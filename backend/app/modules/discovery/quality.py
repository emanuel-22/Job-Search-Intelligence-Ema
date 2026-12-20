"""Content-quality rules: is this a job posting, and is it still open? (RF-Q3, CA-QUAL-4).

Deterministic signal counting. A false "not a job" is cheap to fix because every discard is
reversible; still, the thresholds are conservative and each verdict names the rule that fired.
"""

import re
from dataclasses import dataclass

from app.modules.discovery.normalize import fold
from app.modules.discovery.schemas import PostingCandidate

# Each signal is a family of regex alternatives over accent-folded, lowercase text.
_SIGNAL_TERMS: dict[str, tuple[str, ...]] = {
    "requirements": (
        "requisitos", "requerimientos", "requirements", "qualifications", "must have",
        "nice to have", "deseable",
    ),
    "responsibilities": (
        "responsabilidades", "funciones", "tareas", "responsibilities", "what you.ll do",
        "you will",
    ),
    "hiring": (
        "buscamos", "estamos buscando", "nos encontramos en la busqueda", "incorporar",
        "we are looking", "we.re looking", "we are hiring", "we.re hiring", "hiring",
        "join our team", "sumate",
    ),
    "apply": (
        "postula(te|cion|r)?", "aplica(r)?", "apply", "envi(a|ar|anos) (tu )?cv",
        "send (your )?(cv|resume)", "curriculum",
    ),
    "posting": (
        "vacante", "busqueda laboral", "oferta laboral", "oferta de empleo", "empleo",
        "job description", "job offer", "position", "puesto", "posicion",
    ),
    "experience": (
        "anos de experiencia", "years of experience", "experiencia (en|con|de|comprobable)",
        "experience (with|in)",
    ),
    "conditions": (
        "beneficios", "ofrecemos", "benefits", "we offer", "salario", "sueldo", "remuneracion",
        "salary", "compensation", "full ?-?time", "part ?-?time", "relacion de dependencia",
        "contrato", "contractor", "modalidad",
    ),
}  # fmt: skip
JOB_SIGNALS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(rf"\b({'|'.join(terms)})\b")) for name, terms in _SIGNAL_TERMS.items()
)

CLOSED_SIGNALS = re.compile(
    r"\b(no longer accepting applications|this job is no longer available|job is closed|"
    r"position (has been )?filled|ya no (se )?acepta(n)? (postulaciones|solicitudes)|"
    r"(esta )?(busqueda|vacante|oferta) (ha )?(finalizad[oa]|cerrad[oa])|"
    r"este empleo ya no esta disponible|ya no esta disponible)\b"
)

NOT_A_JOB_SIGNALS = re.compile(
    r"\b(webinar|meetup|inscripciones abiertas|curso gratuito|free course|newsletter|"
    r"unsubscribe|darse de baja|evento|event|podcast|bootcamp)\b"
)

MIN_SIGNALS = 2


@dataclass(frozen=True)
class QualityVerdict:
    reason: str  # a reason of the discard catalog: "not_a_job" or "closed"
    rule_ref: str
    detail: str


def assess(candidate: PostingCandidate) -> QualityVerdict | None:
    """None when the content looks like an open job posting."""
    text = fold(f"{candidate.title}\n{candidate.description}")
    if CLOSED_SIGNALS.search(text):
        return QualityVerdict(
            "closed", "closed-text", "El contenido indica que la búsqueda ya está cerrada."
        )
    if candidate.structured:
        return None  # an explicit JobPosting (JSON-LD/API) is a job by definition

    found = [name for name, pattern in JOB_SIGNALS if pattern.search(text)]
    negative = NOT_A_JOB_SIGNALS.search(text)
    if len(found) < MIN_SIGNALS:
        return QualityVerdict(
            "not_a_job",
            "job-signals-min",
            f"Se encontraron {len(found)} señales de vacante (mínimo {MIN_SIGNALS}): "
            f"{', '.join(found) or 'ninguna'}.",
        )
    if negative and len(found) < MIN_SIGNALS + 1:
        return QualityVerdict(
            "not_a_job",
            "non-job-content",
            f"Parece contenido de otro tipo («{negative.group(0)}») con pocas señales de vacante.",
        )
    return None

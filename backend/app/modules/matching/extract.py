"""Rule-based requirement extraction (docs/SCORING.md §2). Deterministic and offline.

1. The description is split into lines (bullets, and long paragraphs into sentences).
2. Short lines that look like headings open a section: requirements (`must`), desirable
   (`nice`) or something else (responsibilities, benefits... ignored).
3. Lines inside requirement sections yield requirements:
   - a language with its level ("inglés avanzado", "English B2") -> `language`;
   - years of experience ("3+ años", "at least 5 years") -> `experience`;
   - a degree ("título en Sistemas", "Bachelor's in CS") -> `education`;
   - every dictionary skill mentioned -> one `skill` requirement each;
   - anything else -> `other` (always "unknown": reported, never scored).
4. Without requirement sections the whole text is scanned (lower confidence).
5. A posting written in English that states no English level gets an implicit requirement.

Extraction never invents: every requirement quotes the line it came from (except the
implicit English one, which is flagged as implicit).
"""

import re
from dataclasses import dataclass, field

from app.modules.discovery.normalize import fold
from app.modules.matching.config import CEFR, Category, Kind
from app.modules.matching.dictionary import Dictionary

MAX_QUOTE = 300
MAX_OTHER = 15
MAX_REQUIREMENTS = 60

LANGUAGES = {
    "english": (r"ingles", r"english"),
    "portuguese": (r"portugues", r"portuguese"),
    "french": (r"frances", r"french"),
    "german": (r"aleman", r"german"),
    "italian": (r"italiano", r"italian"),
}
LANGUAGE_LABELS = {
    "english": "Inglés",
    "portuguese": "Portugués",
    "french": "Francés",
    "german": "Alemán",
    "italian": "Italiano",
    "spanish": "Español",
}
# Checked in order: explicit CEFR codes first, then words (most demanding first).
_LEVELS: tuple[tuple[CEFR, re.Pattern[str]], ...] = (
    ("C2", re.compile(r"\b(c2|nativ[oa]|native|bilingue|bilingual|proficient)\b")),
    (
        "C1",
        re.compile(
            r"\b(c1|avanzad[oa]|advanced|fluent|fluid[oa]|fluency|fluencia|excellent|excelente)\b"
        ),
    ),
    (
        "B2",
        re.compile(
            r"\b(b2|upper[- ]intermediate|intermedio[- ]avanzado|strong|solid|solido|"
            r"conversacional|conversational|professional working)\b"
        ),
    ),
    ("B1", re.compile(r"\b(b1|intermedi[oa]|intermediate|good|buen[oa]?)\b")),
    ("A2", re.compile(r"\b(a2|basic[oa]?|basic|elemental)\b")),
    ("A1", re.compile(r"\b(a1)\b")),
)

_YEARS = re.compile(
    r"\b(?:al menos|minimo|minimum(?: of)?|at least|mas de|more than|over)?\s*"
    r"(\d{1,2}(?:[.,]5)?)\s*\+?\s*(?:(?:-|a|to|o)\s*\d{1,2}\s*)?\+?\s*"
    r"(?:anos|ano|years?|yrs?)\b"
)
_EXPERIENCE_WORD = re.compile(r"\b(experiencia|experience|exp|trayectoria|track record)\b")
_DEGREE = re.compile(
    r"\b(titulo|graduad[oa]s?|egresad[oa]s?|licenciad[oa]|licenciatura|carrera universitaria|"
    r"estudios universitarios|universitari[oa]|degree|bachelor'?s?|master'?s|maestria|"
    r"estudiante avanzad[oa]|estudiantes? de|ingenier[oa] en|bs in|ba in|bsc|msc)\b"
)
_NICE_MARKER = re.compile(
    r"\b(deseable|deseables|valorable|valoraremos|se valorara|nice to have|a plus|is a plus|"
    r"plus|bonus|preferred|preferably|preferentemente|ideally|idealmente|sumara|opcional)\b"
)

_MUST_HEADING = re.compile(
    r"^(requisitos|requerimientos|requirements|qualifications|minimum qualifications|"
    r"basic qualifications|required|what you('ll| will)? need|what we('re| are) looking for|"
    r"what you bring|you have|you bring|about you|who you are|your profile|tu perfil|perfil|"
    r"lo que buscamos|que buscamos|buscamos|conocimientos|skills|experiencia|must haves?|"
    r"excluyente|what makes you|ideal candidate|candidat[oa] ideal|que necesitas|"
    r"que esperamos|lo que esperamos|habilidades|competencias|knowledge|what we look for|"
    r"who you might be|preferred background|requisitos excluyentes)"
)
_NICE_HEADING = re.compile(
    r"(deseable|valorable|nice to have|plus|bonus|preferred|se valorara|opcional|sumaria|"
    r"would be (great|nice)|extra points)"
)
_OTHER_HEADING = re.compile(
    r"^(responsabilidades|responsibilities|tareas|funciones|what you('ll| will) do|your role|"
    r"el rol|the role|day to day|beneficios|benefits|ofrecemos|we offer|what we offer|perks|"
    r"about (us|the company|the role|the team|gitlab)|sobre (nosotros|la empresa|el rol)|"
    r"quienes somos|compensation|salary|how to apply|proceso|condiciones|modalidad|"
    r"lugar de trabajo|why join|our team|mision|descripcion|description|overview|summary|"
    r"in this role|projects?|proyectos?|que haras|que vas a hacer|tu dia a dia|"
    r"salario publicado|hiring process|the team|equipo)"
)
_ENGLISH_WORDS = frozenset(
    "the and with you we our will for are to of in is your team experience".split()  # noqa: SIM905
)
_SPANISH_WORDS = frozenset(
    "el la los las con para que una del por experiencia equipo somos buscamos tu".split()  # noqa: SIM905
)


@dataclass(frozen=True)
class Requirement:
    text: str
    kind: Kind
    category: Category
    quote: str
    skill: str | None = None
    years: float | None = None
    area: str | None = None  # skill or role family the experience must be in
    language: str | None = None
    level: CEFR | None = None
    implicit: bool = False


@dataclass
class Extraction:
    requirements: list[Requirement] = field(default_factory=list)
    sections_found: bool = False
    posting_language: str = "unknown"  # "english" / "spanish" / "unknown"


def split_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in re.split(r"\n|•|·|▪|◦|\u2022|(?<=\s)- ", text):
        line = raw.strip(" \t-*–—")
        if not line:
            continue
        if len(line) > 250:
            lines.extend(s.strip() for s in re.split(r"(?<=[.;!?])\s+", line) if s.strip())
        else:
            lines.append(line)
    return lines


def heading_kind(line: str, mentions_skills: bool = False) -> str | None:
    """'must' / 'nice' / 'other' when the line is a section heading, else None.

    A heading ends with ':' or is a short line that names no skill: "Experiencia con Jira"
    is a requirement, not the start of an "Experiencia" section."""
    folded = _plain(line)
    if not folded or len(folded) > 70 or len(folded.split()) > 8:
        return None
    if not line.rstrip().endswith(":") and (mentions_skills or len(folded.split()) > 5):
        return None
    if _NICE_HEADING.search(folded) and "excluyente" not in folded:
        return "nice"
    if _MUST_HEADING.match(folded):
        return "must"
    if _OTHER_HEADING.match(folded):
        return "other"
    return None


def _plain(text: str) -> str:
    """Folded text without hyphens and brackets ("Nice-to-Have:" -> "nice to have")."""
    return re.sub(r"\s+", " ", re.sub(r"[-–—_()\[\]]", " ", fold(text))).strip(" :.")


def _subheading_kind(line: str) -> str:
    """Unrecognized short line ending in ':' -> what it most likely introduces."""
    plain = _plain(line)
    if _NICE_HEADING.search(plain) or _NICE_MARKER.search(plain):
        return "nice"
    if re.search(
        r"\b(buscamos|requisit|requerim|conocimiento|experiencia|experience|skills|need|"
        r"looking for)",
        plain,
    ):
        return "must"
    return "other"


def years_of(text: str) -> float | None:
    """Years of experience stated in a requirement ("3+ años", "at least 5 years")."""
    match = _YEARS.search(fold(text))
    if not match:
        return None
    years = float(match.group(1).replace(",", "."))
    return years if 0 < years <= 30 else None


def detect_language(text: str) -> str:
    words = re.findall(r"[a-z]+", fold(text))
    english = sum(w in _ENGLISH_WORDS for w in words)
    spanish = sum(w in _SPANISH_WORDS for w in words)
    if english >= 5 and english > 2 * spanish:
        return "english"
    if spanish >= 5 and spanish > english:
        return "spanish"
    return "unknown"


def level_of(folded: str) -> CEFR | None:
    for level, pattern in _LEVELS:
        if pattern.search(folded):
            return level
    return None


class RuleExtractor:
    name = "rules"

    def __init__(self, dictionary: Dictionary, implicit_english: CEFR | None = "B2") -> None:
        self.dictionary = dictionary
        self.implicit_english = implicit_english

    def extract(self, title: str, description: str) -> Extraction:
        lines = split_lines(description)
        sections = self._sectioned(lines)
        result = Extraction(posting_language=detect_language(description))
        result.sections_found = any(kind in ("must", "nice") for kind, _ in sections)
        if result.sections_found:
            candidates = [(k, line) for k, line in sections if k in ("must", "nice")]
        else:  # no requirement headings: read everything not under another known section
            candidates = [("must", line) for k, line in sections if k is None]

        seen: set[tuple[str, str]] = set()
        others = 0
        for section_kind, line in candidates:
            folded = fold(line)
            nice = section_kind == "nice" or _NICE_MARKER.search(_plain(line))
            kind: Kind = "nice" if nice else "must"
            found = self._from_line(line, folded, kind, require_context=not result.sections_found)
            if (
                not found
                and result.sections_found
                and others < MAX_OTHER
                and len(line.split()) >= 3
            ):
                found = [
                    Requirement(
                        text=line[:160], kind=kind, category="other", quote=line[:MAX_QUOTE]
                    )
                ]
                others += 1
            for req in found:
                key = (req.category, req.skill or req.language or req.area or req.text)
                if key in seen:
                    continue
                seen.add(key)
                result.requirements.append(req)
                if len(result.requirements) >= MAX_REQUIREMENTS:
                    return result

        has_english = any(r.language == "english" for r in result.requirements)
        if result.posting_language == "english" and not has_english and self.implicit_english:
            level = self.implicit_english
            result.requirements.append(
                Requirement(
                    text=f"Inglés {level} (la vacante está escrita en inglés)",
                    kind="must",
                    category="language",
                    quote="",
                    language="english",
                    level=level,
                    implicit=True,
                )
            )
        return result

    def _sectioned(self, lines: list[str]) -> list[tuple[str | None, str]]:
        current: str | None = None
        out: list[tuple[str | None, str]] = []
        for line in lines:
            kind = heading_kind(line, bool(self.dictionary.find_skills(line)))
            if kind is None and line.rstrip().endswith(":") and len(line.split()) <= 10:
                kind = _subheading_kind(line)  # "También buscamos experiencia en:"
            if kind is not None:
                current = kind
                continue
            # Inline heading: "Requisitos: Python, SQL y Scrum".
            head, sep, rest = line.partition(":")
            if sep and rest.strip() and (inline := heading_kind(head + ":")) is not None:
                current = inline
                line = rest.strip()
            out.append((current, line))
        return out

    def _from_line(
        self, line: str, folded: str, kind: Kind, require_context: bool
    ) -> list[Requirement]:
        quote = line[:MAX_QUOTE]
        language = next(
            (
                lang
                for lang, patterns in LANGUAGES.items()
                if any(re.search(rf"\b{p}\b", folded) for p in patterns)
            ),
            None,
        )
        if language:
            level = level_of(folded) or ("B2" if not require_context else None)
            if level:
                label = LANGUAGE_LABELS[language]
                return [
                    Requirement(
                        text=f"{label} {level}",
                        kind=kind,
                        category="language",
                        quote=quote,
                        language=language,
                        level=level,
                    )
                ]

        found: list[Requirement] = []
        skills = self.dictionary.find_skills(line)
        years_match = _YEARS.search(folded)
        if years_match and (_EXPERIENCE_WORD.search(folded) or not require_context):
            years = float(years_match.group(1).replace(",", "."))
            if 0 < years <= 30:
                area = self.dictionary.primary_role(line) or (skills[0].skill if skills else None)
                where = f" en {self._area_label(area)}" if area else ""
                found.append(
                    Requirement(
                        text=f"{years:g}+ años de experiencia{where}",
                        kind=kind,
                        category="experience",
                        quote=quote,
                        years=years,
                        area=area,
                    )
                )
        if _DEGREE.search(folded):
            found.append(
                Requirement(
                    text="Título universitario o formación afín",
                    kind=kind,
                    category="education",
                    quote=quote,
                )
            )
        found.extend(
            Requirement(text=hit.skill, kind=kind, category="skill", quote=quote, skill=hit.skill)
            for hit in skills
        )
        return found

    def _area_label(self, area: str) -> str:
        if area in self.dictionary.config.roles:
            return self.dictionary.label(area).lower()
        return area

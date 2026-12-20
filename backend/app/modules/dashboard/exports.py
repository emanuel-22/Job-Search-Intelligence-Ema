"""Exports: the opportunities list as CSV, and the HTML report of one search (RF-T3, CA-REP-1).

Both contain posting text written by third parties, so both treat it as untrusted:
- CSV: a cell starting with `=`, `+`, `-`, `@` (or a tab/CR) is a formula for Excel/Sheets
  ("CSV injection"); such cells are prefixed with `'` so they are shown as text.
- HTML: Jinja2 with autoescape (no markup from postings is ever rendered), links only when they
  are http(s) (a `javascript:` URL would run code on click), no external resources, and the
  endpoint that serves it sends a restrictive Content-Security-Policy.
"""

import csv
import io
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.modules.discovery.models import JobPosting
from app.modules.matching.models import Evaluation
from app.modules.tracker.service import STATUS_LABELS

WORK_MODE_LABELS = {
    "remote": "Remoto",
    "hybrid": "Híbrido",
    "onsite": "Presencial",
    "unknown": "Sin dato",
}
PRIORITY_LABELS = {"high": "Alta", "medium": "Media", "low": "Baja", "excluded": "Excluida"}
DATE_CONFIDENCE_LABELS = {
    "confirmed": "Confirmada",
    "estimated": "Estimada",
    "unknown": "Desconocida",
}
POSTING_STATUS_LABELS = {"open": "Abierta", "closed": "Cerrada", "discarded": "Descartada"}

CSV_HEADER = (
    "Empresa",
    "Puesto",
    "Fecha de publicación",
    "Confianza de la fecha",
    "Ubicación",
    "Modalidad",
    "Seniority",
    "Salario publicado",
    "Fuente",
    "Compatibilidad estimada",
    "Prioridad",
    "CV recomendado",
    "Estado de candidatura",
    "Estado de la vacante",
    "Enlace original",
    "Enlace de postulación",
    "Correo publicado",
)
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

Row = tuple[JobPosting, Evaluation | None, str]  # posting, evaluation, application status


@dataclass(frozen=True)
class ReportPosting:
    title: str
    company: str
    location: str
    work_mode: str
    published: str
    date_confirmed: bool
    score: str
    priority: str
    priority_key: str
    application: str
    posting_status: str
    url: str | None


def safe_cell(value: str) -> str:
    return f"'{value}" if value.startswith(FORMULA_PREFIXES) else value


def safe_url(url: str | None) -> str | None:
    """The URL if it is a plain http(s) link; None otherwise (never render other schemes)."""
    if not url:
        return None
    try:
        scheme = urlsplit(url).scheme.lower()
    except ValueError:
        return None
    return url if scheme in ("http", "https") else None


def local(dt: datetime | None, tz: ZoneInfo, with_time: bool = False) -> str:
    if dt is None:
        return ""
    return dt.astimezone(tz).strftime("%d/%m/%Y %H:%M" if with_time else "%d/%m/%Y")


def salary(p: JobPosting) -> str:
    def fmt(v: Decimal) -> str:
        return f"{v:,.0f}".replace(",", ".")

    if p.salary_min is None and p.salary_max is None:
        return ""
    if p.salary_min is not None and p.salary_max is not None and p.salary_min != p.salary_max:
        amount = f"{fmt(p.salary_min)}–{fmt(p.salary_max)}"
    else:
        amount = fmt(p.salary_min if p.salary_min is not None else p.salary_max)  # type: ignore[arg-type]
    return " ".join(x for x in (amount, p.salary_currency, p.salary_period) if x)


def _published(p: JobPosting) -> datetime:
    return p.reposted_at or p.posted_at or p.first_discovered_at


def _company(p: JobPosting) -> str:
    return (p.company.name if p.company else p.company_name_raw) or ""


def _score(ev: Evaluation | None) -> str:
    return "" if ev is None or ev.score is None else f"{ev.score:.1f}".replace(".", ",")


def opportunities_csv(rows: list[Row], tz: ZoneInfo) -> str:
    """CSV (RFC 4180, comma separated) with a UTF-8 BOM so Excel shows accents correctly."""
    out = io.StringIO()
    out.write("\ufeff")
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for p, ev, status in rows:
        values = (
            _company(p),
            p.title,
            local(_published(p), tz),
            DATE_CONFIDENCE_LABELS.get(p.date_confidence, p.date_confidence),
            p.location or "",
            WORK_MODE_LABELS.get(p.work_mode, p.work_mode),
            p.seniority or "",
            salary(p),
            p.source.key,
            _score(ev),
            PRIORITY_LABELS.get(ev.priority, ev.priority) if ev else "Sin evaluar",
            (ev.recommended_cv_key or "") if ev else "",
            STATUS_LABELS.get(status, status),
            POSTING_STATUS_LABELS.get(p.status, p.status),
            p.canonical_url or "",
            p.apply_url or "",
            p.apply_email or "",
        )
        writer.writerow([safe_cell(v) for v in values])
    return out.getvalue()


def report_posting(
    p: JobPosting, ev: Evaluation | None, status: str, tz: ZoneInfo
) -> ReportPosting:
    return ReportPosting(
        title=p.title,
        company=_company(p),
        location=p.location or "",
        work_mode=WORK_MODE_LABELS.get(p.work_mode, p.work_mode),
        published=local(_published(p), tz),
        date_confirmed=p.date_confidence == "confirmed",
        score=_score(ev),
        priority=PRIORITY_LABELS.get(ev.priority, ev.priority) if ev else "Sin evaluar",
        priority_key=ev.priority if ev else "unscored",
        application=STATUS_LABELS.get(status, status),
        posting_status=POSTING_STATUS_LABELS.get(p.status, p.status),
        url=safe_url(p.canonical_url),
    )


_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_report(context: dict) -> str:
    return _env.get_template("search_report.html.j2").render(**context)

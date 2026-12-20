"""Publication-date parsing and confidence (ADR-0015).

- `confirmed`: an explicit timestamp from the source (API field, JSON-LD `datePosted`).
- `estimated`: derived from relative text ("hace 3 días") or typed by the user.
- `unknown`: nothing verifiable. Such postings never count as "new" and go to the
  "Fecha no verificada" tab.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.modules.discovery.normalize import fold
from app.modules.discovery.schemas import DateConfidence, DateSource

_UNITS = {
    "minuto": timedelta(minutes=1), "minute": timedelta(minutes=1), "min": timedelta(minutes=1),
    "hora": timedelta(hours=1), "hour": timedelta(hours=1), "h": timedelta(hours=1),
    "dia": timedelta(days=1), "day": timedelta(days=1), "d": timedelta(days=1),
    "semana": timedelta(weeks=1), "week": timedelta(weeks=1), "w": timedelta(weeks=1),
    "mes": timedelta(days=30), "month": timedelta(days=30),
}  # fmt: skip
_WORD_NUMBERS = {"un": 1, "una": 1, "a": 1, "an": 1, "one": 1}

_HACE = re.compile(r"\bhace\s+(\d+|un|una)\+?\s+(minuto|hora|dia|semana|mes)(?:s|es)?\b")
_AGO = re.compile(r"\b(\d+|a|an|one)\+?\s*(minute|hour|day|week|month|min|h|d|w)s?\s+ago\b")
_TODAY = re.compile(r"\b(publicad[oa]|posted|published)\s+(hoy|today)\b")
_YESTERDAY = re.compile(r"\b(publicad[oa]|posted|published)\s+(ayer|yesterday)\b")


@dataclass(frozen=True)
class DateInfo:
    posted_at: datetime | None
    confidence: DateConfidence
    source: DateSource


UNKNOWN = DateInfo(None, "unknown", "none")


def parse_iso(value: str | None, tz: ZoneInfo) -> datetime | None:
    """ISO 8601 date or datetime -> aware UTC. A bare date is midnight in the app timezone."""
    if not value:
        return None
    raw = value.strip()
    try:
        if len(raw) == 10:
            return at_local_midnight(date.fromisoformat(raw), tz)
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(UTC)


def at_local_midnight(day: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)


def parse_relative(text: str, now: datetime) -> datetime | None:
    """ "hace 3 días", "posted 2 weeks ago", "publicado ayer" -> now minus that span."""
    folded = fold(text)
    if _TODAY.search(folded):
        return now
    if _YESTERDAY.search(folded):
        return now - timedelta(days=1)
    for pattern in (_HACE, _AGO):
        match = pattern.search(folded)
        if match:
            amount_raw, unit = match.groups()
            amount = _WORD_NUMBERS.get(amount_raw) or int(amount_raw)
            return now - amount * _UNITS[unit]
    return None

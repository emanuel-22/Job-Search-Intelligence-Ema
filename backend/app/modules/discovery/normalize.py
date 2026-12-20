"""Deterministic normalization of company, title, seniority, location, work mode and salary.

Rules are intentionally conservative: when a value cannot be read with confidence the result
is `None`/`"unknown"` instead of a guess ("nunca inventar"). Limitations are documented in
docs/SCORING.md §2 and will be refined with real data.
"""

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.modules.discovery.schemas import WorkMode


def fold(text: str) -> str:
    """Lowercase, strip accents and collapse whitespace ("Ingeniería  IA" -> "ingenieria ia")."""
    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", without_marks).strip().lower()


def _words(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w+#]+", " ", fold(text))).strip()


# --- company ---------------------------------------------------------------------------------

LEGAL_SUFFIXES = frozenset(
    {
        "sa", "srl", "sas", "sau", "sl", "slu", "sapi", "ltda", "spa", "sac", "saic", "sca",
        "inc", "llc", "ltd", "limited", "plc", "gmbh", "ag", "bv", "corp", "corporation", "co",
        "company",
    }
)  # fmt: skip


def normalize_company(name: str) -> str:
    """ "Acme Argentina S.R.L." -> "acme argentina"; "ACME, Inc." -> "acme"; "X S. A." -> "x"."""
    tokens = _words(name.replace(".", "")).split()
    # Join runs of single letters ("s a" -> "sa") so spaced suffixes are recognized.
    merged: list[str] = []
    in_letter_run = False
    for token in tokens:
        if len(token) == 1 and token.isalpha() and in_letter_run:
            merged[-1] += token
            continue
        merged.append(token)
        in_letter_run = len(token) == 1 and token.isalpha()
    while len(merged) > 1 and merged[-1] in LEGAL_SUFFIXES:
        merged.pop()
    return " ".join(merged)


# --- title and seniority ---------------------------------------------------------------------

_GENDER_MARKERS = re.compile(r"\((?:m/f/d|m/w/d|f/m/d|h/m|m/f|f/m|all genders)\)", re.IGNORECASE)

# Checked in order: semi-senior before senior, lead/manager after the generic levels.
SENIORITY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("intern", re.compile(r"\b(trainee|intern(ship)?|pasante|practicante|becari[oa])\b")),
    ("junior", re.compile(r"\b(junior|jr)\b")),
    ("semi-senior", re.compile(r"\b(semi ?-?senior|ssr|semi ?sr|mid ?-?level|mid|intermediate)\b")),
    ("senior", re.compile(r"\b(senior|sr)\b")),
    ("lead", re.compile(r"\b(lead|lider|tech lead|staff|principal)\b")),
    ("manager", re.compile(r"\b(manager|head of|director|gerente|jefe)\b")),
)


def normalize_title(title: str) -> str:
    return _words(_GENDER_MARKERS.sub(" ", title))


def detect_seniority(title: str) -> str | None:
    folded = fold(title).replace("-", " ").replace(".", " ")
    for level, pattern in SENIORITY_PATTERNS:
        if pattern.search(folded):
            return level
    return None


# --- location and work mode ------------------------------------------------------------------

LOCATION_ALIASES: dict[str, tuple[str, ...]] = {
    "caba": (
        "caba",
        "capital federal",
        "ciudad autonoma de buenos aires",
        "ciudad de buenos aires",
        "buenos aires city",
        "autonomous city of buenos aires",
        "cdad autonoma de buenos aires",
    ),
    "remote": ("remote", "remoto", "anywhere", "worldwide", "global"),
}


def normalize_location(location: str | None) -> str | None:
    if not location:
        return None
    words = _words(location)
    for canonical, aliases in LOCATION_ALIASES.items():
        if any(re.search(rf"\b{re.escape(alias)}\b", words) for alias in aliases):
            return canonical
    return words or None


_HYBRID = re.compile(r"\b(hibrid[oa]|hybrid)\b")
_ONSITE = re.compile(r"\b(presencial|on ?-?site|in ?-?office|en oficina)\b")
_REMOTE = re.compile(r"\b(remot[oa]s?|remote|teletrabajo|home ?office|work from home|wfh)\b")
_NEGATED_REMOTE = re.compile(r"\b(no|not|sin)\s+(es\s+)?(remot[oa]|remote)\b")


def detect_work_mode(text: str) -> WorkMode:
    """Hybrid wins; remote vs. onsite only when unambiguous; otherwise "unknown"."""
    folded = fold(text)
    if _HYBRID.search(folded):
        return "hybrid"
    remote = bool(_REMOTE.search(folded)) and not _NEGATED_REMOTE.search(folded)
    onsite = bool(_ONSITE.search(folded))
    if remote and not onsite:
        return "remote"
    if onsite and not remote:
        return "onsite"
    return "unknown"


# --- salary ----------------------------------------------------------------------------------

_CURRENCY = r"(?P<{name}>usd|us\$|u\$s|u\$d|ars|ar\$|eur|€|d[oó]lares|pesos|euros)"
# "2.800.000" | "2,5" | "3000", optionally followed by a multiplier ("3k", "2,8 millones").
_AMOUNT = (
    r"(?P<{name}>\d{{1,3}}(?:[.,]\d{{3}})+(?:[.,]\d{{1,2}})?|\d+(?:[.,]\d+)?)"
    r"\s*(?P<{mult}>k|m|mil|millones?|mm)?\b"
)
SALARY_RE = re.compile(
    _CURRENCY.format(name="cur1")
    + r"?\s*"
    + _AMOUNT.format(name="a", mult="ma")
    + r"(?:\s*(?:-|–|a|to|hasta)\s*"
    + _CURRENCY.format(name="cur2")
    + r"?\s*"
    + _AMOUNT.format(name="b", mult="mb")
    + r")?\s*"
    + _CURRENCY.format(name="cur3")
    + r"?",
    re.IGNORECASE,
)
_CURRENCY_CODES = {
    "usd": "USD", "us$": "USD", "u$s": "USD", "u$d": "USD", "dolares": "USD", "dólares": "USD",
    "ars": "ARS", "ar$": "ARS", "pesos": "ARS", "eur": "EUR", "€": "EUR", "euros": "EUR",
}  # fmt: skip
_MULTIPLIERS = {
    "k": 1_000, "mil": 1_000, "m": 1_000_000, "mm": 1_000_000, "millon": 1_000_000,
    "millones": 1_000_000,
}  # fmt: skip
_MONTHLY = re.compile(r"(mensual|por mes|/ ?mes|al mes|per month|/ ?month|monthly|/ ?mo\b)")
_YEARLY = re.compile(
    r"(anual|por ano|al ano|per year|/ ?year|annual|yearly|per annum|/ ?yr\b|a year)"
)


@dataclass(frozen=True)
class Salary:
    minimum: Decimal
    maximum: Decimal | None
    currency: str
    period: str | None


def _parse_amount(raw: str, multiplier: str | None) -> Decimal | None:
    value = raw
    if "." in value and "," in value:
        decimal_sep = "." if value.rfind(".") > value.rfind(",") else ","
        thousands = "," if decimal_sep == "." else "."
        value = value.replace(thousands, "").replace(decimal_sep, ".")
    elif "." in value or "," in value:
        sep = "." if "." in value else ","
        groups = value.split(sep)
        if all(len(g) == 3 for g in groups[1:]) and len(groups[0]) <= 3 and not multiplier:
            value = value.replace(sep, "")  # thousands: "2.800.000"
        else:
            value = value.replace(sep, ".")  # decimal: "2.8" (usually with a multiplier)
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    if multiplier:
        amount *= _MULTIPLIERS[fold(multiplier)]
    return amount if amount > 0 else None


def parse_salary(text: str) -> Salary | None:
    """First amount (or range) with an explicit currency, e.g. "USD 2.000 - 3.000 mensuales".

    A bare "$" is ignored on purpose: it can be ARS or USD, and guessing would be inventing.
    """
    for match in SALARY_RE.finditer(text):
        currency_token = match.group("cur1") or match.group("cur2") or match.group("cur3")
        if not currency_token:
            continue
        minimum = _parse_amount(match.group("a"), match.group("ma"))
        if minimum is None:
            continue
        maximum = (
            _parse_amount(match.group("b"), match.group("mb") or match.group("ma"))
            if match.group("b")
            else None
        )
        if maximum is not None and maximum < minimum:
            maximum = None
        window = fold(text[max(0, match.start() - 60) : match.end() + 60])
        period = (
            "monthly" if _MONTHLY.search(window) else "yearly" if _YEARLY.search(window) else None
        )
        return Salary(minimum, maximum, _CURRENCY_CODES[currency_token.lower()], period)
    return None


# --- identity --------------------------------------------------------------------------------


def fingerprint(company_normalized: str | None, title_normalized: str, place: str | None) -> str:
    """sha256(company | title | location-or-work-mode). Used only when the company is known."""
    raw = f"{company_normalized or ''}|{title_normalized}|{place or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

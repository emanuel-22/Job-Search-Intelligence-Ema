"""Exclusion filters (docs/SCORING.md §1): deterministic, applied before any scoring.

A filter only excludes on explicit evidence. Unknown work mode, unknown location or an
unpublished salary never exclude a posting.

- Work mode outside your modes (e.g. 100 % on-site when you accept remote/hybrid).
- Hybrid/on-site away from your allowed locations, or remote restricted to other countries:
  excluded, unless you are open to relocation (then it only subtracts points).
- Published salary below your minimum, compared only in the same currency (no exchange
  rates: your profile can declare one minimum per currency).
- Excluded companies and keywords.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.modules.discovery.normalize import LOCATION_ALIASES, fold, normalize_location
from app.modules.profile.schemas import Preferences

WORK_MODE_LABELS = {"remote": "remoto", "hybrid": "híbrido", "onsite": "presencial"}
PERIOD_LABELS = {"monthly": "mes", "yearly": "año"}

# Places a remote posting may be restricted to that include someone living in Argentina.
_REMOTE_COMPATIBLE = (
    "argentina", "latam", "lat am", "latin america", "latinoamerica", "america latina",
    "south america", "sudamerica", "americas", "worldwide", "anywhere", "global", "buenos aires",
    "caba", "lac", "western hemisphere", "southern cone", "cono sur",
)  # fmt: skip
# Countries, regions and cities that, alone, mean "somewhere else".
_OTHER_PLACES = (
    "united states", "usa", "us", "u s", "north america", "canada", "mexico", "brazil", "brasil",
    "colombia", "chile", "peru", "uruguay", "paraguay", "bolivia", "ecuador", "venezuela",
    "costa rica", "europe", "emea", "eu", "uk", "united kingdom", "england", "ireland",
    "germany", "france", "spain", "espana", "portugal", "netherlands", "poland", "italy",
    "switzerland", "sweden", "romania", "india", "apac", "asia", "australia", "new zealand",
    "israel", "singapore", "japan", "philippines", "south africa", "nigeria", "egypt", "turkey",
    "new york", "san francisco", "seattle", "austin", "boston", "chicago", "los angeles",
    "london", "berlin", "madrid", "barcelona", "lisbon", "amsterdam", "toronto", "vancouver",
    "sao paulo", "rio de janeiro", "mexico city", "bogota", "medellin", "santiago", "lima",
    "montevideo", "cordoba", "rosario", "mendoza", "dublin", "paris", "warsaw", "bangalore",
)  # fmt: skip


@dataclass(frozen=True)
class PostingFacts:
    title: str
    company: str | None
    location: str | None
    work_mode: str
    description: str
    seniority: str | None = None
    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    salary_currency: str | None = None
    salary_period: str | None = None


@dataclass(frozen=True)
class Exclusion:
    reason: str  # a posting_discards reason: filter_work_mode, filter_location...
    detail: str


@dataclass
class FilterResult:
    exclusions: list[Exclusion] = field(default_factory=list)
    relocation: str | None = None  # why the posting would need relocation (if allowed)
    salary_monthly: Decimal | None = None  # published salary per month (for the target check)


def _has(folded: str, phrases: tuple[str, ...] | list[str] | set[str]) -> list[str]:
    return [p for p in phrases if re.search(rf"(?<![\w]){re.escape(p)}(?![\w])", folded)]


def allowed_location_terms(preferences: Preferences) -> set[str]:
    terms: set[str] = set()
    for location in preferences.allowed_locations:
        if normalize_location(location) == "caba":
            terms.update(LOCATION_ALIASES["caba"])
            terms.add("buenos aires")
        else:
            terms.add(fold(location))
    return terms


# A published monthly salary below this fraction of the floor is treated as a data error.
PLAUSIBLE_SALARY_RATIO = Decimal("0.1")


def monthly(amount: Decimal, period: str | None) -> Decimal:
    return amount / 12 if period == "yearly" else amount


def salary_floors(preferences: Preferences) -> dict[str, Decimal]:
    """Minimum monthly salary per currency (main minimum plus declared alternatives)."""
    floors: dict[str, Decimal] = {}
    if preferences.min_salary and preferences.salary_currency:
        floors[preferences.salary_currency] = monthly(
            preferences.min_salary, preferences.salary_period
        )
    for alt in preferences.alternative_min_salaries:
        floors.setdefault(alt.currency, monthly(alt.amount, alt.period))
    return floors


def money(amount: Decimal, currency: str) -> str:
    return f"{currency} {amount:,.0f}".replace(",", ".")


def apply_filters(posting: PostingFacts, preferences: Preferences) -> FilterResult:
    result = FilterResult()
    modes = set(preferences.work_modes)
    mode = posting.work_mode
    location = fold(posting.location or "")

    if modes and mode in WORK_MODE_LABELS and mode not in modes:
        wanted = ", ".join(
            WORK_MODE_LABELS[m] for m in preferences.work_modes if m in WORK_MODE_LABELS
        )
        result.exclusions.append(
            Exclusion(
                "filter_work_mode",
                f"La vacante es {WORK_MODE_LABELS[mode]} y buscás: {wanted}.",
            )
        )
    elif mode in ("hybrid", "onsite") and location and preferences.allowed_locations:
        allowed = allowed_location_terms(preferences)
        ambiguous = location in ("argentina",) or not _has(location, _OTHER_PLACES)
        if not _has(location, allowed) and not ambiguous:
            reason = f"Es {WORK_MODE_LABELS[mode]} en {posting.location}, fuera de tus ubicaciones."
            if preferences.relocation:
                result.relocation = reason
            else:
                result.exclusions.append(Exclusion("filter_location", reason))
    elif (
        mode == "remote"
        and location
        and not _has(location, _REMOTE_COMPATIBLE)
        and _has(location, _OTHER_PLACES)
    ):
        reason = f"Remoto sólo para personas en {posting.location}."
        if preferences.relocation:
            result.relocation = reason
        else:
            result.exclusions.append(Exclusion("filter_location", reason))

    # Only a salary with a known period and a plausible amount can exclude: sources sometimes
    # publish hourly rates or thousands ("120" meaning 120k) as if they were the salary.
    published = posting.salary_max or posting.salary_min
    if published and posting.salary_currency and posting.salary_period in ("monthly", "yearly"):
        result.salary_monthly = monthly(published, posting.salary_period)
        floor = salary_floors(preferences).get(posting.salary_currency)
        if floor is not None and result.salary_monthly < floor * PLAUSIBLE_SALARY_RATIO:
            result.salary_monthly = None  # unreliable: neither excludes nor adjusts the score
        elif floor is not None and result.salary_monthly < floor:
            result.exclusions.append(
                Exclusion(
                    "filter_salary",
                    f"Publica hasta {money(result.salary_monthly, posting.salary_currency)} "
                    f"por mes; tu mínimo es {money(floor, posting.salary_currency)}.",
                )
            )

    company = fold(posting.company or "")
    for excluded in preferences.excluded_companies:
        if company and _has(company, [fold(excluded)]):
            result.exclusions.append(
                Exclusion("filter_excluded_company", f"Empresa excluida: {excluded}.")
            )
    text = fold(f"{posting.title}\n{posting.description}")
    for keyword in preferences.excluded_keywords:
        if _has(text, [fold(keyword)]):
            result.exclusions.append(
                Exclusion("filter_excluded_keyword", f"Contiene la palabra excluida «{keyword}».")
            )
    return result

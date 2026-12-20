"""Watchlist: which boards and searches the on-demand search reads (docs/SOURCES_POLICY.md §4).

Three ways to add sources, none of which scrapes anything:
- a careers page URL of a known ATS (`boards.greenhouse.io/<board>`, `jobs.lever.co/<board>`,
  `jobs.ashbyhq.com/<board>`): the board token is read from the URL itself;
- rows of the career-ops employer registry (CC BY 4.0, attribution required), from a local
  `.ndjson` file the user downloads;
- the verified example list (decision D3), easy to disable or delete afterwards.
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

CAREER_OPS_ATTRIBUTION = (
    "Empresa tomada del registro de empleadores de career-ops "
    "(Santiago Fernández de Valderrama y colaboradores), licencia CC BY 4.0: "
    "https://github.com/career-ops-hq/career-ops/tree/main/employers"
)
REMOTIVE_ATTRIBUTION = (
    "Vacantes de Remotive (remotive.com): cada aviso enlaza a su página original."
)
HIMALAYAS_ATTRIBUTION = "Vacantes de Himalayas (himalayas.app)."
GETONBRD_ATTRIBUTION = "Vacantes de Get on Board (getonbrd.com)."

SUPPORTED_ATS = ("greenhouse", "lever", "ashby")


@dataclass(frozen=True)
class SourceSpec:
    key: str
    kind: str
    adapter: str
    label: str
    config: dict[str, Any] = field(default_factory=dict)
    attribution: str | None = None


def source_key(adapter: str, board: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", board.lower()).strip("-")
    return f"{adapter}-{slug}"[:64]


def ats_board(adapter: str, board: str, label: str | None = None, region: str = "us") -> SourceSpec:
    config: dict[str, Any] = {"board": board}
    if region == "eu":
        config["region"] = "eu"
    return SourceSpec(
        key=source_key(adapter, board),
        kind="snapshot",
        adapter=adapter,
        label=label or board,
        config=config,
    )


_BOARD_URLS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("greenhouse", re.compile(r"^(?:job-)?boards(?P<eu>\.eu)?\.greenhouse\.io$")),
    ("lever", re.compile(r"^jobs(?P<eu>\.eu)?\.lever\.co$")),
    ("ashby", re.compile(r"^jobs\.ashbyhq\.com$")),
)


def spec_from_careers_url(url: str, label: str | None = None) -> SourceSpec | None:
    """`https://jobs.lever.co/acme/...` -> Lever board "acme". None if the ATS is not supported."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    segments = [s for s in parts.path.split("/") if s]
    if not segments:
        return None
    for adapter, pattern in _BOARD_URLS:
        match = pattern.match(host)
        if match:
            region = "eu" if match.groupdict().get("eu") else "us"
            board = segments[0] if adapter == "ashby" else segments[0].lower()
            return ats_board(adapter, board, label, region)
    return None


def specs_from_registry(
    lines: Iterable[str],
    ats: Iterable[str] = SUPPORTED_ATS,
    boards: Iterable[str] = (),
    name_contains: str | None = None,
    country: str | None = None,
) -> list[SourceSpec]:
    """Select rows of a career-ops `boards/<ats>/*.ndjson` file.

    Rows are filtered by ATS and by explicit boards, a name fragment or a country code
    (countries are rarely filled in the registry). Retired rows are skipped.
    """
    wanted_ats = {a.lower() for a in ats} & set(SUPPORTED_ATS)
    wanted_boards = {b.lower() for b in boards}
    fragment = (name_contains or "").lower()
    specs: list[SourceSpec] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("retired") or row.get("ats") not in wanted_ats or not row.get("board"):
            continue
        if wanted_boards and row["board"].lower() not in wanted_boards:
            continue
        if fragment and fragment not in str(row.get("name", "")).lower():
            continue
        if country and country.upper() not in [c.upper() for c in row.get("countries") or []]:
            continue
        spec = ats_board(row["ats"], row["board"], row.get("name"), row.get("region", "us"))
        specs.append(
            SourceSpec(
                key=spec.key,
                kind=spec.kind,
                adapter=spec.adapter,
                label=spec.label,
                config={**spec.config, "origin": "career-ops"},
                attribution=CAREER_OPS_ATTRIBUTION,
            )
        )
    return specs


def example_specs() -> list[SourceSpec]:
    """Decision D3: boards verified on 2026-12-19 plus searches based on the target roles."""
    boards = [
        ("greenhouse", "gitlab", "GitLab"),
        ("greenhouse", "wildlifestudios", "Wildlife Studios"),
        ("greenhouse", "nubank", "Nubank"),
        ("lever", "kavak", "Kavak"),
        ("lever", "dlocal", "dLocal"),
        ("ashby", "ramp", "Ramp"),
        ("ashby", "supabase", "Supabase"),
        ("ashby", "linear", "Linear"),
        ("ashby", "posthog", "PostHog"),
        ("ashby", "deel", "Deel"),
        ("ashby", "vercel", "Vercel"),
    ]
    specs = [ats_board(adapter, board, label) for adapter, board, label in boards]
    specs += [
        SourceSpec(
            key="getonbrd",
            kind="search",
            adapter="getonbrd",
            label="Get on Board",
            config={
                "queries": [
                    "analista funcional",
                    "business analyst",
                    "product owner",
                    "scrum master",
                    "project manager",
                    "qa analyst",
                ],
                "max_pages": 3,
            },
            attribution=GETONBRD_ATTRIBUTION,
        ),
        SourceSpec(
            key="himalayas",
            kind="search",
            adapter="himalayas",
            label="Himalayas",
            config={
                "queries": ["business analyst", "product owner", "scrum master", "project manager"],
                "country": "AR",
                "worldwide": True,
                "max_pages": 2,
            },
            attribution=HIMALAYAS_ATTRIBUTION,
        ),
        SourceSpec(
            key="remotive",
            kind="feed",
            adapter="remotive",
            label="Remotive",
            config={"min_interval_hours": 6, "extra_lookback_hours": 48},
            attribution=REMOTIVE_ATTRIBUTION,
        ),
    ]
    return specs

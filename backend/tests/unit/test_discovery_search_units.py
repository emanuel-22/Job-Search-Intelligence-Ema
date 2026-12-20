"""Iteration 3 pure logic: API adapters, HTTP client, search windows and the watchlist.

All HTTP goes through `httpx2.MockTransport` with fictitious payloads (tests/api_payloads.py).
"""

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx2
import pytest

from app.modules.discovery.adapters.ats import AshbyAdapter, GreenhouseAdapter, LeverAdapter
from app.modules.discovery.adapters.boards import (
    GetOnBoardAdapter,
    HimalayasAdapter,
    RemotiveAdapter,
)
from app.modules.discovery.http import HttpFetcher, SourceError, SourceNotFoundError
from app.modules.discovery.ports import FetchWindow, ParseContext
from app.modules.discovery.runner import link_api_url
from app.modules.discovery.search import WindowSettings, custom_window, incremental_window
from app.modules.discovery.watchlist import (
    CAREER_OPS_ATTRIBUTION,
    example_specs,
    spec_from_careers_url,
    specs_from_registry,
)
from tests import api_payloads as p

TZ = ZoneInfo("America/Argentina/Buenos_Aires")
NOW = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)
CTX = ParseContext(now=NOW, timezone=TZ)
WINDOW = FetchWindow(start=NOW - timedelta(days=7), end=NOW)


def _parse_all(adapter):
    return [adapter.parse(item, CTX) for item in adapter.fetch(WINDOW)]


# --- adapters --------------------------------------------------------------------------------


def test_greenhouse_parses_board_and_unescapes_content():
    fetcher = p.fake_fetcher(
        p.route(
            {"boards-api.greenhouse.io/v1/boards/ficticia/jobs": {"jobs": [p.greenhouse_job()]}}
        )
    )
    [c] = _parse_all(GreenhouseAdapter("Ficticia", {"board": "ficticia"}, fetcher))
    assert c.external_id == "4001"
    assert c.company == "Empresa Ficticia"
    assert c.work_mode == "hybrid"  # from the "Work Model" metadata
    assert "<" not in c.description and "analista funcional" in c.description
    assert c.posted_at == datetime(2026, 12, 18, 15, 0, tzinfo=UTC)
    assert c.date_confidence == "confirmed" and c.date_source == "api_field"


def test_greenhouse_eu_region_uses_eu_host():
    seen = []

    def handler(request):
        seen.append(request.url.host)
        return httpx2.Response(200, json={"jobs": []})

    adapter = GreenhouseAdapter("X", {"board": "x", "region": "eu"}, p.fake_fetcher(handler))
    assert list(adapter.fetch(WINDOW)) == []
    assert seen == ["boards-api.eu.greenhouse.io"]


def test_lever_parses_salary_lists_and_epoch_ms():
    fetcher = p.fake_fetcher(p.route({"api.lever.co/v0/postings/ficticia": [p.lever_job()]}))
    [c] = _parse_all(LeverAdapter("Empresa Ficticia", {"board": "ficticia"}, fetcher))
    assert c.title == "Product Owner"
    assert c.company == "Empresa Ficticia"  # Lever does not return the company name
    assert c.work_mode == "remote"
    assert "Requisitos" in c.description and "Scrum" in c.description
    assert (c.salary_min, c.salary_max, c.salary_currency, c.salary_period) == (
        Decimal(2000),
        Decimal(3000),
        "USD",
        "monthly",
    )
    assert c.posted_at == datetime(2026, 12, 18, 10, 0, tzinfo=UTC)


def test_ashby_skips_unlisted_and_reads_compensation():
    jobs = [
        p.ashby_job(),
        p.ashby_job(job_id="bbbbbbbb-0000-4000-8000-000000000003", isListed=False),
    ]
    fetcher = p.fake_fetcher(
        p.route({"api.ashbyhq.com/posting-api/job-board/ficticia": {"jobs": jobs}})
    )
    [c] = _parse_all(AshbyAdapter("Empresa Ficticia", {"board": "ficticia"}, fetcher))
    assert c.work_mode == "hybrid"
    assert c.location == "Buenos Aires / Montevideo"
    assert (c.salary_min, c.salary_period, c.salary_currency) == (Decimal(30000), "yearly", "USD")


def test_getonbrd_dedups_across_queries_and_maps_catalogs():
    def handler(request):
        return httpx2.Response(
            200,
            json={
                "data": [p.getonbrd_job()],
                "meta": {"page": 1, "per_page": 100, "total_pages": 1},
            },
        )

    adapter = GetOnBoardAdapter(
        "Get on Board", {"queries": ["analista", "business analyst"]}, p.fake_fetcher(handler)
    )
    [c] = _parse_all(adapter)  # the same job returned by both queries is yielded once
    assert c.seniority == "semi-senior"
    assert c.employment_type == "Full time"
    assert c.work_mode == "remote"
    assert c.company == "Empresa Ficticia"
    assert "Funciones" in c.description
    assert (c.salary_currency, c.salary_period) == ("USD", "monthly")


def test_getonbrd_stops_paging_before_the_window():
    pages = []
    old = int((WINDOW.start - timedelta(days=1)).timestamp())

    def handler(request):
        pages.append(request.url.params["page"])
        job = p.getonbrd_job(slug=f"job-{len(pages)}", published=old)
        return httpx2.Response(200, json={"data": [job], "meta": {"total_pages": 5}})

    adapter = GetOnBoardAdapter("GOB", {"queries": ["qa"], "max_pages": 5}, p.fake_fetcher(handler))
    assert len(list(adapter.fetch(WINDOW))) == 1
    assert pages == ["1"]


def test_himalayas_queries_each_scope_and_keeps_link_unmodified():
    scopes = []

    def handler(request):
        scopes.append(dict(request.url.params))
        return httpx2.Response(200, json={"jobs": [p.himalayas_job()], "limit": 20})

    adapter = HimalayasAdapter(
        "Himalayas", {"queries": ["product owner"], "country": "AR"}, p.fake_fetcher(handler)
    )
    [c] = _parse_all(adapter)
    assert [s.get("country") or s.get("worldwide") for s in scopes] == ["AR", "true"]
    assert c.url == p.himalayas_job()["applicationLink"]
    assert c.seniority == "semi-senior" and c.salary_period == "yearly"


def test_remotive_naive_dates_are_utc_and_salary_text_is_kept():
    fetcher = p.fake_fetcher(
        p.route({"remotive.com/api/remote-jobs": {"jobs": [p.remotive_job()]}})
    )
    [c] = _parse_all(RemotiveAdapter("Remotive", {}, fetcher))
    assert c.posted_at == datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    assert c.description.startswith("Salario publicado: USD 2500")
    assert c.url.startswith("https://remotive.com/")  # links back, as its terms require


# --- HTTP client -----------------------------------------------------------------------------


def test_fetcher_retries_on_429_and_5xx_then_succeeds():
    answers = iter([httpx2.Response(429, headers={"Retry-After": "2"}), httpx2.Response(503)])
    sleeps: list[float] = []

    def handler(request):
        return next(answers, httpx2.Response(200, json={"ok": True}))

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    fetcher = HttpFetcher(
        client=client, retries=2, backoff_seconds=1, delay_seconds=0.5, sleep=sleeps.append
    )
    assert fetcher.get_json("https://api.example.test/jobs") == {"ok": True}
    assert fetcher.calls == 3
    assert 2.0 in sleeps  # Retry-After honoured


def test_fetcher_gives_up_and_maps_not_found():
    fetcher = p.fake_fetcher(lambda r: httpx2.Response(500))
    with pytest.raises(SourceError):
        fetcher.get_json("https://api.example.test/jobs")
    assert fetcher.calls == 3

    with pytest.raises(SourceNotFoundError):
        p.fake_fetcher(lambda r: httpx2.Response(404)).get_json("https://api.example.test/x")
    assert (
        p.fake_fetcher(lambda r: httpx2.Response(410)).status("https://api.example.test/x") == 410
    )


def test_fetcher_rejects_invalid_json():
    fetcher = p.fake_fetcher(lambda r: httpx2.Response(200, text="<html>"))
    with pytest.raises(SourceError, match="invalid JSON"):
        fetcher.get_json("https://api.example.test/jobs")


# --- windows (CA-SEARCH-1, CA-SEARCH-3) ------------------------------------------------------

WS = WindowSettings(first_search_days=7, overlap=timedelta(minutes=60))


def test_first_window_covers_first_search_days():
    window = incremental_window(None, NOW, WS, timedelta())
    assert (window.start, window.end) == (NOW - timedelta(days=7), NOW)


def test_next_window_starts_at_cursor_minus_overlap_and_extra_lookback():
    cursor = NOW - timedelta(hours=5)
    assert incremental_window(cursor, NOW, WS, timedelta()).start == cursor - timedelta(hours=1)
    remotive = incremental_window(cursor, NOW, WS, timedelta(hours=48))
    assert remotive.start == cursor - timedelta(hours=49)


def test_custom_window_uses_local_days_and_clips_to_now():
    window = custom_window(date(2026, 12, 1), date(2026, 12, 31), NOW, TZ, timedelta())
    assert window.start == datetime(2026, 12, 1, 3, 0, tzinfo=UTC)  # 00:00 in Buenos Aires
    assert window.end == NOW


# --- watchlist -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "adapter", "board", "region"),
    [
        ("https://boards.greenhouse.io/EmpresaFicticia", "greenhouse", "empresaficticia", "us"),
        ("https://job-boards.eu.greenhouse.io/ficticia/jobs/123", "greenhouse", "ficticia", "eu"),
        (
            "https://jobs.lever.co/ficticia/0a1b2c3d-0000-4000-8000-000000000001",
            "lever",
            "ficticia",
            "us",
        ),
        ("https://jobs.ashbyhq.com/Ficticia", "ashby", "Ficticia", "us"),
    ],
)
def test_spec_from_careers_url(url, adapter, board, region):
    spec = spec_from_careers_url(url)
    assert spec is not None
    assert (spec.adapter, spec.config["board"], spec.kind) == (adapter, board, "snapshot")
    assert spec.config.get("region", "us") == region


def test_spec_from_unsupported_url_is_none():
    assert spec_from_careers_url("https://empresa-ficticia.example/careers") is None
    assert spec_from_careers_url("https://jobs.lever.co/") is None


def test_registry_rows_are_filtered_and_attributed():
    rows = [
        {
            "ats": "greenhouse",
            "region": "us",
            "board": "alfa",
            "name": "Alfa Ficticia",
            "countries": ["AR"],
        },
        {"ats": "lever", "region": "eu", "board": "beta", "name": "Beta Ficticia"},
        {"ats": "workday", "region": "us", "board": "gamma", "name": "Gamma"},
        {"ats": "ashby", "region": "us", "board": "delta", "name": "Delta", "retired": True},
    ]
    lines = [json.dumps(r) for r in rows] + ["", "not json"]
    specs = specs_from_registry(lines)
    assert [s.key for s in specs] == ["greenhouse-alfa", "lever-beta"]
    assert specs[1].config == {"board": "beta", "region": "eu", "origin": "career-ops"}
    assert all(s.attribution == CAREER_OPS_ATTRIBUTION for s in specs)
    assert [s.key for s in specs_from_registry(lines, country="ar")] == ["greenhouse-alfa"]
    assert [s.key for s in specs_from_registry(lines, name_contains="beta")] == ["lever-beta"]


def test_example_specs_have_unique_keys_and_attributions_for_boards():
    specs = example_specs()
    assert len({s.key for s in specs}) == len(specs)
    assert all(s.attribution for s in specs if s.kind in ("search", "feed"))
    remotive = next(s for s in specs if s.adapter == "remotive")
    assert remotive.config["min_interval_hours"] == 6


# --- link verification -----------------------------------------------------------------------


def test_link_api_url_for_greenhouse_and_lever():
    assert (
        link_api_url("https://boards.greenhouse.io/ficticia/jobs/4001")
        == "https://boards-api.greenhouse.io/v1/boards/ficticia/jobs/4001"
    )
    uuid_ = "0a1b2c3d-0000-4000-8000-000000000001"
    assert (
        link_api_url(f"https://jobs.eu.lever.co/ficticia/{uuid_}")
        == f"https://api.eu.lever.co/v0/postings/ficticia/{uuid_}"
    )
    assert link_api_url("https://empresa-ficticia.example/jobs/1") is None
    assert link_api_url(None) is None

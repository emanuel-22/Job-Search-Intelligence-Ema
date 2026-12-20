"""Candidacy state machine and export safety rules (no database)."""

import csv
import io

import pytest

from app.modules.dashboard.exports import safe_cell, safe_url
from app.modules.tracker.states import APPLICATION_STATUSES, TRANSITIONS, allowed_next, classify


def test_every_status_has_a_transition_entry():
    assert set(TRANSITIONS) == set(APPLICATION_STATUSES)
    for targets in TRANSITIONS.values():
        assert "new" not in targets  # "new" only means "nothing recorded yet"


@pytest.mark.parametrize(
    ("current", "target", "expected"),
    [
        ("new", "applied_pending", "change"),
        ("applied_pending", "interviewing", "change"),
        ("interviewing", "interviewing", "note"),
        ("new", "interviewing", None),  # cannot interview without applying
        ("rejected", "interviewing", None),  # terminal
        ("discarded", "no_application", "change"),  # reconsidering
        ("new", "new", None),
    ],
)
def test_classify_normal_moves(current, target, expected):
    assert classify(current, target, correction=False) == expected


def test_a_correction_allows_any_status_but_new():
    assert classify("rejected", "interviewing", correction=True) == "correction"
    assert classify("closed", "applied_pending", correction=True) == "correction"
    assert classify("rejected", "new", correction=True) is None
    # Same status stays a note even when flagged.
    assert classify("rejected", "rejected", correction=True) == "note"


def test_allowed_next_keeps_the_canonical_order():
    assert allowed_next("applied_pending") == [
        "interviewing",
        "offer_received",
        "rejected",
        "closed",
    ]
    assert allowed_next("closed") == []


@pytest.mark.parametrize("value", ['=HYPERLINK("x")', "+1", "-2+3", "@SUM(A1)", "\tx"])
def test_formula_like_cells_are_neutralized(value):
    cell = safe_cell(value)
    assert cell.startswith("'")
    # Round-trips through the csv module as plain text.
    out = io.StringIO()
    csv.writer(out).writerow([cell])
    assert next(csv.reader(io.StringIO(out.getvalue()))) == [cell]


def test_plain_cells_are_untouched():
    assert safe_cell("Analista Funcional") == "Analista Funcional"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://empresa.example/jobs/1", "https://empresa.example/jobs/1"),
        ("HTTP://empresa.example/", "HTTP://empresa.example/"),
        ("javascript:alert(1)", None),
        ("data:text/html,<script>", None),
        ("", None),
        (None, None),
    ],
)
def test_only_http_links_are_rendered(url, expected):
    assert safe_url(url) == expected

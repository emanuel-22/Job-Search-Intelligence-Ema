"""The candidacy state machine (docs/DATA_MODEL.md, "Application Tracker").

A posting without an `applications` row is implicitly `new`. Each change is an event; the
current status is a copy of the last event's `to_status` (kept on `applications` so lists can
filter by it without reading the history).

The table below lists the *normal* moves. Mistakes happen ("marqué Rechazada por error"),
so a change can be flagged as a correction: it may go to any status except `new`, and the
history keeps it visible as a correction instead of silently rewriting the past.
"""

from typing import Literal

ApplicationStatus = Literal[
    "new",
    "no_application",
    "availability_pending",
    "applied_pending",
    "interviewing",
    "offer_received",
    "rejected",
    "discarded",
    "closed",
]
APPLICATION_STATUSES: tuple[ApplicationStatus, ...] = (
    "new",
    "no_application",
    "availability_pending",
    "applied_pending",
    "interviewing",
    "offer_received",
    "rejected",
    "discarded",
    "closed",
)
EventKind = Literal["change", "note", "correction"]
EVENT_KINDS: tuple[EventKind, ...] = ("change", "note", "correction")

# Statuses before applying: moving back to one of them (by correction) clears `applied_at`.
BEFORE_APPLYING: frozenset[ApplicationStatus] = frozenset(
    {"new", "no_application", "availability_pending", "discarded"}
)

TRANSITIONS: dict[ApplicationStatus, frozenset[ApplicationStatus]] = {
    "new": frozenset(
        {"no_application", "availability_pending", "applied_pending", "discarded", "closed"}
    ),
    "no_application": frozenset({"availability_pending", "applied_pending", "discarded", "closed"}),
    "availability_pending": frozenset({"no_application", "applied_pending", "discarded", "closed"}),
    "applied_pending": frozenset({"interviewing", "offer_received", "rejected", "closed"}),
    "interviewing": frozenset({"offer_received", "rejected", "closed"}),
    "offer_received": frozenset({"rejected", "closed"}),
    # Reconsidering a posting I had discarded.
    "discarded": frozenset({"no_application", "availability_pending"}),
    # Terminal: only a correction leaves them.
    "rejected": frozenset(),
    "closed": frozenset(),
}


def allowed_next(status: ApplicationStatus) -> list[ApplicationStatus]:
    """The normal next statuses, in the canonical order (for buttons in the UI)."""
    return [s for s in APPLICATION_STATUSES if s in TRANSITIONS[status]]


def classify(
    current: ApplicationStatus, target: ApplicationStatus, correction: bool
) -> EventKind | None:
    """What kind of event moving from `current` to `target` is, or None if it is not allowed."""
    if target == "new":
        return None  # "new" only means "nothing recorded yet"
    if target == current:
        return "note"  # same status: a note in the history (e.g. a second interview)
    if correction:
        return "correction"
    return "change" if target in TRANSITIONS[current] else None

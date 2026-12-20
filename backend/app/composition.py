"""Composition root: wiring between modules that must not import each other.

Discovery runs searches; Matching depends on Discovery. To evaluate the postings a search
brought without Discovery importing Matching (ADR-0013), the entry points (API and CLI)
register Matching as a post-run hook here.
"""

from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.logging_config import get_logger
from app.modules.discovery.runner import register_post_run_hook
from app.modules.matching.service import MatchingService


def evaluate_after_search(session: Session) -> None:
    try:
        summary = MatchingService(session).evaluate_pending()
    except ConflictError:  # no profile yet: nothing to compare against
        get_logger(__name__).info("matching_skipped_no_profile")
        return
    get_logger(__name__).info("matching_after_search", **summary.model_dump())


def register_hooks() -> None:
    register_post_run_hook(evaluate_after_search)

"""Shared pieces for API adapters."""

from datetime import UTC, datetime
from typing import Any

from app.modules.discovery.html_extract import html_to_text
from app.modules.discovery.http import HttpFetcher


class ApiAdapter:
    """Base for adapters that read a public API. One instance serves one configured source.

    `snapshot = True` means the source returns every open posting of a board (ATS): the
    search window filters what is new, and absence in consecutive snapshots means closure.
    `snapshot = False` means a search/feed source queried by date (GetOnBoard, Himalayas...).
    """

    name = ""
    snapshot = False

    def __init__(self, label: str, config: dict[str, Any], fetcher: HttpFetcher) -> None:
        self.label = label
        self.config = config
        self.fetcher = fetcher


def from_epoch(value: Any, milliseconds: bool = False) -> datetime | None:
    if not isinstance(value, int | float) or value <= 0:
        return None
    return datetime.fromtimestamp(value / 1000 if milliseconds else value, tz=UTC)


def text_of(html: str | None) -> str:
    return html_to_text(html) if html else ""


def sections(*parts: tuple[str | None, str | None]) -> str:
    """Join (heading, html) pairs into readable plain text, skipping empty ones."""
    out: list[str] = []
    for heading, body in parts:
        text = text_of(body)
        if text:
            out.append(f"{heading}\n{text}" if heading else text)
    return "\n\n".join(out)

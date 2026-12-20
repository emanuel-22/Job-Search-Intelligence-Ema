"""Source adapter port (ports & adapters, ADR-0014).

An adapter knows one source's format and nothing else: it turns a raw item into a
`PostingCandidate`. Normalization, deduplication, quality rules and persistence are shared by
every source and live in the pipeline (`service.py`), so adding a source never touches them.

- `SourceAdapter.parse` is all an import adapter (manual) needs.
- `FetchingAdapter.fetch` is added by API/feed adapters in Iteration 3; it receives the
  search window computed from the source cursor (ADR-0011).
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from app.modules.discovery.schemas import PostingCandidate


@dataclass(frozen=True)
class RawItem:
    """One document exactly as the source delivered it (stored verbatim in raw_documents)."""

    payload: dict[str, Any]
    external_id: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class ParseContext:
    now: datetime  # from the injectable Clock: relative dates ("hace 2 días") depend on it
    timezone: ZoneInfo


@dataclass(frozen=True)
class FetchWindow:
    start: datetime
    end: datetime


class SourceAdapter(Protocol):
    name: str

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate: ...


class FetchingAdapter(SourceAdapter, Protocol):
    def fetch(self, window: FetchWindow) -> Iterator[RawItem]: ...

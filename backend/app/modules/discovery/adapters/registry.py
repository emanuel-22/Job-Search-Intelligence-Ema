"""Adapter registry: maps `sources.adapter` to the class that reads that source.

Adding a source type = writing an adapter and registering it here; nothing else changes.
"""

from app.modules.discovery.adapters.ats import AshbyAdapter, GreenhouseAdapter, LeverAdapter
from app.modules.discovery.adapters.base import ApiAdapter
from app.modules.discovery.adapters.boards import (
    GetOnBoardAdapter,
    HimalayasAdapter,
    RemotiveAdapter,
)
from app.modules.discovery.http import HttpFetcher
from app.modules.discovery.models import Source

ADAPTERS: dict[str, type[ApiAdapter]] = {
    cls.name: cls
    for cls in (
        GreenhouseAdapter,
        LeverAdapter,
        AshbyAdapter,
        GetOnBoardAdapter,
        HimalayasAdapter,
        RemotiveAdapter,
    )
}
ATS_ADAPTERS = frozenset({"greenhouse", "lever", "ashby"})


def build_adapter(source: Source, fetcher: HttpFetcher) -> ApiAdapter:
    try:
        cls = ADAPTERS[source.adapter]
    except KeyError as exc:
        raise ValueError(
            f"source '{source.key}' uses an unknown adapter '{source.adapter}'"
        ) from exc
    return cls(label=source.label, config=dict(source.config or {}), fetcher=fetcher)

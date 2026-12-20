"""HTTP access to public job APIs, with polite defaults (docs/SOURCES_POLICY.md §2).

- Generic User-Agent without personal data.
- A pause between consecutive calls and bounded retries with exponential backoff on
  timeouts, 429 and 5xx (honouring `Retry-After`).
- Every call is counted so search runs can report `api_calls`.
The client is injectable: tests pass an `httpx2.MockTransport` that replays recorded
responses, so the test suite never touches the network.
"""

import time
from collections.abc import Callable
from typing import Any

import httpx2

USER_AGENT = "JSIS/0.1 (personal single-user job search; public APIs only)"
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class SourceError(Exception):
    """A source could not be read; the run marks that source as failed (cursor unchanged)."""


class SourceNotFoundError(SourceError):
    """The board or resource does not exist (HTTP 404/410)."""


class HttpFetcher:
    def __init__(
        self,
        client: httpx2.Client | None = None,
        retries: int = 2,
        backoff_seconds: float = 1.0,
        delay_seconds: float = 0.5,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client or httpx2.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=httpx2.Timeout(20.0),
            follow_redirects=True,
        )
        self.retries = retries
        self.backoff_seconds = backoff_seconds
        self.delay_seconds = delay_seconds
        self.sleep = sleep
        self.calls = 0

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        response = self._get(url, params)
        try:
            return response.json()
        except ValueError as exc:
            raise SourceError(f"invalid JSON from {_host(url)}") from exc

    def status(self, url: str) -> int:
        """HTTP status of a URL (used to verify links); retries like any other call."""
        try:
            return self._get(url, None, raise_for_status=False).status_code
        except SourceNotFoundError:
            return 404

    def _get(
        self, url: str, params: dict[str, Any] | None, raise_for_status: bool = True
    ) -> httpx2.Response:
        for attempt in range(self.retries + 1):
            if self.calls:
                self.sleep(self.delay_seconds)
            self.calls += 1
            last = attempt == self.retries
            try:
                response = self.client.get(url, params=params)
            except httpx2.TransportError as exc:
                if last:
                    raise SourceError(f"{_host(url)} unreachable: {type(exc).__name__}") from exc
                self.sleep(self.backoff_seconds * 2**attempt)
                continue
            if response.status_code in RETRYABLE_STATUS and not last:
                self.sleep(_retry_after(response) or self.backoff_seconds * 2**attempt)
                continue
            if response.status_code in (404, 410):
                if raise_for_status:
                    raise SourceNotFoundError(f"{_host(url)} returned {response.status_code}")
                return response
            if raise_for_status and response.status_code >= 400:
                raise SourceError(f"{_host(url)} returned HTTP {response.status_code}")
            return response
        raise SourceError(f"{_host(url)} failed after {self.retries + 1} attempts")


def _retry_after(response: httpx2.Response) -> float | None:
    value = response.headers.get("retry-after", "")
    return min(float(value), 60.0) if value.isdigit() else None


def _host(url: str) -> str:
    return httpx2.URL(url).host or url

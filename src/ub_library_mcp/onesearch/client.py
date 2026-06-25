"""HTTP client wrapper around UB OneSearch's public `/pnxs` endpoint.

Reference: implementation plan section 16.4 (HTTP client responsibilities)
and section 14 (safety/rate limits):

  - build safe query params (delegated to onesearch.params);
  - use repeated `multiFacets` params;
  - omit `skipDelivery=Y` when availability is requested;
  - apply timeouts;
  - raise typed errors for non-200 responses;
  - no scraping loops or bulk downloading;
  - simple in-memory cache for repeated queries;
  - 1 request/second default throttle for live calls.

This client deliberately only ever talks to the public, unauthenticated
`/pnxs` endpoint. It never sends or stores SAML/session cookies, bearer
tokens, or any other authenticated credential (section 14).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

import httpx

from ub_library_mcp.onesearch.params import build_record_lookup_params, build_search_params
from ub_library_mcp.onesearch.types import SearchFilters

PNXS_URL = "https://search.lib.buffalo.edu/primaws/rest/pub/pnxs"
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_THROTTLE_SECONDS = 1.0
DEFAULT_CACHE_TTL_SECONDS = 60.0
DEFAULT_CACHE_MAX_ENTRIES = 64


class OneSearchError(Exception):
    """Base class for typed OneSearch client errors."""


class OneSearchHTTPError(OneSearchError):
    """Raised when OneSearch returns a non-200 response."""

    def __init__(self, status_code: int, body: str = ""):
        self.status_code = status_code
        self.body = body
        super().__init__(f"OneSearch returned HTTP {status_code}")


class OneSearchNetworkError(OneSearchError):
    """Raised when the request fails before getting a response (timeout, DNS, etc.)."""


class _TTLCache:
    """Minimal in-memory TTL cache keyed by the request's param tuple."""

    def __init__(self, ttl_seconds: float, max_entries: int):
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._store: dict[tuple, tuple[float, Any]] = {}

    def get(self, key: tuple) -> Optional[Any]:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: tuple, value: Any) -> None:
        if len(self._store) >= self._max_entries:
            # Drop an arbitrary (oldest-inserted) entry to bound memory use.
            oldest_key = next(iter(self._store), None)
            if oldest_key is not None:
                self._store.pop(oldest_key, None)
        self._store[key] = (time.monotonic() + self._ttl, value)


class OneSearchClient:
    """Async client for UB OneSearch's public search endpoint."""

    def __init__(
        self,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        throttle_seconds: float = DEFAULT_THROTTLE_SECONDS,
        cache_ttl_seconds: float = DEFAULT_CACHE_TTL_SECONDS,
        cache_max_entries: int = DEFAULT_CACHE_MAX_ENTRIES,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self._throttle_seconds = throttle_seconds
        self._cache = _TTLCache(cache_ttl_seconds, cache_max_entries)
        self._last_request_at: float = 0.0
        self._throttle_lock = asyncio.Lock()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "OneSearchClient":
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def _throttled_get(self, params: list[tuple[str, str]]) -> dict[str, Any]:
        cache_key = tuple(params)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        async with self._throttle_lock:
            elapsed = time.monotonic() - self._last_request_at
            wait_for = self._throttle_seconds - elapsed
            if wait_for > 0:
                await asyncio.sleep(wait_for)
            try:
                response = await self._client.get(
                    PNXS_URL,
                    params=params,
                    headers={"Accept": "application/json, text/plain, */*"},
                )
            except httpx.TimeoutException as exc:
                raise OneSearchNetworkError(f"Request to OneSearch timed out: {exc}") from exc
            except httpx.HTTPError as exc:
                raise OneSearchNetworkError(f"Request to OneSearch failed: {exc}") from exc
            finally:
                self._last_request_at = time.monotonic()

        if response.status_code != 200:
            raise OneSearchHTTPError(response.status_code, response.text[:500])

        try:
            data = response.json()
        except ValueError as exc:
            raise OneSearchHTTPError(response.status_code, "Invalid JSON in response") from exc

        self._cache.set(cache_key, data)
        return data

    async def search(
        self,
        *,
        query: str,
        field: str = "any",
        scope: str = "everything",
        limit: int = 10,
        offset: int = 0,
        sort: str = "relevance",
        include_availability: bool = True,
        filters: Optional[SearchFilters] = None,
    ) -> dict[str, Any]:
        """Runs a search against `/pnxs` and returns the raw decoded JSON."""
        params = build_search_params(
            query=query,
            field=field,
            scope=scope,
            limit=limit,
            offset=offset,
            sort=sort,
            include_availability=include_availability,
            filters=filters,
        )
        return await self._throttled_get(params)

    async def lookup_record(
        self,
        record_id: str,
        *,
        include_availability: bool = True,
    ) -> dict[str, Any]:
        """Runs a targeted single-record lookup against `/pnxs`."""
        params = build_record_lookup_params(record_id, include_availability=include_availability)
        return await self._throttled_get(params)

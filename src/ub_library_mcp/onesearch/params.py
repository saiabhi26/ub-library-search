"""Builds safe, whitelisted query parameters for UB OneSearch's `/pnxs` endpoint.

Reference: implementation plan sections 3 (public API call), 4 (query model),
5 (scopes), and 6 (filters/facets).

This module is the single place that decides what gets sent to OneSearch. It:
  - whitelists supported `field` values so the agent can never inject
    arbitrary API params (section 4: "Whitelist supported fields; do not
    allow the agent to inject arbitrary params.");
  - builds the `q=<field>,<precision>,<value>` query string;
  - builds repeated `multiFacets` params from a small, confirmed mapping
    (section 6.1 / 6.2);
  - omits `skipDelivery=Y` when availability is requested, and adds it when
    a faster metadata-only search is requested (section 3.3, 11.1).
"""

from __future__ import annotations

from ub_library_mcp.onesearch.types import (
    AVAILABILITY_FACET,
    FIELD_MAP,
    INSTITUTION_FACET,
    RESOURCE_TYPE_FACET,
    SCOPE_MAP,
    SUPPORTED_AVAILABILITY,
    SUPPORTED_RESOURCE_TYPES,
    SearchFilters,
)

INST_CODE = "01SUNY_BUF"


class UnsupportedFieldError(ValueError):
    """Raised when an MCP field/scope/filter value is not in the whitelist."""


def build_query_param(field: str, value: str) -> str:
    """Builds the `q=<field>,<precision>,<value>` param value.

    Section 4: default field=any, precision=contains; isbn/issn use exact.
    """
    if field not in FIELD_MAP:
        raise UnsupportedFieldError(f"Unsupported search field: {field!r}")
    if not value or not value.strip():
        raise ValueError("Query value must not be empty.")

    api_field, precision = FIELD_MAP[field]
    return f"{api_field},{precision},{value}"


def build_multi_facets(filters: SearchFilters) -> list[str]:
    """Builds repeated `multiFacets` param values from confirmed filters only.

    Unsupported / unconfirmed values are rejected rather than silently passed
    through (section 6.1: "Do not guess every possible facet value up front.").
    """
    facets: list[str] = []

    for resource_type in filters.resourceType:
        if resource_type not in SUPPORTED_RESOURCE_TYPES:
            raise UnsupportedFieldError(
                f"Unsupported resourceType filter: {resource_type!r}"
            )
        facets.append(f"{RESOURCE_TYPE_FACET},include,{resource_type}")

    for availability in filters.availability:
        if availability not in SUPPORTED_AVAILABILITY:
            raise UnsupportedFieldError(
                f"Unsupported availability filter: {availability!r}"
            )
        facets.append(f"{AVAILABILITY_FACET},include,available_p")

    for institution in filters.institution:
        if not institution or not str(institution).strip():
            raise ValueError("Institution filter value must not be empty.")
        facets.append(f"{INSTITUTION_FACET},include,{institution}")

    return facets


def build_search_params(
    *,
    query: str,
    field: str = "any",
    scope: str = "everything",
    limit: int = 10,
    offset: int = 0,
    sort: str = "relevance",
    include_availability: bool = True,
    filters: SearchFilters | None = None,
) -> list[tuple[str, str]]:
    """Builds the full ordered list of (key, value) query params for `/pnxs`.

    Returns a list of tuples (not a dict) because `multiFacets` may repeat.
    httpx accepts a list of tuples directly for query params, preserving
    repeated keys.
    """
    if scope not in SCOPE_MAP:
        raise UnsupportedFieldError(f"Unsupported scope: {scope!r}")

    filters = filters or SearchFilters()

    params: list[tuple[str, str]] = [
        ("inst", INST_CODE),
        ("lang", "en"),
        ("limit", str(_clamp_limit(limit))),
        ("offset", str(max(offset, 0))),
        ("q", build_query_param(field, query)),
        ("sort", "rank" if sort == "relevance" else "date"),
    ]

    for key, value in SCOPE_MAP[scope].items():
        params.append((key, value))

    for facet_value in build_multi_facets(filters):
        params.append(("multiFacets", facet_value))

    if include_availability:
        # Section 3.3: default mode includes public availability/location data.
        params.append(("pcAvailability", "true"))
        params.append(("rtaLinks", "true"))
        params.append(("rapido", "true"))
        # Section 3.4: present in the captured filtered search call alongside
        # pcAvailability/rtaLinks/rapido.
        params.append(("searchInFulltextUserSelection", "true"))
    else:
        # Section 3.3 / 11.1: faster metadata-only mode.
        params.append(("skipDelivery", "Y"))

    return params


def _clamp_limit(limit: int) -> int:
    """Hard safety cap regardless of caller input (section 14)."""
    if limit < 1:
        return 1
    if limit > 50:
        return 50
    return limit


def build_record_lookup_params(record_id: str, *, include_availability: bool = True) -> list[tuple[str, str]]:
    """Builds params for a targeted lookup of a single record by identifier.

    Used by `get_library_item` when the record is not found in the in-memory
    cache (section 11.2). OneSearch's public `/pnxs` endpoint is queried with
    the record's source id as an exact-match query against the `any` field,
    since there is no dedicated public single-record-by-id endpoint exposed
    by this client.
    """
    # Strip a leading "alma" prefix if present, since the underlying
    # sourcerecordid (control.sourcerecordid) is typically numeric.
    cleaned = record_id[4:] if record_id.lower().startswith("alma") else record_id

    params: list[tuple[str, str]] = [
        ("inst", INST_CODE),
        ("lang", "en"),
        ("limit", "1"),
        ("offset", "0"),
        ("q", f"any,exact,{cleaned}"),
        ("sort", "rank"),
    ]
    for key, value in SCOPE_MAP["everything"].items():
        params.append((key, value))

    if include_availability:
        params.append(("pcAvailability", "true"))
        params.append(("rtaLinks", "true"))
        params.append(("rapido", "true"))
    else:
        params.append(("skipDelivery", "Y"))

    return params

"""Normalizes raw PNX records into the compact MCP output schema.

Reference: implementation plan section 8 (important record fields),
section 9 (normalized MCP response schema), and Phase 2 tasks:
  1. metadata normalizer
  2. identifier parser
  3. creator cleanup for `$$Q` suffixes
  4. public availability parser (see availability.py)
  5. OneSearch detail URL builder
"""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import quote

from ub_library_mcp.onesearch.availability import parse_public_availability
from ub_library_mcp.onesearch.types import SCOPE_MAP, Identifiers, NormalizedRecord

DETAIL_BASE_URL = "https://search.lib.buffalo.edu/discovery/fulldisplay"


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _first(value: Any) -> Optional[str]:
    items = _as_list(value)
    return str(items[0]) if items else None


def clean_creator(raw: str) -> str:
    """Strips Primo `$$Q...` and other `$$X` control suffixes from a creator string.

    PNX creator/author strings sometimes carry trailing relator codes like
    ``Fontenrose, Joseph Eddy$$QFontenrose, Joseph Eddy`` or role markers
    introduced by ``$$``. We only keep the portion before the first ``$$``.
    """
    if not raw:
        return raw
    return raw.split("$$")[0].strip()


def parse_identifiers(addata: dict[str, Any], display: dict[str, Any]) -> Identifiers:
    """Extracts ISBN/ISSN/OCLC/LCCN identifiers (section 8.3, test 13.2)."""
    isbn = [str(v) for v in _as_list(addata.get("isbn"))]
    issn = [str(v) for v in _as_list(addata.get("issn"))]
    oclc = [str(v) for v in _as_list(addata.get("oclcid"))]
    lccn = [str(v) for v in _as_list(addata.get("lccn"))]

    # Fallback: some records carry combined identifiers under display.identifier.
    if not isbn and not issn and not oclc and not lccn:
        for ident in _as_list(display.get("identifier")):
            ident_str = str(ident)
            lowered = ident_str.lower()
            if lowered.startswith("isbn"):
                isbn.append(ident_str.split(":", 1)[-1].strip())
            elif lowered.startswith("issn"):
                issn.append(ident_str.split(":", 1)[-1].strip())
            elif lowered.startswith("(ocolc)") or lowered.startswith("ocm"):
                oclc.append(ident_str.strip())
            elif lowered.startswith("lccn"):
                lccn.append(ident_str.split(":", 1)[-1].strip())

    return Identifiers(isbn=isbn, issn=issn, oclc=oclc, lccn=lccn)


def parse_authors(addata: dict[str, Any], display: dict[str, Any]) -> list[str]:
    """Extracts authors, preferring `addata.au`, falling back to `display.creator`.

    Section 8.3/8.1 + Phase 2 task 3 + test 13.2:
      - Extracts authors from `pnx.addata.au`.
      - Falls back to `pnx.display.creator`.
      - Applies `$$Q` cleanup to every author string.
    """
    authors = [clean_creator(str(a)) for a in _as_list(addata.get("au"))]
    if authors:
        return [a for a in authors if a]

    authors = [clean_creator(str(c)) for c in _as_list(display.get("creator"))]
    return [a for a in authors if a]


def parse_year(display: dict[str, Any], addata: dict[str, Any]) -> Optional[str]:
    """Extracts year from `display.creationdate`, falling back to `addata.date`."""
    year = _first(display.get("creationdate"))
    if year:
        return year
    return _first(addata.get("date"))


def build_one_search_url(
    *,
    record_id: str,
    context: str,
    vid: str = "01SUNY_BUF:everything",
    lang: str = "en",
    search_scope: str = "UBSUNY",
) -> str:
    """Builds the public OneSearch detail URL for a record (Phase 2 task 5)."""
    return (
        f"{DETAIL_BASE_URL}?docid={quote(record_id)}&context={quote(context)}"
        f"&vid={quote(vid)}&lang={quote(lang)}&search_scope={quote(search_scope)}"
    )


def normalize_record(
    doc: dict[str, Any],
    *,
    include_availability: bool = True,
    scope: str = "everything",
) -> NormalizedRecord:
    """Normalizes a single raw `docs[]` entry into a `NormalizedRecord`.

    Handles missing optional arrays gracefully (test 13.2: "Handles missing
    optional arrays.") by defaulting every PNX section to an empty dict.

    `scope` is the MCP scope (`everything` / `ub_catalog`) the search was run
    with, so the built OneSearch detail URL carries the matching `vid`/
    `search_scope` instead of always defaulting to `everything`'s values.
    """
    pnx = doc.get("pnx") or {}
    display = pnx.get("display") or {}
    control = pnx.get("control") or {}
    addata = pnx.get("addata") or {}

    record_id = _first(control.get("recordid"))
    source_record_id = _first(control.get("sourcerecordid"))
    mms_id = _first(display.get("mms")) or source_record_id

    title = _first(display.get("title")) or _first(addata.get("btitle"))
    record_type = _first(display.get("type"))
    language = _first(display.get("language"))
    publisher = _first(display.get("publisher")) or _first(addata.get("pub"))
    description = _first(display.get("description")) or _first(addata.get("abstract"))
    subjects = [str(s) for s in _as_list(display.get("subject"))]

    authors = parse_authors(addata, display)
    year = parse_year(display, addata)
    identifiers = parse_identifiers(addata, display)

    context = doc.get("context") or "L"
    scope_params = SCOPE_MAP.get(scope, SCOPE_MAP["everything"])
    one_search_url = (
        build_one_search_url(
            record_id=record_id,
            context=context,
            vid=scope_params["vid"],
            search_scope=scope_params["scope"],
        )
        if record_id
        else None
    )

    availability = None
    if include_availability:
        availability = parse_public_availability(doc, details_url=one_search_url)

    return NormalizedRecord(
        id=record_id,
        sourceRecordId=source_record_id,
        mmsId=mms_id,
        title=title,
        type=record_type,
        language=language,
        authors=authors,
        publisher=publisher,
        year=year,
        subjects=subjects,
        description=description,
        identifiers=identifiers,
        oneSearchRecordUrl=one_search_url,
        publicAvailability=availability,
    )


def normalize_response(
    raw: dict[str, Any],
    *,
    query: str,
    offset: int,
    limit: int,
    include_availability: bool = True,
    scope: str = "everything",
) -> dict[str, Any]:
    """Normalizes a full raw `/pnxs` response into the MCP output schema (section 9)."""
    info = raw.get("info") or {}
    total = info.get("total", info.get("totalResultsLocal", 0)) or 0

    docs = raw.get("docs") or []
    results = [
        normalize_record(doc, include_availability=include_availability, scope=scope) for doc in docs
    ]

    return {
        "query": query,
        "total": total,
        "offset": offset,
        "limit": limit,
        "results": results,
    }

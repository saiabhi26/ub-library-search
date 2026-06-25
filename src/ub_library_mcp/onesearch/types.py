"""Pydantic models shared across the OneSearch client, normalizer, and MCP tools.

These models define:
  - the supported MCP-facing search input (field/scope/filters),
  - the internal filter representation that maps to OneSearch `multiFacets` params,
  - the normalized output schema returned to the agent (see implementation plan, section 9).

Important: the MCP only ever returns normalized JSON. Raw PNX objects are never
exposed to the agent (implementation plan, section 2).
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Query field mapping (implementation plan, section 4)
# ---------------------------------------------------------------------------

SearchField = Literal["any", "title", "author", "subject", "isbn", "issn"]
SearchScope = Literal["everything", "ub_catalog"]

# MCP field -> (API field, precision)
FIELD_MAP: dict[str, tuple[str, str]] = {
    "any": ("any", "contains"),
    "title": ("title", "contains"),
    "author": ("creator", "contains"),
    "subject": ("sub", "contains"),
    "isbn": ("isbn", "exact"),
    "issn": ("issn", "exact"),
}

# MCP scope -> API params (implementation plan, section 5)
SCOPE_MAP: dict[str, dict[str, str]] = {
    "everything": {
        "tab": "EverythingUBSUNY",
        "scope": "UBSUNY",
        "vid": "01SUNY_BUF:everything",
    },
    "ub_catalog": {
        "tab": "LibraryCatalog",
        "scope": "MyInstitution",
        "vid": "01SUNY_BUF:everything",
    },
}

# Friendly filter -> facet field (implementation plan, section 6.1)
RESOURCE_TYPE_FACET = "facet_rtype"
AVAILABILITY_FACET = "facet_tlevel"
INSTITUTION_FACET = "facet_institution"

# Known, confirmed values only. Do not guess values not seen in fixtures
# (implementation plan, section 6.1 / 6.3).
SUPPORTED_RESOURCE_TYPES = {"books", "articles"}
SUPPORTED_AVAILABILITY = {"available_physical"}


class SearchFilters(BaseModel):
    """Internal filter input (implementation plan, section 6.2)."""

    resourceType: list[str] = Field(default_factory=list)
    availability: list[str] = Field(default_factory=list)
    institution: list[str] = Field(default_factory=list)


class SearchLibraryInput(BaseModel):
    """Input schema for the `search_library` MCP tool (section 11.1, 16.3)."""

    query: str = Field(min_length=1)
    field: SearchField = "any"
    scope: SearchScope = "everything"
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)
    sort: Literal["relevance", "date"] = "relevance"
    include_availability: bool = True
    filters: SearchFilters = Field(default_factory=SearchFilters)


class GetLibraryItemInput(BaseModel):
    """Input schema for the `get_library_item` MCP tool (section 11.2)."""

    record_id: str = Field(min_length=1)
    include_availability: bool = True


class GetSearchFacetsInput(BaseModel):
    """Input schema for the optional `get_search_facets` MCP tool (section 11.3)."""

    query: str = Field(min_length=1)
    scope: SearchScope = "everything"


# ---------------------------------------------------------------------------
# Normalized output models (implementation plan, section 9, 10)
# ---------------------------------------------------------------------------

AvailabilityStatus = Literal[
    "available_physical",
    "available_online",
    "mixed",
    "unavailable",
    "unknown",
]


class AvailabilityLocation(BaseModel):
    status: Optional[str] = None
    library: Optional[str] = None
    collection: Optional[str] = None
    callNumber: Optional[str] = None
    mapUrl: Optional[str] = None


class PublicAvailability(BaseModel):
    status: AvailabilityStatus = "unknown"
    summary: Optional[str] = None
    locations: list[AvailabilityLocation] = Field(default_factory=list)
    onlineLinks: list[str] = Field(default_factory=list)
    detailsUrl: Optional[str] = None


class Identifiers(BaseModel):
    isbn: list[str] = Field(default_factory=list)
    issn: list[str] = Field(default_factory=list)
    oclc: list[str] = Field(default_factory=list)
    lccn: list[str] = Field(default_factory=list)


class NormalizedRecord(BaseModel):
    id: Optional[str] = None
    sourceRecordId: Optional[str] = None
    mmsId: Optional[str] = None
    title: Optional[str] = None
    type: Optional[str] = None
    language: Optional[str] = None
    authors: list[str] = Field(default_factory=list)
    publisher: Optional[str] = None
    year: Optional[str] = None
    subjects: list[str] = Field(default_factory=list)
    description: Optional[str] = None
    identifiers: Identifiers = Field(default_factory=Identifiers)
    oneSearchRecordUrl: Optional[str] = None
    publicAvailability: Optional[PublicAvailability] = None


class SearchLibraryOutput(BaseModel):
    query: str
    total: int
    offset: int
    limit: int
    results: list[NormalizedRecord] = Field(default_factory=list)


class ToolError(BaseModel):
    """Clean error shape returned to the agent on failure (section 13.4)."""

    error: str
    detail: Optional[str] = None

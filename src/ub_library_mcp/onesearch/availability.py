"""Parses public availability/location info from `docs[].delivery`.

Reference: implementation plan section 10 (availability parser rules) and
section 8.4 (delivery fields).

Hard rule (section 10, 14): this module never reports request/renew/login
options, and never builds anything related to Delivery+ authenticated
actions. It only reads public-facing fields already present in the
unauthenticated `/pnxs` response.
"""

from __future__ import annotations

from typing import Any, Optional

from ub_library_mcp.onesearch.types import AvailabilityLocation, PublicAvailability

ONLINE_DELIVERY_CATEGORIES = {"Alma-E"}
ONLINE_SERVICE_MODES = {"Viewit"}


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _holding_to_location(holding: dict[str, Any]) -> AvailabilityLocation:
    """Maps one `delivery.holding[]` entry to a location object.

    Rule 2 (section 10): map each holding to library/collection/callNumber/
    status/mapUrl only — never libraryCode/subLocationCode/holdId/ilsApiId,
    which are internal identifiers rather than public-facing info.
    """
    return AvailabilityLocation(
        status=holding.get("availabilityStatus"),
        library=holding.get("mainLocation"),
        collection=holding.get("subLocation"),
        callNumber=holding.get("callNumber"),
        mapUrl=holding.get("stackMapUrl"),
    )


def _build_summary(location: AvailabilityLocation) -> Optional[str]:
    """Builds a human-readable summary from the best/first holding (rule 3)."""
    if location.status is None and location.library is None:
        return None

    status_word = "Available" if location.status == "available" else (
        location.status.replace("_", " ").capitalize() if location.status else "Status unknown"
    )

    parts = [p for p in [location.library, location.collection, location.callNumber] if p]
    if not parts:
        return status_word

    return f"{status_word} at {', '.join(parts)}"


def parse_public_availability(
    doc: dict[str, Any],
    *,
    details_url: Optional[str] = None,
) -> PublicAvailability:
    """Parses `doc["delivery"]` into a `PublicAvailability` object.

    Implements the six rules from implementation plan section 10:

    1. If `delivery.holding[]` exists and any holding has
       `availabilityStatus=available`, return `status=available_physical`.
    2. Map each holding to a location object.
    3. Build a readable summary from the first/best holding.
    4. If `deliveryCategory` contains `Alma-E` or `serviceMode` contains
       `Viewit`, classify as `available_online` / `online_resource` when
       useful links exist.
    5. If `delivery` exists but nothing public can be parsed, return
       `status=unknown` with `detailsUrl`.
    6. Never report request/renew/login options.
    """
    delivery = doc.get("delivery")

    if not delivery:
        return PublicAvailability(status="unknown", detailsUrl=details_url)

    holdings = _as_list(delivery.get("holding"))
    delivery_categories = set(_as_list(delivery.get("deliveryCategory")))
    service_modes = set(_as_list(delivery.get("serviceMode")))

    locations = [_holding_to_location(h) for h in holdings if isinstance(h, dict)]

    has_available_physical = any(loc.status == "available" for loc in locations)
    looks_online = bool(delivery_categories & ONLINE_DELIVERY_CATEGORIES) or bool(
        service_modes & ONLINE_SERVICE_MODES
    )

    # Online links: rtaLinks / GetIt1 entries that look like public access
    # URLs. We only ever surface link URLs, never request/renew actions.
    online_links: list[str] = []
    for entry in _as_list(delivery.get("GetIt1")):
        if isinstance(entry, dict):
            link = entry.get("link") or entry.get("url")
            if isinstance(link, str) and link.startswith("http"):
                online_links.append(link)

    summary: Optional[str] = None
    status: str

    if has_available_physical and looks_online:
        status = "mixed"
        best = next((loc for loc in locations if loc.status == "available"), locations[0])
        summary = _build_summary(best)
    elif has_available_physical:
        status = "available_physical"
        best = next(loc for loc in locations if loc.status == "available")
        summary = _build_summary(best)
    elif looks_online and online_links:
        status = "available_online"
        summary = "Available online"
    elif locations and any(loc.status == "unavailable" for loc in locations):
        status = "unavailable"
        unavailable = next(loc for loc in locations if loc.status == "unavailable")
        summary = _build_summary(unavailable)
    elif locations:
        # We have holdings but couldn't confidently classify them as
        # available/unavailable/online — surface what we have without
        # guessing a status.
        status = "unknown"
        summary = _build_summary(locations[0])
    else:
        status = "unknown"

    return PublicAvailability(
        status=status,  # type: ignore[arg-type]
        summary=summary,
        locations=locations,
        onlineLinks=online_links,
        detailsUrl=details_url if status == "unknown" else None,
    )

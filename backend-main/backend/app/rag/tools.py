"""
app/rag/tools.py — Live database tools the chatbot can call mid-conversation.

Every tool reads the REAL live pipeline tables (Prisma/Supabase PostgreSQL):
  - "Zone" ("zoneId", "name", "state", "district", "lat", "lng", "population",
            "isRedZone", "zoneColor", "worstHazard", "worstScore", "priority",
            "priorityScore", "floodScore", "landslideScore", "erosionScore",
            "cloudburstScore", "elevationM", "slopeClass", "lastAssessedAt", "isStale")
  - "RelocationPlan" ("id", "zoneId", "totalEvacuees", "timeline", "shortfall",
                      "isFullyAccommodated", "priorityRank", "notes")
  - "RelocationAllocation" ("planId", "siteId", "allocatedPopulation",
                            "distanceKm", "routeStatus", "estimatedTransitHours")
  - "RelocationSite" ("id", "siteCode", "name", "district", "state",
                      "sphereCapacity", "currentOccupancy", "remainingCapacity",
                      "status")

Uses Supabase PostgREST (HTTPS/443) so it works reliably on Render's IPv4-only
network (where direct IPv6 Postgres port 5432 is unreachable).

INSTALLATION: pip install langchain-core httpx
"""
from __future__ import annotations

import math
from typing import Any

from langchain_core.tools import tool
from app.rag.db import sb_get

_ZONE_SELECT = (
    "zoneId,name,district,state,lat,lng,zoneColor,isRedZone,worstHazard,"
    "worstScore,priority,priorityScore,floodScore,landslideScore,erosionScore,"
    "cloudburstScore,population,elevationM,slopeClass,lastAssessedAt,isStale"
)


def _fmt_ts(ts: Any) -> str:
    if not ts:
        return "unknown"
    if hasattr(ts, "strftime"):
        return ts.strftime("%Y-%m-%d %H:%M UTC")
    return str(ts)[:16].replace("T", " ") + " UTC"


def _is_red(z: dict[str, Any]) -> bool:
    return str(z.get("zoneColor") or "").upper() == "RED" or bool(z.get("isRedZone"))


def _matches(z: dict[str, Any], query: str) -> bool:
    q = query.strip().lower()
    if not q:
        return True
    for field in ("name", "zoneId", "district", "state"):
        if q in str(z.get(field) or "").lower():
            return True
    return False


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _load_zones() -> list[dict[str, Any]]:
    return sb_get("Zone", {"select": _ZONE_SELECT, "order": "worstScore.desc.nullslast"})


# ──────────────────────────────────────────────────────────────────────────────
# Tool 1: Specific place / zone lookup
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_zone_status(zone_name: str) -> str:
    """Look up the CURRENT hazard zone classification (RED/YELLOW/GREEN),
    multi-hazard scores (flood, landslide, erosion, cloudburst), priority tier,
    and last assessed timestamp for a specific monitored zone by name, zoneId,
    or district. Use this whenever the user asks about a named place's live
    risk level — never guess this from documents."""
    try:
        rows = [z for z in _load_zones() if _matches(z, zone_name)][:5]
        if not rows:
            return (
                f"No monitored zone found matching '{zone_name}' in the live Zone table. "
                "Try a different spelling or use get_all_active_regions to see "
                "all monitored zones."
            )
        lines = [f"Live hazard status for zones matching '{zone_name}':"]
        for z in rows:
            color = str(z.get("zoneColor") or "UNKNOWN").upper()
            stale_note = " (stale)" if z.get("isStale") else ""
            elev = z.get("elevationM")
            elev_str = f"{elev:.0f} m" if elev is not None else "N/A"
            lines.append(
                f"\n• {z.get('name')} [{z.get('zoneId')}] — {z.get('district')}, {z.get('state')}"
                f"\n  Zone: {color}{' (RED ZONE)' if z.get('isRedZone') else ''}"
                f"  |  Priority: {z.get('priority') or 'NONE'} (score: {(z.get('priorityScore') or 0):.2f})"
                f"\n  Worst hazard: {z.get('worstHazard') or 'N/A'} ({(z.get('worstScore') or 0):.2f})"
                f"\n  Scores — Flood: {(z.get('floodScore') or 0):.2f}, "
                f"Landslide: {(z.get('landslideScore') or 0):.2f}, "
                f"Erosion: {(z.get('erosionScore') or 0):.2f}, "
                f"Cloudburst: {(z.get('cloudburstScore') or 0):.2f}"
                f"\n  Population: {(z.get('population') or 0):,}"
                f"  |  Elevation: {elev_str}"
                f"  |  Slope: {z.get('slopeClass') or 'N/A'}"
                f"\n  Last assessed: {_fmt_ts(z.get('lastAssessedAt'))}{stale_note}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error while looking up '{zone_name}': {exc}"


# ──────────────────────────────────────────────────────────────────────────────
# Tool 2: High-risk zones listing
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_high_risk_habitations(region_slug: str = "") -> str:
    """List all RED zone (highest risk) monitored zones from the live Zone
    table, optionally filtered by state, district, or zone name.
    Use for broad questions like 'which areas need immediate evacuation'
    or 'list all red zones in [state/district]'."""
    try:
        rows = [
            z for z in _load_zones()
            if _is_red(z) and (not region_slug or _matches(z, region_slug))
        ][:20]
        if not rows:
            label = f"matching '{region_slug}'" if region_slug else "overall"
            return f"No RED zones found {label} in the live Zone table."
        label = f"matching '{region_slug}'" if region_slug else "across all monitored areas"
        lines = [f"Top RED zones {label} (up to 20):"]
        for z in rows:
            lines.append(
                f"• {z.get('name')} [{z.get('zoneId')}] ({z.get('district')}, {z.get('state')}) — "
                f"{z.get('worstHazard') or 'N/A'} {(z.get('worstScore') or 0):.2f}, "
                f"priority: {z.get('priority') or 'NONE'}, pop: {(z.get('population') or 0):,}, "
                f"assessed: {_fmt_ts(z.get('lastAssessedAt'))}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error: {exc}"


# ──────────────────────────────────────────────────────────────────────────────
# Tool 3: Region / state / district summary statistics
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_region_summary(region_slug: str) -> str:
    """Get a live risk summary for a state, district, or zone name from the
    Zone table: count of Red/Yellow/Green zones, total population in Red zones,
    and peak hazard score.
    Use for questions like 'summarise the situation in Uttarakhand' or
    'how many red zones are there in Wayanad?'"""
    try:
        rows = [z for z in _load_zones() if _matches(z, region_slug)]
        if not rows:
            return (
                f"No monitored zones found matching '{region_slug}'. "
                "Use get_all_active_regions() to see available states and districts."
            )
        red_rows = [z for z in rows if _is_red(z)]
        yellow_rows = [z for z in rows if not _is_red(z) and str(z.get("zoneColor") or "").upper() == "YELLOW"]
        green_count = len(rows) - len(red_rows) - len(yellow_rows)
        red_pop = sum(int(z.get("population") or 0) for z in red_rows)
        peak_score = max((float(z.get("worstScore") or 0) for z in rows), default=0.0)
        latest_ts = max((str(z.get("lastAssessedAt") or "") for z in rows), default="")
        return (
            f"Live risk summary for '{region_slug}':\n"
            f"  🔴 Red zone:    {len(red_rows)} zones  ({red_pop:,} population at risk)\n"
            f"  🟡 Yellow zone: {len(yellow_rows)} zones\n"
            f"  🟢 Green/Safe:  {green_count} zones\n"
            f"  Peak hazard score: {peak_score:.2f}\n"
            f"  Latest assessment: {_fmt_ts(latest_ts)}"
        )
    except Exception as exc:
        return f"Database error: {exc}"


# ──────────────────────────────────────────────────────────────────────────────
# Tool 4: Relocation plan for a specific zone
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_relocation_plan(habitation_name: str) -> str:
    """Look up the live relocation plan for a specific monitored zone from
    RelocationPlan, RelocationAllocation, and RelocationSite tables.
    Returns evacuee counts, timeline, assigned shelter sites, distances, and
    route status."""
    try:
        matched_zones = [z for z in _load_zones() if _matches(z, habitation_name)][:5]
        if not matched_zones:
            return f"No monitored zone found matching '{habitation_name}' in the live Zone table."

        plans = sb_get("RelocationPlan", {"select": "*"})
        plans_by_zone = {p["zoneId"]: p for p in plans if "zoneId" in p}
        allocs = sb_get("RelocationAllocation", {"select": "*"})
        sites = sb_get("RelocationSite", {"select": "id,name,district"})
        sites_by_id = {s["id"]: s for s in sites if "id" in s}

        lines: list[str] = []
        for z in matched_zones:
            z_id = z.get("zoneId")
            color = str(z.get("zoneColor") or "UNKNOWN").upper()
            plan = plans_by_zone.get(z_id)
            if not plan:
                lines.append(
                    f"• {z.get('name')} [{z_id}] ({color}) — no relocation plan assigned yet."
                )
                continue
            acc_str = "fully accommodated" if plan.get("isFullyAccommodated") else f"shortfall: {(plan.get('shortfall') or 0):,}"
            lines.append(
                f"• {z.get('name')} [{z_id}] ({color}) — "
                f"{(plan.get('totalEvacuees') or 0):,} evacuees, timeline: {plan.get('timeline') or 'N/A'} ({acc_str})"
            )
            if plan.get("notes"):
                lines.append(f"  Notes: {plan['notes']}")
            plan_allocs = [a for a in allocs if a.get("planId") == plan.get("id")]
            for a in sorted(plan_allocs, key=lambda x: float(x.get("distanceKm") or 0)):
                site = sites_by_id.get(a.get("siteId"), {})
                hrs = a.get("estimatedTransitHours")
                transit_str = f", ~{hrs:.1f} hrs" if hrs is not None else ""
                lines.append(
                    f"  → Site: {site.get('name', 'Unknown')} ({site.get('district') or '?'}) | "
                    f"allocated: {(a.get('allocatedPopulation') or 0):,} | "
                    f"distance: {(a.get('distanceKm') or 0):.1f} km{transit_str} | "
                    f"route: {a.get('routeStatus') or 'CLEAR'}"
                )
        return "\n".join(lines)
    except Exception as exc:
        return f"Relocation lookup error for '{habitation_name}': {exc}"


# ──────────────────────────────────────────────────────────────────────────────
# Tool 5: List all monitored zones grouped by state
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_all_active_regions() -> str:
    """List all active monitored states, districts, and zones from the live
    Zone table with current counts of Red/Yellow/Green zones.
    Use for 'which regions are covered?' or 'what areas does this system monitor?'"""
    try:
        rows = _load_zones()
        if not rows:
            return "No zones found in the live Zone table."
        by_state: dict[str, list[dict[str, Any]]] = {}
        for z in rows:
            state = str(z.get("state") or "Unknown")
            by_state.setdefault(state, []).append(z)
        lines = ["Active monitored areas in the live Zone table:"]
        for state in sorted(by_state):
            zs = by_state[state]
            red = sum(1 for z in zs if _is_red(z))
            yellow = sum(1 for z in zs if not _is_red(z) and str(z.get("zoneColor") or "").upper() == "YELLOW")
            green = len(zs) - red - yellow
            names = ", ".join(sorted(str(z.get("name") or "") for z in zs))
            lines.append(f"• {state} ({len(zs)} zones — 🔴 {red}, 🟡 {yellow}, 🟢 {green}): {names}")
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error: {exc}"


# ──────────────────────────────────────────────────────────────────────────────
# Tool 6: Nearest monitored zones by GPS coordinates
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_hazard_by_coordinates(lat: float, lng: float) -> str:
    """Find the nearest monitored hazard zones in the live Zone table to a
    user's GPS coordinates (latitude, longitude). Uses Haversine distance in km.
    Use this whenever user location coordinates are provided and the user asks
    about 'my area', 'near me', 'here', or local hazard risk."""
    try:
        zones = _load_zones()
        with_dist: list[tuple[float, dict[str, Any]]] = []
        for z in zones:
            z_lat, z_lng = z.get("lat"), z.get("lng")
            if z_lat is None or z_lng is None:
                continue
            d = _haversine_km(lat, lng, float(z_lat), float(z_lng))
            with_dist.append((d, z))
        with_dist.sort(key=lambda item: item[0])
        nearest = with_dist[:3]
        if not nearest:
            return "No monitored zones with coordinates found in the live Zone table."

        lines = [f"Nearest monitored zones to coordinates ({lat:.4f}, {lng:.4f}):"]
        for dist_km, z in nearest:
            color = str(z.get("zoneColor") or "UNKNOWN").upper()
            lines.append(
                f"\n• {z.get('name')} [{z.get('zoneId')}] — {z.get('district')}, {z.get('state')} (~{dist_km:.1f} km away)"
                f"\n  Zone: {color}{' (RED ZONE)' if z.get('isRedZone') else ''}"
                f"  |  Priority: {z.get('priority') or 'NONE'}"
                f"\n  Worst hazard: {z.get('worstHazard') or 'N/A'} ({(z.get('worstScore') or 0):.2f})"
                f"\n  Scores — Flood: {(z.get('floodScore') or 0):.2f}, "
                f"Landslide: {(z.get('landslideScore') or 0):.2f}, "
                f"Erosion: {(z.get('erosionScore') or 0):.2f}, "
                f"Cloudburst: {(z.get('cloudburstScore') or 0):.2f}"
                f"\n  Population: {(z.get('population') or 0):,}  |  Last assessed: {_fmt_ts(z.get('lastAssessedAt'))}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error while checking location ({lat}, {lng}): {exc}"


# ──────────────────────────────────────────────────────────────────────────────
AVAILABLE_TOOLS = [
    get_zone_status,
    get_high_risk_habitations,
    get_region_summary,
    get_relocation_plan,
    get_all_active_regions,
    get_hazard_by_coordinates,
]


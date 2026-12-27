"""
app/agent/tools.py — Read-only Rescue Arc agent tools (zero LangChain).

12 tools mapped directly to real Supabase tables & endpoints:
  Hazard & Telemetry (live via Supabase PostgREST HTTPS/443):
    1. get_zone_status
    2. get_hazard_by_coordinates
    3. get_high_risk_habitations
    4. get_region_summary
    5. get_all_active_regions
    6. get_zone_trends_and_analytics
    7. analyze_custom_point
  Relocation & Shelters (read-only):
    8. get_relocation_plan
    9. find_available_shelters
   10. check_evacuation_routes
  Alerts (read-only):
   11. get_alert_history
  Knowledge Base / SOPs:
   12. search_sops_and_docs
"""
from __future__ import annotations

import logging
import math
import os
from typing import Any, Callable

import httpx

from app.rag.db import sb_get
from app.rag.retriever import retrieve_documents

logger = logging.getLogger(__name__)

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
# Tool Implementations (all strictly read-only)
# ──────────────────────────────────────────────────────────────────────────────
def get_zone_status(zone_name: str) -> str:
    try:
        rows = [z for z in _load_zones() if _matches(z, zone_name)][:5]
        if not rows:
            return (
                f"No monitored zone found matching '{zone_name}' in the live Zone table. "
                "Try a different spelling or call get_all_active_regions()."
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
                f"  |  Elevation: {elev_str}  |  Slope: {z.get('slopeClass') or 'N/A'}"
                f"\n  Last assessed: {_fmt_ts(z.get('lastAssessedAt'))}{stale_note}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error while looking up '{zone_name}': {exc}"


def get_hazard_by_coordinates(lat: float, lng: float) -> str:
    try:
        zones = _load_zones()
        with_dist: list[tuple[float, dict[str, Any]]] = []
        for z in zones:
            z_lat, z_lng = z.get("lat"), z.get("lng")
            if z_lat is None or z_lng is None:
                continue
            with_dist.append((_haversine_km(lat, lng, float(z_lat), float(z_lng)), z))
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


def get_high_risk_habitations(region_slug: str = "") -> str:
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


def get_region_summary(region_slug: str) -> str:
    try:
        rows = [z for z in _load_zones() if _matches(z, region_slug)]
        if not rows:
            return (
                f"No monitored zones found matching '{region_slug}'. "
                "Call get_all_active_regions() to see available states and districts."
            )
        red_rows = [z for z in rows if _is_red(z)]
        yellow_rows = [
            z for z in rows
            if not _is_red(z) and str(z.get("zoneColor") or "").upper() == "YELLOW"
        ]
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


def get_all_active_regions() -> str:
    try:
        rows = _load_zones()
        if not rows:
            return "No zones found in the live Zone table."
        by_state: dict[str, list[dict[str, Any]]] = {}
        for z in rows:
            by_state.setdefault(str(z.get("state") or "Unknown"), []).append(z)
        lines = ["Active monitored areas in the live Zone table:"]
        for state in sorted(by_state):
            zs = by_state[state]
            red = sum(1 for z in zs if _is_red(z))
            yellow = sum(
                1 for z in zs
                if not _is_red(z) and str(z.get("zoneColor") or "").upper() == "YELLOW"
            )
            green = len(zs) - red - yellow
            names = ", ".join(sorted(str(z.get("name") or "") for z in zs))
            lines.append(f"• {state} ({len(zs)} zones — 🔴 {red}, 🟡 {yellow}, 🟢 {green}): {names}")
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error: {exc}"


def get_relocation_plan(habitation_name: str) -> str:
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
            acc_str = (
                "fully accommodated"
                if plan.get("isFullyAccommodated")
                else f"shortfall: {(plan.get('shortfall') or 0):,}"
            )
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


# ── New Phase 2 Read-Only Services ───────────────────────────────────────────
def get_zone_trends_and_analytics(zone_name: str) -> str:
    try:
        matched = [z for z in _load_zones() if _matches(z, zone_name)][:2]
        if not matched:
            return f"No monitored zone found matching '{zone_name}'."

        analytics_rows = sb_get("ZoneAnalytics", {"select": "*"})
        analytics_by_zone = {a["zoneId"]: a for a in analytics_rows if "zoneId" in a}

        lines: list[str] = []
        for z in matched:
            z_id = z.get("zoneId")
            lines.append(f"• Analytics & trend for {z.get('name')} [{z_id}]:")
            a = analytics_by_zone.get(z_id)
            if a:
                lines.append(
                    f"  Mean score: {(a.get('meanWorstScore') or 0):.2f} | "
                    f"Peak: {(a.get('peakWorstScore') or 0):.2f} | "
                    f"Volatility: {(a.get('volatilityIndex') or 0):.2f}"
                )
                lines.append(
                    f"  Drivers: primary={a.get('primaryHazardDriver') or 'N/A'}, "
                    f"secondary={a.get('secondaryHazardDriver') or 'N/A'} | "
                    f"Escalation prob: {(a.get('escalationProbabilityPct') or 0):.1f}%"
                )
                lines.append(
                    f"  Correlations — Rainfall: {(a.get('rainfallCorrelation') or 0):.2f}, "
                    f"River: {(a.get('riverCorrelation') or 0):.2f}, "
                    f"Soil saturation: {(a.get('saturationCorrelation') or 0):.2f}"
                )
                lines.append(
                    f"  Days above warning/critical: {a.get('daysAboveWarning') or 0}/{a.get('daysAboveCritical') or 0} | "
                    f"Anomalies: {a.get('anomaliesDetectedCount') or 0}"
                )
                if a.get("generatedBriefing"):
                    lines.append(f"  Briefing: {str(a['generatedBriefing'])[:400]}")
            else:
                lines.append("  No ZoneAnalytics summary record yet.")

            try:
                hist = sb_get(
                    "HazardHistory",
                    {
                        "select": "recordedAt,worstScore,zoneColor,rainfallMm,riverLevelM,soilSaturationPct",
                        "zoneId": f"eq.{z_id}",
                        "order": "recordedAt.desc",
                        "limit": "5",
                    },
                )
                if hist:
                    lines.append("  Recent history (latest 5):")
                    for h in hist:
                        rain = f"{h['rainfallMm']:.1f} mm" if h.get("rainfallMm") is not None else "N/A"
                        river = f"{h['riverLevelM']:.2f} m" if h.get("riverLevelM") is not None else "N/A"
                        lines.append(
                            f"    - {_fmt_ts(h.get('recordedAt'))}: {h.get('zoneColor')} "
                            f"score {(h.get('worstScore') or 0):.2f} | rain {rain} | river {river}"
                        )
            except Exception as hist_exc:
                lines.append(f"  History lookup unavailable: {hist_exc}")
        return "\n".join(lines)
    except Exception as exc:
        return f"Analytics lookup error for '{zone_name}': {exc}"


def find_available_shelters(area: str = "", min_capacity: int = 0) -> str:
    try:
        sites = sb_get(
            "RelocationSite",
            {
                "select": (
                    "siteCode,name,district,state,sphereCapacity,currentOccupancy,"
                    "remainingCapacity,waterSourceType,roadConnectivityRating,"
                    "hospitalDistanceKm,powerGridStatus,status"
                ),
                "order": "remainingCapacity.desc.nullslast",
            },
        )
        q = area.strip().lower()
        filtered = []
        for s in sites:
            status = str(s.get("status") or "").upper()
            rem = int(s.get("remainingCapacity") or 0)
            if status and status != "ACTIVE":
                continue
            if rem < min_capacity:
                continue
            if q and not (
                q in str(s.get("name") or "").lower()
                or q in str(s.get("district") or "").lower()
                or q in str(s.get("state") or "").lower()
                or q in str(s.get("siteCode") or "").lower()
            ):
                continue
            filtered.append(s)

        if not filtered:
            return f"No active shelters found matching area='{area}' and min_capacity={min_capacity}."

        lines = [f"Available active shelters (showing up to 10 of {len(filtered)}):"]
        for s in filtered[:10]:
            hosp = f"{s['hospitalDistanceKm']:.1f} km" if s.get("hospitalDistanceKm") is not None else "N/A"
            power = "Yes" if s.get("powerGridStatus") else "No"
            lines.append(
                f"• {s.get('name')} [{s.get('siteCode')}] — {s.get('district')}, {s.get('state')}"
                f"\n  Capacity: {(s.get('remainingCapacity') or 0):,} remaining / {(s.get('sphereCapacity') or 0):,} Sphere total"
                f" (occupied: {(s.get('currentOccupancy') or 0):,})"
                f"\n  Water: {s.get('waterSourceType') or 'N/A'} | Road rating: {s.get('roadConnectivityRating') or 'N/A'}/5"
                f" | Hospital: {hosp} | Power grid: {power}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Shelter lookup error: {exc}"


def check_evacuation_routes(zone_name: str = "") -> str:
    try:
        zones = _load_zones()
        zone_map = {z["zoneId"]: z for z in zones if "zoneId" in z}
        plans = sb_get("RelocationPlan", {"select": "id,zoneId,timeline"})
        plan_map = {p["id"]: p for p in plans if "id" in p}
        sites = sb_get("RelocationSite", {"select": "id,name,district"})
        site_map = {s["id"]: s for s in sites if "id" in s}
        allocs = sb_get(
            "RelocationAllocation",
            {"select": "planId,siteId,allocatedPopulation,distanceKm,routeStatus,estimatedTransitHours"},
        )

        q = zone_name.strip().lower()
        lines: list[str] = []
        for a in allocs:
            plan = plan_map.get(a.get("planId"), {})
            z = zone_map.get(plan.get("zoneId"), {})
            if q and not (
                q in str(z.get("name") or "").lower()
                or q in str(z.get("zoneId") or "").lower()
                or q in str(z.get("district") or "").lower()
                or q in str(z.get("state") or "").lower()
            ):
                continue
            site = site_map.get(a.get("siteId"), {})
            hrs = a.get("estimatedTransitHours")
            transit_str = f", ~{hrs:.1f} hrs" if hrs is not None else ""
            lines.append(
                f"• {z.get('name', 'Unknown zone')} → {site.get('name', 'Unknown site')} "
                f"({site.get('district') or '?'}) | status: {a.get('routeStatus') or 'CLEAR'} | "
                f"{(a.get('distanceKm') or 0):.1f} km{transit_str} | "
                f"allocated: {(a.get('allocatedPopulation') or 0):,}"
            )
        if not lines:
            label = f"matching '{zone_name}'" if zone_name else "in database"
            return f"No evacuation route allocations found {label}."
        return "Evacuation route statuses:\n" + "\n".join(lines[:20])
    except Exception as exc:
        return f"Route check error: {exc}"


def get_alert_history(limit: int = 10) -> str:
    safe_limit = max(1, min(int(limit or 10), 25))
    try:
        rows = sb_get(
            "alert_log",
            {"select": "*", "order": "sent_at.desc", "limit": str(safe_limit)},
        )
        if not rows:
            return "No alert broadcasts recorded in alert_log yet."
        lines = [f"Recent alert broadcasts (latest {len(rows)}):"]
        for r in rows:
            zone = r.get("zone_id") or r.get("zone_name") or r.get("region") or "Unknown"
            sev = r.get("severity") or r.get("level") or r.get("zone_color") or "INFO"
            msg = r.get("message") or r.get("title") or r.get("body") or ""
            ts = _fmt_ts(r.get("sent_at") or r.get("created_at"))
            lines.append(f"• [{ts}] {zone} ({sev}): {str(msg)[:180]}")
        return "\n".join(lines)
    except Exception as exc:
        return f"Alert history lookup error: {exc}"


def analyze_custom_point(lat: float, lng: float) -> str:
    port = os.getenv("PORT", "8000")
    base_url = os.getenv("SELF_API_URL", f"http://127.0.0.1:{port}").rstrip("/")
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                f"{base_url}/api/analyze-point",
                params={"lat": lat, "lon": lng},
            )
            if resp.status_code != 200:
                return f"Custom point analysis unavailable ({resp.status_code}): {resp.text[:250]}"
            data = resp.json()
        return f"Live point analysis for ({lat:.4f}, {lng:.4f}): {str(data)[:1200]}"
    except Exception as exc:
        return f"Custom point analysis service unreachable for ({lat:.4f}, {lng:.4f}): {exc}"


def search_sops_and_docs(query: str) -> str:
    try:
        docs = retrieve_documents(query, k=4)
        if not docs:
            return "No matching SOP or policy document chunks found in the knowledge base."
        parts = []
        for idx, d in enumerate(docs, start=1):
            meta = d.metadata or {}
            title = meta.get("title") or meta.get("filename") or f"Document {idx}"
            parts.append(f"[Source: {title}]\n{d.page_content[:800]}")
        return "\n\n---\n\n".join(parts)
    except Exception as exc:
        return f"Document search unavailable right now: {exc}"


# ──────────────────────────────────────────────────────────────────────────────
# Tool Registry + OpenAI-compatible JSON Schemas
# ──────────────────────────────────────────────────────────────────────────────
TOOL_FUNCTIONS: dict[str, Callable[..., str]] = {
    "get_zone_status": get_zone_status,
    "get_hazard_by_coordinates": get_hazard_by_coordinates,
    "get_high_risk_habitations": get_high_risk_habitations,
    "get_region_summary": get_region_summary,
    "get_all_active_regions": get_all_active_regions,
    "get_relocation_plan": get_relocation_plan,
    "get_zone_trends_and_analytics": get_zone_trends_and_analytics,
    "find_available_shelters": find_available_shelters,
    "check_evacuation_routes": check_evacuation_routes,
    "get_alert_history": get_alert_history,
    "analyze_custom_point": analyze_custom_point,
    "search_sops_and_docs": search_sops_and_docs,
}


def _schema(name: str, description: str, properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
            },
        },
    }


TOOL_SCHEMAS: list[dict[str, Any]] = [
    _schema(
        "get_zone_status",
        "Look up live hazard classification (RED/YELLOW/GREEN), 4 hazard scores, priority, population, elevation, slope, and last assessed time for a monitored zone by name, zoneId, or district.",
        {"zone_name": {"type": "string", "description": "Zone name, zoneId, or district name"}},
        ["zone_name"],
    ),
    _schema(
        "get_hazard_by_coordinates",
        "Find the 3 nearest monitored hazard zones in the live Zone table to GPS coordinates (lat, lng) using Haversine distance in km.",
        {
            "lat": {"type": "number", "description": "Latitude"},
            "lng": {"type": "number", "description": "Longitude"},
        },
        ["lat", "lng"],
    ),
    _schema(
        "get_high_risk_habitations",
        "List RED zone (highest risk) monitored zones, optionally filtered by state, district, or zone name.",
        {"region_slug": {"type": "string", "description": "Optional state, district, or zone filter"}},
    ),
    _schema(
        "get_region_summary",
        "Get Red/Yellow/Green zone counts, at-risk population, peak score, and latest assessment timestamp for a state, district, or zone.",
        {"region_slug": {"type": "string", "description": "State, district, or zone name"}},
        ["region_slug"],
    ),
    _schema(
        "get_all_active_regions",
        "List all active monitored states and zones from the live Zone table with Red/Yellow/Green counts.",
        {},
    ),
    _schema(
        "get_relocation_plan",
        "Look up the live relocation plan, evacuees, timeline, assigned shelter sites, distances, and route status for a monitored zone.",
        {"habitation_name": {"type": "string", "description": "Zone name, zoneId, or district"}},
        ["habitation_name"],
    ),
    _schema(
        "get_zone_trends_and_analytics",
        "Get statistical trend analytics (mean/peak score, volatility, rainfall/river/soil correlations, escalation probability, anomalies) and recent HazardHistory readings for a zone.",
        {"zone_name": {"type": "string", "description": "Zone name, zoneId, or district"}},
        ["zone_name"],
    ),
    _schema(
        "find_available_shelters",
        "Find active safe relocation shelter sites with remaining Sphere-standard capacity, water source, road rating, hospital distance, and power grid status.",
        {
            "area": {"type": "string", "description": "Optional state, district, or shelter name filter"},
            "min_capacity": {"type": "integer", "description": "Minimum remaining capacity required"},
        },
    ),
    _schema(
        "check_evacuation_routes",
        "Check evacuation route status (CLEAR/blocked/congested), distance, and estimated transit hours for RelocationAllocation records.",
        {"zone_name": {"type": "string", "description": "Optional zone name, zoneId, district, or state filter"}},
    ),
    _schema(
        "get_alert_history",
        "Read the latest alert broadcasts from alert_log (read-only).",
        {"limit": {"type": "integer", "description": "Number of recent alerts to return (1-25)"}},
    ),
    _schema(
        "analyze_custom_point",
        "Run live point hazard analysis via /api/analyze-point for custom coordinates far from pre-seeded zones.",
        {
            "lat": {"type": "number", "description": "Latitude"},
            "lng": {"type": "number", "description": "Longitude"},
        },
        ["lat", "lng"],
    ),
    _schema(
        "search_sops_and_docs",
        "Search ingested NDMA SOPs, policy guidelines, AHP weighting methodology, and documentation.",
        {"query": {"type": "string", "description": "Search query for SOPs/documents"}},
        ["query"],
    ),
]


def execute_tool(name: str, args: dict[str, Any] | None = None) -> str:
    fn = TOOL_FUNCTIONS.get(name)
    if not fn:
        return f"Tool '{name}' is not available."
    try:
        return str(fn(**(args or {})))
    except Exception as exc:
        logger.warning("Agent tool '%s' failed: %s", name, exc)
        return f"Tool execution error ({name}): {exc}"

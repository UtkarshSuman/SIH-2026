"""
app/rag/tools.py — Live database tools the chatbot can call mid-conversation.

Every tool queries the REAL live pipeline tables (Prisma/Supabase PostgreSQL):
  - "Zone" ("zoneId", "name", "state", "district", "population", "isRedZone",
            "zoneColor", "worstHazard", "worstScore", "priority", "priorityScore",
            "floodScore", "landslideScore", "erosionScore", "cloudburstScore",
            "elevationM", "slopeClass", "lastAssessedAt", "isStale")
  - "RelocationPlan" ("id", "zoneId", "totalEvacuees", "timeline", "shortfall",
                      "isFullyAccommodated", "priorityRank", "notes")
  - "RelocationAllocation" ("planId", "siteId", "allocatedPopulation",
                            "distanceKm", "routeStatus", "estimatedTransitHours")
  - "RelocationSite" ("id", "siteCode", "name", "district", "state",
                      "sphereCapacity", "currentOccupancy", "remainingCapacity",
                      "status")

The LLM decides which tool to call based on the user's question.
No guessing — if it needs live data, it calls a tool and gets real rows.

INSTALLATION: pip install langchain-core psycopg2-binary
"""
from __future__ import annotations

from langchain_core.tools import tool
from app.rag.db import get_pg_connection


def _fmt_ts(ts) -> str:
    if ts is None:
        return "unknown"
    return ts.strftime("%Y-%m-%d %H:%M UTC") if hasattr(ts, "strftime") else str(ts)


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
    conn = None
    try:
        conn = get_pg_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT z."zoneId", z."name", z."district", z."state",
                   z."zoneColor"::text, z."isRedZone", z."worstHazard"::text,
                   z."worstScore", z."priority"::text, z."priorityScore",
                   z."floodScore", z."landslideScore", z."erosionScore",
                   z."cloudburstScore", z."population", z."elevationM",
                   z."slopeClass", z."lastAssessedAt", z."isStale"
            FROM "Zone" z
            WHERE z."name" ILIKE %s
               OR z."zoneId" ILIKE %s
               OR z."district" ILIKE %s
            ORDER BY z."worstScore" DESC NULLS LAST
            LIMIT 5
            """,
            (f"%{zone_name}%", f"%{zone_name}%", f"%{zone_name}%"),
        )
        rows = cur.fetchall()
        if not rows:
            return (
                f"No monitored zone found matching '{zone_name}' in the live Zone table. "
                "Try a different spelling or use get_all_active_regions to see "
                "all monitored zones."
            )
        lines = [f"Live hazard status for zones matching '{zone_name}':"]
        for row in rows:
            (
                zone_id, name, district, state, color, is_red, worst_hazard,
                worst_score, priority, priority_score, flood, landslide,
                erosion, cloudburst, population, elevation_m, slope_class,
                last_assessed, is_stale,
            ) = row
            stale_note = " (stale)" if is_stale else ""
            lines.append(
                f"\n• {name} [{zone_id}] — {district}, {state}"
                f"\n  Zone: {(color or 'UNKNOWN').upper()}{' (RED ZONE)' if is_red else ''}"
                f"  |  Priority: {priority or 'NONE'} (score: {priority_score or 0:.2f})"
                f"\n  Worst hazard: {worst_hazard or 'N/A'} ({worst_score or 0:.2f})"
                f"\n  Scores — Flood: {flood or 0:.2f}, Landslide: {landslide or 0:.2f}, "
                f"Erosion: {erosion or 0:.2f}, Cloudburst: {cloudburst or 0:.2f}"
                f"\n  Population: {(population or 0):,}"
                f"  |  Elevation: {f'{elevation_m:.0f} m' if elevation_m is not None else 'N/A'}"
                f"  |  Slope: {slope_class or 'N/A'}"
                f"\n  Last assessed: {_fmt_ts(last_assessed)}{stale_note}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error while looking up '{zone_name}': {exc}"
    finally:
        if conn:
            conn.close()


# ──────────────────────────────────────────────────────────────────────────────
# Tool 2: High-risk zones listing
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_high_risk_habitations(region_slug: str = "") -> str:
    """List all RED zone (highest risk) monitored zones from the live Zone
    table, optionally filtered by state, district, or zone name.
    Use for broad questions like 'which areas need immediate evacuation'
    or 'list all red zones in [state/district]'."""
    conn = None
    try:
        conn = get_pg_connection()
        cur = conn.cursor()
        if region_slug:
            cur.execute(
                """
                SELECT z."name", z."zoneId", z."district", z."state",
                       z."worstHazard"::text, z."worstScore", z."priority"::text,
                       z."population", z."lastAssessedAt"
                FROM "Zone" z
                WHERE (UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE)
                  AND (
                    z."state" ILIKE %s
                    OR z."district" ILIKE %s
                    OR z."name" ILIKE %s
                    OR z."zoneId" ILIKE %s
                  )
                ORDER BY z."worstScore" DESC NULLS LAST
                LIMIT 20
                """,
                (f"%{region_slug}%", f"%{region_slug}%", f"%{region_slug}%", f"%{region_slug}%"),
            )
        else:
            cur.execute(
                """
                SELECT z."name", z."zoneId", z."district", z."state",
                       z."worstHazard"::text, z."worstScore", z."priority"::text,
                       z."population", z."lastAssessedAt"
                FROM "Zone" z
                WHERE UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE
                ORDER BY z."worstScore" DESC NULLS LAST
                LIMIT 20
                """
            )
        rows = cur.fetchall()
        if not rows:
            label = f"matching '{region_slug}'" if region_slug else "overall"
            return f"No RED zones found {label} in the live Zone table."
        label = f"matching '{region_slug}'" if region_slug else "across all monitored areas"
        lines = [f"Top RED zones {label} (up to 20):"]
        for name, zone_id, district, state, worst_hazard, worst_score, priority, pop, last_assessed in rows:
            lines.append(
                f"• {name} [{zone_id}] ({district}, {state}) — "
                f"{worst_hazard or 'N/A'} {worst_score or 0:.2f}, "
                f"priority: {priority or 'NONE'}, pop: {(pop or 0):,}, "
                f"assessed: {_fmt_ts(last_assessed)}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error: {exc}"
    finally:
        if conn:
            conn.close()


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
    conn = None
    try:
        conn = get_pg_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
              COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE) AS red_count,
              COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'YELLOW') AS yellow_count,
              COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'GREEN' OR z."zoneColor" IS NULL) AS green_count,
              COALESCE(SUM(z."population") FILTER (WHERE UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE), 0) AS red_pop,
              MAX(z."worstScore") AS peak_score,
              MAX(z."lastAssessedAt") AS latest_assessed
            FROM "Zone" z
            WHERE z."state" ILIKE %s
               OR z."district" ILIKE %s
               OR z."name" ILIKE %s
               OR z."zoneId" ILIKE %s
            """,
            (f"%{region_slug}%", f"%{region_slug}%", f"%{region_slug}%", f"%{region_slug}%"),
        )
        row = cur.fetchone()
        red, yellow, green, red_pop, peak_score, latest_assessed = row or (0, 0, 0, 0, None, None)
        if (red + yellow + green) == 0:
            return (
                f"No monitored zones found matching '{region_slug}'. "
                "Use get_all_active_regions() to see available states and districts."
            )
        peak_str = f"{peak_score:.2f}" if peak_score is not None else "N/A"
        return (
            f"Live risk summary for '{region_slug}':\n"
            f"  🔴 Red zone:    {red} zones  ({red_pop:,} population at risk)\n"
            f"  🟡 Yellow zone: {yellow} zones\n"
            f"  🟢 Green/Safe:  {green} zones\n"
            f"  Peak hazard score: {peak_str}\n"
            f"  Latest assessment: {_fmt_ts(latest_assessed)}"
        )
    except Exception as exc:
        return f"Database error: {exc}"
    finally:
        if conn:
            conn.close()


# ──────────────────────────────────────────────────────────────────────────────
# Tool 4: Relocation plan for a specific zone
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_relocation_plan(habitation_name: str) -> str:
    """Look up the live relocation plan for a specific monitored zone from
    RelocationPlan, RelocationAllocation, and RelocationSite tables.
    Returns evacuee counts, timeline, assigned shelter sites, distances, and
    route status."""
    conn = None
    try:
        conn = get_pg_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT z."name", z."zoneId", z."zoneColor"::text,
                   p."totalEvacuees", p."timeline", p."shortfall",
                   p."isFullyAccommodated", p."notes",
                   s."name" AS site_name, s."district" AS site_district,
                   a."allocatedPopulation", a."distanceKm",
                   a."routeStatus"::text, a."estimatedTransitHours"
            FROM "Zone" z
            LEFT JOIN "RelocationPlan" p ON p."zoneId" = z."zoneId"
            LEFT JOIN "RelocationAllocation" a ON a."planId" = p."id"
            LEFT JOIN "RelocationSite" s ON s."id" = a."siteId"
            WHERE z."name" ILIKE %s
               OR z."zoneId" ILIKE %s
               OR z."district" ILIKE %s
            ORDER BY z."worstScore" DESC NULLS LAST, a."distanceKm" ASC NULLS LAST
            LIMIT 10
            """,
            (f"%{habitation_name}%", f"%{habitation_name}%", f"%{habitation_name}%"),
        )
        rows = cur.fetchall()
        if not rows:
            return f"No monitored zone found matching '{habitation_name}' in the live Zone table."

        lines = []
        seen_zones = set()
        for row in rows:
            (
                z_name, z_id, color, total_evac, timeline, shortfall,
                accommodated, notes, site_name, site_district,
                alloc_pop, dist_km, route_status, transit_hrs,
            ) = row
            if z_id not in seen_zones:
                seen_zones.add(z_id)
                if total_evac is None:
                    lines.append(
                        f"• {z_name} [{z_id}] ({(color or 'UNKNOWN').upper()}) — "
                        "no relocation plan assigned yet."
                    )
                    continue
                acc_str = "fully accommodated" if accommodated else f"shortfall: {shortfall or 0:,}"
                lines.append(
                    f"• {z_name} [{z_id}] ({(color or 'UNKNOWN').upper()}) — "
                    f"{total_evac:,} evacuees, timeline: {timeline or 'N/A'} ({acc_str})"
                )
                if notes:
                    lines.append(f"  Notes: {notes}")
            if site_name:
                transit_str = f", ~{transit_hrs:.1f} hrs" if transit_hrs is not None else ""
                lines.append(
                    f"  → Site: {site_name} ({site_district or '?'}) | "
                    f"allocated: {(alloc_pop or 0):,} | distance: {dist_km or 0:.1f} km{transit_str} | "
                    f"route: {route_status or 'CLEAR'}"
                )
        return "\n".join(lines)
    except Exception as exc:
        return f"Relocation lookup error for '{habitation_name}': {exc}"
    finally:
        if conn:
            conn.close()


# ──────────────────────────────────────────────────────────────────────────────
# Tool 5: List all monitored zones grouped by state
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_all_active_regions() -> str:
    """List all active monitored states, districts, and zones from the live
    Zone table with current counts of Red/Yellow/Green zones.
    Use for 'which regions are covered?' or 'what areas does this system monitor?'"""
    conn = None
    try:
        conn = get_pg_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT z."state",
                   COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'RED' OR z."isRedZone" = TRUE) AS red_count,
                   COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'YELLOW') AS yellow_count,
                   COUNT(*) FILTER (WHERE UPPER(z."zoneColor"::text) = 'GREEN' OR z."zoneColor" IS NULL) AS green_count,
                   STRING_AGG(z."name", ', ' ORDER BY z."name") AS zone_names
            FROM "Zone" z
            GROUP BY z."state"
            ORDER BY z."state";
            """
        )
        rows = cur.fetchall()
        if not rows:
            return "No zones found in the live Zone table."
        lines = ["Active monitored areas in the live Zone table:"]
        for state, total, red, yellow, green, zone_names in rows:
            lines.append(
                f"• {state} ({total} zones — 🔴 {red}, 🟡 {yellow}, 🟢 {green}): {zone_names}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error: {exc}"
    finally:
        if conn:
            conn.close()


# ──────────────────────────────────────────────────────────────────────────────
# Tool 6: Nearest monitored zones by GPS coordinates
# ──────────────────────────────────────────────────────────────────────────────
@tool
def get_hazard_by_coordinates(lat: float, lng: float) -> str:
    """Find the nearest monitored hazard zones in the live Zone table to a
    user's GPS coordinates (latitude, longitude). Uses Haversine distance in km.
    Use this whenever user location coordinates are provided and the user asks
    about 'my area', 'near me', 'here', or local hazard risk."""
    conn = None
    try:
        conn = get_pg_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT z."zoneId", z."name", z."district", z."state",
                   z."zoneColor"::text, z."isRedZone", z."worstHazard"::text,
                   z."worstScore", z."priority"::text,
                   z."floodScore", z."landslideScore", z."erosionScore",
                   z."cloudburstScore", z."population", z."lastAssessedAt",
                   ROUND((
                     6371.0 * ACOS(
                       LEAST(1.0, GREATEST(-1.0,
                         COS(RADIANS(%s)) * COS(RADIANS(z."lat"))
                         * COS(RADIANS(z."lng") - RADIANS(%s))
                         + SIN(RADIANS(%s)) * SIN(RADIANS(z."lat"))
                       ))
                     )
                   )::numeric, 1) AS dist_km
            FROM "Zone" z
            WHERE z."lat" IS NOT NULL AND z."lng" IS NOT NULL
            ORDER BY dist_km ASC
            LIMIT 3
            """,
            (lat, lng, lat),
        )
        rows = cur.fetchall()
        if not rows:
            return "No monitored zones with coordinates found in the live Zone table."

        lines = [f"Nearest monitored zones to coordinates ({lat:.4f}, {lng:.4f}):"]
        for row in rows:
            (
                zone_id, name, district, state, color, is_red, worst_hazard,
                worst_score, priority, flood, landslide, erosion, cloudburst,
                population, last_assessed, dist_km,
            ) = row
            lines.append(
                f"\n• {name} [{zone_id}] — {district}, {state} (~{dist_km} km away)"
                f"\n  Zone: {(color or 'UNKNOWN').upper()}{' (RED ZONE)' if is_red else ''}"
                f"  |  Priority: {priority or 'NONE'}"
                f"\n  Worst hazard: {worst_hazard or 'N/A'} ({worst_score or 0:.2f})"
                f"\n  Scores — Flood: {flood or 0:.2f}, Landslide: {landslide or 0:.2f}, "
                f"Erosion: {erosion or 0:.2f}, Cloudburst: {cloudburst or 0:.2f}"
                f"\n  Population: {(population or 0):,}  |  Last assessed: {_fmt_ts(last_assessed)}"
            )
        return "\n".join(lines)
    except Exception as exc:
        return f"Database error while checking location ({lat}, {lng}): {exc}"
    finally:
        if conn:
            conn.close()


# ──────────────────────────────────────────────────────────────────────────────
AVAILABLE_TOOLS = [
    get_zone_status,
    get_high_risk_habitations,
    get_region_summary,
    get_relocation_plan,
    get_all_active_regions,
    get_hazard_by_coordinates,
]

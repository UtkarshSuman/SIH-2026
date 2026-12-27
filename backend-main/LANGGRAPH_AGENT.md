# Rescue Arc — LangGraph Multi-Step AI Agent

The Rescue Arc disaster intelligence assistant has been upgraded from a single-shot **LangChain** RAG chain to a **read-only multi-step AI agent built with LangGraph** and direct `httpx` REST calls to Groq / Gemini.

---

## Why LangGraph Is Better Than LangChain Here

| Capability | Previous LangChain Setup | New LangGraph Agent |
|---|---|---|
| **Multi-step reasoning** | Single tool round (`LLM → 1 tool batch → final answer`). Couldn't chain follow-up lookups automatically. | Cyclic `StateGraph` loop (`router → agent ⇄ tools → finalize`, up to `max_steps=5`). Chains multiple read-only tools automatically before answering. |
| **Explicit control flow** | Hidden behind chain wrappers (`bind_tools`, `AIMessage`, `ToolMessage`). | Explicit typed graph (`AgentState` + conditional edges) — easy to trace, debug, and extend. |
| **Memory & RAM on Render** | Pulled in `langchain`, `langchain-community`, `langchain-text-splitters`, `langchain-google-genai`, `google-generativeai` (plus previously PyTorch/ChromaDB). | Only **`langgraph`** + direct `httpx` REST calls and a pure-Python text splitter. Much smaller footprint and faster cold starts on Render's 512 MB tier. |
| **Provider failover** | Separate wrapper code for Groq and Gemini message classes. | Single normalized OpenAI-compatible message format in [llm.py](backend/app/agent/llm.py) with automatic Groq ↔ Gemini failover. |
| **Safety boundary** | No formal separation of routing vs. execution. | Strictly **read-only tools** — no alert triggers, zone overrides, or database mutations can be performed by the LLM. |
| **Intent routing & observability** | No intent metadata exposed. | Dedicated `router` node sets `intent` (`location`, `analytics`, `relocation`, `alerts`, `sop`, `hazard_live`) and exposes it via the `X-Agent-Intent` response header alongside `X-Tools-Executed` and `X-Rag-Sources`. |

---

## Graph Architecture

```mermaid
flowchart LR
    S(["START"]) --> R["router_node<br/>(intent + optional RAG pre-retrieval)"]
    R --> A["agent_node<br/>(Groq / Gemini REST + 12 read-only tools)"]
    A -->|"pending tool calls<br/>& step_count < max_steps"| T["tools_node<br/>(Supabase PostgREST HTTPS/443)"]
    T --> A
    A -->|"final answer<br/>or max_steps reached"| F["finalize_node"]
    F --> E(["END"])
```

Example multi-step execution:
> *"Is my location safe? If not, where should I evacuate and is the road clear?"*
1. `router_node` detects `intent="location"` with shared GPS coordinates.
2. `agent_node` calls `get_hazard_by_coordinates(lat, lng)`.
3. `tools_node` returns nearest live `"Zone"` rows (e.g., `RED` zone + distance in km).
4. `agent_node` loops and calls `get_relocation_plan(...)`, `check_evacuation_routes(...)`, and/or `get_zone_trends_and_analytics(...)`.
5. `agent_node` synthesizes one grounded answer citing live data, distances, shelter capacity, and route status.

---

## Read-Only Services (12 Tools)

All live database tools query **Supabase PostgREST (HTTPS/443)** via `app/rag/db.py` (`sb_get()`), so they work reliably on Render's IPv4-only network (where direct IPv6 Postgres port `5432` is unreachable).

### Hazard & Telemetry
1. `get_zone_status(zone_name)` — Live classification (`RED`/`YELLOW`/`GREEN`), 4 hazard scores, priority, elevation, slope, and `lastAssessedAt` from `"Zone"`.
2. `get_hazard_by_coordinates(lat, lng)` — Nearest 3 monitored zones via Haversine distance (km).
3. `get_high_risk_habitations(region_slug?)` — Top `RED` zones ranked by `worstScore`.
4. `get_region_summary(region_slug)` — Red/Yellow/Green counts, at-risk population, peak score, and latest assessment.
5. `get_all_active_regions()` — All monitored states & zones with live color counts.
6. `get_zone_trends_and_analytics(zone_name)` — Reads `"ZoneAnalytics"` (mean/peak, volatility, rainfall/river/soil correlations, escalation probability, anomalies) + latest 5 `"HazardHistory"` entries.
7. `analyze_custom_point(lat, lng)` — Calls `/api/analyze-point` when coordinates are far from pre-seeded zones.

### Relocation & Evacuation
8. `get_relocation_plan(habitation_name)` — Joins `"Zone"`, `"RelocationPlan"`, `"RelocationAllocation"`, and `"RelocationSite"`.
9. `find_available_shelters(area?, min_capacity?)` — Active shelters with remaining Sphere-standard capacity, water source, road rating, hospital distance, and power grid status.
10. `check_evacuation_routes(zone_name?)` — Route status (`CLEAR`/blocked/congested), distance, and transit time.

### Alerts & Knowledge Base
11. `get_alert_history(limit?)` — Latest broadcasts from `alert_log` (read-only).
12. `search_sops_and_docs(query)` — Retrieves matching chunks from ingested NDMA SOPs & policy documents.

---

## Files Added / Updated

- [`backend/app/agent/state.py`](backend/app/agent/state.py) — `AgentState` TypedDict
- [`backend/app/agent/llm.py`](backend/app/agent/llm.py) — Direct `httpx` Groq & Gemini REST client with automatic failover
- [`backend/app/agent/tools.py`](backend/app/agent/tools.py) — 12 read-only tools + JSON schemas + registry
- [`backend/app/agent/graph.py`](backend/app/agent/graph.py) — Compiled LangGraph `StateGraph` + `prepare_agent_stream()`
- [`backend/app/api/routes/rag.py`](backend/app/api/routes/rag.py) — `/api/v1/rag/chat` now routes through `prepare_agent_stream()`
- [`backend/app/rag/retriever.py`](backend/app/rag/retriever.py) — Pure-Python text splitter (removed `langchain-text-splitters` & `langchain-core`)
- [`backend/app/rag/vector_store.py`](backend/app/rag/vector_store.py) — Pure-Python `Document` dataclass (removed `langchain-core`)
- [`requirements.txt`](requirements.txt) — Removed `langchain*` & `google-generativeai`, added `langgraph>=0.2.0`



Rewrote SupabaseVectorStore to use Supabase REST (HTTPS/443) instead of direct Postgres port 5432:
1. `add_texts()`: Generates Gemini embeddings when available; if unavailable, logs a warning and stores chunks without embeddings so ingest still succeeds.
2. `similarity_search()`: Uses cosine similarity when embeddings exist, and cleanly falls back to keyword overlap scoring (matching title + content) when embeddings aren't available.
3. `delete_document()`: Deletes matching chunks via sb_delete() by metadata->>doc_id (falling back to metadata->>title).
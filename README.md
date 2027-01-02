# RESCUE ARC — Intelligent Hazard-Based Red Zone Classification, Carrying Capacity Assessment & Relocation Platform

> **SIH 2026 Submission** | Problem Solution: Intelligent Identification of Hazard-Based Red Zones, Carrying Capacity Assessment, and Immediate Relocation Needs for Vulnerable Habitations (Problem Statement 26191)  
> **Team:** Team Rescue-Arc  
> **Platform:** Rescue Arc (Multi-Hazard GIS Ingestion, Machine Learning Risk Inference, Multi-Channel Alerting & Evacuation Relocation Engine)  

![Next.js 16](https://img.shields.io/badge/Next.js_16-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![React 19](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-007ACC?style=for-the-badge&logo=typescript&logoColor=white)
![Tailwind CSS v4](https://img.shields.io/badge/Tailwind_CSS_v4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![Python 3.11+](https://img.shields.io/badge/Python_3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Scikit-Learn](https://img.shields.io/badge/Scikit--Learn-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white)
![Supabase PostgreSQL](https://img.shields.io/badge/Supabase_PostgreSQL-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![Prisma ORM](https://img.shields.io/badge/Prisma_ORM-2D3748?style=for-the-badge&logo=prisma&logoColor=white)
![Leaflet GIS](https://img.shields.io/badge/Leaflet_GIS-199900?style=for-the-badge&logo=leaflet&logoColor=white)
![OpenStreetMap](https://img.shields.io/badge/OpenStreetMap-7EBC6F?style=for-the-badge&logo=openstreetmap&logoColor=white)
![Firebase FCM](https://img.shields.io/badge/Firebase_FCM-FFCA28?style=for-the-badge&logo=firebase&logoColor=black)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Step_AI_Agent-1C3C3C?style=for-the-badge&logo=python&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-gpt--oss--120b-F05A28?style=for-the-badge&logo=openai&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Gemini-3.5--flash--lite-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

---

### 🔗 Live Platform & Solution Video

> 🚀 **Live Production Platform**: [https://rescue-arc7.vercel.app/](https://rescue-arc7.vercel.app/)  
> 📺 **Video Explanation & Solution Walkthrough**: [https://www.youtube.com/watch?v=7krJNtkU9Fw](https://www.youtube.com/watch?v=7krJNtkU9Fw)

[![Live Demo](https://img.shields.io/badge/Live_Platform-rescue--arc7.vercel.app-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://rescue-arc7.vercel.app/)
[![YouTube Explanation](https://img.shields.io/badge/YouTube-Solution_Walkthrough-FF0000?style=for-the-badge&logo=youtube&logoColor=white)](https://www.youtube.com/watch?v=7krJNtkU9Fw)

---

## 🎯 What This Platform Does

Rescue Arc transforms national disaster management from **reactive disaster relief** into **proactive, AI-powered geospatial decision-support**. It continuously ingests real-time meteorological, hydrological, and geophysical telemetry across vulnerable habitations (including high-risk pilot zones such as Wayanad, Joshimath, Patna, Guwahati, Puri, and arbitrary user-selected coordinates) using a multi-hazard machine learning ensemble to:

- ![Hazard Classification](https://img.shields.io/badge/🔴_HAZARD_CLASSIFICATION-RED_%7C_YELLOW_%7C_GREEN-FF2A55?style=flat-square)  
  **Classify** habitations dynamically into objective risk color tiers (![RED](https://img.shields.io/badge/RED-%E2%89%A50.70-FF1744?style=flat-square) **$\ge 0.70$**, ![YELLOW](https://img.shields.io/badge/YELLOW-0.40--0.69-FF9100?style=flat-square) **$0.40–0.69$**, ![GREEN](https://img.shields.io/badge/GREEN-%3C0.40-00E676?style=flat-square) **$< 0.40$**) across 4 critical hazards: **Floods**, **Landslides**, **Coastal Erosion**, and **Cloudbursts**.

- ![Carrying Capacity](https://img.shields.io/badge/🛡️_CARRYING_CAPACITY-SPHERE_STANDARDS-00B0FF?style=flat-square)  
  **Assess Carrying Capacity** of candidate relocation shelters evaluated against international **Sphere Project Standards** (**$45\text{ m}^2/\text{person}$** in emergency settlements) with real-time occupancy limits and structural viability validation.

- ![Evacuation Routing](https://img.shields.io/badge/🛣️_EVACUATION_DSS-OSRM_ROUTING-7C4DFF?style=flat-square)  
  **Plan Evacuation Relocation** by algorithmically matching vulnerable populations in Red and Yellow zones to the nearest safe destinations via **OSRM turn-by-turn road corridors** with automated transit time and capacity deficit calculations.

- ![Multi-Channel Alerts](https://img.shields.io/badge/🚨_EARLY_WARNINGS-PUSH_%7C_SMS_%7C_EMAIL-FF3D00?style=flat-square)  
  **Broadcast Multi-Channel Early Warnings** via **Firebase Cloud Messaging (FCM)** Web Push notifications, **Fast2SMS** direct mobile alerts, and **Brevo** emergency email broadcasts on critical zone transitions.

- ![Live Telemetry](https://img.shields.io/badge/📡_LIVE_TELEMETRY-CLICK--TO--ANALYZE-00E5FF?style=flat-square)  
  **Deliver On-Demand GIS Telemetry** via an interactive **"Click Anywhere to Analyze"** map interface pulling live satellite readings (rainfall, discharge, slope, soil moisture) within milliseconds.

- ![AI Copilot](https://img.shields.io/badge/🤖_LANGGRAPH_AI_AGENT-RESCUE_ARC_COPILOT-651FFF?style=flat-square)  
  **Orchestrate Multi-Step Disaster Intelligence** through a read-only **LangGraph (`StateGraph`) AI Agent** featuring 3-way intent routing, 12 parallel geospatial/analytics/relocation/SOP tools, deterministic grounding guardrails, live SSE reasoning traces, two-tier LLM failover, and persistent observability & evaluations.

- ![Admin Command](https://img.shields.io/badge/🏛️_GOVERNANCE_PORTAL-NDRF_%7C_SDMA_%7C_DDMA-E040FB?style=flat-square)  
  **Empower Disaster Authorities** (NDRF, SDMA, DDMA) with an Admin Command Portal to manage emergency states, shelter capacity, and manual overrides.

---

## 🤖 Featured Engineering: Rescue Arc AI Copilot (Multi-Step LangGraph AI Agent)

> **Why this stands out:** Instead of a single-shot RAG chatbot, Rescue Arc includes a production-grade, **strictly read-only multi-step AI agent** built with **LangGraph (`StateGraph`)**, **FastAPI**, and direct async **`httpx`** REST calls (**zero LangChain / PyTorch / ChromaDB bloat** — engineered to run reliably within Render’s 512 MB RAM tier and IPv4-only network).

### Agent Workflow Architecture

```mermaid
flowchart LR
    S(["START"]) --> D["decision_node<br/>(intent + route selector)"]
    D -->|"generic<br/>(greetings / about)"| G["generic_node<br/>(0 LLM · 0 DB · instant)"]
    D -->|"rag_only<br/>(SOPs / safety tips)"| R["rag_node<br/>(docs only · tools=[])"]
    D -->|"hybrid_agent<br/>(live zone / GPS / plans)"| A["agent_node<br/>(Groq ↔ Gemini failover)"]
    A -->|"tool_calls & steps < 4"| T["tools_node<br/>(parallel asyncio · 12s timeout)"]
    T --> A
    A -->|"answer or max_steps"| V["verify_node<br/>(0.03ms deterministic guardrail)"]
    R --> V
    G --> F["finalize_node<br/>(forced synthesis fallback)"]
    V --> F
    F --> E(["END"])
```

### Complete AI Agent Feature Set

| Feature | Implementation Highlights |
|---|---|
| **1. 3-Way `decision` Router** | Routes greetings/meta queries to a zero-LLM `generic` fast path, preparedness/SOP queries (*"what should I do in a flood?"*) to a tool-free `rag_only` branch, and live/location queries to a cyclic `hybrid_agent` (`max_steps=4`). Prevents unnecessary DB queries and token waste. |
| **2. 12 Read-Only Tools (Single Source of Truth)** | All tools query the live Prisma tables over **Supabase PostgREST (`HTTPS/443`)**: `get_zone_status`, `get_hazard_by_coordinates` (Haversine km), `get_high_risk_habitations`, `get_region_summary`, `get_all_active_regions`, `get_zone_trends_and_analytics`, `analyze_custom_point`, `get_relocation_plan`, `find_available_shelters`, `check_evacuation_routes`, `get_alert_history`, and `search_sops_and_docs`. |
| **3. Parallel Tool Execution & Timeouts** | `tools_node` runs multiple tool calls concurrently via `asyncio.gather` + `asyncio.to_thread`, each protected by a `12.0s` `asyncio.wait_for` timeout with per-tool status & latency telemetry (`ok` \| `timeout` \| `error`). |
| **4. Two-Tier Cross-Provider LLM Failover** | Provider-agnostic `httpx` REST client (`app/agent/llm.py`) using a normalized OpenAI-style schema: **Groq `openai/gpt-oss-120b`** → **`openai/gpt-oss-20b`** (on `HTTP 429` / 8K TPM cap) → **Google Gemini `gemini-3.5-flash-lite`** mid-turn without losing tool-call context. |
| **5. Deterministic Verification Guardrail Node** | Zero-extra-LLM `verify` node (`app/agent/verifier.py`, **0.026 ms P50**) checks live-claim grounding (`ungrounded_live_claim`), numeric groundedness (cited scores/counts vs. tool outputs), **>7-day data staleness** (`stale_data_detected`), and read-only safety violations (`readonly_violation`). |
| **6. Live SSE Streaming & Reasoning Trace UI** | Uses LangGraph `astream(stream_mode="updates")` to emit `trace`, `meta`, `token`, and `done` events over SSE. The Next.js chat widget renders a collapsible **Agent reasoning trace** panel with intent pills, step status dots, and per-tool latency badges (`tool_name() · 142ms`). |
| **7. Permission-Based GPS Hazard Check & Re-Prompt** | Asks inline permission (**Allow & Ask** / **Skip**) on the first question and automatically re-prompts whenever the user later asks location-sensitive queries (*"hazard at my location"*, *"near me"*, *"safe here"*) — never forcing manual coordinate entry. |
| **8. Forced Final Synthesis Fallback** | If `hybrid_agent` hits `max_steps` with tool observations already gathered, `finalize_node` executes a forced `tools=[]` synthesis call so users always receive a summarized answer instead of an empty step-limit error. |
| **9. Lightweight Hybrid Document Ingest** | Pure-Python text splitter (`pypdf` for PDFs, `.txt`, `.md`) persisting chunks over **Supabase REST (`HTTPS/443`)** with Gemini REST embeddings (`384`-dim) and automatic **keyword-overlap search fallback** when embedding models are unavailable. |
| **10. Persistent Session Observability & Admin Evals Dashboard** | Tracks anonymous users via `localStorage` `session_id` (no login required), persists every trace (`agent_telemetry`) and eval run (`agent_eval_runs`) in Supabase, and surfaces P50/P95 latency, provider/model usage, tool latency/timeouts, expandable session traces, and one-click **Offline/Live Eval** triggers at `/dashboard/admin/observability`. |

### Verified Evaluation & Observability Metrics (4 Subsystems — Offline & Live)

Measured directly via [`backend-main/scripts/eval_agent_full.py --all`](backend-main/scripts/eval_agent_full.py) (full raw output saved in [`scripts/eval_full_report.json`](backend-main/scripts/eval_full_report.json)), covering **99 total evaluation cases** across every layer of the agent pipeline:

| Subsystem Evaluated | Dataset / Scope | Mode | Key Metrics | Latency (P50 / P95) |
|---|---|---|---|---|
| **1. Routing & Decision System** (`decision_node`) | **50 queries** (7 intents, 3 execution routes) | Offline | Intent Acc: **100.0% (50/50)** · Macro-F1: **1.000** · Route Acc: **98.0% (49/50)** · Route F1: **0.981** | **0.007 ms / 0.015 ms** |
| **2. RAG Retrieval System** (`rag_documents` keyword retriever) | **15 grounded queries** over **50 real Supabase chunks** | Offline | Recall@1: **1.000** · Recall@3: **1.000** · Recall@5: **1.000** · MRR: **1.000** | **0.038 ms / 0.053 ms** |
| **3. Response Guardrail & Verification System** (`verify_node`) | **20 cases** (8 clean, 12 adversarial: ungrounded/stale/fabricated/read-only) | Offline | Accuracy: **100.0% (20/20)** · Precision: **1.000** · Recall: **1.000** · F1: **1.000** (`TP=12, FP=0, TN=8, FN=0`) | **0.015 ms / 0.063 ms** |
| **4. Tool Calling & End-to-End Agent** (`StateGraph` + live LLM + DB) | **14 live queries** (10 tool-calling + 2 `rag_only` + 2 `generic`) | **Online / Live** | Route Acc: **100.0% (14/14)** · Tool Hit Rate: **90.0%** · Tool Recall: **0.900** · Tool Precision: **0.750** · Tool MRR: **0.900** · Avg Groundedness: **0.993 (99.3%)** · Avg Steps: **1.07** | E2E: **5.98s / 12.32s** *(Hybrid: 9.00s / 12.57s; Generic fast-path: **3–10 ms**)* |

> **Failover Verified Under Live Load:** During the 14-query online eval, **6 requests** were served by `groq:openai/gpt-oss-120b`, **6 requests** automatically failed over mid-run on `HTTP 429` (8K TPM limit) to `groq:openai/gpt-oss-20b` with **zero failed user responses**, and **2 requests** (`hello`, `tell me about you`) bypassed both LLM and DB via `generic-fast-path` in **3–10 ms**.  
> **Note on Tool Precision (`0.750`):** Lower precision reflects deliberate *helpful over-fetching* on ambiguous queries (e.g., calling `get_relocation_plan` alongside `get_zone_status` for Joshimath, which is a `RED` zone).  
> **Quick Suite:** [`eval_agent.py`](backend-main/scripts/eval_agent.py) also powers the Admin Dashboard's one-click evals (earlier live run logged in `agent_eval_runs`: `3.45s P50 / 4.39s P95` latency, `1.000` groundedness).

> 📄 Deep dive docs: [`backend-main/LANGGRAPH_AGENT.md`](backend-main/LANGGRAPH_AGENT.md) · [`AI_AGENT_CHANGELOG_README.md`](AI_AGENT_CHANGELOG_README.md)

---

## 📊 SIH Outcome Coverage

| Outcome | Description | Status |
|---|---|---|
| **a** | Multi-Hazard Machine Learning Risk Models | ✅ 4 Specialized Random Forest Regressors (Flood $R^2$: 0.9578, Landslide $R^2$: 0.9010, Erosion $R^2$: 0.9710, Cloudburst $R^2$: 0.9879). |
| **b** | Hazard-Based Red Zone Classification Engine | ✅ Normalized risk scoring (0.000–1.000) with color-tier categorisation (RED, YELLOW, GREEN) achieving 88.5%–96.5% color accuracy. |
| **c** | Settlement Carrying Capacity Framework | ✅ Sphere Standards ($45\text{ m}^2/\text{person}$), real-time occupancy tracking, water source, hospital proximity, and power grid status. |
| **d** | Immediate Relocation Decision Support System (DSS) | ✅ Multi-factor priority ranking (Immediate, Short-Term, Medium-Term) with automated OSRM road distance, transit time, and shortfall calculations. |
| **e** | Multi-Source Live GIS Ingestion Pipeline | ✅ Live queries to 9+ authoritative sources: Open-Meteo, GloFAS, NASA POWER, Open-Elevation, OpenStreetMap Overpass & Nominatim. |
| **f** | Multi-Channel Automated Early Warning System | ✅ Automated triggers on Green ➔ Yellow and Yellow ➔ Red status transitions via Firebase Web Push, SMS, and emergency email broadcasts. |
| **g** | Interactive Geospatial Map & Real OSM Boundaries | ✅ Leaflet-powered GIS interface with verified OpenStreetMap GeoJSON boundary polygons and on-demand coordinate telemetry. |
| **h** | Multi-Step LangGraph AI Agent & RAG Copilot | ✅ Read-only `StateGraph` agent with 12 live tools, 3-way routing, deterministic guardrails, two-tier Groq/Gemini failover, SSE traces, and Supabase observability & evals. |
| **i** | Responder Command Portal & Deployment Architecture | ✅ Role-based authority portal for NDRF/SDMA/DDMA, zero-latency database architecture (Supabase), and Docker deployment. |

**Technical Dimensions:**
- **Dim A (Data & ML Pipeline):** Continuous live satellite and GIS ingestion, 4-hazard Random Forest regressors + Analytical Hierarchy Process (AHP) fallback, 3-tier imputation and inland guardrails.
- **Dim B (Relocation DSS & Optimization):** Mathematical modeling of environmental carrying capacity under humanitarian Sphere Standards, OSRM shortest-safe road routing, and capacity deficit alerts.
- **Dim C (Governance & Operational Telemetry):** Zero-latency snapshot-first PostgreSQL database (Supabase), real OSM boundary polygons, multi-channel broadcast service, and role-based authority consoles.

---

## 🖥️ Platform Interfaces & Key Modules

Rescue Arc provides a unified, interactive web platform for multi-hazard disaster monitoring, risk triage, and predictive relocation planning. Below is a comprehensive overview of the core platform interfaces:

### 1. Interactive Live Zone Map (Click-to-Analyze Telemetry)
![Interactive Live Zone Map](frontend/public/livemap.png)

1. **Page Description:** Real-time GIS mapping console rendering verified OpenStreetMap administrative boundary polygons for monitored zones, color-coded by real-time ML risk severity (Red, Yellow, Green), complete with on-the-fly "Click Anywhere to Analyze" telemetry inspection.
2. **Function:** Enables disaster managers and citizens to inspect hazard risk at any arbitrary GPS coordinate, view live meteorological and hydrological readings (rainfall, discharge, slope, soil moisture), and monitor spatial hazard boundaries across districts.

### 2. Relocation Engine & Evacuation Route Planning
![Relocation Engine](frontend/public/relocationpage.png)

1. **Page Description:** Humanitarian decision-support module that pairs endangered habitations in Red and Yellow zones to verified safe relocation shelters evaluated against international Sphere Standards ($45\text{ m}^2$ per person).
2. **Function:** Calculates total evacuee demand, assesses shelter capacity deficits/shortfalls, generates turn-by-turn road evacuation routes via OSRM, calculates transit times, and displays real-time capacity progress meters.

### 3. Live Telemetry & Multi-Hazard Sensor Dashboard
![Live Telemetry Dashboard](frontend/public/analysispage.png)

1. **Page Description:** Continuous monitoring console featuring live gauge telemetry for 24h & 72h rainfall accumulation, river discharge rates ($m^3/s$), soil saturation percentages, slope inclination angles, and historical disaster recurrence trends.
2. **Function:** Detects dangerous environmental threshold breaches before disaster events occur, displays correlation metrics between rainfall and river levels, and provides longitudinal risk time-series for trend forecasting.

### 4. Automated Alert & Multi-Channel Broadcast System
![Automated Alert System](frontend/public/alertspage.png)

1. **Page Description:** Real-time emergency escalation and alert console that tracks zone state transitions (Green ➔ Yellow, Yellow ➔ Red) and dispatches geo-targeted emergency warnings.
2. **Function:** Dispatches Firebase Cloud Messaging (FCM) Web Push notifications to subscribed devices in affected zones, triggers Fast2SMS direct mobile alerts and Brevo email broadcasts, and maintains an auditable broadcast event log.

### 5. Official Disaster Authority & Admin Command Portal
![Admin Command Portal](frontend/public/adminpage.png)

1. **Page Description:** Role-based administrative dashboard designed for NDRF, SDMA, and DDMA officers to manage crisis operations, inspect live zones, and dispatch operational directives.
2. **Function:** Provides high-level emergency state management, 1-click disaster scenario simulation presets (e.g. Wayanad Landslide, Patna River Flood), auto-sync countdowns, audio alarm toggles, and manual override capabilities.

### 6. Zone Emergency Management & Relocation Capacity Features
![Admin Zone & Capacity Features](frontend/public/admin-zonefeature.png)

1. **Page Description:** Dedicated administrative controls for configuring zone-level emergency parameters and dynamically updating safe shelter capacity allocations.
2. **Function:** Allows emergency controllers to override hazard classification states during localized crises, adjust usable shelter area, update power and water grid status, and reassign evacuation corridors on the fly.

### 7. Rescue Arc AI Copilot (LangGraph Agent) & Observability Portal
![RAG Chatbot Assistant](frontend/public/ragchatbot.png)

1. **Page Description:** Floating conversational copilot powered by a read-only **LangGraph (`StateGraph`) multi-step AI agent** (`openai/gpt-oss-120b` → `gpt-oss-20b` → `gemini-3.5-flash-lite` failover) with collapsible live SSE reasoning traces, permission-based GPS hazard checks, and hybrid SOP/document search.
2. **Function:** Routes greetings instantly (`generic`), answers SOP/preparedness questions via tool-free `rag`, orchestrates 12 parallel read-only tools for live hazard/analytics/relocation/route queries, runs deterministic grounding & staleness verification on every turn, and logs anonymous session traces & evaluation runs to `/dashboard/admin/observability`.

---

## 🏗 System Architecture

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             Web Browser / Citizen / Admin                        │
└────────────────────────┬───────────────────────────────────┬─────────────────────┘
                         │ Next.js Web Traffic               │ Web Push / Alerts
┌────────────────────────▼───────────────────────────────────▼─────────────────────┐
│                    Next.js 16 Web Application (Port 3000)                        │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │  Pages: / | /zones | /relocation | /analysis | /alerts | /admin | /rag     │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │  API Routes: /api/zones | /api/analyze-point | /api/v1/relocation/*         │  │
│  │              /api/alerts/* | /api/admin/* | /api/v1/rag/*                  │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │  Client Modules: Leaflet GIS Maps | OSRM Route Display | Live Gauges       │  │
│  │                  tRPC & TanStack Query | Floating Emergency Toast Pill     │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                    │ Prisma ORM / PostGIS              │ HTTP Proxy              │
└────────────────────┼───────────────────────────────────┼─────────────────────────┘
                     │                                   │
          ┌──────────▼──────────────┐         ┌──────────▼──────────────────────┐
          │  Supabase (PostgreSQL)  │         │  FastAPI ML & GIS Service       │
          │  • Zone & Polygon Cache │         │  (Port 8000 / 10000)            │
          │  • HazardReadings       │         │  • 4 Random Forest Regressors   │
          │  • RelocationSites      │         │  • AHP Decision Engine          │
          │  • RelocationPlans      │         │  • OSRM Routing Engine          │
          │  • rag_documents        │         │  • APScheduler Live Sync Cron   │
          │  • alert_log            │         │  • FCM / Fast2SMS / Brevo       │
          └─────────────────────────┘         └─────────────────┬───────────────┘
                                                                │
                                   ┌────────────────────────────┴─────────────────┐
                                   │           External Authority Feeds           │
                                   │  • Open-Meteo & GloFAS River Forecast        │
                                   │  • NASA POWER & SoilGrids                    │
                                   │  • Open-Elevation SRTM & OSM Overpass        │
                                   │  • Groq (gpt-oss-120b / 20b) & Gemini 3.5     │
                                   │  • Firebase Cloud Messaging (FCM)            │
                                   └──────────────────────────────────────────────┘
```

---

## 🤖 ML Architecture

```
Live GIS APIs (Open-Meteo, GloFAS, NASA POWER, Open-Elevation, OSM)
         │
Data Cleaning, Normalization & Guardrail Layer (cleaning.py & ml_predictor.py)
  ├─ Topographical: elevation_m, slope_deg, land_cover_type
  ├─ Hydrological: rainfall_mm_24h, rainfall_mm_72h, river_discharge_m3s, river_level_change_rate
  ├─ Soil & Geospatial: soil_saturation_pct, distance_to_river_m, distance_to_coast_m
  ├─ Historical: recurrence counts (flood, landslide, erosion, cloudburst)
  └─ Guardrails: Inland coastal guardrail (auto-zero erosion for non-coastal terrain)
         │
Pre-trained Ensemble Regressors & Classifiers (scikit-learn / joblib)
  ┌──────────────────┬──────────────────┬──────────────────┬──────────────────┐
  │      FLOOD       │    LANDSLIDE     │     EROSION      │    CLOUDBURST    │
  │  Random Forest   │  Random Forest   │  Random Forest   │  Random Forest   │
  │    R²: 0.9578    │    R²: 0.9010    │    R²: 0.9710    │    R²: 0.9879    │
  │   Acc: 96.5%     │   Acc: 88.5%     │   Acc: 94.0%     │   Acc: 92.0%     │
  └──────────────────┴──────────────────┴──────────────────┴──────────────────┘
         │
AHP Decision Fallback Engine (Analytical Hierarchy Process / Saaty Pairwise Matrix)
         │
Objective Hazard Scoring (0.000 – 1.000) & Zone Color Classification
  ├─ RED ALERT      : Worst hazard score ≥ 0.70  ➔ Immediate Evacuation
  ├─ YELLOW WARNING : Worst hazard score 0.40–0.69 ➔ Structural Alert & Standby
  └─ GREEN SAFE     : Worst hazard score < 0.40  ➔ Routine Monitoring
         │
Priority Urgency Computation (w_h·Score + w_p·Population + w_s·Vulnerability + w_d·History)
         │
Sphere-Standard Relocation Engine (45 sqm/person shelter matching + OSRM road routing)
```

---

## 📁 Repository Structure

```
sih-main/
├── README.md                                  # Platform documentation (This file)
├── END_TO_END_DEPLOYMENT_AND_TESTING_GUIDE.md  # Comprehensive deployment & test runbook
├── INSIGHTS_README.md                         # Detailed ML verification & data insights
├── SHOWING_rEAL_BOUNDARY_MAP.md               # OSM boundary polygon documentation
├── package.json                               # Monorepo root package configuration
├── pnpm-workspace.yaml                        # PNPM workspace definition
├── turbo.json                                 # Turborepo task pipeline configuration
├── docker/
│   └── docker-compose.yml                     # Local PostgreSQL database container
│
├── packages/
│   ├── database/
│   │   ├── prisma/
│   │   │   └── schema.prisma                  # Prisma schema: Zone, RelocationSite, etc.
│   │   └── package.json
│   ├── types/                                 # Shared TypeScript interfaces & types
│   └── config/                                # Shared TypeScript & ESLint configurations
│
├── frontend/
│   ├── package.json                           # Next.js 16, React 19, Tailwind v4, Leaflet
│   ├── public/                                # Public assets & platform screenshot previews
│   │   ├── livemap.png                        # Live Zone Map preview
│   │   ├── relocationpage.png                 # Relocation Engine preview
│   │   ├── analysispage.png                   # Telemetry & Sensor dashboard preview
│   │   ├── alertspage.png                     # Multi-channel alert console preview
│   │   ├── adminpage.png                      # Admin command portal preview
│   │   ├── admin-zonefeature.png              # Admin zone override controls
│   │   ├── admin-capacityfeature.png          # Relocation site capacity feature
│   │   └── ragchatbot.png                     # RAG assistant preview
│   └── src/
│       ├── app/
│       │   ├── page.jsx                       # / — Single-page auto-scroll home portal
│       │   ├── (marketing)/
│       │   │   ├── zones/                     # /zones — Interactive Live Zone GIS Map
│       │   │   ├── relocation/                # /relocation — Sphere Relocation Engine
│       │   │   ├── analysis/                  # /analysis — Live Multi-Hazard Telemetry
│       │   │   ├── alerts/                    # /alerts — Automated Broadcast Console
│       │   │   └── admin/                     # /admin — Official Authority Command Portal
│       │   └── api/                           # Next.js API routes & proxy handlers
│       └── components/
│           ├── map/                           # Leaflet map & GeoJSON boundary layers
│           ├── marketing/                     # Home sections, Hero, Navbar, Footer
│           └── ui/                            # Reusable UI widgets & emergency toasts
│
└── backend-main/
    ├── main.py                                # Unified FastAPI application entry point
    ├── requirements.txt                       # Core Python backend dependencies
    ├── Dockerfile                             # Container build definition for backend
    ├── backend/
    │   ├── routers/                           # FastAPI routers (habitations, etc.)
    │   ├── app/
    │   │   ├── agent/                         # LangGraph StateGraph, LLM failover, 12 tools, verifier, telemetry
    │   │   ├── api/routes/rag.py              # SSE event-streaming chat, ingest, observability & eval APIs
    │   │   └── rag/                           # Pure-Python splitter, Supabase REST store & keyword fallback
    │   └── GIS-Scripts-FETCH-API-layer/
    │       ├── hazard_platform/
    │       │   ├── pipeline_runner.py         # Batch GIS ingestion & scoring pipeline
    │       │   ├── zones.py                   # Monitored pilot zones registry
    │       │   ├── data_pipeline/             # Live fetchers for Open-Meteo, GloFAS, NASA
    │       │   └── ml_service/
    │       │       ├── inference/             # ML predictor & AHP weighting engines
    │       │       └── ml_training/           # Training scripts & model weights (.joblib)
    │       └── rescue_arc_alert/
    │           ├── alert_service.py           # FCM Web Push, SMS, and email broadcasting
    │           └── test_alert_system.py       # Automated alert test suite (22 tests)
```

---

## 🚀 Local Setup (Windows PowerShell)

### Prerequisites
- **Node.js**: `20.x` or `22.x` (LTS)
- **Package Manager**: `pnpm` (`v9.x` or `v10.x`) — install via `npm i -g pnpm`
- **Python**: `3.10` to `3.13` (64-bit)
- **Git**: Installed and available in PATH

### Step 1 — Install Frontend & Workspace Dependencies
Run from the repository root (`sih-main/`):
```powershell
pnpm install
pnpm approve-builds
```
*(When prompted, approve `@prisma/client`, `@prisma/engines`, `prisma`, and `sharp`).*

### Step 2 — Configure Environment Variables
Verify or create the respective `.env` files:

**1. `sih-main/.env` and `sih-main/packages/database/.env`:**
```env
DATABASE_URL="postgresql_database_url"
DIRECT_URL="postgresql_database_url"
NEXTAUTH_SECRET="sih-rescue-arc-super-secret-key-32-chars-min"
NEXTAUTH_URL="http://localhost:3000"
NEXT_PUBLIC_APP_URL="http://localhost:3000"
```

**2. `sih-main/frontend/.env.local`:**
```env
DATABASE_URL="postgresql_database_url"
DIRECT_URL="postgresql_database_url"
ML_SERVICE_URL="http://localhost:8000"
ML_SERVICE_API_KEY="rescue-arc-internal-key"
NEXTAUTH_SECRET="sih-rescue-arc-super-secret-key-32-chars-min"
NEXTAUTH_URL="http://localhost:3000"
```

**3. `backend-main/.env`:**
```env
DATABASE_URL="postgresql_database_url"
INTERNAL_API_KEY="rescue-arc-internal-key"
GROQ_API_KEY="your-groq-api-key"
LLM_MODEL="openai/gpt-oss-120b"
GEMINI_MODEL="gemini-3.5-flash-lite"
VECTOR_STORE_TYPE="supabase"
EMBEDDING_MODEL="text-embedding-004"
```

### Step 3 — Generate Prisma Database Client
```powershell
pnpm db:generate
```

### Step 4 — Set Up Python Backend Virtual Environment
Open a terminal in `backend-main/`:
```powershell
cd backend-main
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Step 5 — Start Python Backend & ML Service
With `.venv` active in `backend-main/`:
```powershell
uvicorn main:app --reload --port 8000
```
- Interactive API Docs (Swagger UI): http://localhost:8000/docs
- Health Check: http://localhost:8000/health

### Step 6 — Start Next.js Frontend
In a separate terminal, from `sih-main/`:
```powershell
pnpm dev
```
Open: http://localhost:3000

---

## 🐳 Docker Deployment

To spin up the local supporting PostgreSQL instance or containerized services:

```powershell
# Start local PostgreSQL database container
docker compose -f docker/docker-compose.yml up -d

# Build and run Python backend container
cd backend-main
docker build -t rescue-arc-backend .
docker run -p 8000:8000 --env-file .env rescue-arc-backend
```

---

## 🔧 API Reference

### Next.js Frontend API Routes

| Endpoint | Method | Description |
|---|---|---|
| `/api/zones` | GET | Returns all monitored zones with live hazard color classifications |
| `/api/analyze-point` | GET / POST | On-the-fly GIS satellite query and ML prediction for any `lat`/`lon` |
| `/api/v1/relocation/plans` | GET | Returns active relocation plans, allocated shelters, and road routes |
| `/api/v1/relocation/sites` | GET / POST | Retrieves or creates Sphere-standard safe relocation shelters |
| `/api/admin/override-zone` | POST | Manually overrides a zone's hazard status (Red / Yellow / Green) |
| `/api/admin/reset-all` | POST | Resets all zones back to normal monitoring status |
| `/api/alerts/history` | GET | Fetches recent broadcast logs and delivery audit metrics |

### FastAPI Backend API Routes

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | System health check (database status and alert bridge state) |
| `/api/zone-boundaries` | GET | Returns real OpenStreetMap GeoJSON boundary polygons |
| `/api/known-zones` | GET | Monitored pilot zones enriched with ML scores and OSM boundaries |
| `/api/pipeline/trigger-all` | POST | Manually triggers live GIS fetching, ML inference, and DB refresh |
| `/api/pipeline/status` | GET | Returns execution status and rate-limit cooldown remaining |
| `/api/v1/rag/chat` | POST | Live SSE event-streaming multi-step LangGraph agent (`trace`, `meta`, `token`, `done`) |
| `/api/v1/rag/ingest` | POST | Ingests NDMA SOP documents/text into Supabase REST (`rag_documents`) |
| `/api/v1/rag/ingest-file` | POST | Extracts and ingests `.pdf`, `.txt`, and `.md` uploads |
| `/api/v1/rag/documents` | GET | Lists ingested documents from `rag_document_log` |
| `/api/v1/rag/observability` | GET | Returns session-level traces, P50/P95 latency, provider & tool telemetry |
| `/api/v1/rag/evals` | GET | Lists permanently stored offline/live evaluation runs |
| `/api/v1/rag/evals/run` | POST | Executes `offline` or `live` eval suite and saves results to Supabase |
| `/subscribe` | POST | Registers a citizen device token and GPS coordinates for push alerts |
| `/admin/override-zone` | POST | Simulates emergency state transition and dispatches push alerts |
| `/docs` | GET | Swagger UI documentation with interactive schema testing |

---

## 🌡 Environment Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | **Yes** | PostgreSQL connection string for Supabase with PostGIS |
| `DIRECT_URL` | **Yes** | Direct database connection string bypassing connection poolers |
| `INTERNAL_API_KEY` | **Yes** | Secret handshake key between Next.js frontend and Python backend |
| `ML_SERVICE_URL` | **Yes** | Base URL of the running FastAPI service (`http://localhost:8000`) |
| `GROQ_API_KEY` | Optional | Primary LLM inference (`openai/gpt-oss-120b` with `gpt-oss-20b` 429 fallback) |
| `GEMINI_API_KEY` | Optional | Cross-provider failover LLM (`gemini-3.5-flash-lite`) & REST embeddings |
| `FIREBASE_SERVICE_ACCOUNT_PATH` | Optional | Path to Firebase credentials for real Web Push notifications |
| `NEXTAUTH_SECRET` | **Yes** | Cryptographic session signing key for NextAuth authentication |
| `NEXTAUTH_URL` | **Yes** | Canonical frontend URL (`http://localhost:3000`) |

---

## 🧠 Retrain ML Models

To retrain the 4 specialized Random Forest hazard models with updated training datasets:

```powershell
cd backend-main\backend\GIS-Scripts-FETCH-API-layer\hazard_platform\ml_training
python train_hazard_models.py
```

This retrains all 4 hazard regressors and zone classifiers (Flood, Landslide, Coastal Erosion, Cloudburst), validates performance against test splits, and updates `training_summary.csv` and the serialized `.joblib` model weights in `ml_service/inference/trained_models/`.

---

## ⚠️ Data Provenance

| Data Source | Type | Provider / Description |
|---|---|---|
| **Meteorological & Weather** | **Live** | Open-Meteo Weather API (`rainfall_mm_24h`, `72h`, temperature, humidity, wind) |
| **Hydrological & Discharge** | **Live** | Open-Meteo GloFAS API (`river_discharge_m3s`, river level rate of change) |
| **Soil Moisture & Saturation** | **Live** | NASA POWER & SoilGrids (`soil_saturation_pct`, root-zone soil moisture) |
| **Topography & Elevation** | **Live** | Open-Elevation & USGS SRTM (`elevation_m`, computed `slope_deg`) |
| **Geospatial & Boundaries** | **Live** | OpenStreetMap Nominatim & Overpass API (distance to rivers/coasts, boundary GeoJSON) |
| **Historical Recurrence** | **Benchmark** | NDMA & GSI localized disaster recurrence frequencies |
| **Relocation Standards** | **Standard** | The Sphere Project: Humanitarian Charter and Minimum Standards in Disaster Response |

---

## 📚 Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend Framework** | Next.js 16 (App Router, Turbopack), React 19, TypeScript |
| **Styling & Components** | Tailwind CSS v4, Lucide React, Glassmorphism UI, Emergency Pill Toasts |
| **Geospatial & Maps** | Leaflet, React-Leaflet, OpenStreetMap GeoJSON Polygons, OSRM Road Routing |
| **Backend & APIs** | Python 3.11+, FastAPI, Uvicorn, Pydantic, APScheduler |
| **Database & ORM** | Supabase (Cloud PostgreSQL), PostGIS Geometry, Prisma ORM, Prisma Client |
| **Machine Learning** | scikit-learn, Random Forest Regressors, Joblib, AHP Decision Matrix |
| **Agentic AI & RAG** | LangGraph (`StateGraph`), Direct Async `httpx` REST, Groq (`openai/gpt-oss-120b` / `20b`), Gemini (`gemini-3.5-flash-lite`), SSE Streaming, Supabase PostgREST + pgvector / Keyword Hybrid Fallback |
| **Alerting & Push** | Firebase Cloud Messaging (FCM Web Push), Fast2SMS, Brevo Email |
| **Package Management** | PNPM Workspaces, Turborepo |

---

The Rescue Arc solution directly addresses all expected technical dimensions and outcomes of Smart India Hackathon Problem Statement 26191 by integrating real-time GIS telemetry, scientific machine learning ensembles, international Sphere humanitarian standards, and multi-channel disaster alert dissemination into a unified, zero-latency platform.

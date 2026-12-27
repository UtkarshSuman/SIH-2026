# Rescue Arc — AI Agent Upgrade & Engineering README

This document summarizes everything built and fixed to transform Rescue Arc's chatbot into a production-ready, **read-only multi-step LangGraph AI agent** deployed across **Vercel (Next.js)**, **Render (FastAPI)**, and **Supabase (PostgREST + pgvector)**.

---

## Part 1 — Features Added (with How to Use on the Deployed Website)

### 1. Multi-Step LangGraph AI Agent (12 Read-Only Tools)
**Description:**  
Replaced the single-shot LangChain chain with a cyclic `LangGraph` `StateGraph` (`START → router → agent ⇄ tools → verify → finalize → END`, up to `5` reasoning steps). The agent can automatically chain multiple read-only tools in one turn—for example, checking GPS risk → loading a relocation plan → checking evacuation routes → summarizing trend analytics—with automatic **Groq (`openai/gpt-oss-120b`) ↔ Gemini (`gemini-2.5-flash`)** failover.

**How to use on the deployed website:**  
Open the **Rescue Arc Copilot** chat widget (bottom-right button) and ask a multi-part question such as:
- *"List all red zones in Uttarakhand and tell me the relocation plan for Joshimath."*
- *"Show hazard trends and available shelters near Wayanad."*
- *"Are evacuation routes clear right now, and what alerts were broadcast recently?"*

---

### 2. Permission-Based GPS Location Hazard Check (First-Question & Re-Prompt)
**Description:**  
When a user asks their **first question** (or later asks a location-sensitive question like *"hazard at my location"*, *"near me"*, *"safe here"*, or *"my area"* after previously skipping), the chat widget displays an inline permission card (**Allow & Ask** / **Skip**). When allowed, browser GPS coordinates (`lat`, `lng`) are sent to the backend and queried against the live `"Zone"` table using Haversine distance (`get_hazard_by_coordinates`), returning the 3 nearest monitored zones with exact distance in km.

**How to use on the deployed website:**  
1. Open the chat widget and send any question.
2. Click **Allow & Ask** on the location banner and accept the browser permission popup (or click **Skip** to continue without GPS).
3. If you skipped earlier, ask *"What is the hazard at my location?"* — the banner automatically re-appears (never asking you to manually type lat/lng).
4. Click the green **Location active (`lat, lng`) ×** pill in the chat footer anytime to stop sharing your location.

---

### 3. Live SSE Node Streaming & Collapsible Reasoning Trace UI
**Description:**  
Instead of waiting in silence for the entire agent run to finish, FastAPI streams structured Server-Sent Events (`trace`, `meta`, `token`, `done`) as each LangGraph node fires (`router` → `agent` → parallel `tools` → `verify` → `finalize`). The chat widget renders a collapsible **Agent reasoning trace** panel above every answer, auto-expanded while streaming, displaying intent, node steps, per-tool execution latency in `ms`, and guardrail status dots.

**How to use on the deployed website:**  
1. Send any live question in the chat widget.
2. Watch the **Agent reasoning trace** panel update in real time as each node runs.
3. After the answer finishes, click the **Agent reasoning trace (N steps)** header to expand or collapse the step breakdown and latency badges (e.g., `get_hazard_by_coordinates() · 142ms`).

---

### 4. Parallel Tool Execution with Per-Tool Timeouts
**Description:**  
When the LLM requests multiple independent tools in one step, `tools_node` runs them **concurrently** using `asyncio.gather` + `asyncio.to_thread`, each protected by a `12s` `asyncio.wait_for` timeout. Slow or failing tools return a clean timeout/error observation so the rest of the answer still completes.

**How to use on the deployed website:**  
Ask a combined question like *"Check Joshimath status, its trend analytics, and available shelters."* Open the **Agent reasoning trace** panel — you'll see `Executed 3 tool(s) in parallel (...)` with individual `ms` timings for each tool.

---

### 5. Verification, Freshness & Read-Only Safety Guardrail Node
**Description:**  
A deterministic, zero-extra-LLM-latency `verify` node (`backend-main/backend/app/agent/verifier.py`) runs between `agent` and `finalize` on every answer to check:
- **Live-claim grounding:** Flags risk claims (`RED ZONE`, `immediate evacuation`, etc.) if no live DB tool ran.
- **Numeric groundedness score:** Measures what fraction of cited decimal scores (`0.xx`) and large counts (`21,500`) actually appear in this turn's tool outputs.
- **Data freshness:** Detects `(stale)` markers or `assessed: YYYY-MM-DD` timestamps older than 7 days and appends a freshness warning note.
- **Read-only safety:** Flags responses that falsely claim to have sent alerts, subscribed users, or overridden zones.

**How to use on the deployed website:**  
Look inside the **Agent reasoning trace** panel for the final `verify` step:
- **Green dot:** `Verified: grounded (100%)`
- **Amber dot:** `Guardrail flags: ...` (and an automatic verification/freshness note appears at the bottom of the message).

---

### 6. Live Supabase PostgREST Data Access (Real `"Zone"` Pipeline Data)
**Description:**  
Switched all 12 agent tools and document CRUD endpoints from legacy `habitations`/`regions` SQL queries over direct Postgres (`5432`) to **Supabase PostgREST over HTTPS (`443`)**, reading directly from the live Prisma tables (`"Zone"`, `"ZoneAnalytics"`, `"HazardHistory"`, `"RelocationPlan"`, `"RelocationAllocation"`, `"RelocationSite"`, `"alert_log"`).

**How to use on the deployed website:**  
Ask any live status question (e.g., *"What is the current score for Joshimath?"* or *"Which zones are red right now?"*) — the answer reflects the exact rows written by your hazard pipeline.

---

### 7. Lightweight Document Ingest & Hybrid Vector/Keyword Fallback
**Description:**  
Updated `/api/v1/rag/ingest`, `/ingest-file`, `/documents`, `DELETE /documents/{doc_id}`, and `/status` to run over **Supabase REST (`HTTPS/443`)**, returning readable error messages instead of bare `500`s. Document ingest generates Gemini REST embeddings (`384` dims) when available and gracefully falls back to **keyword overlap search** if no embedding-enabled Gemini key is configured.

**How to use on the deployed website:**  
1. Open the RAG Admin page (`/admin/documents` or `/admin/rag` on your backend/frontend admin panel).
2. Paste text or upload a `.pdf`, `.txt`, or `.md` file to ingest it.
3. Ask the chatbot a policy/SOP question — matching chunks appear as blue source pills above the answer.

*(One-time DB requirement: create `public.rag_documents` and `public.rag_document_log` in the Supabase SQL Editor if not already created.)*

---

### 8. Automated Agent Evaluation Suite (`--offline` & `--live`)
**Description:**  
Added `backend-main/scripts/eval_agent.py` with golden test cases measuring intent-routing accuracy, guardrail detection precision, numeric groundedness, tool-routing accuracy, average steps, and P50/P95 latency. Outputs `scripts/eval_report.json`.

**How to use:**  
```powershell
# Fast deterministic eval (zero API cost)
python backend-main/scripts/eval_agent.py --offline

# Live end-to-end eval (real LLM + Supabase REST)
python backend-main/scripts/eval_agent.py --live
```

**Verified offline results:**
- Intent Routing Accuracy: **16/16 (100.0%)** *(improved from 14/16 after catching real bugs)*
- Guardrail Detection: **6/6 (100.0%)**

---

## Part 2 — Improvements & Why We Chose Each Option

### 1. LangGraph + Direct `httpx` REST instead of LangChain
- **Before:** Single-shot LangChain chain with `langchain`, `langchain-core`, `langchain-community`, `langchain-text-splitters`, `langchain-google-genai`, and `google-generativeai`. Couldn't chain multi-step tool calls cleanly and inflated memory/build size.
- **After:** Lean `langgraph>=0.2.0` `StateGraph` + direct `httpx` REST calls to Groq and Gemini + pure-Python text splitter.
- **Why this over other options:**
  - *Vs. keeping LangChain:* LangChain hides control flow and adds heavy dependency churn for simple REST calls.
  - *Vs. custom raw while-loop:* LangGraph gives us explicit typed state, conditional routing, `astream(stream_mode="updates")` for live UI tracing, and an easy upgrade path to persistent checkpointers later.
  - *Vs. CrewAI / AutoGen:* Multi-agent frameworks add unnecessary token cost, latency, and complexity when one deterministic tool-calling graph solves the task cleanly.

### 2. Supabase PostgREST (`HTTPS/443`) instead of Direct PostgreSQL (`5432`)
- **Before:** `psycopg2` connected to `db.<ref>.supabase.co:5432` (IPv6). Render's IPv4-only runtime failed with `Network is unreachable`, causing every live tool call and ingest request to fail.
- **After:** `sb_get`, `sb_post`, and `sb_delete` over `HTTPS/443` via `httpx`.
- **Why this over other options:**
  - *Vs. IPv6 / direct port 5432:* Blocked on Render's free tier and many ISP networks.
  - *Vs. paying for Supabase IPv4 add-on:* PostgREST is already included free, requires no connection pool management, and works identically locally and in production.

### 3. Reading Prisma `"Zone"` Tables instead of Legacy `habitations` / `regions`
- **Before:** Chatbot tools queried `habitations` and `regions`, while the live hazard pipeline updated `"Zone"`. Live status answers were stale/disconnected from the map.
- **After:** All tools query `"Zone"`, `"ZoneAnalytics"`, `"HazardHistory"`, `"RelocationPlan"`, `"RelocationAllocation"`, and `"RelocationSite"`.
- **Why this over other options:**
  - *Vs. syncing data into `habitations`:* Duplicating state creates drift and extra pipeline bugs. Querying the single source of truth (`"Zone"`) guarantees consistency with the dashboard.

### 4. Lightweight API Embeddings + Keyword Fallback instead of Local PyTorch (`sentence-transformers`) & ChromaDB
- **Before:** First RAG request loaded `sentence-transformers/all-MiniLM-L6-v2` (PyTorch + HuggingFace) + ChromaDB locally, causing OOM kills / `502 Bad Gateway` / `503 hibernate-wake-error` on Render's 512 MB RAM tier, and wiped local `./chroma_db` on every restart.
- **After:** Removed `sentence-transformers`, `langchain-huggingface`, `chromadb`, and `langchain-chroma`. Switched to Gemini REST embeddings (`384`-dim) stored in Supabase, with pure-Python keyword-overlap fallback. (Kept explicit `joblib` and `scikit-learn` in `requirements.txt` because `ml_predictor.py` requires them to load `.joblib` hazard models.)
- **Why this over other options:**
  - *Vs. upgrading Render RAM:* Avoids monthly hosting cost when local PyTorch isn't needed for a RAG endpoint.
  - *Vs. external vector DB (Pinecone/Qdrant):* Supabase is already your database — zero new infrastructure or extra API keys.
  - *Vs. failing hard without embeddings:* Keyword fallback ensures document ingest and SOP search remain usable even if an embedding key isn't enabled.

### 5. Deterministic `verify` Node instead of a Second "LLM-as-a-Judge" Call
- **Before:** LLM answers streamed directly with no grounding, freshness, or read-only safety checks.
- **After:** Sub-millisecond regex + date + corpus-overlap verification node inside the graph.
- **Why this over other options:**
  - *Vs. LLM-as-a-Judge:* A second LLM call doubles latency, adds token cost, and can itself hallucinate. Deterministic checks are free, repeatable, and testable in `--offline` eval mode.

### 6. Word-Boundary Regex Intent Routing (Caught by Our Eval Suite)
- **Before:** Naive substring checks caused `"road"` to match inside `"b**road**casts"` (misrouting alerts to `relocation`) and `"camp"` to override `sop` on `"Sphere standards for emergency camps"`.
- **After:** Word-boundary regex (`\b...\b`) with `sop` checked before `relocation`. Verified offline accuracy jumped from **87.5% (14/16)** to **100.0% (16/16)**.

### 7. API Key Sync & Current Live LLM Model Names
- **Before:**
  - `ML_SERVICE_API_KEY` (`internal-shared-secret-change-me`) mismatched `INTERNAL_API_KEY` (`dev-secret-key-change-in-production`), causing `401`/`502`.
  - Deprecated model names (`llama-3.3-70b-versatile` on Groq and `gemini-1.5-flash` on Gemini) returned `404`.
- **After:** Synced shared API keys across `.env` / `.env.local` and switched defaults (verified against live `/models` endpoints) to **`openai/gpt-oss-120b` (Groq)** and **`gemini-2.5-flash` (Gemini)** in `config.py`, `.env`, and `render.yaml`.

### 8. Strictly Read-Only Tools (No Write/Alert Actions)
- **Why:** Keeps the AI agent safe against prompt injection and accidental mass broadcasts or zone overrides while still delivering full hazard intelligence, analytics, relocation, shelter, route, and alert-history visibility.

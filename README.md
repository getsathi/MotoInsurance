# MOTO — AI-assisted Motor Insurance Renewal Workbench

AI Friday Season 3 · *AI-Assisted Insurance Policy Renewal & Customer Engagement*.
Fixed business date **18 Dec 2026**, INR, configurable **30–60 day inclusive** pre-expiry window.

## Run it (Windows)

```bat
start.bat          :: builds the UI and serves everything on http://localhost:8010
start.bat dev      :: hot-reload mode: API :8010 + Vite :5174
```

First run creates `backend/venv`, installs packages, and copies `backend/.env.example` to `backend/.env`.
Deep link straight into a persona: `http://localhost:8010/?as=OFF-01#/queue`.

## LLM configuration (`backend/.env`)

| Setting | TCS GenAI Lab (default) | Claude |
|---|---|---|
| `LLM_PROVIDER` | `openai_compatible` | `anthropic` |
| Endpoint / key | `GENAI_API_BASE_URL=https://genailab.tcs.in/v1`, `GENAI_API_KEY=…` | `ANTHROPIC_API_KEY=…` (or leave blank after `ant auth login`) |
| Model | `GENAI_MODEL=azure/genailab-maas-gpt-4.1-mini` (any model the gateway lists) | `ANTHROPIC_MODEL=claude-opus-5-5`, `ANTHROPIC_EFFORT=low` |

Restart the backend after editing. **Configuration → Test connection / List gateway models** checks the setup.
If the LLM is unreachable, every AI feature falls back to a deterministic, grounded template engine (shown as an amber *fallback* badge), so the demo never stalls.

## What is AI vs. rules

| Area | How |
|---|---|
| Eligibility, idempotency, officer scope | **Rules**: unique `(policy_id, renewal_cycle)`, server-side scope on every endpoint |
| Priority score, pricing band, risk flags, cross-sell (max 2) | **Explainable rules**: every number shows its reasons |
| Coverage briefing | **LLM**, grounded in recorded fields with per-point source tags |
| Call script, email and WhatsApp drafts | **LLM**, plus a numeric **grounding check** against the record; officer edits and approves before any outreach |
| Call notes → intent / follow-up date / decline reason | **LLM** suggestion; officer confirms before anything is saved |
| Ask MOTO copilot and AI mission brief | **LLM** over the user's scoped workspace; actions deep-link to tasks |
| Governance | Every prompt, output, model, latency and officer edit goes to the audit log and AI trace |

Contact details (phone and email) are never sent to the LLM.

## Demo script

Log in as **Config Admin**, open **Demo Check** and press **Run full demo check**. This runs the acceptance script against the real APIs:
reset → run 1 (only POL-1002 at 30d and POL-1003 at 60d qualify) → run 2 (no duplicates) → scope checks → Priya records Renew on POL-1002 (Renewal In Progress) → Karthik records Follow up on POL-1003 for 23 Dec 2026 → it appears in Karthik's queue, and Priya cannot see it.

For a live walkthrough: **Priya** → Run renewal check → open Divya's task → AI briefing → generate a WhatsApp draft → approve → log attempt → Renew.

## Data note
In the design pack, POL-1005, POL-1006, POL-1009 and POL-1011 were listed at 45, 55, 35 and 42 days. Those values fall inside the 30–60 window and would contradict the demo script.
They are re-dated to 75, 20, 25 and 100 days (see `backend/app/seed.py`), so the 29/30/60/61-day edge cases behave as specified.

## Layout
```
backend/app   main.py (API) · engine.py (rules) · ai.py (LLM + fallbacks + grounding) · seed.py · db.py (SQLite)
frontend/src  App.tsx · Copilot.tsx (orb, Ask MOTO, mission brief) · pages/* · styles.css
```

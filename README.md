# Twiggy Genie
Order food from any AI assistant over MCP, or from Genie, the built-in web agent.

Built by **Hitesh Patil**.

**Live:** https://twiggy-genie-af26.onrender.com (free hosting: the first request may take about a minute)
**API docs:** https://twiggy-genie-af26.onrender.com/docs

## Stack
Python 3.12, FastAPI, official MCP SDK (Streamable HTTP), SQLAlchemy, Neon Postgres (SQLite locally), Gemini 3.5 Flash-Lite with optional Groq fallback, plain HTML/CSS/JS, Render.

## Setup (Windows PowerShell)
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env
    python -m pytest -v
    uvicorn app.main:app --port 8000 --env-file .env

Set `LLM_API_KEY` in `.env` for chat (and optional `FALLBACK_API_KEY` for Groq fallback). Open http://localhost:8000.

> If you run on a different port, set `MCP_URL=http://127.0.0.1:<port>/mcp` in `.env` so Genie connects to the same server.

## Test login
- Email: `ADD-DEMO-EMAIL`
- Password: `ADD-DEMO-PASSWORD`

Or switch to the **Guest** tab on the login card.

## Get an MCP test token
    POST /api/eval/token
    {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 500}

Connect your MCP client (Streamable HTTP) to `https://twiggy-genie-af26.onrender.com/mcp` with header `Authorization: Bearer <token>`.

You can also copy the endpoint, Bearer token, and JSON snippet from the **Connect AI** tab after signing in.

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## Feature status
| Item | Status |
|---|---|
| M1 Auth and profile | Done. Address is stored; ETA uses the city centre |
| M2 Commerce API | Done. `is_open` is enforced; opening hours only with `ENFORCE_HOURS=1` |
| M3 MCP server | Done. Verified live in MCP Inspector (all 8 tools, fake ID & replay rejected) |
| M4 Genie agent | Done. Clarifying questions and swaps depend on the model |
| M5 Guardrails | Done in code. Includes Indian-language aliases (e.g. `shengdana` → `peanut`), ₹2,000 double-check, prompt-injection firewall, and atomic single-use confirmation ID |
| M6 Evals | Done (40 intents) |
| G1 Streaming | Partial: tool trace streams, reply arrives whole |
| G2 Preference memory | Done (`GET /api/usual`, `⭐ My usual` button, and injected into Genie's system prompt) |
| G3 Live tracking | Done (SSE + real-time 1-second countdown clock) |
| Voice | Browser speech recognition and synthesis |
| Week Autopilot | Done (7 non-repeating safe dinners inside one weekly budget) |
| SafeSwap | Done. Rule-based closest safe pick using cuisine, word overlap, spice, price, rating, and ETA (not AI) |
| Kitchen Safety Card | Done. Builds a copyable note from fixed translated templates (EN, HI, MR, TA, KN) using the saved profile — not sent to restaurants automatically |
| Group orders | Not included (removed to keep focus on core safety and ordering) |

## Tests
    python -m pytest -v

15 tests passing (`tests/test_core.py`, `tests/test_api.py`, `tests/test_agent.py`, `tests/test_safeswap.py`). Covers core guardrails, Indian allergen aliases (`shengdana`, `doodh`, `kaju`), regression checks (`"No paneer today"` and `"I am not allergic to peanuts"` do not add allergies), Gemini `thought_signature` routing guard, SafeSwap, and Kitchen Safety Card.

## Evals
Run the server on port `8000`, then `python evals/run.py`. The script covers all 40 sample intents.

| Metric | Value |
|---|---|
| Task success | 38/40 |
| Constraint violations | 0 |
| Errors | 0 |
| Avg tool calls | 3.0 |
| Avg latency (s) | 11.4 |
| Cost at paid list price (USD) | 0.0715 |

How to read it:
- Success is defined by our own script, not an official grader.
- Where the requested food does not exist in that city, success means Genie replied and ordered nothing. This is a lenient check.
- Latency is per intent, which can span up to three messages.

**Failures we found and fixed:**
- Searches such as cuisine `"Indian"` or query `"jain"` returned nothing although matching food existed, because search compared the whole phrase. Search now matches word by word, ignores diet words, and allows partial cuisine names. The eval script was also changed to check dataset availability and reject substitute dishes.
- Ordinary requests like `"No paneer today"` or `"coffee without cream"` were adding a permanent `dairy` allergy and clearing the cart after expanding `ALIASES`. Casual avoidance now only triggers on core allergen terms, while explicit allergy statements (`"allergy of shengdana"`, `"allergic to paneer"`) still accept all aliases, and negated phrases (`"not allergic to peanuts"`) are ignored.
- Falling back from Groq to Gemini on a multi-turn tool call caused a `400` (`missing thought_signature`). `llm()` now skips Gemini and stays on the fallback provider whenever a prior tool call lacks a `thought_signature`.

## AI usage log
| Date | Tool | Used for | My part |
|---|---|---|---|
| 22 Dec onwards | Claude | Design, core backend/agent/MCP code, debugging, docs | Setup, running, deploying, testing, reporting errors |
| 24 Dec | Gemini | Frontend redesign, SFX, SafeSwap, Kitchen Safety Card, Indian allergen aliases, tests, bug fixes | Testing live, reviewing edge cases, deciding scope, deploying |
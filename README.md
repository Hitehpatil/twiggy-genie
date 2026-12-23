# Twiggy Genie
Order food from any AI assistant over MCP, or from Genie, the built-in web agent.

**Live:** https://twiggy-genie-af26.onrender.com (free hosting: the first request may take about a minute)
**API docs:** https://twiggy-genie-af26.onrender.com/docs

## Stack
Python, FastAPI, official MCP SDK, SQLAlchemy, Neon Postgres (SQLite locally), Gemini 3.5 Flash-Lite with an optional Groq fallback, Render.

## Setup (Windows PowerShell)
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env
    python -m pytest
    uvicorn app.main:app --env-file .env

Set `LLM_API_KEY` in `.env` for the chat. Open http://localhost:8000.

## Test login
- Email: `ADD-DEMO-EMAIL`
- Password: `ADD-DEMO-PASSWORD`

Or choose **Try as guest**.

## Get an MCP test token
    POST /api/eval/token
    {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 500}

Connect your MCP client (Streamable HTTP) to `https://twiggy-genie-af26.onrender.com/mcp` with header `Authorization: Bearer <token>`.

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## Feature status
| Item | Status |
|---|---|
| M1 Auth and profile | Done. Address is stored; ETA uses the city centre |
| M2 Commerce API | Done. `is_open` is enforced; opening hours only with `ENFORCE_HOURS=1` |
| M3 MCP server | Done |
| M4 Genie agent | Done. Clarifying questions and swaps depend on the model |
| M5 Guardrails | Done in code |
| M6 Evals | Done |
| G1 Streaming | Partial: tool trace streams, reply arrives whole |
| G2 Preference memory | Not built |
| G3 Live tracking | Done (SSE) |
| Voice | Browser speech recognition and synthesis |
| Group orders | Not built |

## Evals
Run the server, then `python evals/run.py`. The script covers all 40 sample intents.

| Metric | Value |
|---|---|
| Task success | 38/40 |
| Constraint violations | 0 |
| Errors | 2 |
| Avg tool calls | 3.5 |
| Avg latency (s) | 12.1 |
| Cost at paid list price, 38 completed (USD) | 0.0866 |

How to read it:
- Success is defined by our own script, not an official grader.
- Where the requested food does not exist in that city, success means Genie replied and ordered nothing. This is a lenient check.
- Latency is per intent, which can span up to three messages.

**One failure and what changed:** searches such as cuisine "Indian" or query "jain" returned nothing although matching food existed, because search compared the whole phrase. Search now matches word by word, ignores diet words and allows partial cuisine names. The script was also changed to check the dataset for availability and to reject substitute dishes.

## AI usage log
| Date | Tool | Used for | My part |
|---|---|---|---|
| 22 Dec onwards | Claude | Design, most of the code, debugging, docs | Setup, running, deploying, testing, reporting errors |
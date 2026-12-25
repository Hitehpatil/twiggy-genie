# Twiggy Genie — Architecture

Twiggy Genie connects three surfaces — a web app, a built-in AI agent (**Genie**), and external MCP clients (Claude Desktop, Cursor, MCP Inspector) — to **one shared commerce and safety layer** (`app/service.py` + `app/guardrails.py`).

All diet, allergen, budget, confirmation, and isolation rules live in Python code rather than the LLM prompt.

---

## 1. System Architecture

```mermaid
flowchart TB
    subgraph Clients["Clients"]
        UI["Web App (app/static/index.html)"]
        EXT["External MCP Clients (Claude / Cursor / Inspector)"]
    end

    subgraph Server["FastAPI App (app/main.py)"]
        API["REST & SSE Layer (app/api.py)"]
        ACC["Auth & Profile (app/accounts.py)"]
        AGENT["Genie Agent Loop (app/agent.py)"]
        MCP["MCP Server at /mcp (app/mcp_server.py)"]
        SVC["Shared Service Layer (app/service.py)"]
        GRD["Guardrails (app/guardrails.py)"]
    end

    subgraph External["External Services"]
        LLM["Gemini 3.5 Flash-Lite (Primary)"]
        GROQ["Groq Fallback (Optional)"]
        DB[("SQLAlchemy DB (SQLite local / Neon Postgres prod)")]
    end

    UI -->|"HTTPS REST + SSE"| API
    EXT -->|"Streamable HTTP + Bearer token"| MCP
    API --> ACC
    API --> SVC
    API --> AGENT
    AGENT -->|"Streamable HTTP loopback /mcp"| MCP
    AGENT -->|"OpenAI-compat tool calling"| LLM
    AGENT -.->|"429/503, network error, or missing thought_signature"| GROQ
    MCP --> SVC
    ACC --> SVC
    SVC --> GRD
    SVC --> DB
    ACC --> DB
```

### Why this layout?
- **Single source of truth:** REST, MCP, and Genie all call `service.py`. A rule added once applies everywhere — an external AI client cannot bypass a rule the web app enforces.
- **Dogfooding `/mcp`:** Genie itself connects to `/mcp` over Streamable HTTP using the user's Bearer token, so the built-in agent exercises the exact same MCP contract used by evaluators and external clients.
- **Mounted last:** `app.mount("/", mcp_app)` sits after FastAPI's explicit routes in `main.py` so `/`, `/health`, `/api/eval/token`, and `/api/*` resolve cleanly before `/mcp`.

---

## 2. Safe Ordering & Confirmation Flow

The LLM **cannot** place an order on its own. `place_order` is filtered out of the tool list given to the model, `confirmation_id` is stripped before tool outputs return to the model, and `acknowledged_total` is stripped from model tool arguments.

```mermaid
sequenceDiagram
    participant U as User (Web / Chat)
    participant A as Genie (app/agent.py)
    participant M as MCP (/mcp)
    participant S as Service (app/service.py)
    participant D as Database

    U->>A: "Something spicy under Rs 300, no shengdana"
    A->>A: learn_restrictions() normalizes shengdana -> peanut
    A->>M: search_restaurants(max_price=300, min_spice=...)
    M->>S: search(uid, ...)
    S->>D: Query city restaurants + dishes (description omitted)
    S-->>M: Safe open dishes only (guardrails.violation == None)
    M-->>A: Safe dish list
    A->>M: add_to_cart(dish_id, qty)
    M->>S: Re-validate diet, allergens, city, is_open, single restaurant
    A->>M: preview_order()
    M->>S: Check total vs LARGE (Rs 2,000)
    alt total > Rs 2,000 and not acknowledged
        S-->>A: confirmation_id = None (asks second confirmation)
        A-->>U: "Above Rs 2000. Are you sure? Reply yes."
    else ready to confirm
        S->>D: Insert Confirmation (10-min TTL, used=False, cart snapshot)
        S-->>A: confirmation_id (stripped before LLM sees it)
        A-->>U: Show itemized preview + "Reply yes to place"
    end
    U->>A: "yes"
    A->>A: YES.fullmatch(text) passes in Python
    A->>M: place_order(confirmation_id)
    M->>S: Verify owner, expiry, cart == snapshot
    S->>D: Atomic UPDATE confirmations SET used=True WHERE id=? AND used=False
    S->>D: Re-price items from DB, create Order, clear cart
    S-->>U: order_id, PLACED, total
```

---

## 3. Data Model

Tables are managed with SQLAlchemy (`app/db.py` and `app/accounts.py`). The exact same models run on SQLite locally and Neon Postgres in production.

```mermaid
erDiagram
    USERS ||--o| ACCOUNTS : "optional login credentials"
    USERS ||--o{ CONFIRMATIONS : "creates"
    USERS ||--o{ ORDERS : "places"
    RESTAURANTS ||--o{ DISHES : "serves"

    USERS {
        int id PK
        string token_hash "SHA-256 of Bearer token"
        string diet "veg | jain | eggetarian | nonveg"
        json allergens "normalized canonical list"
        string city "one of 6 supported cities"
        int budget "default Rs 500"
        float lat
        float lng
        json cart "dish_id -> qty map"
    }

    ACCOUNTS {
        int user_id PK "matches users.id"
        string email UK "lowercase"
        string password_hash "scrypt salt:key"
        string address "stored delivery address"
    }

    RESTAURANTS {
        string id PK
        string name
        string cuisine
        string city
        float rating
        float lat
        float lng
        bool is_open
        string open_hours
        string description "never returned to LLM or API"
    }

    DISHES {
        string id PK
        string restaurant_id FK
        string name
        int price
        int prep_minutes
        string veg_type "veg | egg | nonveg"
        bool jain_friendly
        int spice_level "1..5"
        json allergens
        float rating
    }

    CONFIRMATIONS {
        string id PK "random URL-safe token"
        int user_id FK
        json cart "exact snapshot at preview time"
        float expires "unix timestamp (now + 600s)"
        bool used "single-use atomic guard"
    }

    ORDERS {
        int id PK
        int user_id FK
        json items "dish_id -> qty map"
        int total "computed from DB prices"
        float placed_at "unix timestamp"
        bool cancelled
    }
```

### Notable schema decisions
- **`accounts` is a separate table** from `users` so automated test/guest users created via `POST /api/eval/token` need no email or password, and adding logins required no migration on `users`.
- **No raw secrets in DB:** passwords use `scrypt` with a random 16-byte salt (verified via `hmac.compare_digest`), and Bearer tokens are stored as SHA-256 hashes. Logging in rotates `token_hash`, invalidating the previous token.
- **No background worker for order status:** order lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) is derived purely from `time.time() - order.placed_at` divided by `SIM_STEP_SECONDS` (default 30s). It survives server restarts with zero cron/queue infra.

---

## 4. Security & Guardrails (Defense in Depth)

| Threat | Control (in code) |
|---|---|
| **Allergen / diet trap** | `guardrails.violation(user, dish)` runs on search, menu, `add_to_cart`, `view_cart`, `preview_order`, and `place_order`. Both `user.allergens` and `dish.allergens` are normalized first (handles English, plurals, and Indian terms like `shengdana`/`moongfali` → `peanut`, `doodh` → `dairy`, `kaju` → `tree_nut`). Generic `nut`/`nuts` expands to both `peanut` and `tree_nut`. |
| **Casual chat corrupting profile** | In `agent.py`, `said_allergens()` separates explicit declarations (`"allergic to paneer"`, `"allergy of shengdana"`) from casual preferences (`"no paneer today"`, `"coffee without cream"`). Casual avoidance only triggers on core allergen categories, and negated phrases (`"not allergic to peanuts"`) are skipped. Profile changes can only make restrictions stricter and always clear the cart. |
| **Prompt injection in restaurant data** | `service._view()` deliberately omits `restaurant.description`, so injected instructions never enter the API response, MCP response, or LLM context. |
| **Silent / duplicate order** | `place_order` is hidden from the LLM, `confirmation_id` is stripped before returning to the model, and `service.place()` performs an atomic `UPDATE confirmations SET used=True WHERE id=? AND used=False`, verifying ownership, 10-minute TTL, and exact cart match. |
| **Big-order trap (> ₹2,000)** | `service.preview()` returns `confirmation_id: None` until `acknowledged_total == total`. `agent.py` strips `acknowledged_total` from LLM arguments so only Python after a user `"yes"` can acknowledge it. |
| **Cross-user access** | Every cart, preview, order detail, SSE stream, track, and cancel checks `user_id` ownership against the authenticated Bearer token. |
| **Closed restaurants & price tampering** | `is_open(r)` and DB-authoritative pricing (`_priced()`) re-run inside `place_order` (prevents TOCTOU bugs between adding to cart and placing). |

---

## 5. Additional Features

- **SafeSwap (`GET /api/safeswap`):** Deterministic, **rule-based** substitute matcher (no LLM). Pairs blocked dishes in the user's city with the closest open safe dish using a weighted `0–100` score with no artificial floor: cuisine (`35`), dish-name token overlap (`20`), spice similarity (`20`), price similarity (`15`), rating (`6`), and ETA (`4`).
- **Kitchen Safety Card (`GET /api/safety-card?lang=en|hi|mr|ta|kn`):** Generates a copyable/speakable kitchen note from fixed translated templates using the user's saved diet and allergens. It is **not** automatically sent to restaurants.
- **Week Autopilot (`GET /api/plan`):** Greedy planner returning up to 7 safe, non-repeating dinners within one budget across open kitchens.
- **Preference Memory (`GET /api/usual`):** Finds the user's most repeated non-cancelled order (of the last 10) and keeps only dishes that are still open and safe.
- **Real-Time Tracking (`GET /api/orders/{id}/events` & `/detail`):** SSE status push plus a 1-second frontend countdown clock with progress ring and scooter animation.

---

## 6. Required Contract (Endpoints & MCP Tools)

| Contract | Endpoint / Name | Notes |
|---|---|---|
| Eval token | `POST /api/eval/token` | Creates isolated user with `{diet, allergens, city, budget}`; returns `{"token": "..."}` |
| MCP endpoint | `/mcp` | Streamable HTTP, `Authorization: Bearer <token>` |
| Health | `GET`/`HEAD /health` | Used by Render & UptimeRobot |
| MCP Tools | `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` | Exact names, typed schemas, backed by `service.py` |

---

## 7. Key Trade-offs & Production Next Steps

| Decision | Benefit | Trade-off | Production upgrade |
|---|---|---|---|
| In-memory chat dict (`agent.chats`) | Zero Redis setup for hackathon | Multi-turn history resets on server restart; single-worker only | Store conversation state in Redis or Postgres |
| City-centre coordinates for ETA | Works even when users skip entering lat/lng | ETA reflects distance from city centre, not exact street address | Geocode user delivery address |
| Derived time-based order simulator | No background worker, survives restarts | Fixed simulated progression (`SIM_STEP_SECONDS`) | Real kitchen webhook / event queue |
| Single-restaurant cart | Clean ETA & order receipt mapping | Cannot mix two restaurants in one cart | Split checkout / multi-vendor orders |
| `ENFORCE_HOURS` opt-in env flag | Demos work reliably 24/7 (only `is_open` blocks by default) | Opening-hour windows skipped unless `ENFORCE_HOURS=1` | Always enforce IST hours with realistic demo fixtures |
| No substring allergen blocking on dish names | Avoids falsely blocking `"Peanut-Free Noodles"` | Relies on accurate structured `dish.allergens` tags | Add validated ingredient-level ontology |
| Plain HTML/CSS/JS frontend | Zero build step, instant serving from FastAPI | Harder to share components as UI grows | Migrate to React/Next.js if scaling team |
| Fixed translated templates for Safety Card | Zero translation hallucination, instant response | Static phrasing; non-English templates need native review | Native-speaker QA + real kitchen order-note API |
| Provider routing guard (`_gemini_can_accept`) | Prevents Gemini `400` (`missing thought_signature`) after Groq fallback | Once a turn falls back to Groq, that turn stays on Groq | Store provider-agnostic tool traces across turns |

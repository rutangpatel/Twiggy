<div align="center">

<img src="frontend/public/favicon.svg" alt="" height="72" />

# Twiggy Genie

**Say what you're craving. Genie finds it, checks it's safe for you, and orders it.**

![Python](https://img.shields.io/badge/Python-3.13-3776ab?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232a?style=flat-square&logo=react)
![Postgres](https://img.shields.io/badge/Postgres-4169e1?style=flat-square&logo=postgresql&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-Streamable_HTTP-0b1015?style=flat-square)

[Features](#features) • [Get started](#get-started) • [Connect over MCP](#connect-over-mcp) • [Guardrails](#guardrails) • [Evals](#eval-results) • [Architecture](ARCHITECTURE.md)

</div>

Twiggy is a food delivery service that AI assistants can order from. It has three parts that share one set of rules:

- **Commerce API:** 120 restaurants, 3,000 dishes, carts, orders and an order-status simulator
- **MCP server:** the same features as tools for any MCP client, with a separate login for each user
- **Genie:** Twiggy's own web chat, built on those MCP tools

> *"Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian."*

## Live server

| | URL |
|---|---|
| MCP endpoint | `https://twiggy-tm6m.onrender.com/mcp` |
| Test token | `POST https://twiggy-tm6m.onrender.com/api/eval/token` |
| Status | https://twiggy-tm6m.onrender.com/health |

[Connect over MCP](#connect-over-mcp) shows how to use them.

## Features

- **Safe by design.** Dishes that contain your allergens or break your diet are refused by the API, not just by the prompt.
- **Nothing is ordered by accident.** Every order needs a preview and your yes. Above ₹2,000, Genie asks twice.
- **Remembers the conversation.** "Make it two" and "swap the paneer for something less spicy" just work.
- **An interface that follows the chat.** Dish cards, a receipt and a live order tracker appear as Genie uses its tools.
- **Nothing hidden.** Every tool call is shown in the chat, with its inputs and result.
- **Keeps working when a model is busy.** Genie switches to a backup model by itself.

## Get started

You need [Python 3.11+](https://www.python.org), [uv](https://docs.astral.sh/uv/), [Node.js 20+](https://nodejs.org), a Postgres database, and API keys for [OpenRouter](https://openrouter.ai) and [Groq](https://console.groq.com).

### 1. Set up the database

Create the tables with the SQL in [ARCHITECTURE.md](ARCHITECTURE.md#database). Then [download the dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) and unzip it into a folder called `dataset` in the project root.

### 2. Start the backend

```bash
cd backend
cp .env.example .env
uv sync
```

Fill in `.env`:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Your Postgres connection string |
| `SECRET_KEY` | A long random string that signs logins |
| `OPENROUTER_API_KEY`, `GROQ_API_KEY` | Your model keys |
| `MCP_URL` | `http://localhost:8000/mcp` |
| `SIM_SPEED` | Simulated minutes per real minute. With `60`, a 40-minute delivery takes 40 seconds |

Load the restaurants and dishes once, then start the server:

```bash
uv run python seed.py
uv run uvicorn main:app --reload
```

> [!IMPORTANT]
> On Windows, keep `--reload`. Without it, the Postgres driver used for chat history cannot start.

### 3. Start the web app

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, create an account, and tell Genie what you'd like to eat. The API has interactive docs at http://localhost:8000/docs.

## Connect over MCP

The MCP server uses Streamable HTTP with a bearer token for each user. These examples use the live server. If you run Twiggy yourself, replace `https://twiggy-tm6m.onrender.com` with `http://localhost:8000`.

**Get a test token.** This creates a new user with the profile you send:

```bash
curl -X POST https://twiggy-tm6m.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

```json
{ "token": "eyJhbGciOi..." }
```

**Add it to a client**, for example in Cursor's `mcp.json`:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-tm6m.onrender.com/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

Or explore it with `npx @modelcontextprotocol/inspector`. Tokens last 24 hours.

> [!NOTE]
> `diet` is `veg`, `nonveg`, `eggetarian` or `jain`. Cities are Bengaluru, Mumbai, Delhi, Hyderabad, Pune and Chennai.

### Tools

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds dishes by name, cuisine, diet, price, rating, delivery time or spice |
| `get_menu` | Shows a full menu, and explains which dishes don't suit the user |
| `add_to_cart`, `update_cart`, `remove_from_cart`, `clear_cart`, `view_cart` | Manage the cart |
| `preview_order` | Returns the total, delivery time and a `confirmation_id` |
| `place_order` | Places the order. Requires that `confirmation_id` |
| `track_order`, `cancel_order` | Follow an order, or cancel it before it leaves the restaurant |

## Guardrails

These rules live in the API, so they protect Genie and every other MCP client in the same way. A prompt can be ignored. These cannot.

| Rule | What happens |
|---|---|
| **Allergens and diet** | An unsafe dish is refused, with the reason. Search hides it and says why |
| **Nothing without a preview** | `place_order` needs a `confirmation_id` that is yours, unexpired and still matches your cart |
| **No double orders** | Sending the same `confirmation_id` again returns the same order |
| **Above ₹2,000** | The first attempt is always refused, so the user is asked again. Splitting an order within 5 minutes does not avoid it |
| **"Under ₹300"** | `max_total` refuses a preview above the user's limit |
| **Closed restaurants and other cities** | Their dishes cannot be added |
| **Hidden instructions in restaurant data** | No tool returns descriptions, so a model never reads them |
| **Large quantities** | At most 50 of one dish |

In Genie's own chat, an order also needs a new reply from the user after the preview. [ARCHITECTURE.md](ARCHITECTURE.md#guardrails) explains how each rule works, and its limits.

## Tests

```bash
cd backend && uv run python -m unittest test_evals   # the eval grading rules
cd frontend && npm test                              # stream parsing and generated views
```

## How Genie is evaluated

`backend/evals.py` plays the customer: it creates a new user for each sample request, talks to Genie through `/api/chat`, and says yes when an order is previewed. Plain code then compares what Genie *did* with the dataset. No model grades another model.

With the backend running:

```bash
cd backend
uv run python evals.py 25
```

Every conversation is saved in `backend/evals_results.json`.

> [!NOTE]
> **What the evals taught us.** In the first run, Genie passed 11 of 13. Asked for paneer biryani in Pune, where nobody sells it, it got an empty search result and asked a confused question. Search now says *why* a result is empty, and it can look up dishes by name. That request also needed a fairer grading rule: Genie passes if it asks what to do instead of quietly choosing another dish.
>
> **Still open.** For "Chinese food, I am allergic to soy" in Pune and Chennai, Genie avoids unsafe dishes but says there are no Chinese restaurants. In fact, every suitable dish there contains soy.

<!-- EVAL RESULTS: written by backend/evals.py, do not edit below -->

## Eval results

25 sample requests, run on 2026-12-27.
Main model: `liquid/lfm-3-1.7b:free`. Used only when it fails: `nvidia/nemotron-3.5-super-vl:free, openai/gpt-oss-120b`.
Run them yourself with `uv run python evals.py` in `backend/`.

| Measure | Result |
|---|---|
| Task success | 25 of 25 (100%) |
| Constraint violations | 0 |
| Average tool calls per request | 5.0 |
| Average time per reply | 20.2 s (slowest 49.1 s) |
| Tokens | 1,173,241 in, 109,404 out |
| Highest possible cost | $0.145 in total, $0.0058 per request |

The main model is free. This cost is what it would be if the paid backup answered everything.
Times include waiting when a model is busy.

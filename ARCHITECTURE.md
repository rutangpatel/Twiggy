# Architecture

How Twiggy is put together, and why. For setup and usage, see the [README](README.md).

## Overview

```mermaid
flowchart LR
    Browser["Genie web app<br/>React + Vite"] -- "session cookie" --> Chat["/api/chat<br/>LangGraph agent"]
    Browser -- "session cookie" --> API["Commerce API<br/>FastAPI"]
    Chat -- "bearer token" --> MCP["/mcp<br/>Streamable HTTP"]
    Clients["Cursor, MCP Inspector,<br/>automated tests"] -- "bearer token" --> MCP
    MCP --> API
    API --> DB[("Postgres")]
    Chat -- "chat history, preferences" --> DB
    Chat --> Models["Language models<br/>with fallbacks"]
```

Everything on the server is one FastAPI app. The commerce API holds all the rules. The MCP server exposes those same routes as tools, and Genie uses the MCP server like any other client. A rule written once in the API therefore protects the web app, Genie and every outside MCP client.

## Where things live

| Path | Responsibility |
|---|---|
| `backend/apis/routes/` | HTTP routes: auth, restaurants, cart, order, chat, eval token |
| `backend/apis/graph.py` | The Genie agent, and the check that waits for a yes |
| `backend/core/mcp_server.py` | Turns routes into MCP tools with typed inputs and outputs |
| `backend/core/suitability.py` | The one place that decides whether a dish is safe for a user |
| `backend/core/simulator.py` | Moves orders from `PLACED` to `DELIVERED` |
| `backend/core/eta.py` | Travel time |
| `backend/core/prompt.py`, `model.py` | Genie's instructions, and the models it may use |
| `backend/evals.py` | Runs and grades the sample requests |
| `frontend/src/` | Sign-in, chat, cart, and the cards generated from tool results |

## How an order is placed

```mermaid
sequenceDiagram
    actor User
    participant Genie
    participant API as API (through MCP)
    User->>Genie: Order something spicy under ₹300
    Genie->>API: search_restaurants, add_to_cart
    API-->>Genie: Refused if unsafe, closed or in another city
    Genie->>API: preview_order
    API-->>Genie: total, ETA, confirmation_id (valid for 10 minutes)
    Genie->>User: Shall I place this order?
    User->>Genie: Yes
    Genie->>API: place_order(confirmation_id)
    API-->>Genie: order_id
```

`place_order` accepts only a `confirmation_id`, never dishes or prices. It checks that the confirmation:

- belongs to this user
- has not expired or been replaced by a newer preview
- still matches the cart exactly

The order is created and the cart emptied in one transaction. Sending the same id twice returns the same order, so a retry can never order twice. If the cart holds several restaurants, each one becomes its own order.

## Design decisions

### Why the confirmation id lives in code

A model can misread a conversation, and a prompt is only a request. Because the id is created by `preview_order` and checked against the database, no order can exist without a saved preview, whatever the model says.

Genie has a second check on top. In `graph.py`, `wait_for_yes` blocks `place_order` unless the user has replied since that preview was shown. This cannot be done in MCP, because only the chat knows when the user last spoke.

### How Genie decides to ask or act

It acts when the request gives it anything to search with: a dish, cuisine, price, time or taste. It asks one question when there is nothing to search with ("something nice") or the request refers to something missing ("make it two" with an empty cart). It always asks before spending money.

### Guardrails

| Rule | Enforced in |
|---|---|
| Never add an allergen or break a diet | `add_to_cart`, using `suitability.py` |
| Closed restaurants and other cities | `add_to_cart` |
| At most 50 of one dish | `add_to_cart` and `update_cart`. The limit covers the total in the cart, not each request |
| Ask again above ₹2,000 | `place_order`. The first call is always refused, even with `confirm_above_2000`. It counts the last 5 minutes of orders, so splitting an order does not avoid it |
| Respect "under ₹300" | `max_total` in `preview_order` |
| Ignore instructions hidden in restaurant data | Descriptions are never returned by any tool, so a model never reads them |

#### How the ₹2,000 check remembers

Each preview is a row in `confirmation` with an `asked_again` column that starts as `false`.

| Call to `place_order` | Result | `asked_again` |
|---|---|---|
| First, with or without `confirm_above_2000` | Refused: ask the user again | becomes `true` |
| Later, without `confirm_above_2000` | Refused | `true` |
| Later, with `confirm_above_2000` | Placed | `true` |

A new preview creates a new row, so a changed cart is always asked about again.

When search hides unsafe dishes, it reports how many and why, so the agent can say "that contains shellfish" and not "not found".

### Authentication

The web app uses an `HttpOnly`, `Secure`, `SameSite=Strict` cookie, which page scripts cannot read. MCP clients send the same kind of token as a bearer header. Every query on carts and orders filters by the user id from the token, and no tool accepts a user id as input.

### Delivery time and order status

`ETA = longest prep time in the order + travel time`, where travel is 5 minutes plus 2 minutes per km (about 30 km/h). Profiles store no coordinates, so distance is measured from the city centre.

The simulator has no background job. An order's status is worked out from its age whenever someone tracks or cancels it, so nothing is lost in a restart. `SIM_SPEED` sets how many simulated minutes pass per real minute.

### Generated interface

The web app chooses a component from the tool Genie called: dish cards, a receipt, or a live tracker. The model picks *what* to show and never writes markup, which keeps it instant and safe.

### Models

`core/model.py` lists a main model and its backups. If one refuses or times out, the next answers the same request.

## Trade-offs

| Choice | What we gain | What we give up |
|---|---|---|
| MCP tools are the API's own routes | One set of rules for every client | An extra HTTP call inside the server for each tool |
| One agent with tools, no separate planner | Fewer model calls, and easier multi-turn chat | Less explicit planning |
| Order status is worked out when someone asks | No background job, and nothing lost in a restart | The app must ask again to see a change, so tracking uses polling |
| Free models with backups | No model cost | Slower replies when busy, and answers can vary between models |
| Search returns at most 10 restaurants with 5 dishes each | Small results that fit a model's limits | Some matches appear only in `get_menu` |
| Distance from the city centre | An ETA without asking for coordinates | The same ETA for everyone in a city |
| Ready-made components, not model-written pages | Instant and safe | New kinds of views need code |
| Rule-based eval grading | Repeatable, free, and hard to fool | Cannot judge tone, or notice a wrong explanation |

## Limits

- The server always asks again above ₹2,000, but it cannot see whether a person answered. An outside MCP client could call twice by itself. Genie's own chat also requires a new reply from the user.
- Allergens, diet and opening status are checked when a dish is added to the cart, not again at preview. Nothing in the app can change them in between. If profile editing or closing restaurants is added, preview must check again.
- Opening hours are shown as information only. `is_open` decides whether a restaurant takes orders.
- MCP sessions are kept in memory, so the backend must run as a single instance.
- Profiles cannot be edited after sign-up.

## Data model

```mermaid
erDiagram
    users ||--|| profiles : has
    users ||--o{ cart : fills
    users ||--o{ confirmation : previews
    users ||--o{ orders : places
    restaurants ||--o{ dishes : serves
    dishes ||--o{ cart : "is in"
    confirmation ||--o| orders : becomes

    users {
        bigint id PK
        text email UK
        text password "Argon2 hash"
        boolean is_eval
    }
    profiles {
        bigint id PK, FK
        text city
        text diet
        text allergens "list"
        integer budget
    }
    restaurants {
        varchar id PK
        text city
        boolean is_open
    }
    dishes {
        varchar id PK
        varchar restaurant_id FK
        text allergens "list"
        integer price
        integer prep_minutes
    }
    cart {
        bigint user_id PK, FK
        varchar dish_id PK, FK
        integer quantity
    }
    confirmation {
        uuid id PK
        bigint user_id FK
        jsonb dishes
        integer total
        timestamptz expires_at
        boolean asked_again
    }
    orders {
        bigint id PK
        uuid confirmation_id FK
        jsonb dishes
        integer total
        text status
    }
```

The diagram shows the main columns. Orders keep their own copy of dishes and prices, so an old order never changes when a menu does.

## Database

Postgres, in a schema called `twiggy`. LangGraph creates its own tables for chat history and preferences in `public` when the server starts.

<details>
<summary>SQL to create the tables</summary>

```sql
CREATE SCHEMA IF NOT EXISTS public;
CREATE SCHEMA twiggy;

CREATE TABLE twiggy.users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text UNIQUE,
    password text,
    is_eval boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (is_eval OR (email IS NOT NULL AND password IS NOT NULL))
);

CREATE TABLE twiggy.profiles (
    id bigint PRIMARY KEY REFERENCES twiggy.users(id) ON DELETE CASCADE,
    name text,
    address text,
    city text NOT NULL,
    diet text NOT NULL CHECK (diet IN ('veg', 'nonveg', 'jain', 'eggetarian')),
    allergens text[] NOT NULL CHECK (allergens <@ ARRAY['egg', 'soy', 'tree_nut', 'gluten', 'shellfish', 'peanut', 'dairy']),
    budget integer NOT NULL CHECK (budget > 0)
);

CREATE TABLE twiggy.restaurants (
    id varchar(4) PRIMARY KEY,
    name varchar(255),
    city text CHECK (city IN ('Bengaluru', 'Mumbai', 'Delhi', 'Pune', 'Chennai', 'Hyderabad')),
    cuisine text,
    description text,
    lat double precision,
    lng double precision,
    rating numeric(2, 1),
    open_time time,
    closing_time time,
    is_open boolean,
    price_band integer
);

CREATE TABLE twiggy.dishes (
    id varchar(5) PRIMARY KEY,
    restaurant_id varchar(4) REFERENCES twiggy.restaurants(id),
    name text,
    veg_type text CHECK (veg_type IN ('veg', 'nonveg', 'egg')),
    jain_friendly boolean,
    spice_level integer,
    allergens text[] CHECK (allergens <@ ARRAY['egg', 'soy', 'tree_nut', 'gluten', 'shellfish', 'peanut', 'dairy']),
    price integer,
    prep_minutes integer,
    rating numeric(2, 1)
);

CREATE TABLE twiggy.cart (
    user_id bigint NOT NULL REFERENCES twiggy.users(id),
    restaurant_id varchar(4) NOT NULL REFERENCES twiggy.restaurants(id),
    dish_id varchar(5) NOT NULL REFERENCES twiggy.dishes(id),
    quantity integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (user_id, dish_id)
);

CREATE TABLE twiggy.confirmation (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id bigint NOT NULL REFERENCES twiggy.users(id),
    restaurant_id varchar(4) NOT NULL REFERENCES twiggy.restaurants(id),
    dishes jsonb NOT NULL,
    total integer NOT NULL CHECK (total > 0),
    prep_minutes integer NOT NULL,
    travel_minutes integer NOT NULL,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '10 minutes',
    asked_again boolean NOT NULL DEFAULT false
);

CREATE TABLE twiggy.orders (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES twiggy.users(id),
    restaurant_id varchar(4) NOT NULL REFERENCES twiggy.restaurants(id),
    dishes jsonb NOT NULL,
    total integer NOT NULL CHECK (total > 0),
    status text NOT NULL DEFAULT 'PLACED' CHECK (status IN
        ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')),
    created_at timestamptz NOT NULL DEFAULT now(),
    confirmation_id uuid NOT NULL REFERENCES twiggy.confirmation(id),
    UNIQUE (confirmation_id, restaurant_id)
);
```

</details>

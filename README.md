# NSUT Bites

A campus food app for students at NSUT (Netaji Subhas University of Technology, Dwarka). It helps students decide what is worth ordering and get it more cheaply. It is a **local prototype**: it is not deployed, and it never places real orders or takes payments.

## The problem

Ordering food to campus has two everyday problems:

1. **Hard to know what's actually good.** Ratings in food apps are anonymous and easy to inflate. Students trust what classmates actually re-order.
2. **Delivery fees for one person are expensive.** Many students order from the same places at the same times, but each pays a full delivery fee alone.

## Core features

### 1. Campus Finds: reviews backed by real repeat orders

- A student connects their **own** Swiggy account (Swiggy's official login, read-only) and picks a delivered order to review a dish.
- A review is **published only after Repeat-3**: three separate delivered orders of that dish are verified in the student's own Swiggy order history.
- Each stamp on the punch card is a real delivered order. Mock (demo) purchases are never verified, counted or published.
- Other features: a feed with trending and sorting, "helpful" votes, and "Check again" with a cooldown. Authors can edit and delete their reviews.
- **Privacy:** order ids are stored only as HMAC fingerprints. Names, addresses and order details are never shown.

### 2. Campus Drops: shared pickup slots (a simulation)

- A campus operator schedules pickup slots at campus pickup points, each with a simulated menu and a booking cutoff.
- Students join a slot, build their own basket and confirm it.
- After the cutoff the operator finalizes the drop. One hypothetical delivery fee is split exactly, in paise, between the confirmed baskets.
- **This is a simulation of demand.** No Swiggy order is placed, no payment is taken and no delivery is arranged.

### Supporting features

- **Email-verified registration (Task 09B).** Sign-up is a two-step flow: details, then a 6-digit code sent by email. The account is created only after the code is verified. Codes are stored only as keyed HMAC digests and expire after 10 minutes. Sign-ups are locked after 5 wrong codes, there is a 60-second resend cooldown, and per-email and per-IP limits are kept in the database.
- **Restaurant and dish discovery** near campus, plus menus (read-only Swiggy MCP).
- **Previous Swiggy orders** (read-only), used to pick a purchase for a Campus Find.
- **Swiggy rate-limit handling.** If Swiggy answers HTTP 429 (or its MCP equivalent, JSON-RPC `-32000`), NSUT Bites pauses all Swiggy calls and reconnects for a bounded cooldown. It uses Swiggy's `Retry-After` when sent. The UI shows the wait and disables retry and reconnect until it ends.

## Live versus simulated: what is genuine

| Part | Genuine or simulated |
|---|---|
| Restaurant search, menus, dish search (`SWIGGY_MCP_MODE=live`) | **Genuine** Swiggy data, through the student's own read-only Swiggy connection. The UI tags it "Live from Swiggy". |
| Previous orders and Repeat-3 verification (live mode) | **Genuine** Swiggy order history of the logged-in student. |
| Everything in `SWIGGY_MCP_MODE=mock` | **Fictional** local data, tagged "Mock data" in the UI. Mock purchases can never verify or publish a Campus Find. |
| Campus Drop menus, prices, baskets, delivery fee and split | **Simulated.** Prices are set by the operator and the fee is a hypothetical estimate. Nothing is ordered or paid. |
| Pickup points | **Proposed** prototype locations, not approved by NSUT or Swiggy. |
| Food photos | **Illustrative** stock photos (Wikimedia Commons, credited on the Profile page). |
| Email verification | **Genuine** email delivery over SMTP with TLS, once SMTP is configured. Without SMTP, sign-up is refused; it is never faked. |
| Campus membership | **Not verified.** Email verification proves the inbox, not that the person is an NSUT student. |

NSUT Bites can call only six read-only Swiggy tools: `search_restaurants`, `get_restaurant_menu`, `search_menu`, `get_addresses`, `get_food_orders` and `get_food_order_details`. Cart, order, payment, coupon and address-changing tools are blocked in code.

## Architecture

```
React 19 + TypeScript (Vite)  ──/api proxy──▶  FastAPI (Python 3.12+)  ──▶  PostgreSQL 16 (Docker)
  TanStack Query, Tailwind v4                    routes → controllers → services          │
  Radix UI, Motion, Sonner                       → repositories → SQLAlchemy models       ▼
                                                 integrations/                         Alembic
                                                   swiggy/  (MCP client, OAuth, adapters)
                                                   email/   (SMTP sender over TLS)
                                                         │
                                                         ▼
                                           Swiggy Food MCP (read-only, OAuth per student)
```

- **Backend layers:**
  - `app/routes` (HTTP only);
  - `app/controllers` (turn errors into HTTP answers);
  - `app/services` (business rules);
  - `app/repositories` (database queries);
  - `app/models` (SQLAlchemy 2);
  - `app/schemas` (Pydantic);
  - `app/integrations` (Swiggy MCP and email).
- **Authentication:** NSUT Bites JWT (HS256) and Argon2 password hashing. The Swiggy login is separate (OAuth with PKCE). Swiggy tokens stay in backend memory only.
- **Concurrency:** row locks and PostgreSQL advisory locks protect seat counts, baskets, sign-up codes and abuse limits.
- **Frontend:** the browser only calls `/api/v1`. The Vite dev server proxies to the backend, so no backend address or secret is bundled.

## Setup

### Requirements
- Docker (for PostgreSQL);
- Python 3.12+ with [uv](https://docs.astral.sh/uv/);
- Node.js 20.19+ (or 22.12+) and npm.

### 1. PostgreSQL in Docker
```bash
cd backend
cp .env.example .env            # then edit .env (see "Environment variables")
docker compose up -d            # starts postgres:16 on 127.0.0.1:5433
```

### 2. Backend
```bash
cd backend
uv sync                                         # installs Python dependencies
uv run alembic upgrade head                     # creates/updates all tables
uv run python -m app.scripts.seed_campus        # adds the NSUT campus (safe to rerun)
uv run python -m app.scripts.seed_campus_drops  # adds proposed pickup points (add --with-demo-drops for demo drops)
uv run uvicorn app.main:app --port 8000         # API on http://localhost:8000 (docs at /docs)
```

The backend must run with **one worker**, because Swiggy connections live in its memory. Restarting it forgets every Swiggy connection, so students reconnect afterwards.

Optional demo operator (needed to schedule and finalize Campus Drops). It asks for the password privately:
```bash
uv run python -m app.scripts.create_demo_operator --email demo-operator@example.com --i-approve
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173 (proxies /api to http://localhost:8000)
```
To point the proxy somewhere else, copy `frontend/.env.example` to `frontend/.env.local` and change `NSUT_API_TARGET`.

## Environment variables

All backend settings live in `backend/.env`. `backend/.env.example` lists every setting with placeholders and comments. Never commit `.env`.

| Setting | Purpose |
|---|---|
| `DATABASE_URL`, `POSTGRES_*` | Database connection (Docker publishes port 5433). |
| `JWT_SECRET` | Signs NSUT Bites login tokens. Generate with `python -c "import secrets; print(secrets.token_urlsafe(64))"`. |
| `SWIGGY_MCP_MODE` | `live` (real Swiggy, read-only) or `mock` (fictional data). Required; the app never switches modes by itself. |
| `PURCHASE_FINGERPRINT_SECRET` | HMAC key for purchase fingerprints (at least 32 characters). |
| `SWIGGY_RATE_LIMIT_*_COOLDOWN_SECONDS` | Default, minimum and maximum pause after a Swiggy 429. These are our own waits, not Swiggy quotas. |
| `EMAIL_OTP_SECRET` | HMAC key for sign-up codes (at least 32 characters). Without it, sign-up is refused. |
| `OTP_*` | Code expiry (10 min), wrong-code limit (5), resend cooldown (60 s), and per-email and per-IP limits. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_SECURITY` | Outgoing email. `SMTP_SECURITY` is `starttls` (port 587) or `ssl` (port 465); plain-text SMTP is not supported. |
| `REQUIRE_VERIFIED_EMAIL_FOR_LOGIN` | `false` (default) lets accounts created before email verification keep logging in. `true` refuses them. |

**Setting up email locally (for example with Gmail):**
1. Turn on 2-Step Verification for the Google account.
2. Create an **App Password** under Google Account → Security → App passwords.
3. In `backend/.env`, set:
   - `SMTP_HOST=smtp.gmail.com`;
   - `SMTP_PORT=587`;
   - `SMTP_SECURITY=starttls`;
   - `SMTP_USERNAME` and `SMTP_FROM_EMAIL` to that Gmail address;
   - `SMTP_PASSWORD` to the 16-character app password;
   - `EMAIL_OTP_SECRET` to a new random secret.
4. Restart the backend.

Any SMTP provider that supports TLS works the same way.

## Migrations
```bash
cd backend
uv run alembic upgrade head          # apply all migrations
uv run alembic current               # show the database's revision
uv run alembic check                 # confirm models and migrations match
```
The newest migration (`9b3e5c1d7a20`) only **adds** `pending_registrations` and `auth_rate_events`.

## Tests
```bash
cd backend && uv run pytest -q                 # backend: unit, API, concurrency and journey tests
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
```
- **Backend:** tests run inside transactions that are rolled back. Concurrency tests create a temporary database and drop only that database. Swiggy and email are always faked in tests: no real calls, no real emails.
- **`tests/test_submission_journeys.py`:** walks the eight demo journeys below through the real API in mock mode.

## Demo walkthrough

1. **Register with email verification.** Open http://localhost:5173/register, enter your name, email and password, and press **Send verification code**. Type or paste the 6-digit code from the email; you land on Home, logged in.
2. **Log in and view your profile.** The Profile page shows **E-mail: Verified** and **Campus: Not verified**.
3. **Browse restaurant discovery.** Search "biryani" on Home and open a restaurant's menu. The tag says "Live from Swiggy" or "Mock data".
4. **View previous Swiggy orders.** In live mode, connect Swiggy on the Swiggy page (Swiggy's own login) first. Then open **Previous orders**.
5. **Submit and inspect a Campus Find.** From a delivered order, review a dish and open it under **My Activity**. It stays *pending* until Repeat-3 is verified. Mock purchases never verify.
6. **Join a Campus Drop.** Open **Campus Drops**, pick an open slot and press **Join**.
7. **Build and confirm a simulated basket.** Choose dishes, then confirm. It is labelled as a simulation.
8. **Finalize the simulated delivery split.** As the operator (Operator dashboard), close booking after the cutoff. Each confirmed basket then shows its exact share of the hypothetical fee.

If live Swiggy is rate-limited, the app shows the wait and pauses Swiggy calls. Use mock mode (`SWIGGY_MCP_MODE=mock`, clearly labelled) to demo without Swiggy.

## Current limitations

- **Local prototype only.** It runs a single backend worker with in-memory Swiggy connections, and has one local OAuth callback port, so only one Swiggy login can be in progress at a time. Production use would need Swiggy's approval.
- **Campus membership is not verified.** Email verification does not prove someone is an NSUT student.
- **Accounts created before email verification** stay "not verified". They have no self-service verification flow yet. They can still log in unless `REQUIRE_VERIFIED_EMAIL_FOR_LOGIN=true`.
- **Per-IP sign-up limits** use the address the backend sees. Behind the Vite dev proxy that is the same local address for everyone, so per-email and per-sign-up limits do most of the work locally. `X-Forwarded-For` is deliberately not trusted.
- **Swiggy publishes no quotas,** so the rate-limit cooldown is our own bounded wait, not a guaranteed reset time. Order-details text from Swiggy is parsed from plain text, which Swiggy says is "meant to be read, not parsed".
- **Campus Drops are a simulation.** They never become real orders, payments or deliveries.

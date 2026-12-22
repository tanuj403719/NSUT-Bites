
## Task 01 - Backend Foundation and Database Setup

### Task Given
Finish the FastAPI backend base: settings, SQLAlchemy database setup, a health check that talks to PostgreSQL, and Alembic migrations. No models or business features yet.

### Work Completed
- `backend/app/core/config.py`: Pydantic Settings class (APP_NAME, ENVIRONMENT, DATABASE_URL) read from `backend/.env`.
- `backend/app/core/database.py`: renamed from `db.py`. Engine with pooling and `pool_pre_ping=True`, `SessionLocal`, `Base`, and a `get_db` dependency that always closes the session.
- `backend/app/main.py`: app title from settings, `/` root endpoint, `/health` endpoint that runs `SELECT 1` and returns 503 if the database is down.
- Alembic initialised in `backend/migrations/` and `backend/alembic.ini`. `migrations/env.py` takes the URL from app settings and uses `Base.metadata`. The URL line in `alembic.ini` was replaced by a comment, so no credentials are in it.
- `backend/.env`: added `ENVIRONMENT=development`. `backend/.env.example`: filled with placeholder values only.
- `.gitignore` already had all five required entries.

### Problems Faced
1. `.env` had no newline at the end, so my first append glued `ENVIRONMENT=development` onto the `DATABASE_URL` line.
2. The existing file was named `db.py`, but the task asked for `database.py`.
3. `.env.example` was empty and there was no ENVIRONMENT setting.

### Solutions
1. I noticed it before running anything, removed the glued text, added a newline and appended the setting again.
2. Renamed the file. Nothing imported it yet.
3. Wrote placeholder values into `.env.example` and added the ENVIRONMENT setting.

### Testing
- Imported settings and database modules: worked, environment printed `development`.
- `SELECT 1` through the SQLAlchemy engine: returned 1 (host port 5433, password hidden).
- `alembic current`: connected to PostgreSQL (no migrations exist yet, so no revision is shown).
- Started uvicorn: `GET /` returned 200 with the welcome message. `GET /health` returned 200 `{"status":"ok","database":"connected"}`.
- Stopped the Postgres container for a moment: `/health` returned 503 `Database unavailable`. After starting it again, `/health` returned 200. The Docker volume was never removed.

### Pending Work
- No tests exist in `backend/tests/` yet.
- No migrations created, as no models exist yet.
- Layer folders (routes, controllers, services, repositories) are still empty.

## Task 02 - Campus and User Database Models

### Task Given
Create the `Campus` and `User` database models, generate the first Alembic migration, apply it to the local PostgreSQL database, and test the models with automated tests. No authentication or password hashing yet.

### Work Completed
- `backend/app/models/campus.py`: `Campus` model (table `campuses`). Fields: id (UUID), name, slug (unique, indexed), city, timezone (default `Asia/Kolkata`), is_active (default true), created_at, updated_at. It has a one-to-many `users` relationship.
- `backend/app/models/user.py`: `User` model (table `users`). Fields: id (UUID), campus_id (foreign key to campuses, `ON DELETE RESTRICT`, indexed), full_name, email, password_hash, role (default `student`), is_email_verified, is_campus_verified (both default false), is_active, created_at, updated_at. It has a many-to-one `campus` relationship. A check constraint allows only `student`, `operator` and `admin`.
- Email is unique, and there is also a unique index on `lower(email)`, so `A@x.com` and `a@x.com` count as the same email.
- `backend/app/models/__init__.py`: exposes both models. `backend/migrations/env.py` imports `app.models` so Alembic sees the tables.
- Migration `backend/migrations/versions/7e86827bfa6f_create_campuses_and_users_tables.py`.
- Tests: `backend/tests/conftest.py` and `backend/tests/test_models.py`. `pytest` was added as a dev dependency, and a `[tool.pytest.ini_options]` section was added to `pyproject.toml`.

### Problems Faced
1. Pytest could not import the `app` package.
2. One test (campus with users cannot be deleted) failed at first. It expected the error when flushing, but the database raised it while running the delete.

### Solutions
1. Added `pythonpath = ["."]` to the pytest settings in `pyproject.toml`.
2. Moved the `pytest.raises` check around the delete statement itself.

### Testing
- Reviewed the migration by reading it: it creates both tables, primary keys, the foreign key, unique constraints, the role check constraint and indexes. Its only drop commands are in `downgrade()`.
- `alembic upgrade head`: ran the migration successfully.
- `alembic current`: `7e86827bfa6f (head)`.
- `alembic check`: "No new upgrade operations detected", so the models and database match.
- `\dt` and `\d users` in psql: `campuses`, `users` and `alembic_version` exist with the expected columns, indexes and constraints.
- `pytest`: 16 passed. Tests cover creating a campus, the user-campus relationship, defaults, duplicate email (also with different letter case), invalid role, invalid campus, required fields, duplicate slug and delete protection.
- Each test runs inside a transaction that is rolled back. Afterwards `users` and `campuses` both have 0 rows.

### Pending Work
- Password hashing and authentication (next task).
- Schemas, repositories, services, controllers and routes for these models.

## Task 03 - Authentication and JWT

### Task Given
Let students register and log in with a password, and let them call a protected endpoint with a JWT (login token). The code had to follow the layers: routes, controllers, services, repositories, schemas.

### Work Completed
- **Packages added with uv:** `pwdlib[argon2]` (password hashing), `PyJWT` (tokens), `email-validator` (email checking), and `httpx` (dev only, for API tests).
- **Core:**
  - `app/core/config.py` has the new JWT settings. `JWT_SECRET` has no default and must come from `.env`. A random secret was generated into `.env`. It is not shown anywhere.
  - `app/core/security.py` has `hash_password`, `verify_password`, `create_access_token` and `decode_access_token`. Only HS256 is accepted. The token checks signature, expiry, issuer, audience and type.
- **Schemas:** `app/schemas/auth_schema.py` (RegisterRequest, LoginRequest, TokenResponse) and `app/schemas/user_schema.py` (UserResponse, with no password hash). Extra fields such as `role` are rejected. Emails are lowercased. Passwords are never trimmed.
- **Repositories:** `user_repository.py` and `campus_repository.py` only run queries. They flush but never commit.
- **Services:** `auth_service.py` (register and login, with the commit and rollback) and `user_service.py` (loads an active user).
- **Exceptions:** `app/exceptions/auth_exceptions.py` has plain Python errors with no HTTP code in them.
- **Dependency:** `app/dependencies/auth.py` has `get_current_user`, which reads the Bearer token, validates it, and loads the user from the database. Role and active status come from the database, not from the token.
- **Controllers:** `auth_controller.py` and `user_controller.py` call the services and turn errors into HTTP codes.
- **Routes:** `auth_routes.py` (`POST /api/v1/auth/register`, `POST /api/v1/auth/login`) and `user_routes.py` (`GET /api/v1/users/me`). They are registered in `app/main.py`.
- **Seed script:** `app/scripts/seed_campus.py` adds the NSUT campus if it is missing.
- **Config files:** `.env.example` has JWT placeholders only.
- **Tests:** `tests/test_auth.py`, plus a `client` fixture in `tests/conftest.py`.

### Problems Faced
1. Service code calls `commit()`, which could save test data permanently.
2. Pytest printed a warning that `httpx` with Starlette's TestClient is deprecated.

No other problems came up.

### Solutions
1. The test database session uses savepoints. A service `commit()` only releases the savepoint, and the outer transaction is rolled back at the end of every test. The `users` table had 0 rows after the tests.
2. Left as is. It is only a warning and tests pass. It can be fixed later by switching the dev dependency.

### Testing
- `uv run pytest -q`: **45 passed**, 1 warning. These are the 16 model tests from Task 02 and 29 new ones. They cover registration, login, the protected endpoint, and the root and health endpoints.
- `uv run python -m app.scripts.seed_campus`, run twice: the first run printed "NSUT campus created." and the second printed "already exists; nothing changed."
- psql check: exactly one `nsut` campus, and 0 users.
- `uv run alembic check`: "No new upgrade operations detected." No new migration was needed.
- The OpenAPI document lists all five paths and the HTTPBearer scheme.
- I did not start the real server and call the endpoints by hand.

### How to Test Manually
1. Start Postgres (`docker compose up -d` in `backend`) and run `uv run uvicorn app.main:app --reload`.
2. Open http://localhost:8000/docs.
3. Use `POST /api/v1/auth/register` with a body like:
   ```json
   {
     "full_name": "Your Name",
     "email": "you@example.com",
     "password": "a-long-password-at-least-15-chars",
     "campus_slug": "nsut"
   }
   ```
   You should get 201.
4. Use `POST /api/v1/auth/login` with:
   ```json
   { "email": "you@example.com", "password": "a-long-password-at-least-15-chars" }
   ```
   Copy the `access_token` from the response.
5. Click **Authorize** (top right), paste the token (without the word "Bearer"), and click Authorize.
6. Try `GET /api/v1/users/me`. It should return your profile and no password.

This creates a real user in the development database.

### Pending Work
- Refresh tokens.
- Real email verification (OTP), so `is_email_verified` can become true.
- Campus membership verification, so `is_campus_verified` can become true.
- Abuse throttling, such as rate limits and lockout on login.
- Production hardening: HTTPS, secret management, stricter CORS, logging and monitoring, and a way to revoke tokens.
- Swapping the `httpx` test dependency to remove the warning.

## Task 04 - Swiggy MCP and Food Discovery APIs

### Task Given
Connect the backend to the Swiggy Food MCP server (read-only) and build three login-protected APIs: restaurant search, restaurant menu, and dish search. A fictional "mock" mode was also needed for development and tests.

### Work Completed
- **Documentation read first.** The official Swiggy pages gave the endpoint (`https://mcp.swiggy.com/food`, Streamable HTTP), the tool names and inputs, the result format (`structuredContent`, `isError`) and the authentication rules. Nothing was guessed.
- **Config** (`app/core/config.py`, `.env.example`): `SWIGGY_MCP_URL`, `SWIGGY_MCP_MODE` (`live` or `mock`, no default, so it must be set on purpose), `SWIGGY_MCP_TIMEOUT_SECONDS`. `.env` was set to `mock`.
- **SDK:** the official `mcp` package, pinned to `>=1.0,<2`.
- **Integration layer** (`app/integrations/swiggy/`):
  - `client.py`: the MCP client. It opens the session, lists tools, calls one allowed tool, and closes safely. Only `search_restaurants`, `get_restaurant_menu` and `search_menu` are on the allow-list, so cart, order, payment and address tools can never be called. It uses timeouts and turns failures into our own errors.
  - `adapter.py`: the live adapter. It maps arguments to the documented names, reads `structuredContent`, keeps real Swiggy ids, and leaves missing optional values as `null`.
  - `mock_adapter.py`: fictional restaurants and dishes, always labelled `mock`.
  - `base.py`: the interface both adapters follow.
- **Other layers:**
  - `app/schemas/restaurant_schema.py`
  - `app/exceptions/swiggy_exceptions.py`
  - `app/services/restaurant_service.py`
  - `app/dependencies/restaurant.py` (picks the adapter from the configured mode only, with no fallback)
  - `app/controllers/restaurant_controller.py`
  - `app/routes/restaurant_routes.py`
  - a change in `app/main.py`
- **New endpoints** (all need a login token; unverified students may use them):
  - `GET /api/v1/restaurants/search?query=&latitude=&longitude=&offset=`
  - `GET /api/v1/restaurants/{restaurant_id}/menu?latitude=&longitude=&page=&page_size=`
  - `GET /api/v1/menu/search?query=&latitude=&longitude=&offset=&veg_only=`
- **Tests:** `backend/tests/test_restaurants.py`.
- **Prices:** Swiggy's docs do not say whether prices are rupees or paise. We return `price` exactly as Swiggy sends it and do not convert it. It is a menu price, not a checkout total.

### Problems Faced
1. The SDK I first installed was `mcp` 2.4.0. It is a rewrite (different transport function, different HTTP library) and does not match Swiggy's 1.x example.
2. Swiggy says every caller must use OAuth 2.1 with PKCE, and the docs describe no guest login.
3. My first live connection attempt failed with a raw `CancelledError` instead of a clean error. The SDK cancels the waiting call when the HTTP request fails, and the real error only appears when the connection is closed. My code had swallowed it.
4. The docs do not state the units of prices.

### Solutions
1. Pinned `mcp` to 1.x, which matches the documented API (`mcp` 1.30.0).
2. Did not work around it. Live mode sends no token and Swiggy decides. No Swiggy login was invented, and the app JWT is never used as a Swiggy token. See the blocker below.
3. The client now closes the connection first and reads the real error from there, then turns it into `SwiggyAuthRequiredError`. A regression test covers this.
4. Prices are passed through unchanged and not labelled as paise.

### Testing
- `uv run pytest -q`: **82 passed**. That is the 45 earlier tests plus 37 new ones in `test_restaurants.py`. The new tests cover:
  - login required
  - mock search, menu and dish search
  - invalid coordinates and empty queries
  - correct data source labels
  - provider errors, timeouts and invalid MCP responses
  - missing optional fields
  - the read-only tool allow-list
  - live mode never returning mock data
  All Swiggy calls in the tests are faked, so the suite does not need Swiggy.
- `uv run alembic check`: "No new upgrade operations detected." No migration was needed and no tables were added.
- **Live smoke test:** I connected to `https://mcp.swiggy.com/food` once, with no token, and asked for the tool list. Swiggy refused, and the client reported `SwiggyAuthRequiredError`. No tool was called. **Live discovery was not possible.**
- I did not call any live tool successfully, and no order, cart or payment tool was ever called.
- After the tests, the `users` table has one row. It was created at 16:20 IST with a gmail.com address, before my Task 04 test runs, and my tests only use `example.com`. It looks like a real account registered earlier, so I left it alone.

### MCP Integration Status
- **Live:** code is written and unit-tested with fakes, but it has **never returned real Swiggy data**. It is blocked on authentication.
- **Mock:** works. Every response says `"data_source": "mock"`.
- **Authentication blocker:** Swiggy needs a real user to sign in (phone number and OTP) in a browser through OAuth 2.1 with PKCE. Our app would then need to store each user's Swiggy token securely. That needs redirect endpoints, token storage and a Swiggy-approved redirect URI. It must be built as its own task.
- The response shape from live Swiggy (a `data` wrapper) is based on the docs and has not been checked against a real answer.

### How to Test Manually
1. Make sure `SWIGGY_MCP_MODE=mock` is in `backend/.env`.
2. Run `uv run uvicorn app.main:app --reload` in `backend`, then open http://localhost:8000/docs.
3. Register with `POST /api/v1/auth/register` (campus_slug `nsut`), then log in with `POST /api/v1/auth/login` and copy the `access_token`.
4. Click **Authorize** and paste the token.
5. Try `GET /api/v1/restaurants/search` with `query=biryani`, `latitude=28.6`, `longitude=77.0` (any valid test values). You should get "Mock Biryani House" with `data_source: mock`.
6. Try `GET /api/v1/restaurants/mock-rest-1/menu` with the same coordinates, and `GET /api/v1/menu/search` with `query=biryani`.
7. If you set `SWIGGY_MCP_MODE=live`, the same calls return 503 ("Swiggy access is not authorized"). They never fall back to mock data.

### Pending Work
- Per-user Swiggy OAuth 2.1 + PKCE login and secure token storage, so live mode can work. A Swiggy production redirect URI may need approval from Swiggy.
- A real live smoke test once authorization exists.
- Check how real Swiggy answers are shaped, and confirm price units.
- Restaurant filters and sorting from Swiggy (`filters`, `sortKey`) are not exposed yet.
- A campus pickup location (so coordinates need not be sent each time).
- No rate-limit handling or caching of Swiggy results yet.
- The `httpx2`/`mcp-types` packages from the first (2.x) install may still be in the environment. They are not required.


## Task 04B - Swiggy OAuth Local Proof

### Task Given
Prove, on a local machine only, that the backend can sign in to the Swiggy Food MCP server with the official OAuth 2.1 + PKCE flow and then call a read-only discovery tool. Tokens must stay in memory, nothing secret may be printed or saved, and Swiggy's login must not be bypassed.

### Work Completed
- `app/integrations/swiggy/oauth.py`:
  - Uses the official `mcp` SDK OAuth flow: Dynamic Client Registration, PKCE with S256, scope `mcp:tools`, and the callback `http://localhost:8765/callback`.
  - The registered client uses a generic name ("Local Dev MCP Client"), so no personal or project details are sent to Swiggy.
  - `SwiggyOAuthProvider` is a small subclass that sends the token request as JSON, because Swiggy's token endpoint expects JSON.
  - Tokens and the PKCE verifier live only in memory. They are never written to the database, `.env`, logs or source code.
- `app/scripts/test_swiggy_live.py`: a manual script. It opens the official Swiggy login page in the browser, waits for the local callback, lists the tools and runs one `search_restaurants` call. It prints only counts and field names, never tokens or codes.
- `tests/test_swiggy_oauth.py`: tests for the flow, using a fake Swiggy server.

### Problems Faced
1. Swiggy's token endpoint did not accept the form-encoded body the SDK sends by default.
2. The macOS terminal has no `timeout` command, which an early command used.

### Solutions
1. The provider subclass re-encodes the same token request as JSON. No other part of the flow was changed.
2. Ran the command without `timeout`.

### Testing
- `uv run pytest -q`: **113 passed** (82 earlier + 31 new).
- No order, cart or payment tool was called.

### Live MCP Verification
- **Reported by the user:** the user ran `test_swiggy_live.py` and completed the Swiggy login in the browser themselves. Discovery found **20 tools**, and `search_restaurants` returned **10 restaurants**.
- Real search answers are **not** wrapped in `data`. The keys seen were `dishes, hasMore, nextOffset, query, restaurants, total, totalDishes, totalRestaurants`. The adapter accepts both the wrapped and unwrapped shapes.

### Pending Work
- Turn the one-off proof into a per-user connection inside the API (done in Task 04C).
- Production use needs Swiggy-approved redirect URIs and Swiggy's access approval.

## Task 04C - Per-User Swiggy Connection

### Task Given
Let each logged-in NSUT Bites student connect their own Swiggy account through the browser login, and then use live discovery with their own connection. Tokens stay in memory, one user's token is never used for another user, and the app JWT is never used as a Swiggy token.

### Work Completed
- `app/integrations/swiggy/connection_manager.py`: an in-memory connection manager (one server worker, local development only).
  - Connection states: `disconnected`, `pending`, `connected`, `failed`, `expired`.
  - Only one login can be pending at a time; a second one gets 409.
  - Each user has their own lock.
  - The login runs as a background task. After it succeeds, interactive login is switched off, so a normal query can never open a browser login.
  - Sessions expire after `SWIGGY_SESSION_LIFETIME_MINUTES`.
  - On shutdown (FastAPI `lifespan`), pending logins are cancelled and tokens are wiped.
- Endpoints (login required):
  - `POST /api/v1/swiggy/connect`: starts the login and returns the official Swiggy login link.
  - `GET /api/v1/swiggy/status`: shows only your own connection state.
  - `DELETE /api/v1/swiggy/connection`: forgets your connection, and can optionally end it at Swiggy.
- In live mode, discovery now uses the student's own connection. Without one, it returns a clear "connect first" error and never falls back to mock data.
- `tests/test_swiggy_connection.py`: 27 tests.

### Problems Faced
1. Port 8000 was already in use by the user's own development server.
2. The first log path for my test server did not exist, so that server never started.

### Solutions
1. Ran my live test server on port 8001 and left the user's server alone.
2. Created the folder and started the server again.

### Testing
- `uv run pytest -q`: **140 passed** (113 earlier + 27 new).
- **Reported by the user:** after the browser login, `GET /api/v1/swiggy/status` showed `connected`.

### How to Test Manually
1. Set `SWIGGY_MCP_MODE=live` and start the server.
2. Log in to NSUT Bites in Swagger and click **Authorize**.
3. Call `POST /api/v1/swiggy/connect`, open the returned link, and finish the Swiggy login yourself.
4. Call `GET /api/v1/swiggy/status` until it says `connected`.
5. Try a discovery endpoint.
6. Call `DELETE /api/v1/swiggy/connection` to disconnect.
7. Restarting the server always loses the connection, so connect again afterwards.

### Pending Work
- Connections live in one process's memory. They are lost on restart and do not work with several workers.
- Encrypted, persistent token storage would be needed for production.

## Task 05A - Order History and Purchase Verification

### Task Given
Let a student read their own recent Swiggy orders and the safe details of one order. Add a purchase-verification rule for later use by Campus Finds. Only read-only tools are allowed, private data must be dropped, and mock data must never count as a real purchase.

### Work Completed
- Added read-only tools to the allow-list: `get_addresses` (used only to get an address id, which Swiggy requires), `get_food_orders` and `get_food_order_details`.
- Endpoints (login required; live mode also needs a Swiggy connection):
  - `GET /api/v1/swiggy/orders?limit=1..15`: lists recent orders.
  - `GET /api/v1/swiggy/orders/{order_ref}`: shows one order.
- **Temporary references** (`app/integrations/swiggy/order_refs.py`): instead of Swiggy's real order ids, each order gets a temporary `order_ref`. It is tied to the user and their current connection, it expires, and it is cleared on disconnect.
- **Privacy:** addresses, phone numbers, coordinates, customer ids, payment method and coupon codes are dropped in the adapter.
- **Verification rule:** only an exact "delivered" status qualifies. Cancelled, failed, refunded, rejected and void are blocked, and unknown statuses are not eligible. Mock data never gives `verified_purchase = true`.
- **Money:** the documentation gives no units, so amounts are returned unchanged and marked "unconfirmed".
- `tests/test_swiggy_orders.py`.

### Problems Faced
1. The user saw mock orders. Their own server on port 8000 runs with `.env`'s `SWIGGY_MCP_MODE=mock`, while live mode was only on my port-8001 test server.
2. `GET /orders/{order_ref}` returned HTTP 502 on the live server.
3. Two older tests broke. The restaurant service now needs the current user, and `get_addresses` had moved from "blocked" to "allowed".

### Solutions
1. Explained the difference between the two servers. Live mode must be set on purpose; there is no fallback.
2. Investigated and fixed in the "Task 05A Bug Fix" and debugging sections below.
3. Updated those tests to match the intended design.

### Testing
- `uv run pytest -q`: **185 passed** (140 earlier + 45 new).

### Live Integration Status
- **Reported by the user and seen in my server log:** live order history returned HTTP 200.
- Live order details failed with 502 at first. That was fixed later (see below).

### How to Test Manually
1. With live mode and a connected Swiggy account, call `GET /api/v1/swiggy/orders`.
2. Copy an `order_ref` and call `GET /api/v1/swiggy/orders/{order_ref}`.
3. Check that no address, phone number or payment data appears in the response.

### Pending Work
- Money units were unconfirmed at this point. They were later handled with explicit "₹" labels in Task 05B.

## Task 05A Bug Fix

### Task Given
Two problems:
1. Order history gave different `order_ref` values for the same orders on every fetch.
2. `GET /api/v1/swiggy/orders/{order_ref}` returned 502 "Swiggy returned an unusable response".

### Problems Faced
- References changed on every listing, so an order's reference from an earlier listing no longer matched the current one.
- The details call failed for every order.

### Root Cause
1. `OrderReferenceStore.issue()` always created a brand-new random reference and never reused the existing one for the same order.
2. A safe diagnostic log (labels and line lengths only) showed that Swiggy's live `get_food_order_details` does **not** return the documented JSON. It returns an empty `structuredContent`, `isError=false`, and one plain-text block of labelled lines (`Placed:`, `Items (N):`, item lines, `Delivery address:`, `Order total:`, `Payment:`, `Reorderable:`). Our client tried to read that text as JSON, failed, and the controller turned the error into 502.

### Solutions
1. **Stable references:** the same user, connection and order get the same reference. A reference expires after 15 minutes without use (listing again extends it), with a hard limit of 2 hours. References are still cleared on disconnect, expiry and shutdown. The per-user cap never removes references that were just returned.
2. **Plain text accepted only where needed:** the client accepts plain text only for `get_food_order_details`, and every other tool still needs structured data. A real Swiggy error (`isError`) is never parsed as an order.
3. **Text parser** for the observed layout. It keeps status, time, items and order total. It drops the delivery address, payment method, reorder flag and image links. A status is set only if it is a known status word.
4. Diagnostics show labels and value lengths only, never values.

### Testing
- `uv run pytest -q`: **203 passed** (185 + 18 new), three runs in a row.
- `uv run alembic check`: no changes.

### Pending Work
- The parser depends on Swiggy's current text layout. Swiggy's docs say the text is "meant to be read, not parsed", so a format change could break it.

## Debugging - Swiggy Order Details Failure

### Task Given
Find the exact reason the order details API still returned 502 with a fresh `order_ref`. Trace route, controller, service, reference store, adapter and MCP client. Inspect the real response safely, fix only the confirmed cause, and confirm a live HTTP 200.

### Actual Root Cause
- The request flow was correct. References are created by our backend and resolve to the right Swiggy order id. The tool name `get_food_order_details` and the argument `{"orderId": "<string>"}` match Swiggy's documentation.
- The failure was in `SwiggyMcpClient._read_result`. The live server returns plain text with an empty `structuredContent`, not JSON. The client raised `SwiggyInvalidResponseError`, and `swiggy_error_to_http` turned it into 502.

### Problems Faced
- The code was rewound to an earlier state during the session, so the first fix was lost from disk.
- Swiggy's documentation and its live behaviour do not match.

### Solutions
- Re-applied the confirmed fix: plain-text reading for this one tool only, and the text parser.
- Re-applied the stable reference store.
- Added regression tests that use the observed layout with fictional values.

### Testing Results
- Automated: **203 passed**.
- **Live, confirmed from my server log:** two real `GET /api/v1/swiggy/orders/{order_ref}` calls returned **HTTP 200**, with a status found, one item and the order total read.
- The identity check at that time only tested whether the requested order id appeared anywhere in the text. That was too loose, and it was replaced in Task 05B.

### Pending Work
- Strict order identity (done in Task 05B).

## Task 05B - Campus Finds and Repeat-3 Verification

### 1. Task Given
Build Campus Finds: students voluntarily share a review of a dish they really bought. A review stays **pending** (visible only to its author) until the same dish from the same restaurant appears in at least **three separate delivered Swiggy orders**. Then it is **published** in the author's campus feed. Order identity checks also had to become strict. No rewards, orders or cart changes.

### 2. Business Objective
- Help students find affordable food they can trust: every published review is backed by three real purchases.
- Make negative and positive reviews pass exactly the same check.
- Show a possible way to encourage repeat Swiggy orders (see the reward proposal in section 13, which is **not** implemented).

### 3. Work Completed
- **Initial checks:**
  - Read `work_done.md`, the order history, order details, reference store and verification code.
  - Wrote the missing documentation for Tasks 04B, 04C, 05A, the 05A bug fix and the debugging task (above).
  - Checked Swiggy's data rules before storing anything (see section 7).
- **Strict order identity** (`adapter.py`, `order_models.py`):
  - The order id is read only from the explicit header (`Order <id> - ...`) or from the documented JSON field `order.order_id`. It must exactly equal the requested id.
  - A matching number anywhere else (for example inside an address) is ignored.
  - A missing or different id means "not verified", and `GET /orders/{order_ref}` now also requires it.
  - The old "id appears somewhere" log was replaced with `identity=confirmed / missing / mismatched`.
- **Money** (`app/utils/money.py`):
  - Uses `Decimal` and integer paise. Only amounts explicitly labelled `₹`, `Rs` or `INR` are converted (for example `₹112` becomes 11200 paise).
  - Bare numbers are never converted, because their unit is unknown.
- **New files:**
  - `app/models/campus_find.py`, `app/schemas/campus_find_schema.py`, `app/repositories/campus_find_repository.py`
  - `app/services/campus_find_service.py`, `app/services/repeat_purchase_service.py`
  - `app/controllers/campus_find_controller.py`, `app/routes/campus_find_routes.py`
  - `app/exceptions/campus_find_exceptions.py`, `app/dependencies/campus_find.py`
  - Tests: `tests/test_campus_finds.py`, `tests/test_repeat_purchase_verification.py`, `tests/order_fakes.py`
- **Changed files:**
  - `app/main.py` (new router), `app/core/config.py` (new settings), `.env.example`
  - `app/dependencies/order.py` (shared adapter builder)
  - `app/controllers/swiggy_order_controller.py` (error mapper made public as `swiggy_error_to_http`)
  - `app/services/swiggy_order_service.py` (`evaluate_purchase`: identity + status)
  - The mock adapter, the adapter protocol and `order_models.py`
- **New settings:**
  - `PURCHASE_FINGERPRINT_SECRET` (required, at least 32 characters, no default). It was generated and added to `backend/.env` without being printed.
  - `CAMPUS_FIND_VERIFY_COOLDOWN_SECONDS` (default 60).
  - `CAMPUS_FIND_MAX_DETAIL_LOOKUPS` (default 15).

### 4. Database Models and Migration
- **Table `campus_finds`** holds the fields from the task:
  - ids and foreign keys to users and campuses;
  - the HMAC purchase fingerprint;
  - restaurant and dish identity, quantity, safe `items` JSONB;
  - money in paise, rating, review;
  - status, verification flags and counts, method, reason, data source;
  - timestamps.
- **Check constraints:**
  - rating 1-5; review 1-500 characters;
  - status `pending` or `published`; data source `swiggy_live` or `mock`;
  - known verification methods; quantity above 0; counts and money never negative; required count at least 3;
  - "repeat verified" needs enough purchases;
  - **the publication guard:** a row can be `published` only if it is repeat-verified, verified, has a count of at least the required count, is `swiggy_live`, has an order total and has `published_at`.
- **Unique indexes, so there are no silent duplicates:**
  - (user, restaurant, normalized dish name);
  - (user, restaurant, item id) when the item id is known.
- **Feed indexes:** (campus, published_at, id) and (campus, item price), both only for published rows.
- **Deletion:** deleting a user deletes their reviews (`CASCADE`). Campuses with reviews cannot be deleted (`RESTRICT`).
- **Migration** `4933bdfe7e95_create_campus_finds_table.py`: generated, read before use, and applied with `uv run alembic upgrade head`. It only creates the new table. Existing data was kept: 1 user and 1 campus both before and after.

### 5. API Endpoints
All endpoints need the NSUT Bites login.
- `POST /api/v1/campus-finds`
  - Body: `order_ref`, `dish_name` and/or `item_id`, `rating`, `review`, `share_confirmed: true`.
  - Returns 201 whether the review is pending or published.
  - Errors: 409 for a duplicate; 422 for invalid input or an unverifiable purchase (with a reason code); 404 for someone else's or an expired `order_ref`.
  - Any extra field (price, count, status, campus, user) is rejected with 422.
- `GET /api/v1/campus-finds`
  - Shows published posts from your own campus only.
  - Filters: `max_price_paise` (per-unit dish price; posts with an unknown price are excluded), `max_order_total_paise`, `min_rating`, `query`.
  - `sort`: `latest`, `price_low_to_high` or `rating_high_to_low`.
  - Paging with `limit` (1-50) and `offset`. Ordering is fixed: the id is the last sort key.
- `GET /api/v1/campus-finds/me`: your own reviews, with an optional `status`. Each shows progress and a plain-English reason.
- `GET /api/v1/campus-finds/{id}`: your own review, or a published one from your campus. Anything else gives 404.
- `POST /api/v1/campus-finds/{id}/verify`
  - Author only, needs a Swiggy connection, and has a cooldown (429 with `Retry-After`).
  - The count is recalculated, never increased. A review that is already published is returned without calling Swiggy.
- `PATCH /api/v1/campus-finds/{id}`: author only, and only `rating` and `review` can change.
- `DELETE /api/v1/campus-finds/{id}`: author only. Returns 204 and deletes the stored evidence too.

### 6. Repeat Purchase Verification Logic
1. The student's `order_ref` is resolved with the existing reference store. It must belong to this user and their current Swiggy connection.
2. The recent history (`get_food_orders`, at most 15, Swiggy's documented maximum) and the original order's details are fetched.
3. The original order must:
   - name exactly the requested order id;
   - be delivered;
   - have a reliable restaurant id (from the history entry or the documented JSON; if both are present they must agree);
   - contain the selected dish exactly once (no ambiguous selection).
4. Other orders from the **same restaurant** are fetched through their **own order details**, through one Swiggy session, one call at a time, at most 15 in total. History entries that are active or cancelled are skipped before fetching.
5. **Dish matching:**
   - The Swiggy item id is used first when both sides have one.
   - Otherwise the exact normalized name is used: Unicode NFKC, lower case, trimmed, single spaces.
   - There is no fuzzy matching. "Paneer Roll (Large)" is a different dish. Two lines with the same name, or conflicting item ids, do not count.
   - The method used is saved.
6. **What counts:** only distinct, identity-confirmed, delivered orders. Quantity never adds to the count.
7. Everything happens within one account context. If the Swiggy connection changes during the run, the result is thrown away.
8. **Re-verification:**
   - The original order is found again by its **HMAC fingerprint** in the current account's history, and confirmed again.
   - The count comes from that single scan only; counts from separate scans are never added together.
   - If the original order is no longer in the recent history (or a different Swiggy account is connected), the review stays pending with `ORIGINAL_PURCHASE_NOT_ACCESSIBLE`.
9. **Status update:**
   - Below 3: `pending` with the real count.
   - 3 or more: `published`, `repeat_purchase_verified = true`, `published_at` set to the current UTC time.
   - The write is done under a row lock, and the count is replaced, not incremented.
10. **Concurrency and transactions:**
    - The database read transaction is ended before any Swiggy call, so no transaction is held open while waiting on the network.
    - A manual verification "claims" its run with one atomic `UPDATE ... WHERE cooldown passed`.
    - A duplicate submission is stopped by the unique indexes, and the user gets 409.
11. A whole run has a 90-second limit; each Swiggy call also keeps its own 15-second timeout. A Swiggy timeout or outage stores a safe reason (`PROVIDER_TIMEOUT` or `PROVIDER_UNAVAILABLE`) and returns 504 or 502. The review stays pending and no count is invented.

### 7. Swiggy MCP Usage
- **Tools used, all read-only:** `get_addresses`, `get_food_orders`, `get_food_order_details`. No cart, order or payment tool exists in the allow-list.
- **Swiggy's data rules, checked on the builder documentation pages "Data and compliance", "Access", "Rate limits", "Brand guidelines" and "Read tool results":**
  - Tool responses are to be treated as personal data.
  - Data should not be kept "longer than needed to serve the current session" **unless you have your own lawful basis and user consent**. Campus Finds therefore requires explicit consent (`share_confirmed: true`) and stores only the minimum.
  - Swiggy asks that user identifiers be hashed at rest. We store only HMAC fingerprints, never raw order ids.
  - Derived data must be deleted on request. Authors can delete a review and its evidence.
  - Swiggy asks for "Powered by Swiggy" with no endorsement claims. Responses include a neutral attribution line.
  - Production use needs Swiggy's approval, and a Data Processing Agreement if data is processed outside India. **This project is a local prototype only.**
  - Swiggy publishes no exact rate limits. Calls are bounded as described above.
- Swiggy's docs say the text output is "meant to be read, not parsed". The live server returns only text for order details, so we parse it. This is a known risk.

### 8. Privacy and Security
- **Never stored or returned:**
  - raw Swiggy order ids, addresses, phone numbers, customer ids, payment information;
  - Swiggy tokens;
  - raw provider responses;
  - fingerprints and student emails.
- **What is stored:** only the selected dish's name, quantity and veg flag, plus historical amounts.
- The user and campus always come from the logged-in user's database record, never from the request.
- Every feed and read query is limited to the student's campus. Pending reviews are visible only to their authors; other students get 404.
- Logs contain only reason codes and `identity=confirmed/missing/mismatched`, never order data.
- Campus membership is **not** verified yet. Being registered with a campus does not make someone a "verified student", and the API does not claim that.

### 9. Problems Faced
1. Swiggy's live order details have no item ids and no restaurant id, only text.
2. Prices in the text might be per line, not per unit.
3. Swiggy's data rules limit keeping order data.
4. Long Swiggy calls could keep a database transaction open.
5. During testing:
   - a fake "second account" reused the first account's order ids;
   - the fake world silently reconnected a "disconnected" student;
   - an old test stub returned order details without an identity.

### 10. Solutions
1. Restaurant identity comes from the history entry of the same account. Dish identity uses exact normalized names when item ids are missing.
2. `item_price_paise` is stored only when the quantity is 1. Otherwise it is `null`, and the line price is never divided.
3. Explicit consent, minimal fields, HMAC fingerprints, deletion support and local-only use.
4. The read transaction is ended before Swiggy calls, and results are written afterwards in a short, locked transaction.
5. Fixed the test fakes so they behave like the real world (unique order ids per account; a disconnected student stays disconnected), and updated the stub to state its order identity. The application code was correct in each case.

### 11. Testing Results
- `uv run pytest -q`: **320 passed**, run twice. That is the 203 earlier tests plus 117 new ones:
  - 58 in `test_repeat_purchase_verification.py`
  - 59 in `test_campus_finds.py`
- The new tests cover all 44 required scenarios. Examples:
  - counts of 1, 2 and 3; immediate publication; pending becoming published;
  - quantity counting once; duplicate order ids;
  - other restaurant, other dish and variant names; exact normalized names; item ids; ambiguous items;
  - cancelled, refunded, undelivered and unknown statuses;
  - missing and mismatched identity; another user's and expired references;
  - mock data; no count inflation; account and connection changes; original order no longer accessible; timeouts;
  - duplicates; positive and negative ratings; visibility; campus isolation;
  - budget filters, unknown prices, sorting and paging; missing discount; paise conversion;
  - validation; consent; edit and delete rules; immutability; concurrent submissions; privacy; forged fields;
  - no rewards or orders.
- `uv run alembic check`: "No new upgrade operations detected."
- The live-mode server on port 8001 started with the real `.env`. `/health` was OK and `GET /api/v1/campus-finds` without a login gave 401.
- **Live Campus Finds was NOT verified yet.** No real Swiggy order has been used to create a Campus Find. All Repeat-3 results above are **simulated** with fictional test data.
- **Live strict identity was NOT confirmed yet.** The new header-based check needs one real order details call to confirm `identity=confirmed` in the server log.

### 12. Manual Testing Instructions
Setup:
1. Run the server in live mode: `SWIGGY_MCP_MODE=live uv run uvicorn app.main:app --port 8001` in `backend`.
2. Open http://localhost:8001/docs and log in.
3. Connect Swiggy with `POST /api/v1/swiggy/connect`, then check `GET /api/v1/swiggy/status`.
4. Call `GET /api/v1/swiggy/orders?limit=15` and pick a **delivered** order, noting its `order_ref`.
5. **Only continue if you agree to share that purchase with your campus.**

- **Scenario A (bought once):** `POST /api/v1/campus-finds` with the `order_ref`, the exact `dish_name` shown in `GET /api/v1/swiggy/orders/{order_ref}`, a rating, a review and `share_confirmed: true`. Expected: 201, `pending`, `verified_purchase_count: 1`.
- **Scenario B (bought twice):** if the same dish from the same restaurant is in two delivered orders, create the review (or re-verify it with `POST /api/v1/campus-finds/{id}/verify`). Expected: `pending`, count 2.
- **Scenario C (bought three times):** expected `published`, `repeat_purchase_verified: true`, `published_at` set.
- **Scenario D:** log in as another student on the same campus and call `GET /api/v1/campus-finds`. Published posts appear; pending ones do not, and `GET /api/v1/campus-finds/{id}` of a pending post gives 404.
- **If no real repeat purchases exist:** do **not** place orders to test this. Run `uv run pytest tests/test_campus_finds.py tests/test_repeat_purchase_verification.py -v`. These tests show every state change with fictional, **simulated** data. That is not a real Swiggy verification.
- **Mock mode** (`SWIGGY_MCP_MODE=mock`): reviews can be created for a demo, but they always stay `pending` with `data_source: mock`, and verifying them returns 409.

### 13. Future Swiggy Reward Proposal (not implemented)
- **The idea:** once a student completes Repeat-3 verification, Swiggy could offer a small, approved reward for an authentic, useful and non-duplicate review. The reward must **not** depend on giving a positive rating.
- **Possible outcomes:** more reviews, more trust in affordable food discovery, more repeat orders, better discovery of restaurant partners, and better student engagement and retention.
- These are **business hypotheses to test, not measured results**.
- Nothing is implemented: no wallets, balances, transfers, coupons, redemption or "Swiggy cash".
- A real reward would need Swiggy's authorization, business approval and a cost-effective incentive policy. Swiggy's rules also forbid "manipulating order flows, incentives, or ranking systems", so any reward would need Swiggy's own design.

### 14. Current Limitations
- Only the **most recent 15 orders** can be checked, so older purchases are not seen.
- If the original order leaves the recent history, the review cannot be re-verified and stays pending.
- Live order details are parsed from **text**, so a layout change at Swiggy could break parsing. Identity checks then fail safely: nothing is verified.
- The text format has no item ids and no discount, so `discount_paise` is usually `null` and `item_price_paise` is set only for quantity 1.
- Swiggy connections are kept in memory and lost on restart. This is a local, single-worker prototype.
- Campus membership is not verified.
- Restaurant names come from the order history and may be missing.

### 15. Pending Work
- Run one live order details call to confirm the strict header identity (`identity=confirmed`).
- Create one real Campus Find with explicit consent from a real delivered order.
- Campus membership verification.
- Production requirements from Swiggy: approval, a DPA if needed, and "Powered by Swiggy" in the frontend.
- Out of scope here: helpful votes, trending, rewards, Campus Drops, group ordering, payments and the frontend.

## Task 05C - Helpful Votes and Trending Campus Finds

### Task Given
Let students mark published Campus Finds from their own campus as "helpful", and use these votes to add two new feed sorts: **Most Helpful** and **Trending** (votes from the last 7 days). Rules:
- one vote per student per review;
- no voting on your own review or on pending reviews;
- students can remove their own vote;
- no Swiggy calls, no rewards, and no effect on Swiggy ratings or rankings.

### Status Check Before Starting
- **My port-8001 server log:** no live order-details call had been made since the last restart, so the strict header identity (`identity=confirmed`) is still **not confirmed from my log**.
- **The database:** it contains **one Campus Find with `data_source = swiggy_live`**, status **pending**, with **2** verified purchases. It was created after Task 05B through a server whose log I cannot see.
  - This suggests that a real create passed the strict identity and delivered-status checks.
  - Repeat-3 **publication has still not happened with real data**: no live review has reached 3 purchases.
- No real orders were placed for testing.

### Work Completed
- **New files:**
  - `app/models/campus_find_vote.py`: the `CampusFindVote` model.
  - `app/schemas/campus_find_vote_schema.py`: `HelpfulVoteResponse` (`helpful_count`, `is_helpful_by_me`).
  - `app/repositories/campus_find_vote_repository.py`:
    - vote queries (insert if allowed, remove, summary);
    - shared SQL pieces for vote counts, reused by the feed query.
  - `app/services/campus_find_vote_service.py`: the voting rules and transactions.
  - `app/controllers/campus_find_vote_controller.py`: HTTP error mapping.
  - `tests/test_campus_find_votes.py`: 24 tests.
  - Migration `migrations/versions/087298c61366_create_campus_find_votes_table.py`.
- **Changed files:**
  - `app/routes/campus_find_routes.py`: the two new routes were added to the **existing** Campus Finds router. No second router was created.
  - `app/repositories/campus_find_repository.py`:
    - the feed and "my reviews" queries now return vote numbers in the same SQL query;
    - new sorts `most_helpful` and `trending`.
  - `app/services/campus_find_service.py`:
    - every response now includes `helpful_count` and `is_helpful_by_me`;
    - pending reviews always show 0 and false;
    - new constant `TRENDING_WINDOW = 7 days`.
  - `app/schemas/campus_find_schema.py`: two new sort values; the two new response fields (existing fields unchanged).
  - `app/controllers/campus_find_controller.py`: the error mapper is now public (`campus_find_error_to_http`) so the vote controller reuses it, and two new errors were added.
  - `app/exceptions/campus_find_exceptions.py`: `SelfVoteNotAllowedError`, `CampusFindNotPublishedError`.
  - `app/dependencies/campus_find.py`: new `get_campus_find_vote_service`. It does **not** build anything Swiggy-related.
  - `app/models/__init__.py`: exports `CampusFindVote`.
  - `tests/test_campus_finds.py`: two small updates (the service now also receives the vote repository; the "tables that exist" check now includes `campus_find_votes`).

### Database Changes
- **New table `campus_find_votes`:**
  - `id` (UUID primary key);
  - `campus_find_id` (required; `ON DELETE CASCADE`);
  - `user_id` (required; `ON DELETE CASCADE`);
  - `created_at` (timezone-aware, set by the database).
- **Unique constraint** `uq_campus_find_votes_find_user` on (`campus_find_id`, `user_id`): one student can never have two votes on one review, even with simultaneous requests. Its index (review first) is also used to count a review's votes and to check "did I vote?".
- **Index** `ix_campus_find_votes_find_created` (`campus_find_id`, `created_at`): counts a review's recent votes for trending.
- **Index** `ix_campus_find_votes_user_created` (`user_id`, `created_at`): a student's own votes, and fast clean-up when a user is deleted.
- **Migration** `087298c61366`:
  - It was generated, read before use, and only creates the new table and its indexes.
  - It was applied with `uv run alembic upgrade head`.
  - After the upgrade: users = 1, campuses = 1 (the same as recorded after Task 05B), campus_finds = 1, campus_find_votes = 0. No existing row was changed or deleted.

### API Endpoints
Both endpoints need the NSUT Bites login. The user and campus always come from the login, never from the request. There is no request body.
- **`PUT /api/v1/campus-finds/{id}/helpful`** marks a review as helpful and returns `200 {"helpful_count": N, "is_helpful_by_me": true}`.
  - Calling it again changes nothing: there is still exactly one vote.
  - `404`: the review does not exist, is from another campus, or is someone else's pending review. All of these look the same, so nothing is revealed.
  - `403 SELF_VOTE_NOT_ALLOWED`: your own review.
  - `409 CAMPUS_FIND_NOT_PUBLISHED`: your own pending review.
- **`DELETE /api/v1/campus-finds/{id}/helpful`** removes **your own** vote and returns `200 {"helpful_count": N, "is_helpful_by_me": false}`.
  - Repeating it, or calling it without ever voting, is not an error.
  - Other students' votes are never touched.
- **Existing endpoints** (`GET /api/v1/campus-finds`, `GET /me`, `GET /{id}`, and the answers of create, verify and edit) now also return:
  - `helpful_count`: counted from real vote rows; always 0 for pending reviews;
  - `is_helpful_by_me`.
- **Not exposed:** who voted (no voter ids, emails or vote ids).
- **Not accepted from the app:** `helpful_count`. Editing a review with it gives 422.

### Trending Logic
- **`sort=most_helpful`:** total helpful votes (high to low), then publication time (newest first), then review id.
- **`sort=trending`:** helpful votes created **in the last 7 days** (high to low), then publication time (newest first), then review id.
  - Older votes do not change the trending order, but they still count in `helpful_count` and in `most_helpful`.
- **Existing behaviour kept:** the sorts `latest`, `price_low_to_high` and `rating_high_to_low`, the budget, rating and search filters, and `limit`/`offset` paging all work as before, and together with the new sorts.
- **How it is calculated:**
  - All counting and sorting happens **in PostgreSQL**, in the same query that loads the page, so there is no extra query per post (no N+1).
  - A test checks that the feed sends the same number of SQL statements for 2 posts as for 6.
- **Limits of what it affects:**
  - This is a simple vote count, with no machine learning.
  - It only orders our own Campus Finds feed. It does not change Swiggy ratings, Swiggy rankings or anything else on Swiggy, and no Swiggy call is made.
- No reward, cash or incentive is linked to votes.

### Problems Faced
1. A vote request could arrive while the review is being deleted, or two vote requests from the same student could arrive at the same moment.
2. The feed needed vote counts for every post without one extra query per post.
3. Vote numbers had to appear in all existing responses without breaking any existing field or endpoint.
4. While applying the migration, my small row-count script failed with `No module named 'app'`. Python looks for imports next to the script, and the script was saved outside `backend/`. The migration itself applied correctly, but the "before" count of that run was lost.

### Solutions
1. **The vote is stored with one SQL statement, `INSERT ... SELECT ... ON CONFLICT DO NOTHING`:**
   - it inserts only if the review is published, repeat-verified, in the student's campus and written by someone else;
   - it ignores a vote that already exists.
   - **Simultaneous requests:** PostgreSQL's unique index lets only one vote exist.
   - **Review deleted at the same moment:** the student gets 404 instead of an error.
   - The service also checks the same rules first, so the student gets a clear error message.
2. **Counting in the database:** the vote counts and "did I vote?" are SQL subqueries inside the feed query. Trending uses a count limited to the last 7 days.
3. **Existing responses:**
   - `helpful_count` and `is_helpful_by_me` were added with safe defaults;
   - the error mapper was shared instead of copied;
   - only two lines of the old tests needed updating.
4. **The failed count script:**
   - I explained the failure, then re-ran the count with `PYTHONPATH=.`;
   - I compared the result with the counts recorded after Task 05B (1 user, 1 campus);
   - the migration only contains `CREATE TABLE` and `CREATE INDEX`, so it cannot change existing rows.

### Testing Results
- `uv run pytest tests/test_campus_find_votes.py -q`: **24 passed**.
- `uv run pytest -q` (full suite): **344 passed**, run twice. That is the 320 earlier tests plus 24 new ones, so all previous endpoints still pass their tests.
- `uv run alembic check`: "No new upgrade operations detected." `uv run alembic current`: `087298c61366 (head)`.
- **Port-8001 server, restarted with the new code:**
  - `/health` OK;
  - `PUT` and `DELETE /api/v1/campus-finds/{id}/helpful` without login return **401**;
  - Swagger lists both endpoints and the sorts `most_helpful` and `trending`.
- **The new tests cover all 20 required scenarios:**
  - a successful vote, login required, a repeated PUT, a self-vote, a pending review, another campus;
  - removing a vote, removing it again, not removing another student's vote, several voters;
  - exact counts, `is_helpful_by_me` for each viewer;
  - most-helpful and trending sorts, 7-day-old votes, sorts with budget filters, paging;
  - duplicate votes blocked by the database, review deletion deleting votes, no voter data exposed.
- **They also cover:**
  - unknown review ids;
  - deleting a student deleting their votes;
  - pending reviews always showing 0 votes;
  - `helpful_count` refused from the app;
  - voting working with no Swiggy service at all;
  - no N+1 queries.
- **Honest limitation, simultaneous requests:**
  - The tests check that the database refuses a duplicate vote, and that repeating the "insert if missing" statement adds nothing.
  - They do **not** start two real database connections at the same time. The test setup keeps all data inside one rolled-back transaction, so a second connection could not see it.
  - The protection against true simultaneous requests is PostgreSQL's unique index together with `ON CONFLICT DO NOTHING`.
- **Test data:** all of it was fictional and rolled back after each test. The published posts in these tests are fictional test rows inserted directly by the tests, used only to set up the test. They do not go through, or bypass, the application's Repeat-3 check.

### Manual Testing Instructions
Setup:
1. Run `uv run uvicorn app.main:app --port 8001` in `backend`. Voting does not need Swiggy, so mock or live mode both work. My port-8001 server is already running the new code.
2. Open http://localhost:8001/docs.
3. Create two students **on the same campus** with `POST /api/v1/auth/register` (use the same `campus_slug`), for example Student A and Student B.
4. Log in as each with `POST /api/v1/auth/login`, and use the **Authorize** button with that student's token.

**If Student A has a real published review** (one that passed Repeat-3 with real purchases):
1. As Student B, call `GET /api/v1/campus-finds` and copy the review's `id`.
2. As Student B, call `PUT /api/v1/campus-finds/{id}/helpful`. Expected: `helpful_count` goes up by 1 and `is_helpful_by_me: true`.
3. As Student B, call the same PUT again. Expected: `helpful_count` stays the same.
4. As Student B, call `DELETE /api/v1/campus-finds/{id}/helpful`. Expected: `helpful_count` goes down by 1 and `is_helpful_by_me: false`. Calling it again still returns 200.
5. As Student A, call `PUT` on the same review. Expected: `403 SELF_VOTE_NOT_ALLOWED`.
6. Call `GET /api/v1/campus-finds?sort=most_helpful` and `?sort=trending`. Each item shows `helpful_count` and `is_helpful_by_me`.

**If no real published review exists** (currently the only live review is still pending with 2 purchases):
- Do **not** publish a mock or hand-edited review as genuine, and do not place orders.
- In Swagger, you can still check the protections:
  - Student B voting on Student A's **pending** review gets `404`;
  - Student A voting on their own pending review gets `409 CAMPUS_FIND_NOT_PUBLISHED`;
  - calling the endpoints without logging in gives `401`.
- To see the full vote flow with fictional data, run `uv run pytest tests/test_campus_find_votes.py -v` in `backend`. These tests show every step (vote, repeat, remove, counts, most helpful, trending) with **simulated** test data that is rolled back afterwards.

### Pending Work
- No real published Campus Find exists yet, so helpful votes have not been tried on a real published review. The voting itself does not depend on Swiggy.
- The live strict identity still needs one order-details call on my port-8001 server to show `identity=confirmed` in the log.
- A real two-connection concurrency test would need committed test data. That was avoided to keep the local database clean.
- Out of scope here: Campus Drops, payments and rewards, frontend, automatic Swiggy order monitoring.

## Task 06 - Campus Drop and Scheduled Pickup Slots

### 1. Task Given
Build Campus Drop: scheduled pickup slots where students of one campus who want food from the same restaurant join a common pickup time and place. An operator creates pickup points and drops. Students join or leave before the booking cutoff. After the cutoff, an operator finalizes the drop.

The revised rule applies throughout: **a drop is never cancelled because too few students joined.** Every non-empty drop goes ahead.

This is a local prototype. No real Swiggy order, delivery, payment or group fulfilment happens.

### 2. Business Objective
- Group students' demand into fewer, scheduled deliveries, which could lower the delivery cost per student in the future (see section 14).
- Never take away a student's chance to order just because fewer people joined. One student is enough for the drop to go ahead.

### 3. Work Completed
- **Initial checks:**
  - Read `work_done.md` and the models, authentication and repositories.
  - Confirmed the Alembic head was `087298c61366` (Task 05C) and that no Campus Drop code, table or migration existed.
  - `users.role` already allowed `student`, `operator` and `admin`, and registration always creates `student` (a `role` field in the request is rejected). That role is used for operator permissions.
- **New files:**
  - Models: `app/models/campus_pickup_point.py`, `app/models/campus_drop.py`, `app/models/campus_drop_participant.py`.
  - Schemas: `app/schemas/campus_pickup_point_schema.py`, `app/schemas/campus_drop_schema.py`.
  - Repositories: `app/repositories/campus_pickup_point_repository.py`, `app/repositories/campus_drop_repository.py`, `app/repositories/campus_drop_participant_repository.py`.
  - Services:
    - `app/services/campus_pickup_point_service.py` and `app/services/campus_drop_service.py`;
    - `app/services/campus_actor.py`: who is asking (user, campus, role and time zone, all from the login), plus the operator check.
  - Controllers: `app/controllers/campus_pickup_point_controller.py`, `app/controllers/campus_drop_controller.py`.
  - Routes: `app/routes/campus_pickup_point_routes.py`, `app/routes/campus_drop_routes.py`.
  - `app/exceptions/campus_drop_exceptions.py`, `app/dependencies/campus_drop.py`.
  - `app/utils/text.py`: name normalization (NFKC, lower case, single spaces).
  - Scripts:
    - `app/scripts/seed_campus_drops.py`: the predefined pickup points (and optional demo drops), safe to re-run;
    - `app/scripts/create_demo_operator.py`: a new operator account, only with explicit approval.
  - Migration `migrations/versions/125c8d14f9ad_create_campus_drop_tables.py`.
  - Tests: `tests/test_campus_drops.py` (56 tests), `tests/test_campus_drop_concurrency.py` (3 tests).
- **Changed files:**
  - `app/main.py`: two new routers.
  - `app/models/__init__.py`: the three new models.
  - `app/core/config.py`: `CAMPUS_DROP_MAX_CAPACITY`, default 50, at most 100.
  - `tests/test_campus_finds.py`: the "which tables exist" check now lists the three new tables. They are not reward, payment or order tables.

### 4. Database Models
- **`campus_pickup_points`:** id, campus, name, normalized name, description, latitude, longitude, `is_active` (default true), timestamps.
  - Latitude must be -90 to 90 and longitude -180 to 180 (checked both in the API and in the database). Coordinates are stored as exact decimals with 6 places.
  - **Unique** (campus, normalized name): "Main Gate Pickup" and " main  GATE pickup " count as the same name on one campus.
- **`campus_drops`:**
  - **Fields:**
    - campus, pickup point;
    - restaurant id, name and source (`demo`, `operator_configured` or `swiggy_live`);
    - title;
    - `booking_cutoff`, `pickup_start`, `pickup_end` (all `timestamptz`, stored in UTC);
    - `target_participants`, `capacity`;
    - status (`open`, `locked`, `closed_empty`, `cancelled`), `cancellation_reason`;
    - `created_by`, timestamps, `locked_at`.
  - **Checks in the database:**
    - target > 0;
    - capacity ≥ target;
    - capacity ≤ 100 (a hard ceiling; the configurable limit `CAMPUS_DROP_MAX_CAPACITY`, default 50, is enforced by the API);
    - cutoff < pickup start < pickup end;
    - a cancellation reason is present exactly when the status is `cancelled`;
    - a `locked` drop always has `locked_at`.
  - **Same-campus pickup point:** the drop points to (pickup point id, campus id) **together**, so PostgreSQL itself refuses a pickup point from another campus.
  - **No duplicate active slots:** a partial unique index allows only one `open` or `locked` drop for the same restaurant, pickup point and pickup window. A cancelled or closed drop frees the slot.
  - **Indexes:** (campus, pickup start, id) for listing; (campus, status) for status filtering.
  - **Restaurant source:** set by the backend, never by the client. Drops created through the API are `operator_configured`, the seed script uses `demo`, and `swiggy_live` is reserved until a verified Swiggy lookup exists.
- **`campus_drop_participants`:** id, drop, user, status (`joined` or `left`), `joined_at`, `left_at`.
  - **Unique** (drop, user): one row per student per drop. Leaving marks the row `left`; rejoining sets the same row back to `joined`.
  - Only `joined` rows count as participants. A partial index makes that count fast.
  - Deleting a drop or a user deletes their participation rows (`CASCADE`).
- **Migration `125c8d14f9ad`:**
  - One new migration, generated, read before use, and applied.
  - It only creates the three tables and their constraints and indexes.
  - **Row counts before and after:** users 2, campuses 1, campus_finds 1, campus_find_votes 0, all unchanged. The new tables started empty.

### 5. API Endpoints
All endpoints need the NSUT Bites login. The user, campus and role always come from the logged-in user's database record, never from the request. Request bodies reject unknown fields, so forged `participant_count`, `remaining_capacity`, `status`, `restaurant_source`, `campus_id` and similar fields are refused with 422.

**Students:**
- `GET /api/v1/campus/pickup-points`: active pickup points of your campus.
- `GET /api/v1/campus-drops`: drops of your campus, soonest pickup first.
  - **Filters:** `status`, `restaurant_id`, `pickup_point_id`. **Paging:** `limit` (1-50), `offset`.
  - **Each drop includes:**
    - id, title, restaurant fields, `pickup_point`;
    - the times in UTC, **plus** `booking_cutoff_local`, `pickup_start_local` and `pickup_end_local` in Asia/Kolkata (and `timezone`);
    - `participant_count`, `target_participants`, `target_reached`, `capacity`, `remaining_capacity`;
    - `status`, `status_message`, `booking_open`, `is_joined_by_me`, `can_join`;
    - `is_simulated: true` and a `simulation_notice`.
- `GET /api/v1/campus-drops/me`: the drops you are currently in. It is declared before `/{id}`.
- `GET /api/v1/campus-drops/{id}`: one drop of your campus. Other campuses get 404.
- `POST /api/v1/campus-drops/{id}/join`: join before the cutoff if a place is free.
  - Joining again changes nothing.
  - Errors: 409 `CAMPUS_DROP_FULL`, `BOOKING_CUTOFF_PASSED`, `DROP_LOCKED`, `DROP_CANCELLED` or `DROP_CLOSED_EMPTY`.
- `POST /api/v1/campus-drops/{id}/leave`: leave before the cutoff and free your place. Leaving again, or without having joined, returns 200 and frees nothing more.

**Operators or admins, only within their own campus** (students get 403 `OPERATOR_REQUIRED`; other campuses get 404):
- `POST /api/v1/campus/pickup-points`: add a proposed pickup point. A duplicate name gives 409.
- `POST /api/v1/campus-drops`: create a drop at an **active** pickup point of your campus.
  - All times must include a time zone (for example `+05:30` or `Z`) and are stored in UTC.
  - The cutoff must be in the future.
  - Errors: 409 for an inactive pickup point or a duplicate active slot; 404 for another campus's pickup point.
- `POST /api/v1/campus-drops/{id}/finalize`: see section 6. It makes no Swiggy call.
- `POST /api/v1/campus-drops/{id}/cancel` with `{"reason": "..."}` (10-300 characters): exceptional operational cancellation only.

**Privacy:** responses contain only counts. No participant names, emails, ids or `created_by` are returned.

### 6. Pickup Slot Lifecycle
1. **`open`, before the cutoff:** students can join and leave.
2. **`open`, after the cutoff:**
   - Joining and leaving are refused (`BOOKING_CUTOFF_PASSED`). The current time is always checked, so an out-of-date `open` status can never let anyone in.
   - `booking_open` and `can_join` are `false`, and the status message says the drop is waiting for finalization.
   - Reading drops (GET) never changes the database.
3. **Operator finalizes** (only after the cutoff; before it, the answer is 409 `BOOKING_CUTOFF_NOT_REACHED`):
   - **1 or more participants**, and the pickup window not yet over: the drop becomes **`locked`** with `locked_at` set, and goes ahead with **all** participants, even if the target was not reached.
   - **0 participants:** the drop becomes **`closed_empty`**. No order coordination is needed.
   - **Participants, but the pickup window already ended:** refused with 409 `PICKUP_WINDOW_EXPIRED` and a clear message. The drop is **not** locked and stays `open`. The operator can cancel it with an operational reason. An expired window is never treated as a successful delivery.
   - **Repeating finalize** is safe: a locked or closed drop is returned unchanged ("already finalized"), with the same `locked_at`.
   - A **cancelled** drop cannot be finalized (409).
4. **`cancelled`:**
   - Only by an operator, with a reason, for exceptional operational problems. It is allowed from `open` or `locked`.
   - Cancelling twice gives 409 `DROP_ALREADY_CANCELLED`. Cancelling a `closed_empty` drop gives 409.
   - Nothing cancels a drop automatically.
5. **"Locked" means booking is closed, nothing more.** The response says plainly that no Swiggy order was placed and no delivery partner was assigned.

### 7. Revised Participation Rules
- **`target_participants` is an efficiency goal, not a fulfilment requirement.** It is the number of students that would make a delivery efficient. Missing it never stops the drop.
- `capacity` is the maximum. `remaining_capacity = capacity - participant_count`.
- `target_reached = participant_count >= target_participants`, shown for information only.
- **The business example (target 10, capacity 15):**
  - 1, 3, 10 or 15 students: locked, going ahead with exactly those students;
  - 0 students: `closed_empty`.
- There is no `min_participants` field and no "cancel for low demand" rule anywhere. Every response carries a `target_note` that says so.
- Joining records **ordering intent** only. It is not an order or a payment.

### 8. Concurrency Protection
- **Short, locked transactions:** join, leave, finalize and cancel each lock **only that drop's row** (`SELECT ... FOR UPDATE`) in a short transaction. Inside it they:
  1. check the status and the cutoff;
  2. count the `joined` rows;
  3. create or update the participant row;
  4. commit.
- **What waits and what doesn't:** requests for the same drop take turns, while other drops and the rest of the table are not blocked. No Swiggy call is ever made, so no lock waits on the network.
- **Duplicates:** the unique (drop, user) constraint stops duplicate participant rows, and the partial unique index stops duplicate active slots.
- **Real simultaneous testing:**
  - The tests create a **temporary, separate database** with a random name, build the tables in it, and run threads with **independent connections** that start at the same moment.
  - Afterwards only that temporary database is deleted. Real data and real students are never touched; I checked that no temporary database was left behind.
  - Each capacity check pauses briefly after counting, to make a race as likely as possible.
  - **Results:**
    - 12 students racing for 3 places: exactly 3 joined and 9 got "full";
    - capacity 10 with 9 already in, 2 students at once: exactly 1 joined;
    - 5 simultaneous joins by the same student: one row.
  - **Proof that the lock matters:** a one-off throwaway check (not part of the project) ran the same race **without** the row lock, and 12 students got into a drop with capacity 3. With the lock, exactly 3 got in.

### 9. Problems Faced
1. There was no Campus Drop code yet, and the first message was only an update to an unseen Task 06 prompt.
2. An expired pickup window had to be refused without being shown as a successful delivery.
3. The normal test setup (one rolled-back transaction) cannot test truly simultaneous requests.
4. Two new tests failed at first:
   - the privacy test searched for the text `participants"`, which also appears in the normal field `"target_participants"`;
   - in the authorization test, a service rollback also undid the test's not-yet-committed "make this user an operator" change, so the second request came from an ordinary student (403 instead of 404).
5. Two of my own shell commands misbehaved:
   - a `grep` with an unquoted `*.py` (zsh expanded it itself);
   - an endpoint check that relied on word splitting, which zsh does not do, so it sent broken requests and got 400.

### 10. Solutions
1. I stopped and asked for the full Task 06 prompt instead of guessing, then built everything from it, with the revised rules built in from the start. Since nothing had been migrated before, one clean new migration was enough.
2. Finalize returns 409 `PICKUP_WINDOW_EXPIRED` with a clear message and leaves the drop `open`, so the operator can cancel it with an operational reason. An empty drop can still be closed as `closed_empty`.
3. A separate concurrency test file uses its own temporary database (section 8). Removing the lock in a one-off check showed that the test really catches an overfill.
4. Both failures were test mistakes; the application code was correct.
   - The privacy test now searches for the exact key `"participants"`.
   - The test helpers now commit their setup data. In tests a commit only ends a savepoint, so everything is still rolled back after each test.
5. I quoted the pattern, and rewrote the check with a small function that passes the method and path separately. All 9 endpoints then correctly returned 401 without a login.

### 11. Testing Results
- `uv run pytest -q` (full suite): **403 passed**, run twice. That is the 344 earlier tests plus 59 new ones (56 in `test_campus_drops.py`, 3 in `test_campus_drop_concurrency.py`). The concurrency tests also passed in several more separate runs.
- `uv run alembic check`: "No new upgrade operations detected." `uv run alembic current`: `125c8d14f9ad (head)`.
- **The tests cover all 42 required scenarios.** Examples:
  - pickup point creation, duplicates, coordinates, permissions, campus isolation;
  - drop creation with invalid times, target and capacity; inactive or other-campus pickup points;
  - join, repeated join, full, after the cutoff, locked, cancelled, other campus;
  - leave, released place, repeated leave, rejoin, leave after the cutoff; counts and remaining places;
  - finalization with 0, 1, 2 (target 5), 5 (target 5) and 7 (target 5) students, plus the business example (3 students, target 10, capacity 15);
  - finalization before the cutoff, expired window, repeated finalization; unauthorized finalize and cancel; operational cancellation;
  - real concurrent joins; `/me`; filters and paging; time zones (input in `+05:30`, stored as UTC, shown in both); duplicate active slots;
  - no private participant data; no Swiggy calls (the Swiggy client was set to fail the test if used); no order, cart or payment tables.
- **Also tested:**
  - GET never changes the status;
  - the seed script is safe to repeat, never overwrites, and creates no participants;
  - the operator script refuses to run without `--i-approve`.
- **Port-8001 server, restarted with the new code:** `/health` OK; all 9 new endpoint calls return 401 without a login; Swagger lists every route.
- **What was not tested:** the seed script and the operator script were **not** run against the real local database. That is left to the user's decision (see section 12).

### 12. Swagger Testing Instructions
Use local demo accounts and fictional data only. Nothing here places an order.

1. **Make an operator** (only if you approve). In `backend`, run:
   `uv run python -m app.scripts.create_demo_operator --email demo-operator@example.com --i-approve`
   - It asks for a password twice (at least 15 characters) and creates a **new** operator account on the NSUT campus.
   - It never promotes an existing student and refuses an email that already exists.
2. The three predefined pickup points are added with `uv run python -m app.scripts.seed_campus_drops` (see Task 06A; already done on the local database). Add `--with-demo-drops` only if you also want 3 fictional demo drops. It is safe to run again: nothing is added twice and nothing existing is changed.
3. **Register two students on NSUT** (Student A and Student B) with `POST /api/v1/auth/register` and `"campus_slug": "nsut"`.
4. Open http://localhost:8001/docs. Log in with `POST /api/v1/auth/login` and use **Authorize** with the right token for each step.
5. **As any logged-in student or operator:** `GET /api/v1/campus/pickup-points` and copy the id of, for example, "Main Gate Pickup". (Creating a new point is still possible:) **As the operator:** `POST /api/v1/campus/pickup-points` with `{"name": "Main Gate Pickup", "description": "Collect food near the gate", "latitude": 28.0, "longitude": 77.0}`. These coordinates are illustrative only.
6. **As the operator:** `POST /api/v1/campus-drops` with the pickup point id, `"restaurant_id": "demo-1"`, `"restaurant_name": "Demo Kitchen (fictional)"`, `"target_participants": 5`, `"capacity": 10`, and times a few minutes ahead in Indian time. For example:
   - `"booking_cutoff": "2026-12-22T15:10:00+05:30"`
   - `"pickup_start": "2026-12-22T15:30:00+05:30"`
   - `"pickup_end": "2026-12-22T16:00:00+05:30"`
7. **Student A** `POST /api/v1/campus-drops/{id}/join` → `participant_count: 1`.
8. **Student B** joins → `participant_count: 2`. Student B joins **again** → still `2`.
9. **Student A** `POST /api/v1/campus-drops/{id}/leave` → `participant_count: 1`, `remaining_capacity: 9`.
10. Wait until the cutoff time has passed. Joining or leaving now gives 409 `BOOKING_CUTOFF_PASSED`.
11. **As the operator:** `POST /api/v1/campus-drops/{id}/finalize`. Expected: `participant_count: 1`, `target_reached: false`, `status: "locked"`. This shows that missing the target does **not** cancel the drop. Calling finalize again changes nothing.

### 13. Current Limitations
- **The delivery is simulated.** No Swiggy order, cart, payment, restaurant agreement or delivery partner is involved, and `locked` only means booking closed.
- **Restaurant details are not verified with Swiggy.** API-created drops are `operator_configured`, and `swiggy_live` is not set by any code path yet.
- **There is no background scheduler.** A drop stays `open` after its cutoff until an operator finalizes it, but booking is closed by time in the meantime.
- **The demo pickup points are proposed locations** with approximate, unverified coordinates, not approved delivery points.
- **Campus membership is not verified.** "Registered on a campus" does not mean "verified student".
- **Operators are scoped to their own campus.** Admins are treated the same as operators (own campus only).
- **There are no endpoints to edit drops or switch pickup points off.** That is done in the database, as the inactive-pickup test shows.

### 14. Future Delivery Cost Proposal (not implemented; Task 07)
- **Idea:** if one consolidated delivery to a pickup point were estimated to cost ₹60, sharing it would give:
  - 1 student: ₹60 each;
  - 2 students: ₹30 each;
  - 3 students: ₹20 each;
  - 10 students: ₹6 each.
- **These are illustrative calculations only.** They are not live delivery quotes, not approved Swiggy prices and not guaranteed savings. Real costs could depend on distance, order size, time and operational limits.
- This is why the target is an **efficiency** goal: bigger groups may lower the estimated share per student, but a small group still goes ahead.
- No cost sharing, money handling, discounts or "Swiggy savings" were built in this task.

### 15. Pending Work
- **Task 07:** delivery cost simulation (estimates only).
- **Not built:** choosing food items inside a drop, shared checkout, automatic finalization (background scheduling), real Swiggy ordering, payments, wallets and rewards, the frontend.
- **For verified restaurant details,** a read-only Swiggy discovery lookup (with the user's own connection) could set `swiggy_live`.
- **Running the demo scripts** on the local database is left to the user's explicit decision.

---

## Task 06A - Predefined NSUT Campus Pickup Points

### 1. What Was Done
- The existing seed script `backend/app/scripts/seed_campus_drops.py` now sets up three predefined pickup points on the existing NSUT campus (`nsut`):
  - **Main Gate Pickup**
  - **Hostel Common Pickup**
  - **Academic Block Common Pickup**
- All three are **active** when added. Students see them with `GET /api/v1/campus/pickup-points`. Operators can create Campus Drops at any of them with `POST /api/v1/campus-drops`.
- No new model, table, migration or endpoint was needed. The existing `CampusPickupPoint` model and endpoints are reused.
- The seed was **run once on the local database** (only the pickup points; no drops). It was then run a second time to prove it is idempotent.

### 2. Files Changed
- `backend/app/scripts/seed_campus_drops.py`:
  - `PREDEFINED_POINT_NAMES` holds the three names.
  - `_ensure_points` adds the missing points and reports which ones were added, already present, or inactive.
  - Demo drops are now **opt-in** with `--with-demo-drops`. The default run adds pickup points only.
  - A new `--campus-slug` option defaults to `nsut`.
- `backend/app/schemas/campus_pickup_point_schema.py`: the `location_note` returned with every pickup point now reads "Proposed prototype pickup location configured in NSUT Bites. It is not a university-approved or Swiggy-approved delivery location."
- `backend/tests/test_campus_drops.py`:
  - the old seed test was replaced by 7 new tests;
  - one assertion was updated for the new note wording.

### 3. Coordinates (honest labelling)
- The database requires a latitude and a longitude for every pickup point, and no confirmed coordinates were available.
- Instead of inventing a separate "exact" position for each point, all three share **one rounded campus-area placeholder** (28.609, 77.035; three decimals, roughly 100 m).
- Each point's description says so: "Proposed prototype pickup location for NSUT Bites. Not approved by NSUT or Swiggy for deliveries. Coordinates are an approximate, unverified campus-area placeholder shared by all predefined points, not this point's exact position."
- **Do not use these coordinates for navigation.** When confirmed coordinates are available, they can be corrected.
  - The seed never overwrites an existing row, so a correction is a separate, deliberate update.

### 4. Idempotency and Preserving Existing Data
- A point is added only if the campus has no point with the same **normalized** name (case and extra spaces ignored).
- An existing point with that name is reused **exactly as it is**: it is not renamed, re-described, moved or reactivated. If it is inactive, the summary says so ("Inactive and left inactive: ...").
- Other existing pickup points (for example, ones an operator created) are not touched.
- Only the chosen campus is changed. An unknown campus slug changes nothing.
- No drops, participants or students are created by the default run.

### 5. How to Run
From the `backend` folder:
- Pickup points only: `uv run python -m app.scripts.seed_campus_drops`
- Pickup points plus 3 labelled, fictional demo drops: `uv run python -m app.scripts.seed_campus_drops --with-demo-drops`

### 6. Tests
- `test_seed_adds_predefined_pickup_points`:
  - the three exact names are added, active and labelled;
  - a second run adds 0;
  - no drops are created.
- `test_seed_preserves_existing_pickup_points`:
  - an inactive "main  GATE pickup" and an unrelated "Library Pickup" stay exactly as they were;
  - only the 2 missing points are added.
- `test_seed_only_touches_the_chosen_campus`: another campus gets nothing, and an unknown slug changes nothing.
- `test_students_can_list_seeded_points`: a student's `GET /api/v1/campus/pickup-points` returns the 3 points with the prototype notice.
- `test_operator_can_create_drops_at_seeded_points`: an operator creates an open drop at each of the 3 points.
- `test_seed_demo_drops_only_when_asked`:
  - with the option, 3 "(Demo)" drops are added (source `demo`), using the predefined points;
  - they are added once and have no participants.
- `test_seed_command_line_defaults_to_points_only`: the default is points only, on `nsut`.

### 7. Verification Results
- `tests/test_campus_drops.py`: **62 passed**.
- Full backend suite: **409 passed** (previously 403).
- Local database, **before** the seed: users 2, campuses 1, pickup points 0, drops 0, participants 0.
- **First run:** "Pickup points added: 3. Already present (left unchanged): 0. Existing rows unchanged."
- **After:**
  - the three points exist on `nsut`, all active, at the labelled placeholder coordinate;
  - users 2, campuses 1, drops 0 and participants 0 are unchanged.
- **Second run:** "Pickup points added: 0. Already present (left unchanged): 3."
- The port-8001 server was restarted with the new code: `/health` is OK, and `GET /api/v1/campus/pickup-points` without a login returns 401.
- **Not done:** listing the points through the live API *while logged in* on the real database.
  - That would need a real account's password or a new account, so it is covered by the automated API test instead.

### 8. Problems Faced and Solutions
- **Problem:** the coordinate columns are required, but no confirmed coordinates were provided, and inventing precise positions would be misleading.
  - **Solution:** use one rounded campus-area placeholder for all three points, and say clearly in every description that it is approximate, unverified and not the point's real position.
- **Problem:** the old seed always added 3 demo drops. Running it to configure pickup points would therefore also have put fictional drops into the real local database.
  - **Solution:** demo drops are now opt-in (`--with-demo-drops`).
- **Problem:** the old response note said "configured ... by a campus operator", which is not true for seeded points. It also did not mention the university.
  - **Solution:** the note now says the location is a proposed prototype location, and is not university-approved or Swiggy-approved.
- **Problem:** the old seed test expected "(Demo)" point names and drops by default.
  - **Solution:** it was replaced by tests for the new behaviour.

### 9. Limitations and Pending Work
- **Coordinates are placeholders.** Confirmed coordinates for each pickup point are still needed.
- **The locations are proposed prototype locations,** not approved by NSUT, and not Swiggy delivery locations.
- **There is still no endpoint to edit or switch off a pickup point.**
- **An operator account still does not exist on the local database.** Creating one needs `create_demo_operator` (Task 06, section 12) and the user's approval.
- **Next:** Task 07 (delivery cost simulation), when requested.

---

## Task 07 - Food Baskets and Shared Delivery Cost Simulation

### 1. Task Given
- Every student in a Campus Drop can pick their own dishes from the drop's restaurant, in their **own separate basket**.
- The backend estimates each student's share of one **hypothetical** group delivery cost, split between the students who **confirmed a non-empty basket**.
- When an operator finalizes the drop, each confirmed basket's simulated bill is **frozen**.
- **Everything is a simulation:**
  - no Swiggy order is placed;
  - no Swiggy cart is touched;
  - no payment is started.

### 2. Work Completed
- **Simulated menu per drop:**
  - Operators add dishes, with prices in **paise** (a known unit).
  - Students see the available dishes.
- **Baskets:**
  - Each joined student can create, replace, confirm or remove only their **own** basket, before the booking cutoff.
  - The server copies each dish's name and price into the basket. The client only sends dish ids and quantities.
- **Delivery estimate:**
  - Before finalization: a **provisional** share, which can still change.
  - After finalization: a **frozen** share and total.
- **Finalization** (extended): when a drop is locked, every eligible basket gets its frozen simulated bill in the **same transaction** as the status change.
- **Leaving** (extended): a confirmed basket goes back to draft, so the student is no longer counted.
- **Drops now carry `estimated_delivery_fee_paise`** (default 6000 = ₹60, a hypothetical cost) and `finalized_basket_count`.
- **Demo seed:** `--with-demo-drops` now also adds a fictional demo menu. The default run still adds pickup points only.
- **New files:**
  - Models: `app/models/campus_drop_menu_item.py`, `campus_drop_basket.py`, `campus_drop_basket_item.py`.
  - Repositories: `app/repositories/campus_drop_menu_repository.py`, `campus_drop_basket_repository.py`.
  - Services:
    - `app/services/delivery_cost.py`: the pure split calculation;
    - `campus_drop_billing.py`: the freeze and leave steps, shared by both services;
    - `campus_drop_basket_service.py`.
  - Schemas, controller and tests: `app/schemas/campus_drop_basket_schema.py`, `app/controllers/campus_drop_basket_controller.py`, `tests/test_campus_drop_baskets.py`.
  - Migration: `migrations/versions/41b84a20d888_add_campus_drop_baskets.py`.
- **Changed files:**
  - Model, service and schema:
    - `app/models/campus_drop.py`: 2 new columns and 2 new checks;
    - `app/services/campus_drop_service.py`: fee on create, leave, finalize, new response fields;
    - `app/schemas/campus_drop_schema.py`: fee input and output, `finalized_basket_count`, a fee note.
  - Repository, routes and wiring: `app/repositories/campus_drop_repository.py` (a plain `get_for_campus` read), `app/routes/campus_drop_routes.py` (6 new endpoints), `app/dependencies/campus_drop.py`, `app/controllers/campus_drop_controller.py` (new error codes), `app/exceptions/campus_drop_exceptions.py`.
  - Config and seed: `app/core/config.py` (`CAMPUS_DROP_DEFAULT_DELIVERY_FEE_PAISE`), `app/scripts/seed_campus_drops.py`.
  - Tests: `tests/test_campus_drops.py` (seed test), `tests/test_campus_drop_concurrency.py` (2 race tests), `tests/test_campus_finds.py` (table list).

### 3. Database Changes
Migration `41b84a20d888` (revises `125c8d14f9ad`) is **non-destructive**: it only adds tables, columns and checks.
- **`campus_drop_menu_items`:** one dish on one drop's simulated menu.
  - **Columns:** `price_paise` (0 to ₹10,000), `is_veg` (nullable), `is_available`, `provider_item_id` (nullable, an unverified reference only).
  - **`data_source`** is checked to be `demo` or `operator_simulated`, and is always set by the server.
  - **No mixing:** every dish belongs to one drop, and a drop has one restaurant, so a drop's menu cannot mix restaurants.
- **`campus_drop_baskets`:** one student's basket, with a **unique `participant_id`**. A participant row is one student in one drop, so there is one basket per student per drop.
  - Status is `draft`, `confirmed` or `finalized`.
  - Checks:
    - a draft basket has no `confirmed_at`;
    - a finalized basket, and only a finalized one, has a share, a total and `finalized_at`;
    - the total always equals food + share;
    - amounts are never negative.
- **`campus_drop_basket_items`:** one line, with a **name and unit price snapshot**.
  - Unique per (basket, dish).
  - Quantity is 1–10.
  - Checked: `line_total_paise = quantity × unit_price_paise`.
  - A dish that is in a basket cannot be deleted on its own.
- **`campus_drops` new columns:**
  - `estimated_delivery_fee_paise` (NOT NULL, default 6000, range 0–100,000);
  - `finalized_basket_count` (nullable, ≥ 0).
  - Autogenerate does not detect CHECK constraints on existing tables, so I added those two checks to the migration by hand.
- **Before and after:** users 2, campuses 1, pickup points 3, drops 0 and participants 0 were unchanged.

### 4. API Endpoints
All need the NSUT Bites login and work only on the user's own campus. Another campus's drop looks "not found" (404).

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/campus-drops/{id}/menu` | anyone on the campus | Simulated menu: students see available dishes; operators also see unavailable ones. |
| POST | `/api/v1/campus-drops/{id}/menu` | operator/admin | Add a dish (201), only while the drop is open and before the cutoff. |
| GET | `/api/v1/campus-drops/{id}/basket` | the student | **Your** basket, with `estimate_status` `provisional`, `finalized` or `none`. |
| PUT | `/api/v1/campus-drops/{id}/basket` | joined student | Create or replace your basket: `{"items": [{"menu_item_id": "...", "quantity": 2}]}`. |
| POST | `/api/v1/campus-drops/{id}/basket/confirm` | joined student | `{"confirm_simulation": true}`: agree to take part in the simulation. |
| DELETE | `/api/v1/campus-drops/{id}/basket` | the student | Remove your basket before the cutoff (safe to repeat). |

- **Extended:**
  - `POST /api/v1/campus-drops` accepts an optional `estimated_delivery_fee_paise`.
  - Every drop response now includes `estimated_delivery_fee_paise`, `finalized_basket_count` and a `delivery_fee_note`.
  - `POST /{id}/finalize` now freezes the bills.
- **Basket response fields:**
  - `items`, `food_subtotal_paise`, `estimated_delivery_share_paise`, `estimated_total_paise`, `estimate_status`;
  - `confirmed_participant_count`, `group_delivery_fee_paise`, `is_joined`, `included_in_delivery_split`, `can_edit`, `status`, `message`;
  - `is_simulated: true`, plus a simulation notice and a charges note.
- **Error codes:**

| Code | HTTP status | Meaning |
|---|---|---|
| `NOT_JOINED` | 409 | the student hasn't joined (or has left) |
| `MENU_ITEM_NOT_IN_THIS_DROP` | 422 | a dish belongs to another drop or doesn't exist |
| `MENU_ITEM_UNAVAILABLE` | 409 | the dish is marked unavailable |
| `BASKET_EMPTY` | 409 | only a non-empty basket can be confirmed |
| `BOOKING_CUTOFF_PASSED` / `DROP_<STATUS>` | 409 | baskets can't change after the cutoff |
| `MENU_CLOSED` | 409 | dishes can't be added after the cutoff |
| `OPERATOR_REQUIRED` | 403 | only operators and admins can add dishes |

- **Unknown fields are refused (422).** A request that includes a price, total, status or data source is rejected.
- **Real Swiggy menus versus simulated billing:**
  - Real restaurant menus can still be inspected, read-only, with the existing `GET /api/v1/restaurants/{restaurant_id}/menu` (it needs the user's own Swiggy connection).
  - Those live prices are **not** copied into baskets: the Swiggy menu `price` has no documented unit (rupees or paise), so it is never converted or billed.
  - The simulated menu is entered locally, in paise, and every dish says `is_verified_swiggy_price: false`.

### 5. Delivery Cost Calculation
- All amounts are **integer paise**.
- **F** = the drop's hypothetical delivery fee. **N** = the number of **eligible** baskets.
  - A basket is eligible when it is confirmed, has at least one line, and its owner is still joined.
- **Each share** is `F // N`. The leftover `F % N` paise go **one each to the earliest-confirmed baskets** (ties broken by basket id).
- **The shares always add up to exactly F**, and never differ by more than 1 paisa.
- **Examples** (F = 6000):
  - 1 student: 6000;
  - 2 students: 3000 + 3000;
  - 3 students: 2000 each;
  - **7 students: 858 + 6 × 857 = 6000.**
- **Individual estimate** = food subtotal (from the price snapshots) + delivery share.
- **Before finalization:**
  - a confirmed basket shows a **provisional** share (what it would get if the drop were finalized now);
  - a draft, empty or "left" basket shows **no** share;
  - if nobody has confirmed, there is no estimate at all.
- **At finalization:** the same calculation is frozen into each eligible basket. Drafts get nothing. Zero eligible baskets is reported as "0 finalized baskets".
- **Exclusions:** taxes, packaging charges, platform fees and discounts are **not included**.
- **What it is not:** not a checkout price, not an actual Swiggy delivery charge and not a guaranteed saving.
- **Where the code lives:** the rule is in `app/services/delivery_cost.py` (pure functions, tested over 64 fee and count combinations).

### 6. Problems Faced
1. A quick route listing printed nothing. This FastAPI version wraps included routers, so `app.routes` does not show their paths.
2. Alembic autogenerate does not detect new CHECK constraints on an **existing** table (`campus_drops`).
3. After the migration, the existing privacy test that lists every table failed: 408 passed, 1 failed.
4. Inside a test, every row created in the same transaction gets the same `created_at`, so the menu order depended on random UUIDs.
5. The basket service needed the same "now" as the Campus Drop service, so tests could move one clock for both. A second clock would have made cutoff checks disagree.
6. A first version of the seed change only treated drops with source "demo" as already existing. The seed could then have tried to add a demo drop in a slot an operator already used, which the database's unique slot index would reject.
7. A race between "edit basket" and "finalize" can't happen with one shared test clock (one side is before the cutoff, the other after).
8. I ran the concurrency test file once without first explaining that pytest command on its own.

### 7. Solutions
1. Listed the routes from the OpenAPI schema instead.
2. Added `ck_campus_drops_delivery_fee_range` and `ck_campus_drops_finalized_basket_count` to the migration by hand. Afterwards, checked in PostgreSQL that both exist.
3. Added the 3 new tables to that test's expected list. None of the names contain "order", "payment", "wallet" or "cart".
4. The menu now sorts by `created_at`, then name, then id.
5. The basket service reads the time through `campus_drop_service._utc_now()`, so there is a single clock.
6. Restored the original slot check. Only the decision about which drops get a **demo menu** looks at the source.
7. The race tests give **each thread its own clock**: the student 1 second before the cutoff, the operator 1 second after. A deliberate pause *inside* the lock makes the order certain.
8. Noted here. Every other command was explained before it ran.

### 8. Testing Results
- **`tests/test_campus_drop_baskets.py`: 111 passed** (33 test functions; several run with many inputs). They cover the task's scenarios 1–27 and 29:
  - operator and student menu rules;
  - cross-campus 404s;
  - basket create, replace and remove;
  - nonparticipants and leavers refused;
  - foreign and unknown dishes, invalid quantities, duplicates, too many lines, unavailable dishes;
  - forged prices, totals and statuses (422);
  - the subtotal;
  - privacy between students;
  - confirmation: non-empty only, exactly `true`, idempotent;
  - an edit returns a basket to draft, while an identical save changes nothing;
  - everything blocked after the cutoff;
  - leavers and drafts excluded;
  - 1 basket and below-target groups proceed;
  - splits for 2, 3 and 7 students, plus the pure split checks;
  - zero eligible baskets, and `closed_empty` with count 0;
  - the fee field rules;
  - frozen prices after a later menu change;
  - idempotent re-finalization;
  - a cancelled drop shows no bill;
  - **no Swiggy call** (the client is patched to fail), with the tool allow-list unchanged.
- **Scenario 28** is in `tests/test_campus_drop_concurrency.py`. It uses **real independent connections** to an **isolated temporary database**, which is deleted afterwards:
  - **Edit first:** finalization really **waited** (≥ 0.3 s), then billed only the other student (6000). The edited basket stayed a draft.
  - **Finalize first:** the edit really **waited**, then was refused with `DROP_LOCKED`. Both frozen bills (3000 + 3000 = 6000) were unchanged.
  - **Negative control:** with the drop row lock removed (in a throwaway file, deleted afterwards), **both race tests failed**.
    - In the first race, only a database check stopped a half-applied basket.
    - In the second, the late edit succeeded after the bills were frozen.
- **Seed:** `--with-demo-drops` adds 3 demo drops and 12 demo dishes (4 per drop, source `demo`, "fictional price"), with no baskets. A second run adds 0.
- **Full suite: 522 passed** (previously 409).
- **Alembic:**
  - `alembic upgrade head` → `41b84a20d888 (head)`;
  - `alembic check` → "No new upgrade operations detected.";
  - existing rows were unchanged.
- **Port-8001 server:** restarted with the new code. `/health` OK. All 6 new endpoints return 401 without a login.
- **Not tested:**
  - the new endpoints through the running server **while logged in**, because the local database has no operator and no drops;
  - truly simultaneous **HTTP** requests. The race was tested at the service level, with real separate database connections.

### 9. Swagger Testing Instructions
Use fictional local accounts and data only. Nothing here orders, pays or touches a Swiggy cart.

1. **Create an operator** (only with your approval), from `backend`:
   `uv run python -m app.scripts.create_demo_operator --email demo-operator@example.com --i-approve`
2. **Register three students** (A, B and C) on campus `nsut`, then open http://localhost:8001/docs. Log in and use **Authorize** with the right token at each step.
3. **As the operator:**
   - `GET /api/v1/campus/pickup-points` and copy the "Main Gate Pickup" id.
   - `POST /api/v1/campus-drops` with that id, `"restaurant_id": "demo-1"`, `"restaurant_name": "Demo Kitchen (fictional)"`, `"target_participants": 5`, `"capacity": 10`, `"estimated_delivery_fee_paise": 6000`, and Indian times a few minutes ahead. For example:
     - `"booking_cutoff": "...T15:10:00+05:30"`
     - `"pickup_start": "...T15:30:00+05:30"`
     - `"pickup_end": "...T16:00:00+05:30"`
4. **As the operator,** add dishes with `POST /api/v1/campus-drops/{id}/menu`:
   - `{"name": "Paneer Roll", "price_paise": 8900}`
   - `{"name": "Veg Biryani", "price_paise": 12900}`
5. **As each student,** in order:
   - `POST /{id}/join`;
   - `PUT /{id}/basket` with `{"items": [{"menu_item_id": "<Paneer Roll id>", "quantity": 1}]}`;
   - `POST /{id}/basket/confirm` with `{"confirm_simulation": true}`.
6. **`GET /{id}/basket` as A:**
   - after A confirms: `provisional`, share 6000;
   - after B confirms: 3000;
   - after C confirms: 2000.
7. **Try a forged price:** add `"unit_price_paise": 1` to a basket line. You get **422**.
8. **Try an edit** as B: `PUT` 2 Paneer Rolls. B's basket becomes `draft`, and A's provisional share goes back to 3000 until B confirms again.
9. **After the cutoff,** as the operator: `POST /{id}/finalize`.
   - The drop is `locked`, with `finalized_basket_count` = the number of confirmed baskets.
   - Each confirmed student's `GET /{id}/basket` now shows `estimate_status: "finalized"` and the frozen share and total.
   - Finalizing again changes nothing.
10. **Optional demo data:** `uv run python -m app.scripts.seed_campus_drops --with-demo-drops` adds 3 demo drops, each with the 4 fictional dishes.

### 10. Current Limitations
- **Simulation only:**
  - no Swiggy order, cart, checkout or payment;
  - no restaurant agreement;
  - no delivery partner.
- **Menu prices are typed in by an operator** (or are fictional demo prices). They are **not** verified Swiggy prices. `provider_item_id` is an unverified reference.
- **Live Swiggy menu prices are not imported,** because their unit is undocumented.
- **The delivery fee is hypothetical** (default ₹60). It is not a Swiggy quote. Taxes, packaging, platform fees and discounts are not included.
- **The split is equal.** Leftover paise go to the earliest confirmations, which is deterministic but a design choice.
- **Menus are add-only:** no endpoint to edit a dish, change its price or availability, or remove it.
  - If a dish is made unavailable in the database later, baskets that already contain it keep their snapshot.
- **A drop cancelled after locking keeps its frozen basket rows** in the database, but shows students no bill.
- **No automatic finalization:** an operator must finalize.
- **The local database still has no operator and no drops,** so the new endpoints were tested through automated tests, not live while logged in.

### 11. Pending Work
- Operator endpoints to edit dishes, switch dishes on and off, and edit drops.
- Optional: a reviewed way to use **live** Swiggy menu data for display, once its price unit is confirmed and data-retention rules are clear. Billing would stay local.
- Optional: other fair-split rules (for example, by order value), if wanted.
- Frontend, notifications and automatic finalization.
- **Not planned in this prototype:** real Swiggy ordering, payments, wallets and rewards.

---

## Task 08 - NSUT Bites Frontend

### 1. Task Given
- Build a polished, original, mobile-first frontend for NSUT Bites on top of the finished backend, using four design skills throughout.
- Integrate the real APIs for both primary journeys:
  - **Campus Finds:** login → connect Swiggy → previous orders → pick a dish → review → genuine Repeat-3 progress;
  - **Campus Drops:** browse → join → choose food → confirm a simulated basket → delivery-share estimate;
  - plus the operator journey.
- Review it visually in a real browser, check accessibility and responsiveness, and document it.
- **Never:** fake data on failures, prices or totals sent from the browser, real orders or payments, commits or pushes.

### 2. Design Skills Used
None of the four skills were installed at first. You approved installing them.

**Installation.** The four repositories were cloned into a scratch folder:
- `nextlevelbuilder/ui-ux-pro-max-skill` @ `08bf7cb6`;
- `pbakaus/impeccable` @ `863e10a9`;
- `emilkowalski/skills` @ `82d613b2`;
- `vercel-labs/agent-skills` @ `18e8440f`.

Each remote URL was checked, and the files were inspected for symlinks, executables, network calls and secret access. Only the skill folders were copied into the project's `.claude/skills/`:

| Skill | Path | How it was used |
|---|---|---|
| UI UX Pro Max | `.claude/skills/ui-ux-pro-max/` (93 files) | Ran its local search script (no network, no secrets):<br>• `"food delivery student campus app" --design-system` gave "Vibrant & Block-based", an orange primary with **dark text on orange**, and a `#FFF7ED` ground;<br>• plus typography and UX (navigation) searches;<br>• its checklist was used in review. |
| Impeccable | `.claude/skills/impeccable/` (64 files) | Read `SKILL.md` and the new-work, new-work-world, craft-floor and operate playbooks; wrote a direction contract (in `frontend/design_system.md`); applied the craft floor (no eyebrow labels, gradient text, glass, nested cards or side-stripe accents; contrast checks) and the Operate-mode rules. **Its launcher was NOT run** (see Problems). |
| Emil Design Engineering | `.claude/skills/emil-design-eng/` | Easing tokens and durations; press scale (0.97); dialogs 220ms in / 160ms out from scale 0.96 (never 0); stamp landing only on a genuine server increase; helpful-vote icon pop; 140ms quantity-number slide; no page-load choreography; hover only on hover-capable devices; reduced motion (`MotionConfig reducedMotion="user"` plus a CSS fallback). |
| Web Design Guidelines | `.claude/skills/web-design-guidelines/` | Bundled rules file (SHA-256 checked against the pinned value) used for the final review. The findings are in §8. |

The skill repositories are **not** frontend dependencies.

### 3. Design System Decisions
The design documents are `frontend/design_system.md`, `frontend/frontend_plan.md` and `frontend/frontend_architecture.md`.

- **Idea ("proof-first"):** every claim shows its receipt.
  - A Campus Find carries a **punch card**, stamped once per verified delivered order (Repeat-3).
  - A Campus Drop is a **pickup ticket** (notches and a tear line), with a **seat strip**: one dot per place and a separate "goal" marker.
- **Colours** (contrast measured):
  - warm white `#FFF8F0`, charcoal ink `#1F1A15`, action orange `#F76B15` **with ink text** (5.8:1);
  - white on that orange is only 2.97:1, so it is banned;
  - orange text `#B23A0A` (5.7:1); verified green `#1B6E45` and pending amber `#8A5300` on tints (both above 5.5:1).
- **Type:**
  - **Baloo 2** for headings (Ek Type, an Indian foundry; the voice of canteen signboards) and **Figtree** for all UI text and numbers (with tabular figures), both self-hosted.
  - UI UX Pro Max's Playfair + Karla suggestion was replaced, because Impeccable lists Playfair as a training-data default and Operate mode prefers one workhorse sans.
- **Images:**
  - Campus Find cards have **no photos**: they're reviews of real dishes, and a stock photo would misrepresent them.
  - Restaurants use only Swiggy's own `image_url`, with a typographic fallback.
  - Seven licensed Wikimedia Commons photos (CC0, public domain, CC BY, CC BY-SA) illustrate **simulated** drop dishes and the auth and Home panels. They are always tagged "Illustrative photo", and credited in Profile → Image credits (`src/assets/food/credits.json`).
  - Two biryani photos were rejected: one showed an egg and the other looked like meat, so neither honestly illustrates "Veg Biryani".

### 4. Frontend Architecture
- **Stack:** React 19, TypeScript 6 (strict), Vite 8, Tailwind v4, Radix primitives in the shadcn/ui pattern (`cn`, `cva`, `components/ui`), React Router 8, TanStack Query 5, Axios, Lucide, Motion 15, Sonner. No Zustand.
- **Folders:** `src/{components/{ui,layout,feedback,authentication,campus-finds,campus-drops,swiggy,restaurants},pages,services,hooks,context,types,utils,config,styles,assets}`.
- **Layers:** page → hook (TanStack Query) → service (the only place that knows URLs) → `apiClient` (Axios) → Vite proxy `/api` → FastAPI.
- **The backend stays authoritative.** The frontend never calculates prices, shares, counts or eligibility. Its only local maths is the countdown *display* and the fixed ₹60 → ₹30 → ₹20 *hypothetical illustration*.
- **Auth:** JWT in `sessionStorage` (this tab only). Expiry is handled two ways (a timer at `expires_in`, plus a 401 interceptor); both clear the token **and the whole query cache**. Route guards: protected, operator and guest.
- **No backend changes and no CORS changes.** The Vite proxy target comes from `NSUT_API_TARGET`, which has no `VITE_` prefix, so it is never bundled. Public settings are in `frontend/.env.example`.
- **Routes are lazy-loaded:** the main chunk dropped from 808 KB to 521 KB (166 KB gzipped).

### 5. Pages Implemented
| Page | Route | Highlights |
|---|---|---|
| Login, Register | `/login`, `/register` | Orange brand panel with an illustrative photo; password toggle; inline errors with focus on the first one; "campus not verified"; session-expired notice |
| Home | `/` | Greeting with India time; campus chip; orange search band; Campus Finds and Campus Drops entry stubs; trending finds; drops still open for booking; Swiggy status and shortcuts |
| Campus Finds | `/finds`, `/finds/:id` | Search, dish-price chips, rating chips, all 5 sorts, "Load more"; punch card; paid dish price vs whole-order price vs whole-order discount; helpful vote (hidden on your own finds) |
| Share a find (wizard) | `/finds/new` | Order → dish → rating → review → consent → result with the backend's punch card; warns before leaving with typed text |
| My Activity | `/activity` | Reviews (pending vs published: Check again with the 429 cooldown and retry time, edit, delete with confirmation) and joined drops |
| Previous orders | `/orders` | Totals "as listed"; details; "Share as Campus Find"; an expired reference refreshes the list |
| Swiggy connection | `/swiggy` | Opens Swiggy's own login; polls every 2s **only during an attempt**, stopping on connected, failed, expired or timeout; disconnect with confirmation |
| Restaurants & dishes | `/restaurants`, `/restaurants/:id` | Search on submit; Live or Mock tag; cuisine chips; veg-only; prices "as listed" (unit unconfirmed) |
| Campus Drops | `/drops`, `/drops/:id` | Pickup points (proposed prototype locations); tickets with a countdown and seat strip; join and leave; simulated menu with steppers; sticky basket bar; split illustration |
| My Basket | `/drops/:id/basket` | Server lines and totals; provisional vs finalized estimate; confirm dialog with a required checkbox; remove; frozen bill after finalization |
| Profile | `/profile` | Account facts, shortcuts, logout, image credits |
| Operator dashboard | `/operator` | Pickup points; drops by status; create (India time sent as `+05:30`; fee typed in ₹ and sent as paise); add simulated dish; finalize; cancel (10–300 character reason) |

### 6. API Integration
- **Used, exactly as in OpenAPI:**
  - auth register, login and `users/me`;
  - Swiggy connect, status and DELETE connection;
  - restaurants search and menu, menu search;
  - Swiggy orders and order details;
  - Campus Finds (feed, get, `me`, create, verify, PATCH, DELETE, helpful PUT and DELETE);
  - pickup points;
  - Campus Drops (list, `me`, get, create, join, leave, finalize, cancel);
  - menu GET and POST; basket GET, PUT, confirm and DELETE.
- **No endpoint was invented.**
- **Requests carry only allowed fields.** A basket `PUT` sends only `{menu_item_id, quantity}`, and a unit test proves forged price fields are stripped. A review sends only `order_ref`, `item_id`, `dish_name`, `rating`, `review` and `share_confirmed`.
- **Errors** are mapped by `utils/errors.ts`: network, expired session, Swiggy not connected or reconnect, timeout, conflict codes, 422 lists and 429 with `Retry-After`. Failures never fall back to fake data. Mock data always carries a **Mock data** tag.

### 7. Problems Faced
1. None of the four design skills were installed.
2. Impeccable's launcher (`scripts/impeccable`) **downloads and runs a compiled program** from GitHub releases.
3. The Wikimedia search API answered 429, then "search too busy".
4. Newer library majors than expected (React Router 8, Motion 15, Vite 8, TypeScript 6, ESLint 10), and Lucide 1.x stores its icons in a different file layout.
5. Zsh gotchas: `PIPESTATUS` doesn't exist in zsh, and a loop variable named `path` wiped out `PATH`.
6. React Hooks v7 lint: setState inside effects (basket editor, Swiggy polling) and `Date.now()` during render (cooldown).
7. Vite 8 refused a second dev server for the same project (a "command lock").
8. End-to-end failures that were mistakes in my test script: no-wait visibility checks, a case-insensitive text match hitting two elements, and clicking screen-reader-only text.
9. Visual review found:
   - backend notes with field names or API paths shown to students (`target_participants…`, `GET /api/v1/…`, `item_price_paise…`);
   - "Check again" offered on a mock review that can never verify;
   - a hardcoded pickup-point list on Home;
   - the toast covering the desktop navigation;
   - 7px overflow at 360px (rating chips);
   - the header wrapping at 768px;
   - an "Open" pill shown next to "Booking closed";
   - active controls and a wrong basket-bar label on a locked drop.
10. The first bundle was 808 KB.

### 8. Solutions
1. Reported the missing skills and asked first. After your approval: cloned, verified, inspected, and installed only the skill folders.
2. **Did not run the launcher.** Followed the skill's own "launcher unavailable" path: read the playbooks directly and did the review steps by hand (direction contract, real-browser captures, guideline review).
3. Paced the requests, and switched to Commons *category* listings (not the search service).
4. Checked every export and icon name before use.
5. Used `$?` and renamed the variable to `page_path`.
6. Rewrote the logic so screens are worked out from the data instead of copied into state; the cooldown only ticks inside a timer callback. Lint result: 0 problems.
7. Used Vite's own `--bypass-lock` for the separate test server, after reading the log.
8. Fixed the test script (proper waits, exact matching, clicking the visible star label); the app was correct.
9. **Visual-review fixes:**
   - the frontend's own student copy replaces those backend notes, and the discount is labelled "on that whole order";
   - the Check again button is hidden for `MOCK_DATA_NOT_VERIFIABLE`;
   - Home lists the real pickup points and only drops still open for booking;
   - toasts are top-right on desktop and top-centre on phones;
   - the rating chips scroll;
   - the header navigation starts at 1024px (tablets use the tab bar);
   - the pill follows `booking_open`;
   - a closed menu becomes read-only ("×2 in your basket");
   - the delivery share is labelled (provisional or finalized).

   **Web Design Guidelines fixes:**
   - image width and height;
   - placeholder ellipses;
   - `translate="no"` on the brand;
   - `fetchpriority` on hero images;
   - scroll padding for the sticky bars;
   - an unsaved-review warning;
   - `autoComplete="off"` on operator fields;
   - no rubber-band scrolling for mouse users.

   **Kept by choice:** sentence-case buttons (the guidelines prefer Title Case).
10. Lazy routes brought the main chunk to 521 KB.

### 9. Testing Results
- **Type check** `npm run typecheck`: pass. **Lint** `npm run lint`: 0 problems. **Unit tests** (Vitest): **17 passed**. They cover:
  - paise and rupee conversion;
  - India time and `+05:30`;
  - error mapping (401, Swiggy codes, 429 + `Retry-After`, 422, network, 504);
  - the punch card using server values;
  - the seat strip never calling the goal a minimum;
  - a whole-order price never shown as the dish price;
  - basket requests containing only ids and quantities.
- **Production build** `npm run build`: pass. One Vite advisory remains: the main chunk is 521 KB, just over its 500 KB hint.
- **Real-browser end-to-end** (installed Google Chrome via `playwright-core`; `frontend/scripts/e2e.mjs`):
  - **25 of 25 checks passed, with 0 console or page errors**, after all fixes;
  - run against an **isolated throwaway database** (`nsut_bites_ui_…`) and a **mock-mode** backend on port 8002, with fictional students and a fictional demo operator;
  - both were deleted afterwards. Your `nsut_bites` was unchanged: users 2, campuses 1, pickup points 3, drops 0.
  - **Covered:**
    - protected-route redirect;
    - operator creates a drop and adds 3 dishes;
    - two students register, join, add food and confirm (shares ₹60 → ₹30);
    - seat strip;
    - Swiggy page;
    - review wizard to the backend's real "pending, 0 of 3" answer (mock data can't verify);
    - session expiry → login with an explanation;
    - finalize after the real cutoff → "2 finalized baskets";
    - frozen ₹30 share;
    - no payment or order language.
- **Not tested:**
  - **live** Swiggy OAuth, live discovery, live orders, and genuine Repeat-3 verification, because they need your own Swiggy login (the run used mock mode);
  - real touch devices (only a headless desktop Chrome at phone widths);
  - screen-reader software (the accessibility structure was checked in code).
- **No backend files were changed,** so the backend suite (522) was not re-run.

### 10. Responsive Design Verification
- **Widths and pages:**
  - at 360, 390, 768, 1024 and 1440px: Home, Campus Finds, Campus Drops, drop detail, basket and My Activity;
  - Operator at 390, 768, 1024 and 1440px;
  - Login at 390 and 1440px.
- **After the fixes:** 0px horizontal overflow on every capture, and 0 console errors.
- **Each capture was opened and inspected.** The issues found are listed in §7.9 and fixed in §8.9.
- **Caveat about full-page screenshots:** fixed bars (the tab bar and the basket bar) appear in the middle of full-page screenshots. That's a capture artefact, not a layout bug.

### 11. How to Run
1. Start the backend as usual. The live-mode server used during development was on port 8001; the mock-mode server is on 8000.
2. Then:

   ```
   cd frontend
   npm install      # first time only
   npm run dev      # http://localhost:5173 (proxies /api to NSUT_API_TARGET, default http://localhost:8001)
   ```

   To use the mock-mode backend, create `frontend/.env.local` with `NSUT_API_TARGET=http://localhost:8000`.

### 12. How to Demonstrate
1. **Operator account (needs your approval; the password is chosen privately):**
   `uv run python -m app.scripts.create_demo_operator --email demo-operator@example.com --i-approve`
2. **Optional fictional drops and menus (needs your approval):** `uv run python -m app.scripts.seed_campus_drops --with-demo-drops`
3. **Journey 2 (Campus Drops):**
   - register two students at `/register`;
   - as the operator, open `/operator` → Create drop (cutoff a few minutes ahead) → Menu → add dishes;
   - as each student: Campus Drops → the ticket → Join → add dishes → View basket → Confirm simulated basket. The share changes ₹60 → ₹30.
   - After the cutoff: operator → Finalize. The students see the frozen estimate.
4. **Journey 1 (Campus Finds), with your real Swiggy account on the live backend:** Swiggy connection → Connect (log in on Swiggy's page) → Previous orders → a delivered order → Share as Campus Find → My Activity shows the punch card ("1 of 3 purchases verified" and so on), all from the backend.
   - If no review is genuinely Repeat-3 verified yet, demonstrate the pending flow. Don't create fake published reviews.

### 13. Current Limitations
- **Live Swiggy flows were not tested by me** (they need your login). Mock-mode data is always tagged "Mock data".
- **The campus label comes from frontend config** (`VITE_CAMPUS_LABEL`), because `/users/me` returns only `campus_id`. Campus membership is never verified.
- **Swiggy amounts with an unconfirmed unit** (order totals, menu prices) are shown as listed, without ₹ conversion.
- **Discovery searches from one approximate campus coordinate.**
- **Operator menus are add-only,** because the backend has no edit or availability endpoint.
- **The operator status filter isn't saved in the URL.**
- **Buttons use sentence case,** a deliberate deviation from the guidelines' Title Case.
- **The main JS chunk is still 521 KB** (166 KB gzipped).
- **No real-device or screen-reader testing.**
- **The Impeccable engine** (its detector, screenshot tool and finish-reviewer) wasn't used, because running it would mean executing a downloaded binary.

### 14. Pending Work
- Run the live Swiggy journeys with your own account, and record the results.
- After your approval, create the demo operator (and optional demo drops) in the local database for the competition demo.
- Optional:
  - vendor chunk splitting;
  - operator status filter in the URL;
  - a Playwright CI job against a seeded throwaway database;
  - real-device and screen-reader passes.
- Not planned: real ordering, payments, rewards and delivery-partner assignment.

## Task 08A - Fix Live Restaurant Menu API 502 Error

### 1. Actual Root Cause
- **Wrong arguments. It was not a parsing problem and not a Swiggy outage.** The backend called `get_restaurant_menu` with `restaurantId`, `latitude`, `longitude`, `page` and `pageSize`.
- **The live tool's published `inputSchema` is different.** It **requires** `restaurantId` **and `addressId`**, and it has **no** `latitude`/`longitude` inputs. Only `search_restaurants` and `search_menu` accept coordinates, which is why search worked and menus didn't.
- **What Swiggy answered:** `isError=True` with `structuredContent = {success: false, error: {message, reportId, reportHint}, retryable: false}`. The message was "addressId is required. Call get_addresses first to retrieve the user's saved addresses, then pass the selected addressId to this tool."
- **Exact path to the 502:**
  1. The MCP client raised `SwiggyToolError`.
  2. The restaurant controller turned it into **502 "Swiggy returned an unusable response"**, a misleading message.
  3. Nothing was logged, so the cause wasn't visible.
- **Why the bug existed:** the menu code was written from the docs during Task 03, when live access wasn't yet possible, and was never run live.
- **Confirmation:** confirmed live for all 4 failing restaurants (1449669, 649420, 655891, 35278).
- **Retries:** the frontend retried every 5xx once, so each failed visit made 2 full Swiggy sessions. The log shows 6 requests for 3 visits.

### 2. Work Completed
- **Live inspection** with a one-off, read-only diagnostic script in a temporary folder, not in the repository:
  - It logged in through Swiggy's official page (the student finished the login in their own browser) and read the published tool definitions.
  - It called only `get_addresses` and `get_restaurant_menu`, and printed only shapes (key names and types).
  - Its token was wiped on exit.
- **Fix (`backend/app/integrations/swiggy/adapter.py`):**
  - `get_restaurant_menu` now opens one session, calls `get_addresses`, and keeps **only** the address id (Swiggy's default first). Address text and phone are thrown away.
  - It then calls `get_restaurant_menu` with `{restaurantId, addressId, page, pageSize}`. Coordinates are no longer sent.
  - Order history now uses the same small `_saved_address_id` helper. Its behaviour is unchanged.
- **Parser checked against the real successful reply:**
  - `restaurant`, `categories[]` with `items[]` or `subcategories[]`, `page`, `pageSize`, `totalCategories` and `hasMore` were already read correctly.
  - Three silent data losses were fixed:
    - **Dish ratings** arrive as text ("4.3") and are now read as numbers.
    - **Delivery time:** `deliveryTime` (minutes, next to Swiggy's own "15-20 MINS") fills `delivery_time_minutes` when `deliveryTimeMinutes` is absent.
    - **Partial sections:** each section's `totalItems` / `hasMoreItems` are exposed as the new optional `total_items` / `has_more_items`.
- **Controller (`backend/app/controllers/restaurant_controller.py`):**
  - Every Swiggy error is now **logged** with its class and our safe message (no tokens, no personal data).
  - Status codes:
    - **No saved Swiggy address** → clear **409**.
    - **Swiggy refusing a request** → 502 "Swiggy could not complete this request".
    - **Unreadable reply** → keeps 502 "Swiggy returned an unusable response".
- **Route:** same contract, so the frontend and Swagger keep working. The docs now say Swiggy's menu tool uses the saved Swiggy address, not the coordinates.
- **Frontend:**
  - **Retry rule:** moved to `src/config/queryRetry.ts`. It retries **once, only when no answer arrived** (a network blip). Any backend answer, 5xx included, is final, and "Try again" is still on the error screen.
  - **Partial-section note:** the menu page notes when Swiggy shared only part of a section ("Swiggy shared 10 of 20 dishes in this section…"). The helper is in `src/utils/menu.ts`.

### 3. Problems Faced
- **No error detail:** the 8001 log had only "502 Bad Gateway" lines, because the controller swallowed the error.
- **Token location:** the Swiggy token lives only in the 8001 server's memory, so the live reply couldn't be inspected from outside without a separate login.
- **First live run:** every call was rejected before any menu came back, so the shape of a successful reply was still unknown and a second login was needed.
- **Price comparison:** my first comparison matched nothing because dish lines in Swiggy's text are indented. I fixed the matching rather than drawing a wrong conclusion.
- **Restart cost:** restarting 8001 to load the fix erases its in-memory Swiggy connection, so you have to reconnect once.
- **Vite address:** Vite listens on `localhost` (IPv6), so a `127.0.0.1` health check falsely looked down.

### 4. Solutions
- **Separate diagnostic login:** one with the same official OAuth flow as `test_swiggy_live.py`, printing only shapes and saving public menu data locally for comparison. Nothing from the student's address was printed or kept.
- **Arguments fixed from the source of truth:** the live tool's `inputSchema`, not guesses.
- **Price unit (evidence only):** for all **268** live dishes, `price` exactly equals the "₹" amount in Swiggy's own text for the same dish ID, so this tool's price is in whole rupees. The stored value is unchanged and the page still shows it "as listed". Changing the display is left as your decision.
- **Errors are now logged** (safe class and message), and refusals have their own honest message.
- **The frontend no longer repeats deterministic failures,** and Swiggy itself marked this one `retryable: false`.

### 5. Testing Results
- **Live, before the fix:** all 4 restaurants returned `isError=True` with "addressId is required", reproducing the exact `SwiggyToolError` behind the 502.
- **Live, after the fix, through the real stack** (route → controller → service → fixed adapter → MCP client; only login checks swapped out in memory):
  - **HTTP 200 for all 4 restaurants**, all `data_source = swiggy_live`;
  - 62, 57, 80 and 37 dishes on page 1;
  - `has_more = true`, with 19, 15, 9 and 14 categories;
  - every dish had a price and a veg flag.
- **Page 2 (live):** also succeeded, and contained sections with sub-sections.
- **Regression proof:** the old committed adapter, run against a fake that follows Swiggy's live rules, fails with `SwiggyToolError: … addressId is required`. The fixed adapter succeeds.
- **Backend:** **527 passed** (522 before + 5 new):
  - address id sent and no coordinates;
  - real live shape mapped;
  - no saved address → 409, with the menu tool never called;
  - refusal → honest 502 plus a log line;
  - the live error envelope read as `SwiggyToolError`.
  - Two existing tests were updated for the new call order.
- **Frontend:** type check pass, ESLint 0 problems, **Vitest 23/23** (6 new: retry rule and partial sections), production build pass (main chunk 521.5 KB).
- **8001 restarted** in live mode with the fix (`/docs` → 200). The frontend proxy reaches it (401 without login), and your 8000 server was untouched.
- **Pending:** clicking through the real frontend and Swagger after you reconnect Swiggy (see below).

### 6. Current Limitations
- **Menus use your saved Swiggy default address,** because the live tool requires one. If that address is far from campus, Swiggy may show delivery details for that address.
- **Up to 10 dishes per section:** Swiggy's menu tool sends at most 10 dishes per section and offers no way to fetch the rest. The page now says so instead of looking complete.
- **Menu prices are still labelled "as listed",** although the live evidence shows whole rupees for this tool. Swiggy's docs don't state the unit.
- **Search dish ratings:** `search_menu` dish ratings use the same reader and now also accept numeric text. Search replies weren't re-inspected live in this task.

## Task 09A - Targeted MCP Performance Optimization

### 1. Task Given
- **Request:** make Swiggy MCP calls faster without breaking the working prototype (deadline tonight).
- **Backend steps:**
  - measure each step;
  - reuse one MCP session per connected student (extending `SwiggyConnectionManager`, with a correct task lifecycle);
  - keep the tool list for the session's life;
  - cache **only** the address id for a short time.
- **Frontend steps:**
  - pass the abort signal;
  - never retry cancelled requests;
  - clear Swiggy-derived caches when the connection changes;
  - fix the Repeat-3 timeout mismatch.
- **Constraints:** add a discovery cache only if profiling justifies it; no Redis, no new tools, no carts, orders or payments, no commits.

### 2. Problems Found (confirmed in code)
- **A new session per request:** every food request built a new MCP client (`authorized_client()`), so each one paid for HTTP setup, the MCP `initialize` handshake and a `tools/list` call before the real tool.
- **An extra address call:** menus and order history called `get_addresses` every time.
- **Timeout mismatch:** the frontend's global 45 s timeout was shorter than the backend's 90 s Repeat-3 verification limit, so a slow but valid verification looked like a failure.
- **Stale caches:** disconnecting Swiggy refreshed only `["swiggy"]` queries, so restaurant, menu and dish results from the old connection stayed cached.
- **SDK constraint (checked in `mcp` 1.30.0):** a failed HTTP request inside a session cancels the task that **opened** the session, and the real cause (for example a 401) only appears while closing. So a session must be opened and closed by one owner task, never closed by an unrelated request.

### 3. Work Completed
- **`persistent_session.py` (new):** `PersistentMcpSession` gives each connected student one long-lived session.
  - **Owner task:** one background task opens it, waits, and is the **only** task that closes it, in the same task, as the SDK requires.
  - **Requests:** these only send calls through it. Each call also watches the owner, so if the connection breaks the request gets the owner's real reason at once instead of waiting for its timeout.
  - **Idle cleanup:** after `SWIGGY_MCP_SESSION_IDLE_SECONDS` (default 300) unused, the owner closes the session; the next request reopens it.
- **`connection_manager.py` (extended, no second manager):**
  - **On each connection:** `UserConnection` now holds the student's `mcp_session`, plus **only** `address_id` and its timestamp.
  - **`use_client()`:** keeps the existing per-user lock, connection id and order-reference isolation.
  - **`call_shared()`:**
    - retries a read-only call **once** on a fresh session if a *reused* session turned out stale;
    - never retries a fresh session's failure;
    - reports the real cause (for example an expired login) instead of retrying.
  - **When sessions close:** on disconnect, expiry, shutdown, and if the request is cancelled mid-open (no orphans). Expiry also drops the cached address id.
  - **Lock wait** is timed.
- **`client.py`:**
  - The tool list is kept for the client's life, so one `tools/list` per session. The allow-list check still runs before every call, and SDK validation is unchanged.
  - Shared clients never close themselves on a failed call.
  - Errors now keep the HTTP status (and a numeric `Retry-After`) in the safe log message.
  - Timing points added.
- **`adapter.py`:**
  - Menus and order history use the connection's cached address id while fresh (`SWIGGY_ADDRESS_CACHE_SECONDS`, default 300; 0 = off).
  - If Swiggy rejects a cached id, it is forgotten, `get_addresses` is asked again, and the call is retried once.
  - Address text and phone numbers are never kept or logged.
  - The Task 08A fix stays: `addressId` is always sent, coordinates never.
- **`timing.py` (new):** records step names and milliseconds only, when `SWIGGY_TIMING_LOGS=true`.
- **Settings** (`config.py`, `.env.example`): `SWIGGY_REUSE_MCP_SESSIONS` (set to `false` to restore the old one-session-per-request behaviour), `SWIGGY_MCP_SESSION_IDLE_SECONDS`, `SWIGGY_ADDRESS_CACHE_SECONDS` and `SWIGGY_TIMING_LOGS`.
- **Frontend:**
  - `discoveryService.ts` passes TanStack Query's `AbortSignal` to Axios. `RestaurantsPage` and `RestaurantMenuPage` hand it over.
  - `queryRetry.ts` never retries a cancelled request.
  - `utils/swiggyCache.ts` and `useSwiggyStatus.ts` remove cached orders, order details, restaurant searches, menus and dish searches on connect, disconnect, and any connected ↔ not-connected change (for example expiry). Logout already clears everything, so private answers can't cross accounts.
  - `campusFindService.ts`: only `createFind` and `verifyFind` (the two calls that verify) use a 100 s timeout; every other request keeps 45 s.
  - The design is unchanged, and search is still on submit only.
- **Step 6, backend discovery cache:** **not added.**
  - The frontend already caches discovery for 2 minutes.
  - Measured warm-path time is dominated by Swiggy's own tool time (search 1565 ms, menu 840 ms), which only a cache of identical repeated queries would remove.
  - Such a cache would risk showing stale open/closed or availability data, for little benefit in this prototype.

### 4. Problems Faced
- **Swiggy refused new sessions:** during the first live measurement, after two successful requests in the old mode (each opening a new session), Swiggy refused every further new session for that account within about 120 ms.
  - An unauthenticated probe still got the normal 401, so the computer wasn't blocked.
  - The exact HTTP status wasn't logged, because the old error mapping hid it. Now fixed.
  - This is consistent with a limit on creating sessions too quickly, which the old per-request design triggers easily.
- **Logins timed out:** three login attempts timed out or failed before measuring. I wrongly said a link lasts 10 minutes; it lasts 5 (`DEFAULT_ATTEMPT_TTL_SECONDS = 300`). My script also didn't print the failure reason. Both fixed.
- **Script bug:** the concurrency part passed `params` positionally (`TypeError`). Fixed.

### 5. Solutions
- **Owner-task design:** a dedicated owner task per session, with requests watching the owner, so no request ever closes a session it didn't open.
- **Easy rollback:** behaviour flags allow switching off quickly before the demo, with no code change.
- **Gentler measurement:** the new mode runs first (one session), requests are spaced 2 s apart, and the run stops at the first refusal.

### 6. Measured Results (live Swiggy, read-only, real API stack in-process)
- **Before, the old path** (one run, n = 1 each; values are real and not averaged):

  | Request | Total | `initialize` | `tools/list` | `get_addresses` | Swiggy tool |
  |---|---|---|---|---|---|
  | Search | 1963 ms | 140 ms | 234 ms | n/a | `search_restaurants` 1565 ms |
  | Menu | 1279 ms | 139 ms | 195 ms | 96 ms | `get_restaurant_menu` 840 ms |

- **Lock wait:** 0 ms for sequential requests.
- **After, the new path:** **not yet measured live.** Swiggy refused new sessions, and the next login attempt failed before measuring.
- **Expected warm-request saving** (arithmetic from the measured parts above; **not** a measured after-result): a warm request skips `initialize` and `tools/list`, plus `get_addresses` for menus and orders.
  - **Menu:** about 430 ms of 1279 ms (about 34%).
  - **Search:** about 374 ms of 1963 ms (about 19%).
- **Cold requests:** still pay the full setup cost once per session (or after 5 minutes idle).

### 7. Testing Results
- **Backend:** **544 passed** (527 before + 17 new in `tests/test_swiggy_session_reuse.py`). The new tests cover:
  - one session reused across requests, and opened and closed by the same owner task (never by a request);
  - `tools/list` once per session with the real client code, while the allow-list still blocks `place_food_order`;
  - five concurrent requests sharing one session, one at a time;
  - a cancelled request leaving the session usable;
  - idle close and reopen;
  - a stale reused session retried once, and a fresh-session failure not retried;
  - the owner's real failure (401) reaching a waiting request in under 2 s;
  - expiry and disconnect closing the session and forgetting the address id;
  - two students isolated (sessions, address ids, tokens);
  - address-cache expiry, and 0 = off;
  - the reuse switch off restoring one client per request;
  - through the API: one session plus one `get_addresses` for three menus; cache expiry; a rejected cached address refreshed; disconnect clearing everything.
  - All existing Campus Finds, Drops, auth, discovery and order tests still pass.
- **Frontend:** type check pass, ESLint 0 problems, **Vitest 27/27** (4 new: cancellation not retried, abort signal passed, Swiggy caches cleared while others are kept, verification-only timeout), build pass (main chunk 521.8 KB).

### 8. Manual Testing Instructions
1. Restart the backend so it runs the new code. In-memory Swiggy connections are lost, so connect again on the Swiggy page. Optionally set `SWIGGY_TIMING_LOGS=true` to see step timings in the server log.
2. Open several restaurant menus. In the log, the first request shows `session_open`, `list_tools` and `tool:get_addresses`; later ones show `session_reused` and `address_cache_hit`, then only `tool:get_restaurant_menu`.
3. Disconnect on the Swiggy page. Restaurants and menus refetch, with nothing from the old connection.
4. Leave a menu page while it's loading. The request is cancelled and not retried.
5. Rollback for the demo if anything misbehaves: `SWIGGY_REUSE_MCP_SESSIONS=false` (and optionally `SWIGGY_ADDRESS_CACHE_SECONDS=0`), then restart.

### 9. Current Limitations
- **Live after-numbers are still pending** (see section 6).
- **Swiggy's session-creation limit is unknown.** The new log message will show its HTTP status next time.
- **Sessions are in memory,** for one backend worker only, as before.
- **No backend discovery cache** (see the step 6 decision).

## Task 09B - Email Verification and Submission Hardening

### 1. Task Given
Prepare NSUT Bites for tonight's submission without breaking working features:
1. **Swiggy rate limits.** Add a dedicated `SwiggyRateLimitError` for HTTP 429 and the MCP equivalent, keeping `Retry-After`. After a rate limit there must be no automatic retry or session reopen. Add a bounded backend cooldown that covers per-user and aggregate limits, and a frontend cooldown message with retry and reconnect disabled.
2. **Email OTP registration.** No account may exist before its email is verified. This needs:
   - a pending-registration table and migration;
   - `register/start`, `register/verify` and `register/resend`;
   - HMAC-digested six-digit codes (10 minutes, 5 attempts, 60-second resend cooldown);
   - per-challenge, per-email and per-IP limits that hold under concurrency;
   - SMTP over TLS with an injected fake sender for tests;
   - the old register endpoint closed.
3. **Frontend.** A two-step sign-up (details, then the code) and the profile showing the real verification status.
4. **Polish.** Less repetitive text, visible simulation notices, and a clear line between live and simulated data.
5. **Submission readiness.** A full root README, the eight user journeys verified, and every check run. No Swiggy write actions, orders or payments, no deleted records, no commits and no deployment.

### 2. Work Completed

**Phase 1: Swiggy rate limits (backend)**
- **New error:** `SwiggyRateLimitError` (in `app/exceptions/swiggy_exceptions.py`) carries `retry_after_seconds`. It is deliberately **not** a kind of `SwiggyUnavailableError`, because an unavailable session may be retried once and a rate-limited one may not.
- **`translate_error`** in `client.py` detects a rate limit in three forms:
  - **HTTP 429**, keeping `Retry-After` as seconds or as an HTTP date via `parse_retry_after`;
  - **JSON-RPC `-32000`**, Swiggy's documented MCP form of a 429. The same code also means "method not allowed", so that message is excluded and unclear `-32000` errors count as rate limits (the safe side);
  - **tool answers** whose error message mentions a rate limit.
- **Connection manager:**
  - **Bounded cooldown:** `bounded_cooldown_seconds` uses Retry-After or the default (120 s), clamped between 15 s and 1800 s.
  - **Starting a cooldown:** `note_rate_limit` sets a cooldown for that student and an aggregate one for everyone (Swiggy has per-user and aggregate caps, and a 429 doesn't say which was hit).
  - **Refusing locally:** during a cooldown, `use_provider` (checked before and after the student's lock) and `connect()` refuse without contacting Swiggy.
  - **No retry or reopen:** `call_shared` never retries a rate limit and never opens a new session for it.
  - **Reconnect can't skip it:** cooldowns are keyed by user id, not by connection.
- **API answers:** `app/controllers/swiggy_rate_limit.py` builds one 429 answer (`code: SWIGGY_RATE_LIMITED`, `retry_after_seconds`, a `Retry-After` header) for restaurants, orders, Campus Finds and connect.
  - `GET /swiggy/status` now returns `cooldown_seconds`.
  - Campus Find re-verification stores the new reason `PROVIDER_RATE_LIMITED`.
- **New settings:** `SWIGGY_RATE_LIMIT_DEFAULT/MIN/MAX_COOLDOWN_SECONDS`.

**Phase 2: email OTP registration (backend)**
- **Models:**
  - `PendingRegistration` (`pending_registrations`) stores the random challenge id (unique), full name, normalized email, Argon2 hash, campus, OTP HMAC digest, expiry, failed attempts, send count, last sent time and created time. It has check constraints and indexes on email and created time.
  - `AuthRateEvent` (`auth_rate_events`) stores the action and an HMAC key of the email or IP, so no raw IP is stored.
- **Migration:** `9b3e5c1d7a20` only adds these two tables.
- **OTP helpers (`app/core/otp.py`):**
  - codes come from `secrets.randbelow`;
  - challenge ids come from `secrets.token_urlsafe(32)`;
  - the digest is HMAC-SHA256 over `challenge|email|code`, so a code is bound to one challenge and one email;
  - comparison uses `hmac.compare_digest`.
- **Email integration (`app/integrations/email/`):**
  - an `EmailSender` protocol;
  - `SmtpEmailSender`, which uses STARTTLS or implicit TLS with `ssl.create_default_context()` and never sends in clear text;
  - `UnconfiguredEmailSender`, which always fails and never pretends;
  - a factory and the `get_email_sender` dependency.
- **`RegistrationService`:**
  - **start:** hashes the password before taking any lock, cleans up expired challenges, checks per-email and per-IP send limits under advisory locks, stores the challenge, commits, then sends. If sending fails, the challenge is deleted.
  - **resend:** locks the row, checks the cooldown, the attempt lock, the 5-codes-per-sign-up limit and the email/IP limits, then sets a new digest so the old code dies. Wrong-code counts are never reset.
  - **verify:** locks the row, checks the email/IP failure limits, the attempt limit, expiry and the HMAC comparison. On success it creates `User(is_email_verified=True, is_campus_verified=False, is_active=True, role="student")` and deletes every pending sign-up for that email in one transaction. It returns a normal JWT.
  - **existing emails:** an email that already has an account gets the same API answer plus a "you already have an account" email, so the API reveals nothing.
- **Routes:**
  - `POST /api/v1/auth/register/start` (202);
  - `POST /api/v1/auth/register/verify` (201, token plus user);
  - `POST /api/v1/auth/register/resend` (200);
  - `POST /api/v1/auth/register` now answers **410** `EMAIL_VERIFICATION_REQUIRED` and never creates users.
- **Legacy accounts** are not marked verified. They keep logging in by default. The new `REQUIRE_VERIFIED_EMAIL_FOR_LOGIN=true` refuses them with 403 `EMAIL_NOT_VERIFIED`, and only after a correct password.
- **Settings:** `EMAIL_OTP_SECRET`, `OTP_*` limits and `SMTP_*`, all optional, so the app still starts without them. `.env.example` has placeholders only.
- **Cleanup script:** `app/scripts/cleanup_pending_registrations.py`.

**Phase 3: frontend authentication**
- **`RegisterPage`:**
  - **Step 1** (name, email, password, campus): "Send verification code".
  - **Step 2** ("Check your email"): a six-box code field with the expiry countdown, the resend countdown and "send a new code", plus messages for wrong codes (tries left), expiry, too many attempts ("Start again") and delivery failure.
  - **Change email** goes back to step 1.
  - The code auto-submits when the sixth digit arrives.
- **`OtpInput`:** one real input (`inputmode="numeric"`, `autocomplete="one-time-code"`) drawn as six boxes, so paste, autofill and screen readers work.
- **`AuthContext`:** `startRegistration`, `resendRegistrationCode` and `completeRegistration`. The token comes from verify. The password and code live only in component memory, never in localStorage or sessionStorage.
- **Profile:** a Verified (green) or Not verified (amber) tag from the real `is_email_verified`. Campus stays "Not verified".
- **`errors.ts`:**
  - new kinds `provider-rate-limited` and `email-unavailable`;
  - OTP reason codes;
  - reason codes are now checked before plain 503/429, so email problems are no longer shown as "reconnect Swiggy".
- **Swiggy cooldown in the UI:** `utils/swiggyCooldown.ts` and `useSwiggyCooldown`, filled from 429 answers (in the API client) and from `/swiggy/status`.
  - `ErrorState` shows the countdown and disables "Try again".
  - The Swiggy page disables Connect/Reconnect ("Wait m:ss").
  - Activity's "Check again" waits out the pause.
  - Home's Swiggy card shows the pause.

**Phase 4: polish (timeboxed, no redesign)**
- **Campus Drops:** the simulation notice moved from small print at the bottom to a visible note under the title, and the header text was shortened.
- **Restaurants header and Home search band:** they no longer say "Live" in every mode. The per-result "Live from Swiggy" / "Mock data" tag decides.

**Phase 5: submission readiness**
- **Root `README.md`** (it was one line) now covers:
  - the description and the problem;
  - the features, and live versus simulated;
  - the architecture and setup (Docker, backend, frontend);
  - environment variables, including exact local SMTP steps;
  - migrations, tests, the demo walkthrough and limitations.
- **`tests/test_submission_journeys.py`** walks all eight journeys through the real API in mock mode.

### 3. Problems Faced
1. **The tests created users through the old `/auth/register`** (`test_auth.py`, `test_restaurants.py`, `test_swiggy_connection.py`). Closing the endpoint would have broken about 100 tests.
2. **Swiggy's `-32000` code is shared** between too-many-requests and method-not-allowed, and Swiggy documents no symbolic error code, no `Retry-After` format and no quotas.
3. **Lock ordering.** Concurrent sign-ups could slip past "count, then add" limits. Row locks plus advisory locks risk deadlocks if taken in different orders.
4. **The frontend mapped every 503 to "Reconnect Swiggy",** which would have mislabelled the new email errors.
5. **A guard test** (`test_no_rewards_or_orders`) lists every allowed table, so the two new tables failed it.
6. **Mistakes in my own new tests:**
   - two fake clients were created up front, so the "one session" count was wrong;
   - the restaurant search is a GET, not a POST;
   - the restaurant id field is named `restaurant_id`;
   - the frontend tests needed an explicit `cleanup()` because Vitest runs without globals here;
   - one hook called `Date.now()` during render, which the React purity lint rule forbids.
7. **`backend/.env` has no SMTP settings or `EMAIL_OTP_SECRET`,** so no real email could be sent.

### 4. Solutions
1. **A shared `register_verified` test helper** (in `conftest.py`) goes through start, the emailed code and verify, using an autouse `FakeEmailSender` and a test-only OTP secret. The old helpers now call it.
2. **Swiggy's rate-limit docs** (and its errors reference) were read first. `-32000` counts as a rate limit unless the message says "method not allowed". Both `Retry-After` forms are parsed, and the cooldown is our own bounded wait, never a promised reset time.
3. **Locks are always taken in one order:** the pending row first, then advisory locks sorted by key, held until commit. `start` takes advisory locks only and never waits for a row. Concurrency tests prove it, with real threads in a temporary database.
4. **Reason codes are checked before status numbers** in `toApiError`.
5. **The two auth-only tables were added** to the guard test's allowed list. It still forbids reward and order tables.
6. **Each test mistake was fixed in the test itself,** and the hook now lets `useCountdown` handle past times.
7. **Registration refuses with 503 `EMAIL_VERIFICATION_UNAVAILABLE`** until SMTP is configured. Nothing is faked. Setup steps are in the README and the pending section below.

### 5. Testing Results (actual)
- **Migration:**
  - `alembic upgrade head` ran `41b84a20d888 -> 9b3e5c1d7a20`, adding two tables only;
  - `alembic check` reported "No new upgrade operations detected".
- **Backend: `uv run pytest -q` → 598 passed** (544 before this task). New files:
  - `test_swiggy_rate_limit.py`, **16 tests:** 429 with seconds and date Retry-After, exception groups, `-32000` versus method-not-allowed, the tool-envelope message, bounded cooldown, no retry, no reopen during the cooldown, refusal for every student, reconnect refused, never shortened, the Campus Find reason, and API 429 plus status `cooldown_seconds` plus the reconnect 429;
  - `test_registration_otp.py`, **32 tests:**
    - start creates no user or token and stores only a digest and a hash;
    - the code is bound to its challenge and email;
    - success, replay (410), wrong code, missing and malformed codes (422), unknown challenge;
    - another challenge's code, expiry, the attempt lock (the right code is refused after 5 wrong);
    - the resend cooldown and the invalidated old code, resend not resetting attempts, the per-sign-up send limit;
    - per-email, per-IP and failed-verify limits (by email and by IP), resends counting towards limits;
    - failed delivery and failed resend create nothing, an unconfigured sender refuses, codes never appear in logs or answers;
    - two challenges for one email, and cleanup;
    - SMTP STARTTLS before login with certificate checks, no clear-text fallback, implicit TLS;
  - `test_registration_concurrency.py`, **4 tests** with 12 real threads in a temporary database:
    - the right code 12 times at once gives exactly 1 user;
    - 12 wrong codes give exactly 5 attempts and then a lock;
    - 12 resends give exactly 1 pass;
    - 12 starts for one email give exactly 5 sends;
  - `test_submission_journeys.py`, **1 test:** all 8 journeys in mock mode;
  - `test_auth.py`, rewritten:
    - the old `/register` answers 410 and creates no user;
    - a duplicate email gets a note, not a code;
    - the legacy-account login behaviour.
- **Frontend:**
  - `npm run typecheck` passes;
  - `npm run lint` reports 0 problems;
  - **`npm test` → 39/39** (27 before). New `registration.test.tsx` has 12 tests covering: the OTP input (paste and attributes), error mapping (rate limit, email 503, tries left, no retry on 429), the cooldown store and the disabled "Try again", and the two-step flow (Home after verify, password and code never stored, wrong code, Start again, delivery failure, resend countdown).
  - `npm run build` passes at 531.77 KB. The existing "chunk larger than 500 kB" warning was already there before this task (521 KB).
- **Not run:**
  - **a real email send:** no SMTP credentials are configured;
  - **any live Swiggy call:** none was made, as the task asked;
  - **the 8 journeys in a browser:** they were verified in-process through the API in mock mode, not clicked through;
  - **anything against your port 8000 backend:** it still runs code from before Task 08A until you restart it.

### 6. Manual Testing Instructions
1. **Configure email** (see "Setting up email locally" in `README.md`). In `backend/.env`, set `EMAIL_OTP_SECRET` to a new 48-character secret, plus `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`, `SMTP_PASSWORD` and `SMTP_FROM_EMAIL`.
2. **Restart the backend:** `cd backend && uv run uvicorn app.main:app --port 8000`.
3. **Register.** Open http://localhost:5173/register and enter a name, your email and a password. The code email should arrive. Try a wrong code (it shows the tries left), wait 60 s and "send a new code" (the old code then fails), then enter the right code: you land on Home. The Profile shows E-mail Verified and Campus Not verified.
4. **Old endpoint.** In http://localhost:8000/docs, `POST /api/v1/auth/register` answers 410.
5. **Rate limits.** If Swiggy ever answers 429, menus, searches and orders show "Swiggy asked us to slow down" with a countdown. "Try again" and Connect/Reconnect stay disabled until it ends, and `GET /api/v1/swiggy/status` shows `cooldown_seconds`.
6. **Cleanup (optional):** `uv run python -m app.scripts.cleanup_pending_registrations`.

### 7. Pending Work
- **Real email smoke test:** waits for your SMTP credentials (not attempted without your approval).
- **Restart your port 8000 backend** to load Task 08A, 09A and 09B, then reconnect Swiggy.
- **Click-through check of the 8 journeys in the browser,** and in live mode if Swiggy is not rate-limiting.
- **Legacy unverified accounts** have no self-service "verify my email" flow yet.
- **Per-IP limits** see one shared local address behind the Vite proxy. A deployment would need a trusted-proxy setting.

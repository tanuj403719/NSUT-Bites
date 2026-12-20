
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

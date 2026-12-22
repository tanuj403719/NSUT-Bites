# NSUT Bites — Frontend Architecture

## Stack
- **Core:** React 19 + TypeScript 6 (strict), Vite 8.
- **Styling:** Tailwind CSS v4, with design tokens as CSS variables in `src/styles/index.css`.
- **UI primitives:** shadcn/ui conventions (`src/components/ui`, `cn()` helper, `cva` variants) on top of **Radix** primitives (Dialog, AlertDialog, Tabs, Slot).
- **Routing:** React Router 8 (`createBrowserRouter`).
- **Server state:** TanStack Query 5. **HTTP:** Axios.
- **Code splitting:** every signed-in page is a lazy route (`router.tsx`), so the first download is smaller (main chunk 808 KB → 521 KB; 166 KB gzipped).
- **Icons and motion:** Lucide icons. Motion 15, only for stamp, vote and quantity feedback and dialog presence.
- **Toasts:** Sonner.
- **Auth:** React Context. No Zustand: there is no complex shared client state.

## Folder structure

```
frontend/src/
  assets/food/          bundled CC-licensed illustrative photos + credits.json
  components/
    ui/                 Button, Input, Field, Dialog, ConfirmDialog, Tabs, Skeleton, Chip, StatusPill, …
    layout/             AppShell, TopBar, BottomNav, ProtectedRoute, OperatorRoute, PageHeader
    authentication/     AuthLayout, PasswordInput
    campus-finds/       FindCard, PunchCard, HelpfulButton, RatingStars, PriceFacts, FindFilters
    campus-drops/       DropTicket, SeatStrip, Countdown, MenuDishCard, QuantityStepper, SplitStrip, BasketSummary
    swiggy/             SwiggyStatusChip, ConnectPanel, SourceTag
    restaurants/        RestaurantCard, DishRow
    feedback/           EmptyState, ErrorState, QueryBoundary
  pages/                one file per route (LoginPage, HomePage, CampusFindsPage, …)
  services/             apiClient.ts (axios instance) + one module per backend area
  hooks/                useCountdown, useDebouncedCallback, query hooks per area
  context/              AuthContext (session, current user, login/logout)
  types/                api.ts (TypeScript types mirroring the OpenAPI schemas)
  utils/                money.ts, time.ts, errors.ts, cn.ts, foodImages.ts
  config/               env.ts (public VITE_ settings), queryKeys.ts
  styles/               index.css (Tailwind + tokens + base styles)
  test/                 Vitest setup
  App.tsx, main.tsx, router.tsx
```

## Data flow

```
Page → hook (useQuery/useMutation) → service function → apiClient (axios) → Vite proxy /api → FastAPI
                                     ↑ types/api.ts                ↑ Authorization: Bearer <JWT>
```

- **Services** are the only place that knows URLs and request shapes. Pages never call axios directly.
- **Business rules stay in the backend.** The frontend never calculates prices, shares, counts, verification or eligibility. It renders the backend's fields (`can_join`, `booking_open`, `estimate_status`, `verified_purchase_count`, …).
  - The only local calculation is the **countdown display**, which only shows time and never decides anything; the backend status stays authoritative.
  - The other local calculation is the **hypothetical ₹60 illustration**.

## Authentication
- `POST /auth/login` returns `{access_token, expires_in}`. The token is kept in **sessionStorage**, so it lasts for the current browser-tab session and is gone when the tab closes, together with its expiry time.
- `AuthContext` loads `GET /users/me` once the token exists, and exposes `user`, `isOperator`, `login`, `register`, `logout`.
- `ProtectedRoute` sends anonymous visitors to `/login?next=…`. `OperatorRoute` also requires `role ∈ {operator, admin}`; other users get a "not available for your account" screen. The backend still enforces this.
- **Expiry:**
  - The axios response interceptor sees a 401 on any authenticated call, clears the token, **clears the whole Query cache** (private data), and redirects to `/login?reason=expired`.
  - A timer also logs out at `expires_in`.
- **Logout** clears the token and the cache, and returns to `/login`.
- **Swiggy:** no Swiggy token, OTP or credential ever reaches the frontend. It only sees `status`, `connected`, `message` and the one-time `authorization_url`.

## Server-state rules (TanStack Query)
- **Keys** live in `config/queryKeys.ts` (for example `['campus-finds','feed',filters]`). `logout` clears everything, so data never leaks between accounts in one tab.
- **Freshness:**
  - feeds and drops: `staleTime` 30s;
  - Swiggy status: 15s;
  - orders: 60s (to avoid extra MCP calls).
- **No background polling,** with two exceptions:
  - Swiggy status during an active connection attempt (stops on connected, failed, expired or timeout);
  - the drop detail refreshes once when its countdown reaches zero.
- **After mutations, the related caches are updated or invalidated:**
  - join/leave → drop, drops list, my drops, basket;
  - basket edits → basket (from the response), drop;
  - helpful → patch that find in the feed caches from the response;
  - create/verify/edit/delete find → my finds, feed.
- **Retries:** queries retry once only for network and 5xx errors. Never for 4xx.

## Error model
`utils/errors.ts` turns any Axios error into `{ kind, status, code, message, retryAfterSeconds }`:
- **`kind`** is one of `network | expired-session | swiggy-not-connected | swiggy-reconnect | provider-timeout | provider-unavailable | validation | conflict | cooldown | forbidden | not-found | unknown`.
- **`detail`** may be a string, `{code, message}`, or FastAPI's validation array. All three are handled.
- **Messages:** backend messages written for developers (for example "call POST /api/v1/swiggy/connect") are replaced with student-friendly text. Stack traces are never shown.

## Configuration
- **`VITE_*` values are public** (campus slug and label, discovery coordinate) and are bundled into the app. No secrets.
- **`NSUT_API_TARGET`** is used only by the Vite dev and preview proxy. The browser always calls the same origin, `/api/...`, so the backend needs no CORS change.

## Images
`utils/foodImages.ts` maps a simulated dish name to a bundled illustrative photo only on a clear keyword match. Otherwise the typographic tile is used. Provider images are used as returned (`image_url`), with lazy loading and an error fallback.

## Testing
- **Vitest + Testing Library:** for utilities and small components.
- **`playwright-core`:** drives the installed Google Chrome for real-browser journeys and screenshots (scripts in `frontend/scripts/`, not shipped).

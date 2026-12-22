# NSUT Bites — Frontend Plan

The source of truth for every request and response is the backend's OpenAPI schema (checked against `app.openapi()` before building). No endpoint is invented.

## User journeys

### Journey 1: Campus Finds (verified reviews)
1. Register or log in. Registration sends `campus_slug: "nsut"`. The campus is **not verified**, and the UI says so.
2. **Connect Swiggy** (`/swiggy`):
   - `POST /swiggy/connect` returns an `authorization_url`, which opens in a new tab on Swiggy's own page;
   - the app polls `GET /swiggy/status` every 2s until `connected`, `failed` or `expired`, or until it times out (`expires_in`, at most 5 minutes);
   - NSUT Bites never asks for a Swiggy OTP, password or phone number.
3. **Previous orders** (`/orders`): `GET /swiggy/orders?limit=10`. Selecting an order calls `GET /swiggy/orders/{order_ref}`. A 404 for an expired reference refreshes the list automatically.
4. **Share as Campus Find** (`/finds/new?order=<ref>`):
   - pick a purchased dish (`item_id`, `dish_name` exactly as returned);
   - rate 1–5 and write a review of 1–500 characters;
   - tick the explicit consent box;
   - submit `POST /campus-finds` with `{order_ref, item_id, dish_name, rating, review, share_confirmed: true}`.
5. **Repeat-3 progress** shows from the response: `verified_purchase_count` / `required_purchase_count`, `status`, `verification_message`.
6. **My Activity → Reviews** (`/activity`): pending and published are shown separately. "Check again" calls `POST /campus-finds/{id}/verify`.
   - A cooldown (429) shows the retry time from `Retry-After`.
   - Edit uses `PATCH`. Delete uses `DELETE`, after a confirmation.
7. **Campus Finds feed** (`/finds`):
   - search, budget chips (`max_price_paise`), rating chips (`min_rating`), sort (`latest`, `most_helpful`, `trending`, `price_low_to_high`, `rating_high_to_low`);
   - "Load more" through offset pagination;
   - helpful `PUT/DELETE /campus-finds/{id}/helpful`, using only the returned `helpful_count` and `is_helpful_by_me`. There's no helpful button on your own finds.

### Journey 2: Campus Drops (simulated group pickup)
1. **Campus Drops** (`/drops`):
   - the pickup points from `GET /campus/pickup-points`, labelled "Proposed prototype location";
   - drops from `GET /campus-drops`, filterable by pickup point and status;
   - each ticket shows the restaurant, pickup point, cutoff countdown, pickup window (Asia/Kolkata), seat strip, joined state and `can_join`.
2. **Drop detail** (`/drops/:id`):
   - join or leave (`POST …/join`, `…/leave`), with the button disabled while a request is in flight;
   - the backend's `status_message` and `simulation_notice` are always visible.
3. After joining, the **simulated menu** appears (`GET …/menu`):
   - quantity steppers send the whole basket as `PUT …/basket {items:[{menu_item_id, quantity}]}`, debounced, and the response replaces the local copy;
   - the delivery-split explainer shows the hypothetical ₹60 illustration, plus this drop's real fee from `estimated_delivery_fee_paise`.
4. **My Basket** (`/drops/:id/basket`):
   - lines, subtotal, `confirmed_participant_count`, `estimated_delivery_share_paise`, `estimated_total_paise`, `estimate_status` (provisional or finalized), and the status;
   - **Confirm simulated basket** opens a dialog with an explicit checkbox, then `POST …/basket/confirm {confirm_simulation:true}`;
   - remove basket uses `DELETE …/basket`.
   - After finalization, the frozen bill appears with the label "Finalized simulation estimate", with no payment or order language.

### Operator journey (`/operator`, only for `role` = operator or admin)
- Pickup points (read-only list) and all campus drops, grouped by status.
- **Create drop** (`POST /campus-drops`):
  - `datetime-local` inputs are interpreted as **Asia/Kolkata** and sent as ISO strings with `+05:30`;
  - the fee is typed in rupees and sent as integer `estimated_delivery_fee_paise`.
- **Add simulated dish** (`POST …/menu`): the price is typed in rupees and sent as `price_paise`, with veg and available flags.
- **Finalize** (`POST …/finalize`): after a confirmation dialog, showing the message the backend returns.
- **Cancel** (`POST …/cancel {reason}`): the reason must be 10–300 characters, and the dialog explains that low demand is never a reason.
- No student names or e-mails are shown (the API does not expose them).

## Screens and routes

| Route | Screen | Main APIs |
|---|---|---|
| `/login` | Login | `POST /auth/login`, `GET /users/me` |
| `/register` | Register | `POST /auth/register` then login |
| `/` | Home | `/users/me`, `/swiggy/status`, `/campus-finds?sort=trending&limit=6`, `/campus-drops?status=open&limit=4` |
| `/finds` | Campus Finds feed | `/campus-finds`, helpful PUT/DELETE |
| `/finds/:id` | Find detail | `/campus-finds/{id}` |
| `/finds/new` | Create review (wizard) | `/swiggy/orders`, `/swiggy/orders/{ref}`, `POST /campus-finds` |
| `/drops` | Campus Drops | `/campus/pickup-points`, `/campus-drops` |
| `/drops/:id` | Drop detail + menu | `/campus-drops/{id}`, join/leave, `/menu`, `/basket` |
| `/drops/:id/basket` | My Basket | basket GET/PUT/confirm/DELETE |
| `/activity` | My Activity (Reviews, Drops) | `/campus-finds/me`, verify, PATCH, DELETE, `/campus-drops/me` |
| `/orders` | Previous orders | `/swiggy/orders`, `/swiggy/orders/{ref}` |
| `/restaurants` | Restaurants and dishes | `/restaurants/search`, `/menu/search` |
| `/restaurants/:id` | Restaurant menu | `/restaurants/{id}/menu` |
| `/swiggy` | Swiggy connection | connect, status, DELETE connection |
| `/profile` | Profile | `/users/me`, logout, image credits |
| `/operator` | Operator dashboard | drops list, create, menu add, finalize, cancel, pickup points |

## States every data screen handles

| State | Behaviour |
|---|---|
| Loading | skeletons shaped like the content |
| Empty | what to do next, with one action; no fabricated reviews or groups |
| Session expired (401) | token cleared, private cache cleared, redirect to `/login`, "Your session expired" |
| Swiggy not connected (403 `SWIGGY_CONNECTION_REQUIRED`) | inline panel with a Connect button |
| Swiggy auth / reconnect needed (503) | "Reconnect Swiggy" panel |
| Provider timeout (504) / unavailable (502) | "Swiggy didn't answer in time", with Retry |
| Invalid input (422) | the field-level or first validation message |
| Duplicate / conflict (409) | the backend's code mapped to plain words (already reviewed, drop full, booking closed, not joined…) |
| Verification cooldown (429) | the time from `Retry-After`; "Check again" disabled until then |
| Network failure | "Can't reach NSUT Bites right now", with Retry; no fake data |

Mock responses (`data_source: "mock"`) always show a **Mock data** tag. Live ones show **Live from Swiggy**.

## Testing plan
- **Static checks:** `npm run typecheck`, `npm run lint`, `npm run build`.
- **Vitest unit tests:**
  - money formatting (paise);
  - Asia/Kolkata time formatting and conversion of `datetime-local` to `+05:30`;
  - API error mapping (codes, 401, 429 `Retry-After`, network);
  - punch-card progress uses only server values;
  - the seat strip never calls the goal a minimum;
  - the basket request contains only ids and quantities.
- **Real browser (Chrome via `playwright-core`):**
  - against an **isolated throwaway database** and a mock-mode backend on port 8002, so the real `nsut_bites` data is untouched;
  - covers register/login, protected routes, Home, Finds, Drops join → menu → basket → confirm, operator create, menu add and finalize, the finalized bill, and session expiry;
  - screenshots at 360, 390, 768, 1024 and 1440 px.
- **Not testable here:** real Swiggy OAuth and live data need the student's own Swiggy login. They are reported as untested rather than claimed.

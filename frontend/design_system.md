# NSUT Bites — Design System

How this was made: **UI UX Pro Max** generated the starting system (`search.py "food delivery student campus app" --design-system`, plus typography and UX searches). It recommended "Vibrant & Block-based", an orange primary with **dark text on orange**, a warm `#FFF7ED` ground, and *Playfair Display SC + Karla*. **Impeccable** then refined it:
- the app screens are **Operate** surfaces, which suit one workhorse sans with restrained colour;
- Playfair is on its list of training-data defaults;
- cream + serif + terracotta is the "AI default" look to avoid.

So the brief's colours are kept (orange action, warm-white ground, charcoal ink, green verified, amber pending), but the typography and component language are this product's own. Motion rules come from **Emil Design Engineering**. Final checks use **Web Design Guidelines** (`.claude/skills/web-design-guidelines/references/command.md`).

> Impeccable's launcher (`scripts/impeccable`) downloads and runs a compiled engine, so it was **not run** (see `work_done.md`). Its markdown playbooks were followed by hand: new-work, craft-floor, operate, animate, polish and audit. The `concept-seed` roll could not run, so the direction below records `seed: none (unavailable)`.

## Direction contract

- **THESIS:** NSUT Bites is a *proof-first* food app. Every claim shows its receipt.
  - A Campus Find carries a punch card that is stamped once per delivered order (Repeat-3).
  - A Campus Drop is a pickup ticket with a seat strip, not a vague "group order".
  - It refuses the category default: glossy delivery-app carousels, discount badges and hype.
- **OWN-WORLD:**
  - **Materials:** canteen card stock (warm white `#FFF8F0`), charcoal print ink, and masala-orange ink (`#F76B15`) used for actions and stamps. Green ink for a completed stamp, haldi amber for a pending one.
  - **Component language:** perforated tear lines, punched holes, rubber-stamp rings and ticket stubs.
  - **Type:** Baloo 2 headings (Ek Type, an Indian foundry; the chunky, warm voice of hand-painted canteen boards) over Figtree text.
- **STORY:** A student sees what classmates actually re-ordered, with genuine receipts. They join a pickup slot, choose their own food, and see their share of a *hypothetical* delivery fee. They never mistake the simulation for a real order.
- **FIRST VIEWPORT (Home):**
  - a greeting and a campus chip;
  - a full-width orange search band;
  - two large entry stubs, **Campus Finds** (punch card) and **Campus Drops** (ticket), side by side on tablet and up, stacked on phones.
  - **Primary action:** search, then the two entry stubs.
- **FORM:** code-led, Operate mode; seed: none (unavailable).
- **FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

## Colour tokens

The strategy is **Restrained+**: tinted warm neutrals and one action colour. Orange commits at page scale in exactly two places: the Home search band and the auth brand panel. Ratios below are measured (WCAG 2.x).

| Token | Hex | Use | Contrast |
|---|---|---|---|
| `--color-ground` | `#FFF8F0` | page background (warm white) | — |
| `--color-surface` | `#FFFFFF` | raised cards, inputs | — |
| `--color-kraft` | `#F5EADC` | second neutral: panels, bands, nav | — |
| `--color-line` | `#E6D9C9` | decorative dividers only | — |
| `--color-line-strong` | `#8A7B6C` | input and control borders | ≥ 3:1 on ground |
| `--color-ink` | `#1F1A15` | main text | 16.4:1 on ground |
| `--color-ink-2` | `#5C5249` | secondary text (also on kraft) | 7.2:1 |
| `--color-ink-3` | `#776B5F` | meta text, **only on ground or white** | 4.9:1 (fails on kraft) |
| `--color-orange` | `#F76B15` | primary buttons, stamps, active nav (text on it = ink) | ink on it 5.8:1 |
| `--color-orange-ink` | `#B23A0A` | orange **text** on light grounds | 5.7:1 |
| `--color-orange-tint` | `#FFE8D6` | selected chips, hovered rows | — |
| `--color-green` | `#1B6E45` | verified / success text and stamps | 5.5:1 on its tint |
| `--color-green-tint` | `#E6F4EC` | verified chip ground | — |
| `--color-amber` | `#8A5300` | pending text | 5.6:1 on its tint |
| `--color-amber-tint` | `#FFF0D2` | pending chip ground | — |
| `--color-amber-ink` | `#F2B33D` | pending stamp ring (decorative) | — |
| `--color-red` | `#B42318` | errors, destructive actions | 6.2:1 on ground |
| `--color-red-tint` | `#FDECEA` | error panels | — |

Rules:
- **Never put white text on orange** (2.97:1). Orange buttons use ink text.
- Text on orange-tint, green-tint and amber-tint uses the matching dark ink.
- Gradients, glass, glows, gradient text and one-sided accent bars are not used (Impeccable craft floor).

## Typography

| Role | Font | Size / line | Weight |
|---|---|---|---|
| Display (Home greeting, auth) | Baloo 2 | 2.25rem / 1.05 (2.75rem ≥ md) | 700 |
| H1 page title | Baloo 2 | 1.75rem / 1.1 (2rem ≥ md) | 700 |
| H2 section | Baloo 2 | 1.375rem / 1.15 | 700 |
| H3 card title (dish, restaurant) | Baloo 2 | 1.125rem / 1.2 | 600 |
| Body | Figtree | 1rem / 1.5 | 400 |
| Body small | Figtree | 0.875rem / 1.45 | 400 / 500 |
| Label, button | Figtree | 0.9375rem / 1.2 | 600 |
| Meta, caption | Figtree | 0.8125rem / 1.4 | 500 |
| Prices, counts, times | Figtree, `tabular-nums` | as context | 600–700 |

- **Fonts:** both are self-hosted through `@fontsource-variable`, so there are no third-party font requests.
- **Scale:** fixed rem steps (ratio about 1.2, not fluid), per Impeccable's Operate mode.
- **Display face:** Baloo 2 is never used for buttons, labels or data.
- **Prose measure:** at most 65ch. Headings use `text-wrap: balance`, with a tracking floor of −0.02em.
- **Typographic details:** real ellipsis "…" and curly quotes in copy. Body text is never smaller than 14px, and nothing is smaller than 12px.

## Spacing, radius, depth

- **Spacing:** 4px base. Scale 4, 8, 12, 16, 20, 24, 32, 40, 48, 64. There is more space above a heading than below it.
- **Page gutters:** 16px on mobile, 24px at md and up, 32px at xl. Content max width 72rem; prose max 40rem.
- **Radius:**
  - 10px for controls;
  - 16px for cards and tickets;
  - 999px for chips;
  - punched holes are true circles.
- **Depth:** only `--shadow-card` (`0 1px 2px rgb(31 26 21 / .06), 0 10px 24px -16px rgb(31 26 21 / .35)`) and `--shadow-pop` for dialogs. Shadows always have an offset and a soft blur. Hard offset shadows and glows are never used.

## Breakpoints and layout

- **Mobile first.** Tailwind defaults: `sm` 640, `md` 768, `lg` 1024, `xl` 1280. Verified at 360, 390, 768, 1024 and 1440.
- **Below `lg` (phones and tablets):**
  - a compact top bar (logo + campus chip);
  - a **bottom tab bar** (Home, Finds, Drops, Activity, Profile), 64px tall plus the safe-area inset;
  - content gets matching bottom padding.
- **`lg` (1024px) and up:** a sticky header with the logo, the five primary links and a Swiggy status chip. **Operator** appears only when `role` is `operator` or `admin`.
  - Visual review moved this from `md` to `lg`: at 768px the text links wrapped onto two lines.
- **Grids:**
  - Finds feed: 1 column, then 2 at `md`, then 3 at `xl`.
  - Drop tickets: 1 column, then 2 at `lg`.
  - Menu: 1 column, then 2 at `sm`, then 3 at `lg`.
  - Basket: single column on phones (with a sticky summary bar); a two-column layout with a sticky summary aside at `lg`.
- No nested cards. Sections are separated by space, kraft bands and tear lines, not by putting boxes inside boxes.

## Signature components

- **Punch card (Repeat-3 progress):**
  - Three punched holes on a perforated stub.
  - A verified purchase is an orange-ink stamp with a check. An unverified one is an empty hole with a dashed ring.
  - The label reads "2 of 3 purchases verified", always from `verified_purchase_count` / `required_purchase_count`.
  - Published finds show the green **Repeat-3 verified** stamp.
  - Only a genuine increase (a server value newer than the cached one) animates the new stamp. It never animates on first paint.
- **Pickup ticket (Campus Drop card):**
  - a ticket with side notches and a tear line between the "slot" part and the "stub" part;
  - the stub shows the countdown to the cutoff;
  - the body shows the restaurant, pickup point and window in Asia/Kolkata.
- **Seat strip (participation):**
  - one dot per capacity place (rows of up to 25); filled dots are the joined students;
  - a thin **target marker** line after the target-th dot, labelled "goal".
  - Copy: "3 joined · goal 5 · 7 places left". The goal is never shown as a requirement.
- **Split strip (delivery cost):** a ₹60 bar split into 1, 2 and 3 equal parts, labelled **"Hypothetical illustration"**. The real basket uses only the backend's quote.
- **Veg mark:** the Indian square-and-dot symbol, drawn as SVG (green for veg, brown-red for non-veg), with a text label for screen readers. It is shown only when `is_veg` is known.
- **Source tags:**
  - `Live from Swiggy` (green outline);
  - `Mock data` (amber);
  - `Simulated price` / `Demo dish` (ink outline);
  - `Illustrative photo` on stock imagery.

## Base components and their states

Every interactive component has default, hover (only on `hover: hover` devices), `focus-visible`, active (scale 0.97), disabled, loading and error states.

| Component | Variants |
|---|---|
| Button | `primary` (orange + ink), `secondary` (white + strong line), `ghost`, `danger` (red outline → red fill on confirm), `link`; sizes `sm` 36px / `md` 44px / `lg` 52px; the loading state keeps the width and shows a spinner + label |
| IconButton | 44×44 minimum, `aria-label` required |
| Input, Textarea, Select | visible label, help text, error text tied with `aria-describedby`, `autocomplete`, correct `type` and `inputmode`; 44px height |
| PasswordInput | show/hide toggle (`aria-pressed`, label changes) |
| Chip / FilterChip | `aria-pressed` toggle, 36px minimum height (44px hit area) |
| StatusPill | open / joined / locked / closed_empty / cancelled / pending / published / draft / confirmed / finalized |
| Price | paise → "₹89" or "₹89.50"; unconfirmed provider values are shown as given with an "as listed" note |
| QuantityStepper | − value +; the value uses tabular numbers and changes without layout shift |
| Dialog / ConfirmDialog | Radix, focus trapped, Esc closes, returns focus, 200ms enter / 150ms exit |
| Toast | Sonner, top-centre on phones (clear of the tab bar), top-right from `md` (clear of the header links), polite live region |
| Skeleton | same shape as the content; pulse disabled under reduced motion |
| EmptyState | says what to do next, with one action |
| ErrorState | human message + retry; never shows fake fallback data |
| ProgressPunch, SeatStrip, SplitStrip, Countdown | see Signature components |

## Motion (Emil Design Engineering)

- **Easing:** `--ease-out: cubic-bezier(.23,1,.32,1)`, `--ease-in-out: cubic-bezier(.77,0,.175,1)`.
- **Durations:**
  - press 120–160ms;
  - hover colour 150ms;
  - popovers 180ms;
  - dialogs 220ms in / 160ms out;
  - toasts follow Sonner's defaults.
- **What animates:**
  - **press feedback** (`scale(.97)`);
  - **stamp landing** on a genuine verification increase (scale .9 → 1 + opacity, 240ms);
  - **helpful vote** (the icon pops 1 → 1.15 → 1, 220ms; the count changes without layout shift);
  - **quantity number** (a 2px vertical slide, 140ms);
  - **seat dot filling** on join (160ms);
  - **dialog / sheet enter and exit**;
  - **skeleton → content** fade (150ms).
- **What doesn't:** no page-load choreography, no scroll-triggered fades, no animation for keyboard-initiated actions, never `transition: all`, never `scale(0)`.
- **Reduced motion:** transforms are removed and short opacity fades are kept (`prefers-reduced-motion`; Motion's `MotionConfig reducedMotion="user"`).

## Imagery

- **Restaurant photos:** only `image_url` returned by Swiggy, shown as provided. When it's missing, a typographic fallback tile (initials on kraft) is shown, never a stock photo.
- **Campus Finds:** no photos. These are real reviews of real dishes, and a stock image would misrepresent the dish, so the cards are typographic (dish name in Baloo 2 + punch card).
- **Simulated Campus Drop dishes:** an **illustrative** photo only when the dish name clearly matches a bundled photo (for example "Paneer Roll"), always tagged "Illustrative photo". Otherwise a typographic tile.
- **Bundled photos:** CC-licensed Wikimedia Commons images, resized and self-hosted, with author, licence and source listed in `src/assets/food/credits.json` and shown in Profile → Image credits.
- **Image handling:**
  - fixed aspect ratios (4:3 cards, 16:9 hero) with `width`/`height` set, so loading never shifts the layout;
  - `loading="lazy"` below the fold;
  - a kraft placeholder while loading;
  - an `onError` fallback to the typographic tile.

## Accessibility requirements

- **Contrast:** at least 4.5:1 for text and 3:1 for UI component boundaries and focus rings (see the token table).
- **Focus:** a 2px ink ring with a 2px ground-coloured offset on every interactive element. `outline: none` is never used without a replacement.
- **Semantics:**
  - landmarks (`header`, `nav`, `main`, `footer`), a "Skip to content" link, one `h1` per page, and headings in order;
  - buttons for actions and links for navigation;
  - icon-only controls have `aria-label`, and decorative icons have `aria-hidden`.
- **Forms:**
  - labels on every field and correct `autocomplete`;
  - errors are inline next to the field, and focus moves to the first error on submit;
  - Enter submits; the submit button stays enabled until the request starts, then shows a spinner;
  - paste is never blocked.
- **Async updates:** toasts and inline status use `aria-live="polite"`.
- **Touch:** targets of at least 44×44 and `touch-action: manipulation`.
- **Layout:** no horizontal scroll at 360px. Safe-area insets for the bottom bar.
- **Text:** long dish and restaurant names truncate or wrap without overlapping (`min-w-0`, `line-clamp`).
- **Time:** all times are shown in **Asia/Kolkata** with `Intl.DateTimeFormat`. Countdowns are labelled for screen readers and refresh every second without announcing each tick.

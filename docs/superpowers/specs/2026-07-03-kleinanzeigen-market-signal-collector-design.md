# Kleinanzeigen Market-Signal Collector — Design

- **Date:** 2026-07-03
- **Status:** Draft (design approved, pending spec review)
- **Layer:** 1 of a 4-layer venture (see "Venture context" below)
- **Repo:** `MiladBahariQaragoz/ekbot`, branch `Side`
- **Builds on:** the existing `ek-scraper` fetch/parse/notify code

## Venture context

This project is the first buildable piece of a larger side-business experiment: sourcing
under-priced goods on kleinanzeigen.de and reselling them for a margin. The venture is
deliberately decomposed into four layers so each can be validated before money or effort is
committed to the next:

| Layer | What | Type | Depends on |
| --- | --- | --- | --- |
| 0 — Thesis math | Define what "good buy/sell ratio" means as a number (unit economics) | 1-page doc | — |
| **1 — Market-signal collector** | **Measure price distribution, sell velocity and supply per category; flag under-priced listings** | **Build (this spec)** | Layer 0 metric |
| 2 — Pilot | Do a handful of real flips with small capital; compare actual vs predicted margin | Method + capital | Layer 1 output |
| 3 — Business program | The 1–2 year staged plan: capital gates, KPIs, go/no-go criteria | Doc | Layer 2 results |

This spec covers **Layer 1 only**. Layers 2 and 3 depend on the data this collector produces
and are intentionally out of scope here.

## Problem

The existing `ek-scraper` answers "did a *new* listing appear that matches my search?" It is a
snapshot deduplication tool: it fetches listings, remembers which IDs it has already seen, and
sends a push notification for genuinely new ones. It then prunes anything it no longer sees.

A resale business needs to answer different questions:

1. **Which product categories are worth trading?** — i.e. which have enough price spread,
   fast enough resale, and steady enough supply to make flipping viable.
2. **Which individual live listing is under-priced right now?** — a buy signal to act on.

Neither question is answerable today, because the current tool throws away exactly the
information both require: it does not parse prices to numbers, does not record when a listing
first appeared or disappeared (so it cannot measure how fast things sell), keeps no history,
and computes no per-category statistics.

## Goals

- Measure, per tracked category: price distribution, sell velocity (a proxy for liquidity),
  sell-through rate, and supply.
- Rank categories by a transparent "opportunity score" so the operator can decide where to play.
- Detect and alert on individual under-priced *used, working* listings in real time.
- Reuse the existing fetch/parse/notify code without disturbing the current apartment-alert use.
- Respect kleinanzeigen.de scraping etiquette (the tool must not get the operator's IP blocked).

## Non-goals (this layer)

- No repair/refurbishment workflow (the chosen flip model is pure arbitrage — buy under-priced,
  resell as-is).
- No automated buying, messaging, or listing — the tool surfaces candidates; a human acts.
- No claim that flagged prices are *sale* prices (they are asking prices — see Limitations).
- No business plan, capital model, or KPI framework (those are Layers 0/3).

## Definition of success

Success is defined at four escalating tiers. A tier is only meaningful once the tier below it is
met. Numbers marked *(thesis)* are set in Phase 0 from the unit-economics model. Phase 0 is
complete (see `2026-07-04-phase-0-thesis-math-unit-economics.md`); the values below now reflect
its output and remain operator-tunable from real data.

**Tier 1 — Build correctness (the collector works).**
- Every unit test (price, condition, store, analytics, deals, report) passes.
- On a manual sample of 100 real ads, condition classification is ≥ 95% correct.
- The integrity test proves a failed/suspect fetch never sets `gone_at`.
- A live shadow sweep completes without errors or IP block.

**Tier 2 — Signal validity (the numbers can be trusted).** After a ≥ 4-week shadow run:
- Data integrity: suspect-sweep rate < 5%; `gone_at` events are spread over time, not clustered
  (which would indicate mass false "sold" from a block).
- Coverage: ≥ 8 watchlist categories reach `n_comps ≥ 8`.
- Alert precision (from the `--dry-run` audit): ≥ 60% of flagged candidates are, on manual
  review, genuine comparable *used* listings priced below the used median for no disqualifying
  reason. (Purely a "the filter isn't garbage" bar — not a claim about profit.)

**Tier 3 — Market thesis (the opportunity is real).**
- At least one category clears the *tradeable bar*: `spread ≥ 0.30` *(thesis)* **and**
  `velocity ≤ 14 days` *(thesis)* **and** `supply ≥ 3/week` *(thesis)* **and** `n_comps ≥ 8`,
  with resale prices concentrated in the **~€70–100** viable sub-band (Phase 0).
- If **no** category clears the bar after the shadow run, the market thesis is falsified for the
  chosen domains — stop, or re-scope the watchlist, before spending any money. This is the
  cheapest and most important kill point in the venture.

**Tier 4 — Pilot economics (money actually validates it).** Over the Phase 3 pilot flips:
- Realized net margin per flip (after fees + a realistic time cost) ≥ target *(thesis: ≥ €10 net,
  ~12–15% of resale, Phase 0)* on ≥ 60% of flips.
- Achieved resale price lands within 15% of the collector's predicted used median (i.e. asking
  prices were a usable proxy).
- If realized margins are systematically below prediction, the asking-vs-sold gap is too large —
  recalibrate thresholds or stop, before scaling capital.

## Design decisions

Four decisions frame the whole build. Each was chosen deliberately over the alternatives noted.

1. **Flip model: pure arbitrage.** Buy a used listing priced well below its comparables and
   resell it as-is. Chosen over repair-arbitrage (buy broken → fix → sell) because it needs no
   repair stack, works immediately, and reaches a first signal fastest — matching the venture's
   validate-before-invest sequence. Repair-arbitrage remains a possible future direction but is
   out of scope.

2. **Comparables: condition-filtered.** A listing is only compared against *like* listings.
   The baseline is restricted to **used, working** items; broken and brand-new items are
   excluded from it. Chosen over a naive whole-category median (too noisy — cheap-because-broken
   listings would flood the alerts) and over full variant clustering (tighter, but more build and
   tuning than validation needs right now).

3. **Watchlist focus: electronics the operator knows.** The initial watchlist is ~10–15 searches
   in domains the operator can evaluate at a glance (phones, consoles, GPUs, audio, power tools).
   Standardized models give clean comparables and high liquidity, and the operator can spot
   broken units and scams instantly. The collector itself is category-agnostic; only the seed
   watchlist is opinionated.

4. **v1 output: report + live alerts.** Ship both a ranked category report (the strategic
   "where to play" view) and real-time under-priced-listing push alerts (the operational buy
   signal). Chosen over report-only or alerts-only so the operator can start acting while still
   validating which categories are worth it.

## Architecture

### Reused from `ek-scraper` (unchanged)

- **Fetch + parse:** `scraper.get_soup`, `scraper.get_all_ad_items`,
  `scraper.get_ad_items_from_soup` already yield an `AdItem` with
  `id, url, title, description, location, price` (text), `is_top_ad`, `image_url`.
- **Search configuration:** `config.SearchConfig` (`name`, `url`, `recursive`) — reused verbatim
  as the watchlist entries.
- **Notifications:** the existing `notifications` package (`ConfiguredSendNotifications`, the
  Pushover and ntfy.sh `send_notification` callbacks) — reused to deliver deal alerts.
- **Deployment pattern:** the cron/systemd approach in `DEPLOY.md`.

The existing apartment-alert behavior (the current `run` command and its JSON `DataStore`) is
left entirely intact. The market collector is additive.

### New: a self-contained `market/` module

Each file has one responsibility and is testable in isolation.

| File | Responsibility |
| --- | --- |
| `market/price.py` | Parse price text (`"230 € VB"`, ranges, "Zu verschenken") to a numeric euro value plus a `negotiable` flag. Lifts and generalizes the parser already present in `telegram_bot.py`. |
| `market/condition.py` | Classify each ad as `broken`, `new`, or `used` via curated, word-boundary keyword lists. |
| `market/store.py` | SQLite time-series store: ad lifecycle (`first_seen`, `last_seen`, `gone_at`), price history, alert bookkeeping. |
| `market/sweep.py` | One collection run: fetch each search → parse → classify → upsert store → reconcile disappeared ads → invoke the deal detector. |
| `market/analytics.py` | Per-category statistics (median, spread, velocity, sell-through, supply) and the opportunity score. |
| `market/deals.py` | The under-priced-used detector: given a candidate and its baseline, decide whether to alert; build the alert payload. |
| `market/report.py` | Render the ranked category table to markdown and CSV. |
| CLI | Two new subcommands wired into the existing argparse setup: `market-sweep` (run on a schedule) and `market-report` (generate the report on demand). |

### Why SQLite (the one storage change)

The existing store is a snapshot deduplication file — by design it forgets. Velocity requires
memory: when each ad appeared and when it vanished. SQLite is a single file with no server, sits
comfortably on the existing DigitalOcean host, supports the time-series queries the analytics
need, and loads cleanly into pandas for the report. The market module owns its own `market.db`;
the apartment JSON store is untouched.

### Module dependencies

Dependencies flow one direction; nothing below depends on anything above it. This keeps every
unit testable in isolation.

```
                 config (SearchConfig + market block)
                             │
        ┌────────────────────┼───────────────────────┐
        ▼                    ▼                         ▼
   scraper.*           price.py   condition.py      (reused notifications)
   (fetch/parse)            │          │                     ▲
        │                   └────┬─────┘                     │
        ▼                        ▼                           │
      sweep.py ───────────►  store.py  ◄──────── analytics.py│
        │   (orchestrates)   (SQLite)              │         │
        │                                          ▼         │
        └────────────────► deals.py ───────────────┴─────────┘
                                                    │
                                                    ▼
                                                 report.py
```

- `price.py` and `condition.py` are pure functions over an `AdItem` — no I/O, trivially testable.
- `store.py` is the only module that touches SQLite.
- `sweep.py` orchestrates; it is the only module that touches the network (via reused `scraper.*`).
- `analytics.py` and `deals.py` read from `store.py` and are pure computation given store data.
- `report.py` renders `analytics` output; it never touches the network.

### Key interfaces

Signatures are indicative, not final — they fix the contracts between units.

```python
# price.py
@dataclass
class ParsedPrice:
    value_eur: float | None      # None when unparseable / "Zu verschenken"
    negotiable: bool             # True for "VB"
    raw: str
def parse_price(text: str) -> ParsedPrice: ...

# condition.py
Condition = Literal["broken", "new", "used"]
def classify(ad: AdItem, broken_kw: list[str], new_kw: list[str]) -> Condition: ...

# store.py — context-managed, one transaction per sweep
class MarketStore:
    def begin_sweep(self) -> int: ...                                   # -> sweep_id
    def record_search(self, sweep_id: int, search: str,
                      status: Literal["ok", "failed", "suspect"], n_seen: int) -> None: ...
    def upsert_ad(self, ad: MarketAd, seen_at: datetime) -> bool: ...   # True if newly inserted
    def reconcile_gone(self, search: str, seen_ids: set[str], at: datetime) -> int: ...
    def mark_alerted(self, ad_id: str) -> None: ...
    def used_baseline(self, search: str) -> list[MarketAd]: ...         # live, condition == used
    def gone_used(self, search: str, since: datetime) -> list[MarketAd]: ...

# analytics.py
@dataclass
class CategoryStats:
    search: str
    median: float | None; p25: float | None; p75: float | None
    spread: float | None; velocity_days: float | None
    sell_through: float | None; supply_per_week: float | None
    n_comps: int
    score: float | None          # None when n_comps < min_comps
def category_stats(store: MarketStore, search: str, cfg: MarketConfig) -> CategoryStats: ...
def rank(stats: list[CategoryStats], weights: ScoreWeights) -> list[CategoryStats]: ...

# deals.py
@dataclass
class DealDecision:
    ad: MarketAd
    is_deal: bool
    pct_below_median: float | None
    reason: str                  # human-readable pass/reject reason — drives the audit CSV
def evaluate(ad: MarketAd, stats: CategoryStats, cfg: MarketConfig) -> DealDecision: ...

# sweep.py
async def run_sweep(cfg: Config, *, dry_run: bool = False) -> SweepSummary: ...
```

### Verification affordances (built into the architecture)

Two features exist specifically so each phase can be *verified*, not just assumed to work:

- **`market-sweep --dry-run`** runs the full pipeline — fetch, classify, store, evaluate — but
  fires **no** notifications and sets **no** `alerted` flag. It writes every `DealDecision`
  (flagged *and* rejected, each with its `reason`) to `deals-audit.csv`. This is what makes the
  alert-precision audit in Phase 1/2 possible without spamming the operator.
- **The `sweeps` audit table** records the status and ad count of every `(sweep, search)`,
  making data-integrity checks (suspect-fetch rate, gone-event plausibility) queryable after the
  fact rather than invisible.

## Data model

SQLite, schema-versioned. Two core tables.

### `ads` — one row per listing (its lifecycle)

| Column | Type | Notes |
| --- | --- | --- |
| `ad_id` | TEXT PK | kleinanzeigen ad id |
| `search_name` | TEXT | which watchlist search found it |
| `title` | TEXT | latest seen title |
| `url` | TEXT | listing url |
| `location` | TEXT | |
| `condition` | TEXT | `broken` \| `new` \| `used` (latest classification) |
| `price_eur` | REAL | latest parsed price; NULL if unparseable |
| `negotiable` | INTEGER | 1 if "VB"/negotiable |
| `first_seen` | TEXT (ISO) | first sweep that observed this ad |
| `last_seen` | TEXT (ISO) | most recent sweep that observed it |
| `gone_at` | TEXT (ISO) | set when the ad stops appearing in a *successful* sweep; NULL while live |
| `alerted` | INTEGER | 1 once a deal alert has fired for this ad (prevents repeat pings) |

### `price_history` — price changes over time (append-only)

| Column | Type | Notes |
| --- | --- | --- |
| `ad_id` | TEXT FK | |
| `observed_at` | TEXT (ISO) | sweep timestamp |
| `price_eur` | REAL | parsed price at that sweep |

Derived quantities (never stored, always computed): `days_on_market = gone_at − first_seen`
for gone ads; category medians and the opportunity score at report time.

### `sweeps` — audit of each run (integrity guard)

| Column | Type | Notes |
| --- | --- | --- |
| `sweep_id` | INTEGER PK | |
| `started_at` / `finished_at` | TEXT (ISO) | |
| `search_name` | TEXT | one row per (sweep, search) |
| `status` | TEXT | `ok` \| `failed` \| `suspect` (see error handling) |
| `n_ads_seen` | INTEGER | listings parsed this run |

`gone_at` is only ever reconciled for `(sweep, search)` rows with `status = ok`. This is the
single most important integrity rule in the system (see Error handling).

## Metrics and scoring

All metrics are computed **per category** (one watchlist search = one category) over its
**used, working** ads only (baseline excludes `broken` and `new`). Every metric appears as a
raw column in the report — the score is never a black box.

| Metric | Definition |
| --- | --- |
| `median`, `p25`, `p75` | percentiles of live used asking prices |
| `spread` | `(p75 − p25) / median` — how much price room exists to find a deal |
| `velocity` | median `days_on_market` of *gone* used ads over the trailing `velocity_window_days`; lower = sells faster |
| `sell_through` | share of used ads first seen in the trailing `sellthrough_window_days` that are now gone within that window — a liquidity measure |
| `supply` | new used ads per week (rate of `first_seen`) |
| `n_comps` | size of the used baseline; a trust gate, not scored |

### Opportunity score

Each of the three scored components is min-max normalized to `[0, 1]` **across the currently
tracked categories**, then combined:

```
velocity_fast = normalized(1 / velocity)      # faster resale scores higher
score = 0.45 * spread_n
      + 0.35 * velocity_fast_n
      + 0.20 * supply_n
```

Weights live in config. Rationale: for pure arbitrage, price room (`spread`) is the direct
profit lever and weighted highest; fast resale (`velocity`) recycles capital and limits holding
risk; steady `supply` determines how often a shot appears. Categories with `n_comps < min_comps`
are shown in the report but marked "insufficient data" and excluded from normalization.

## Deal detector

On each sweep, for every ad **first seen on that sweep**, an alert fires only if **all** hold:

1. `condition == used` (no broken keywords, no new keywords).
2. `n_comps >= min_comps` (default 8) — the baseline is large enough to trust the median.
3. `price_eur <= median * (1 - underprice_threshold)` (default 0.35 → at least 35% below; Phase 0).
4. `price_eur >= median * scam_floor` (default 0.15) — rejects absurd lows, typos, and
   "Zu verschenken" (which parses to 0 and is excluded anyway).
5. The ad has not already been alerted (`alerted == 0`), so re-sweeps never re-ping.

The alert reuses the existing notification callbacks. Example message:

> 📱 Under-priced **iPhone 11 128GB** — **120 €**, 48% below used median (230 €), n=14 comps → *link*

The payload mirrors the existing `Result` shape (title, message, url) so it flows through
`ConfiguredSendNotifications` unchanged.

## Configuration

The existing config file gains one `market` block. The `searches` and `notifications` blocks are
reused as-is. All thresholds are defaults the operator tunes from real data.

```json
{
  "searches": [ /* existing shape: name, url, recursive */ ],
  "notifications": { /* existing Pushover / ntfy.sh blocks */ },
  "market": {
    "store_path": "market.db",
    "report_path": "market-report.md",
    "broken_keywords": ["defekt", "bastler", "ersatzteil", "kaputt", "für teile", "glasbruch", "wasserschaden"],
    "new_keywords": ["neu", "ovp", "versiegelt", "originalverpackt"],
    "underprice_threshold": 0.35,
    "scam_floor": 0.15,
    "min_comps": 8,
    "sellthrough_window_days": 14,
    "velocity_window_days": 30,
    "score_weights": { "spread": 0.45, "velocity": 0.35, "supply": 0.20 },
    "sweep_min_delay_seconds": 5,
    "sweep_max_delay_seconds": 20,
    "max_pages_per_search": 20
  }
}
```

Keyword lists are matched case-insensitively with word boundaries (see the classifier trap in
Error handling).

## Sweep flow

`market-sweep` performs, in order:

1. Load config; open `market.db`; open a new `sweeps` audit row.
2. For each search in the watchlist (with a randomized delay between searches):
   a. Fetch and parse live ads via the reused scraper functions.
   b. Parse each price to euros (`price.py`); classify each ad (`condition.py`).
   c. Upsert into `ads`: new `ad_id` → insert with `first_seen = now`; existing → update
      `last_seen = now`, append to `price_history` if the price changed.
   d. Mark the `(sweep, search)` audit row `ok` and record `n_ads_seen`.
   e. **Reconcile disappearances** — only if the row is `ok`: any live `ads` row for this
      `search_name` not seen this sweep gets `gone_at = now`.
   f. Run the deal detector over ads first seen this sweep; fire alerts; set `alerted = 1`.
3. Close the audit row; commit the transaction.

`market-report` is independent: it reads `market.db`, computes analytics, and writes the ranked
markdown + CSV report. It never touches the network.

## Error handling and data integrity

The core risk is not crashes — it is *silently poisoned data* that makes the operator trust bad
numbers. The rules below exist to prevent that.

1. **Never mark ads gone on a failed or suspect fetch.** If a search errors (IP block, timeout,
   non-HTML — the existing `UnexpectedHTMLResponse`), its audit status is `failed` and no
   `gone_at` reconciliation happens for it. If a search that returned many ads last sweep
   suddenly returns zero, its status is `suspect` and reconciliation is likewise skipped and
   logged. Without this rule, a single block would mark an entire category "sold" and corrupt
   velocity and sell-through.

2. **Respect the site (avoid IP blocks).** Randomized delay between searches
   (`sweep_min_delay_seconds`..`sweep_max_delay_seconds`), cap pages per recursive search
   (`max_pages_per_search`), reuse the real browser `User-Agent` already set in `scraper.py`,
   and apply exponential backoff on `UnexpectedHTMLResponse`. A blocked sweep aborts cleanly
   without corrupting the store. Cron cadence is 6–12h, not minutes.

3. **Repost churn (documented bias).** A seller who deletes and reposts creates a new `ad_id`:
   the old row looks like a fast sale and the new one resets the clock, so velocity is biased
   optimistically and supply upward. v1 documents this; v2 may fuzzy-link reposts by
   `normalized(title) + price + location`.

4. **Asking prices, not sale prices.** Every price is an *asking* price, and "VB" means
   negotiable. The `negotiable` flag is stored, but the collector only ever claims to find
   *candidates*; real achieved margins are validated in the Layer 2 pilot.

5. **Thin categories.** `n_comps < min_comps` → no alerts and a grayed "insufficient data" report
   row. Prevents acting on an untrustworthy median.

6. **Classifier trap.** `"neu"` must not match `"neuwertig"` or `"erneuert"`. Classification uses
   word-boundary regex over curated terms, never substring containment.

7. **Unparseable prices** are stored as NULL, excluded from all statistics, and never crash a
   sweep.

8. **Idempotent sweeps.** Re-running a sweep upserts by `ad_id` and does not double-count;
   the whole run is one transaction so a mid-sweep crash leaves the store consistent.

## Testing strategy

Tests are written first (test-driven), and no test hits the live network — parsing and sweep
tests run against saved kleinanzeigen HTML fixtures.

- **`price.py`** — an input/output table: `"230 € VB"` → `(230.0, negotiable=True)`, price
  ranges, `"1.250 €"` → `1250.0`, "Zu verschenken" → excluded, garbage → `None`.
- **`condition.py`** — broken/new/used keyword hits including case, umlauts, and the word-boundary
  negatives (`"neuwertig"`, `"erneuert"` must not classify as `new`).
- **`store.py`** — two consecutive fixture sweeps assert the new/updated/gone transitions;
  a dedicated test asserts that a `failed`/`suspect` fetch does **not** set `gone_at`; a
  re-run asserts idempotency.
- **`analytics.py`** — fixture ads assert each metric (median, spread, velocity, sell-through,
  supply) and the normalized score math, including the `n_comps` exclusion.
- **`deals.py`** — a candidate/baseline matrix asserts every alert gate: threshold, scam floor,
  `min_comps`, freshness, and once-per-ad.
- **`report.py`** — a snapshot test of the rendered markdown/CSV table.

## Deployment

Reuse the `DEPLOY.md` cron/systemd pattern on the existing DigitalOcean host:

- `market-sweep` on a 6–12h schedule (respects the IP-block constraint).
- `market-report` weekly, or run manually whenever a fresh strategic view is wanted.

## Phased validation and verification plan

The venture is staged so that each phase costs almost nothing until the previous one has proven
itself. Every phase has a measurable exit criterion, an explicit verification method, a capped
cost, and a gate decision. If a gate fails, the venture stops having spent only the (near-zero)
cost of the phases before it — that is the entire point of the staging.

### Phase 0 — Thesis math (no code, no money)

- **Objective:** turn "good buy/sell ratio" into numbers.
- **Work:** write the one-page unit-economics model — target buy price, resale price, platform
  and payment fees, packaging/shipping, a realistic per-flip time cost, and from those the
  minimum viable spread, target net margin/flip, capital tied up per cycle, and break-even flip
  count. Derive the collector's thresholds from this model rather than guessing:
  `underprice_threshold`, the tradeable-bar values (`spread`, `velocity`, `supply`), and the
  Tier-4 target margin all trace back to it.
- **Exit criteria:** an internally consistent model showing a plausible margin exists on paper,
  and a concrete value for every *(thesis)* threshold used elsewhere in this spec.
- **Verification:** self-check the arithmetic; sanity-check assumed prices against a handful of
  real listings.
- **Capital at risk:** €0.
- **Gate:** margin plausible on paper → build. Not plausible → stop here.

### Phase 1 — Build the collector (TDD, no money)

Built and verified in four sub-milestones, each gated on its own tests before the next starts.

| Sub-milestone | Exit criteria | Verification |
| --- | --- | --- |
| 1a — `price.py` + `condition.py` | unit tests green; ≥ 95% correct condition on a 100-ad manual sample | fixture tests + manual audit sheet |
| 1b — `store.py` + `sweep.py` | new/updated/gone transitions correct; **failed/suspect fetch never sets `gone_at`**; idempotent re-run | two-sweep fixture tests + the integrity test |
| 1c — `analytics.py` + `report.py` | every metric + score matches hand-computed fixtures | fixture math tests + eyeball first real report |
| 1d — `deals.py` + alerts | every alert gate enforced (threshold, floor, min_comps, freshness, once-per-ad) | gate matrix tests + a `--dry-run` pass on live data |

- **Exit criteria (phase):** Definition-of-Success **Tier 1** met.
- **Verification:** full test suite green in CI; one clean live shadow sweep.
- **Capital at risk:** €0 (development time only).
- **Gate:** Tier 1 met → start the shadow run. Persistent IP blocks or unfixable parsing → stop.

### Phase 2 — Shadow run / market validation (run it, still no money)

- **Objective:** find out whether a tradeable market exists — the make-or-break question.
- **Work:** run `market-sweep` on the ~10–15-search electronics watchlist every 6–12h for
  ≥ 4 weeks. Run `market-report` weekly. Keep a manual audit log of ≥ 20 dry-run candidates
  (labelled real deal / not, with the reason).
- **Exit criteria:** Definition-of-Success **Tier 2 and Tier 3** met — trustworthy data, and at
  least one category clears the tradeable bar.
- **Verification:** the weekly report + the audit log + integrity queries over the `sweeps` table
  (suspect rate, gone-event distribution).
- **Capital at risk:** €0 (compute only).
- **Gate:** ≥ 1 tradeable category with acceptable alert precision → pilot. No tradeable category
  → **stop or re-scope the watchlist** (cheapest kill point). Data looks corrupt → fix Phase 1
  and re-run.

### Phase 3 — Pilot (small capital, Layer 2)

- **Objective:** validate that paper spread becomes real margin.
- **Work:** act on alerts in the winning category/categories. Cap total capital at a small,
  pre-set amount *(thesis; e.g. €300–€500)* across a pre-set number of flips *(e.g. 5–10)*.
  Maintain a flip ledger: predicted (collector median, expected margin) vs actual (buy price,
  sale price, fees, days held, hours spent) for every item.
- **Exit criteria:** Definition-of-Success **Tier 4** met.
- **Verification:** the flip ledger — predicted vs actual per item, aggregated.
- **Capital at risk:** the pre-set pilot cap, and only that.
- **Gate:** Tier 4 met → write the Layer 3 program and scale in stages. Margins systematically
  below prediction → recalibrate thresholds and re-pilot once, or stop.

### Phase 4 — Business program (Layer 3, staged scaling)

- **Objective:** run it like a business with capital gates.
- **Work:** the 1–2 year staged plan — capital tranches released only when the prior tranche hits
  its KPI, a monthly review cadence, and explicit go/expand/exit criteria per tranche.
- **Exit criteria:** a documented program with per-tranche KPI gates.
- **Verification:** monthly KPI review against the ledger.
- **Capital at risk:** staged and KPI-gated; never a lump sum.
- **Gate:** each tranche's KPI gates continuation; a missed gate pauses or exits before the next
  tranche is committed.

### Kill-switch summary

| Gate | Fails if… | Cost sunk if it fails here |
| --- | --- | --- |
| Phase 0 | no plausible paper margin | ~a day of thinking |
| Phase 1 | can't build/parse reliably | development time |
| Phase 2 | no tradeable category / bad data | compute only |
| Phase 3 | paper margin ≠ real margin | the small pilot cap |
| Phase 4 | a tranche misses its KPI | only the committed tranche |

## Known limitations

- **"Gone" ≠ "sold."** A disappeared ad may have been delisted rather than sold. Velocity and
  sell-through are liquidity *proxies*, not confirmed sales.
- **Asking-price basis.** All spread and under-pricing math is over asking prices; achieved sale
  prices (especially with "VB") are unknown until the pilot.
- **Repost churn** biases velocity optimistically and supply upward (see Error handling #3).
- **Velocity resolution** is bounded by sweep cadence: a 12h cycle resolves days-on-market to
  ~half a day, which is adequate for day-scale velocity.

## Out of scope / future (v2+)

- Repair-arbitrage model (broken → fix → sell) with a broken→working gap score.
- Variant clustering for tighter comparables.
- Fuzzy repost linking.
- Any automated buying, messaging, or relisting.
- The Layer 2 pilot method and the Layer 3 business program.

## Open questions

- Exact seed watchlist URLs (the operator will supply ~10–15 electronics searches at build time).
- Whether the report should also emit a small per-category price-history chart, or stay tabular
  for v1 (leaning tabular).

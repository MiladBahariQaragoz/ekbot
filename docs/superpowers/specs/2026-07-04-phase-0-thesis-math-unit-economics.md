# Phase 0 — Thesis Math (Unit-Economics Model)

- **Date:** 2026-07-04
- **Status:** Draft (Layer 0 deliverable)
- **Layer:** 0 of 4 (see the Layer-1 design spec for venture context)
- **Feeds:** every *(thesis)* threshold in
  `2026-07-03-kleinanzeigen-market-signal-collector-design.md`
- **Gate:** margin plausible on paper → build Layer 1. Not plausible → stop here.

## Purpose

Turn "good buy/sell ratio" into numbers. This one-pager builds a per-flip unit-economics model
from stated assumptions, then derives a concrete value for **every** threshold the Layer-1
collector needs: `underprice_threshold`, the tradeable-bar values (`spread`, `velocity`,
`supply`), and the Tier-4 target margin. Nothing downstream should invent these numbers — they
trace back to here.

## Operating assumptions (the inputs, chosen 2026-07-04)

| Input | Value | Source |
| --- | --- | --- |
| Resale channel | Kleinanzeigen, local cash pickup | operator |
| Platform fee | 0 % (private listing) | Kleinanzeigen private terms |
| Payment fee | €0 (cash) | cash handover |
| Shipping / packaging | €0 (local pickup + handover) | local-only channel |
| Target price band | €30–100 (used resale price) | operator |
| Time cost | €10 / hour | operator (hobby-rate) |

These are **planning anchors**, not measured facts. Phase 0's verification step is to spot-check
the assumed resale prices against a handful of real live listings before trusting the output; the
operator confirms the anchors at build time.

## The cost stack (per flip)

Because the channel is local cash, the usual killers — platform fees, payment fees, shipping —
are all €0. What remains is **time and travel**, which are fixed per flip and do *not* shrink
with a cheaper item. This is the whole story of the low band.

| Cost | Estimate | Basis |
| --- | --- | --- |
| Sourcing / messaging / arranging | 0.25 h | evaluate ad, message seller, agree pickup |
| Pickup round trip | 0.50 h | local drive, batched where possible |
| Test / clean / photograph | 0.25 h | verify working, list-ready |
| Listing + buyer handling + handover | 0.75 h | write ad, answer buyers, meet buyer |
| **Time per flip** | **~1.0 h effective** | above, after batching pickups on one trip |
| Time cost | **€10** | 1.0 h × €10/h |
| Fuel / vehicle wear | **€3** | two short local round trips |
| Consumables (cleaning, bag) | **€1** | |
| **Fixed cost per flip `C`** | **≈ €14** | time + fuel + consumables |

A "VB" (negotiable) resale is expected to close **~5 % below** the asking price the operator
lists at. This is modeled as a haircut `h = 0.05` on the achieved sell price, not as a cost.

## Net-margin formula

Let `S` = resale price (the used median the collector reports), and `t` = the discount the buy
listing sits below that median (`underprice_threshold`). Then buy price `B = S·(1 − t)`, and:

```
net = S·(1 − h) − B − C
    = S·(1 − h) − S·(1 − t) − C
    = S·(t − h) − C
```

With `h = 0.05` and `C = €14`:  **`net = S·(t − 0.05) − 14`**.

Note `net` is profit **after** the operator's time is already paid at €10/h. A `net > 0` flip
means the hour was paid *and* something was left over.

## Sensitivity: net margin per flip (€)

`net = S·(t − 0.05) − 14`, across the price band and candidate discounts:

| Resale `S` | t = 0.25 | t = 0.30 | t = 0.35 | t = 0.40 |
| --- | --- | --- | --- | --- |
| €40 | −6 | −4 | −2 | 0 |
| €60 | −2 | +1 | +4 | +7 |
| €80 | +2 | +6 | **+10** | +14 |
| €100 | +6 | +11 | **+16** | +21 |

**What the table says.**

- Below ~€60 resale, a flip barely pays for its own hour — the fixed €14 cost eats the whole
  spread. Sub-€50 items are **not viable** once time is counted honestly.
- The money in the "low" band lives at its **top (~€70–100)**. Recommendation: bias the seed
  watchlist and the buy trigger toward that sub-band.
- A **~35 % discount** is the point where an €80 item clears ~€10 net — a modest but real profit
  on top of paid time.

## Derived thresholds (the model's output)

Each value below replaces a *(thesis)* placeholder in the Layer-1 spec. All remain
operator-tunable from real data; these are the defensible starting points.

| Threshold | Model value | Spec default | Why |
| --- | --- | --- | --- |
| `underprice_threshold` | **0.35** | 0.30 | From `net ≥ €10` target on an €80 item: `t ≥ h + (C + target)/S = 0.05 + 24/80 = 0.35`. Raised above the 0.30 default to protect thin low-band margins. |
| `spread` (tradeable bar) | **0.30** | 0.25 | A category can only *produce* a 35 %-below listing if its price range is at least that wide. Require IQR/median ≥ 0.30 so the lower tail can reach the discount; deals live below p25. |
| `velocity` (tradeable bar) | **≤ 14 days** | 14 | Keep. At ~€60 capital/slot, 14 days ≈ 26 cycles/yr/slot; faster is better but 14 caps holding risk on cheap goods. Tighten to 10 if capital slots are scarce. |
| `supply` (tradeable bar) | **≥ 3 / week** | 3 | Keep as a per-category floor (median stays fresh, occasional deals appear). Aggregate supply across the 10–15-search watchlist is what actually feeds the pilot. |
| Tier-4 target margin | **≥ €10 net / flip (~12–15 % of `S`)**, on ≥ 60 % of flips | *(thesis)* | The base-case profit above already-paid time. Below this, the effort isn't worth more than the €10/h wage it already books. |

## Capital and cycle economics

- **Capital per cycle:** `B = S·(1 − t)` ≈ €80 × 0.65 ≈ **€52** tied up per active flip (~€45–65
  across the target sub-band).
- **Cycle time:** ~14 days (velocity bar) → **~26 cycles/year** per capital slot.
- **Annual yield per slot (illustrative):** €10 net × 26 ≈ **€260/yr** on ~€52 working capital —
  attractive as a *rate*, tiny in *absolute* terms. This is a signal-validation exercise, not an
  income yet; scale (more slots) is a Layer 3 question.

## Break-even

Fixed setup cost is ≈ €0: the collector reuses existing tooling and needs no capital equipment.
Break-even is therefore **per-flip**, not amortized over a big upfront outlay:

- A flip breaks even when `S·(t − 0.05) ≥ 14`, i.e. `t ≥ 0.05 + 14/S`. For €80 that's `t ≥ 0.225`.
- The chosen `underprice_threshold = 0.35` sits comfortably above break-even at every viable
  price point — the safety margin absorbs a bad test, a no-show, or a €5 haggle surprise.
- **Pilot break-even:** the Phase 3 pilot of 5–10 flips at ~€10 net yields ~€50–100. Its purpose
  is to *validate* that paper spread becomes real margin — not to profit. One flip that goes
  negative (dead item, misjudged condition) wipes ~1–2 good flips, so condition-classification
  accuracy is the pilot's real risk, not price.

## Gate decision

**Margin is plausible on paper — proceed to build Layer 1 — with two conditions.**

1. **Constrain the band.** Restrict the seed watchlist / buy trigger to **~€70–100** used-resale
   items. The €30–60 end does not survive an honest €10/h time charge.
2. **Hold the discount high.** Ship `underprice_threshold = 0.35`, not 0.30. At the low band the
   fixed-cost drag demands the extra room.

If, at Phase 2, real categories in the €70–100 band cannot produce 35 %-below listings at `spread
≥ 0.30` with `n_comps ≥ 8`, the thesis is falsified for this band — re-scope upward (mid band,
€100–300) or stop. That is the intended cheap kill point.

## Assumptions to revisit (what would change the numbers)

- **Time per flip.** The single biggest lever. If batching pickups pushes effective time below
  1.0 h, the whole low band opens up; if it's really 1.5–2 h, sub-€80 flips die entirely.
- **Haggle haircut `h`.** Modeled at 5 %. If "VB" buyers routinely knock 10–15 % off, raise `h`
  and `underprice_threshold` rises with it.
- **Time rate.** At €20/h (the "realistic wage" option), `C ≈ €24` and the viable floor moves up
  to ~€100 resale — effectively forcing the mid band. Re-run this sheet if the rate changes.
- **Price band.** Moving to mid band (€100–300) roughly triples absolute €/flip and makes the
  fixed cost negligible, at the cost of more capital per slot and slower categories. The model
  structure is unchanged; only `S` and `C`'s relative weight move.

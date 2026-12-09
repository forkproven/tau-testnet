# Item 1 — Split arithmetic of COMPOSITION_CLAUSE_V2 (Tau B01, lab 2026-12-08)

Lab only, local. Nothing posted, pushed, or emailed.
Raw facts: `item1-facts.json` (engine outputs per case),
`item1-legcheck.json` (downstream `legs_from_outputs` effect).
Driver: `item1_driver.py`. Engine: native Tau (tau-lang
build-Release nanobind, CPython 3.14) via `venv314-twonode`,
tree `b01-f2f3-run/tree`; clause seeded exactly as the native
suites seed it (canonical text, `apply_rules_update=True`) and
stepped with the production input map
(`consensus.payouts.payout_values`, trigger kind 1 = arrival).

## 1. Source determination: the form is single-product, in percent

From `item1-texts.json` (canonical clause, arrival case i30 = 1):

- o21 = `((i1 * {#x000046}) / {#x000064})` in bv[24] — 70 / 100
- o23 = `((i1 * {#x000014}) / {#x000064})` in bv[24] — 20 / 100 (held leg, index o24 = 255)
- o25 = `((i1 * {#x00000a}) / {#x000064})` in bv[24] — 10 / 100 (collaborator, index o26 = 1)

That is the **single-product form** `(amount × share) / divisor`
computed entirely in bv[24]. There is no decomposition and no cap.
It differs from the marox-cited form only in constants: ours is
percent (/100, shares 70/20/10), his was basis points (/10000).
The wrap condition is the same shape: the product is reduced
mod 2^24 = 16,777,216 **before** the division, so a leg is wrong
as soon as `amount × share ≥ 16,777,216`:

| leg | share | first wrong amount | at that amount |
|---|---|---|---|
| o21 (70%, owner free) | 70 | **239,675** | product 16,777,250 → mod 34 → leg **0** (correct: 167,772) |
| o23 (20%, held) | 20 | **838,861** | product 16,777,220 → mod 4 → leg **0** (correct: 167,772) |
| o25 (10%, collaborator) | 10 | **1,677,722** | product 16,777,220 → mod 4 → leg **0** (correct: 167,772) |

The locked percentage-route template
(`TEMPLATE_PERCENTAGE_ROUTE_CLAUSE`, o21 = `(i1 * 20) / 100`,
bv[24]) is the same form and wraps at amount ≥ 838,861.

## 2. Boundary regression on the real engine (measured)

All rows are the interpreter's own outputs (o21/o23/o25),
`item1-facts.json`. "Expected" is unbounded floor math
`amount × share // 100`.

| amount | leg70 | leg20 (held) | leg10 | sum legs | residual (amount − sum) | floor-correct? |
|---:|---:|---:|---:|---:|---:|:--|
| 0 | 0 | 0 | 0 | 0 | 0 | yes |
| 1 | 0 | 0 | 0 | 0 | 1 | yes (all floor to 0) |
| 99 | 69 | 19 | 9 | 97 | 2 | yes |
| 100 | 70 | 20 | 10 | 100 | 0 | yes |
| 101 | 70 | 20 | 10 | 100 | 1 | yes |
| 2,000 | 1,400 | 400 | 200 | 2,000 | 0 | yes (the trace case) |
| 8,388 | 5,871 | 1,677 | 838 | 8,386 | 2 | yes |
| 8,389 | 5,872 | 1,677 | 838 | 8,387 | 2 | yes |
| 8,390 | 5,873 | 1,678 | 839 | 8,390 | 0 | yes |
| 10,000 | 7,000 | 2,000 | 1,000 | 10,000 | 0 | yes |
| 100,000 | 70,000 | 20,000 | 10,000 | 100,000 | 0 | yes |
| 239,674 | 167,771 | 47,934 | 23,967 | 239,672 | 2 | yes — last fully correct amount |
| **239,675** | **0** | 47,935 | 23,967 | 71,902 | **167,773** | **NO — leg70 wrapped to 0** |
| 239,676 | 1 | 47,935 | 23,967 | 71,903 | 167,773 | NO |
| 300,000 | **42,227** | 60,000 | 30,000 | 132,227 | 167,773 | NO — leg70 should be 210,000 |
| 838,860 | 83,885 | 167,772 | 83,886 | 335,543 | 503,317 | NO (leg70 already wrapped; leg20 still correct) |
| **838,861** | 83,886 | **0** | 83,886 | 167,772 | **671,089** | **NO — held leg wrapped to 0** |
| 838,862 | 83,886 | 0 | 83,886 | 167,772 | 671,090 | NO |
| 1,677,721 | 167,771 | 167,772 | 167,772 | 503,315 | 1,174,406 | NO (leg70/leg20 wrapped, leg10 still correct) |
| **1,677,722** | **0** | **0** | **0** | 0 | **1,677,722** | **NO — all three legs 0** |
| 16,777,215 (bv[24] max) | 167,771 | 167,771 | 167,772 | 503,314 | **16,273,901** | NO — only 3.0% of the amount is allocated |

The marox bps boundary (8,388 / 8,389) does **not** bite our
clause: at percent scale those amounts are far below every wrap
threshold, and the engine returns the correct 1,677 held leg for
both. Our first failure is at 239,675, on the 70% leg.

## 3. Conservation / remainder

The clause defines no explicit remainder leg. In the arrival
path the owner is credited the gross and debited the leg total
(`engine.py`: `staged_writes[owner] = balance − a_total`), so
`sum legs + residual = amount` holds by construction at the
balance level — the residual simply stays with the owner,
unallocated. Below the wrap thresholds the residual is pure
flooring dust (0–2 in every measured case: at most 1 per floored
leg). Above a threshold the residual explodes (167,773 at
239,675; 16,273,901 of 16,777,215 at the bv[24] maximum): the
split silently stops allocating the money.

Downstream effect, measured through the real
`legs_from_outputs` (`item1-legcheck.json`):

- A leg that wraps to **exactly 0** (239,675; 838,861;
  1,677,722) raises `PayoutShapeError: a leg amount must be
  positive` → `_step_triggered_payout` returns None → **the
  whole arrival settlement settles nothing** (the credit stands,
  no split, no settlement recorded). Fail-closed, but the rule
  silently never fires for such amounts.
- A leg that wraps to a **positive wrong value** (300,000 →
  leg70 = 42,227 instead of 210,000) passes every check and
  **settles at the wrong amounts**.

## 4. Reachability bound (install caps)

`check_execution` rejects a settlement whose leg total exceeds
the install's `max_per_execution` / `max_per_period`. The
composition trace installs with caps of 10,000 / 10,000, and at
amount 10,000 the split is exact — so under the trace's own caps
the wrap region is unreachable. But the caps are install
parameters, not clause constants: `validate_payout_shape` bounds
them only by `max_per_execution > 0` and
`max_per_period ≥ max_per_execution` — no upper bound. An
install with caps ≥ 239,675 exposes the wrap fully.

## Verdict — Item 1

**The flaw is ours too.** COMPOSITION_CLAUSE_V2's split is the
single-product form in bv[24] — the same construction as the
marox-cited case, in percent (/100) instead of basis points
(/10000). Measured on the real engine: correct up to amount
239,674; the 70% leg wraps at 239,675 (to 0 → whole settlement
aborted by the leg-positivity check), the held 20% leg wraps at
838,861, the 10% leg at 1,677,722, and at the bv[24] maximum
input only 503,314 of 16,777,215 is allocated. It is not a
decomposed or capped form. The only mitigation in the shipped
trace is incidental: its 10,000 install caps keep amounts below
every threshold.

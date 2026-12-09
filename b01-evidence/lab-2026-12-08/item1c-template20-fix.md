# Item 1c — Decomposed form of the locked 20% template: PROVEN on the real engine (Tau B01, lab 2026-12-08)

Lab only, local. Nothing posted, pushed, or emailed.
Fix run for the one gap Item 1b left open
(`item1b-decomposed-fix.md` §6): the locked percentage-route
template (`TEMPLATE_PERCENTAGE_ROUTE_CLAUSE` in the tree's
`consensus/payouts.py`, 20/100, single leg o21) still used
the single-product form `((i1 × 20) / 100)` in bv[24] and
still wrapped from amount 838,861. This run applies the
same decomposition as Item 1b to the template text and steps
it on the **same native engine, same tree, same seeding and
stepping path** as `item1b_driver.py` (driver
`item1c_driver.py`; clause texts `item1c-texts.json`; facts
`item1c-boundary-old.json`, `item1c-boundary-new.json`,
`item1c-regression-old.json`, `item1c-regression-new.json`,
`item1c-compare.json`).

## 1. The decomposed form

Only the template's one leg term changes; the rest of the
text is byte-identical (the replacement asserts the original
term occurs exactly once). For share 20 and divisor 100,
with q = i1 / 100 and r = i1 − 100·q:

```
leg = (q × 20) + ((r × 20) / 100)
```

Intermediate bounds over the whole bv[24] input domain
(i1 ≤ 16,777,215): q ≤ 167,772; q × 100 ≤ 16,777,200
(< 2^24 by 16); q × 20 ≤ 3,355,440; r ≤ 99; r × 20 ≤ 1,980.
**No intermediate reaches 2^24.** In unbounded math
q·20 + floor(r·20/100) is exactly floor(i1·20/100) — the
same function, computed without the wrap.

## 2. Boundary matrix — measured

All rows are the interpreter's own output (o21), stepped
with the production input map (`payout_values`, trigger
kind 1 = arrival), with a `legs_from_outputs` check per row.

| amount | old leg | new leg | exact floor | old downstream | new downstream |
|---:|---:|---:|---:|:--|:--|
| 0 | 0 | 0 | 0 | PayoutShapeError (leg 0) | PayoutShapeError (leg 0) — dust behaviour unchanged |
| 1 | 0 | 0 | 0 | PayoutShapeError (leg 0) | PayoutShapeError (leg 0) — unchanged |
| 99 | 19 | 19 | 19 | leg 19 | leg 19 |
| 100 | 20 | 20 | 20 | leg 20 | leg 20 |
| 101 | 20 | 20 | 20 | leg 20 | leg 20 |
| 10,000 | 2,000 | 2,000 | 2,000 | leg 2,000 | leg 2,000 |
| 300,000 | 60,000 | 60,000 | 60,000 | leg 60,000 | leg 60,000 |
| 838,860 | 167,772 | 167,772 | 167,772 | leg 167,772 — last amount the old form had right | leg 167,772 |
| **838,861** | **0** | **167,772** | 167,772 | **PayoutShapeError → the route settles nothing** | leg 167,772 |
| 838,862 | 0 | 167,772 | 167,772 | PayoutShapeError → settles nothing | leg 167,772 |
| **1,677,722** | **0** | **335,544** | 335,544 | **PayoutShapeError → settles nothing** | leg 335,544 |
| **16,777,215** (bv[24] max) | **167,771** | **3,355,443** | 3,355,443 | leg 167,771 — settles, at ~5% of the correct route | leg 3,355,443 |

The old form's failure shape on this template: from
838,861 the product `amount × 20` reduced mod 2^24 lands
below 100 across a wide band, so the leg floors to exactly
0 and the leg-positivity check aborts the whole route
settlement; at the domain maximum the wrapped product
happens to stay positive (16,777,196 → leg 167,771), so the
route settles at a silently wrong amount. The new form is
exact at every row, and returns the leg through
`legs_from_outputs` at all three former abort points.

## 3. Regression against the old form, ≤ 10,000

Both forms stepped on the same engine path over **1,401
amounts**: every amount 0..1,000, plus a deterministic
sample of 400 in 1,001..10,000 (seed 20261208, identical
list for both forms — the same protocol as Item 1b).
Compared per amount: leg (o21), leg count (o20), verdict
(o37), recipient index (o22).

**Result: 0 differing amounts.** Both forms also match
unbounded floor math on all 1,401 amounts
(`item1c-compare.json`). Nothing in the range the shipped
trace has ever exercised changes.

## 4. Screen figures (same counters as the item-4 setup)

Measured with `consensus.rule_offers` (`clause_body_v1`,
`clause_comparison_count`) on both texts:

| figure | old template | decomposed template |
|---|---:|---:|
| bytes | 164 | **294** |
| comparisons | 3 | **3** (unchanged) |

## 5. Scope, stated exactly

- Proven for `TEMPLATE_PERCENTAGE_ROUTE_CLAUSE` — the
  locked 20% percentage-route template, the last
  single-product split text named in Item 1 / Item 1b.
  Together with Item 1b, every split form in the design
  now has a decomposed variant proven exact over the full
  bv[24] domain on the real engine.
- The proof is at the clause-evaluation level (the Item 1 /
  Item 1b path), plus the production `legs_from_outputs`
  read of the outputs — the same level as Item 1b.
- The template as shipped in the tree is **not** modified
  by this run; the decomposed text lives in
  `item1c-texts.json` as the proven replacement candidate,
  exactly as Item 1b handled the composition clause.

## Verdict — Item 1c

**TERBUKTI.** The decomposed template form is exact against
unbounded floor math at every boundary amount in the
bv[24] domain — including the 838,861 wrap point, where
the shipped form's leg collapses to 0 and the route
settles nothing, and the maximum input, where the shipped
form routes 167,771 of the correct 3,355,443. It is
leg-for-leg identical to the shipped form on all 1,401
amounts in the previously safe range ≤ 10,000, at a cost
of +130 bytes and zero added comparisons. The Item 1 /
Item 1b template gap is closed.

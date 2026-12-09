# Item 1b — Decomposed split form: PROVEN on the real engine (Tau B01, lab 2026-12-08)

Lab only, local. Nothing posted, pushed, or emailed.
Fix run for the Item 1 verdict (`item1-split-arithmetic.md`):
the stage-1 composition clause's arrival legs wrapped in
bv[24] from amount 239,675 because each leg was a single
product `((i1 × share) / 100)`. This run implements the
decomposed form in the clause text itself and steps it on
the **same native engine, same tree, same seeding and
stepping path** as `item1_driver.py` (driver
`item1b_driver.py`; clause texts `item1b-texts.json`; facts
`item1b-boundary-new.json`, `item1b-regression-old.json`,
`item1b-regression-new.json`, `item1b-compare.json`; screen
figures `item1b-measure-facts.json` via
`item1b_measure.py`).

## 1. The decomposed form

Only the three leg terms of the arrival branch (i30 = 1)
change; the rest of the clause is byte-identical to the
canonical text (the replacement asserts each original term
occurs exactly once). For share s and divisor 100, with
q = i1 / 100 and r = i1 − 100·q:

```
leg = (q × s) + ((r × s) / 100)
```

Intermediate bounds over the whole bv[24] input domain
(i1 ≤ 16,777,215): q ≤ 167,772; q × 100 ≤ 16,777,200
(< 2^24 by 16); q × s ≤ 11,744,040 (s = 70); r ≤ 99;
r × s ≤ 6,930; the final sum ≤ 11,744,109. **No intermediate
reaches 2^24.** In unbounded math q·s + floor(r·s/100) is
exactly floor(i1·s/100), so the form preserves the clause's
floor semantics — it is the same function, computed without
the wrap.

## 2. Comparability of the harness (checked first)

- Today's old-form run reproduces `item1-facts.json`
  leg-for-leg on every overlapping amount (0, 1, 99, 100,
  101 in the regression set; and the boundary cross-check
  below).
- The old form matches unbounded floor math on all 1,401
  regression amounts (the known-safe range ≤ 10,000) —
  zero mismatches, as Item 1 established.
- Cross-check against Item 1's own boundary rows: on the 12
  amounts Item 1 found exact, the new form returns identical
  legs; on the 9 amounts Item 1 found wrong, the new form is
  exact on every one (`item1b-compare.json` plus the
  boundary table below).

## 3. Boundary matrix — new form, measured

All rows are the interpreter's own outputs (o21/o23/o25).
"Old" is Item 1's measured result at the same amount.

| amount | leg70 | leg20 (held) | leg10 | sum legs | residual | exact? | old form |
|---:|---:|---:|---:|---:|---:|:--|:--|
| 0 | 0 | 0 | 0 | 0 | 0 | yes | same |
| 1 | 0 | 0 | 0 | 0 | 1 | yes | same |
| 99 | 69 | 19 | 9 | 97 | 2 | yes | same |
| 100 | 70 | 20 | 10 | 100 | 0 | yes | same |
| 101 | 70 | 20 | 10 | 100 | 1 | yes | same |
| 2,000 | 1,400 | 400 | 200 | 2,000 | 0 | yes | same |
| 8,388 | 5,871 | 1,677 | 838 | 8,386 | 2 | yes | same |
| 8,389 | 5,872 | 1,677 | 838 | 8,387 | 2 | yes | same |
| 8,390 | 5,873 | 1,678 | 839 | 8,390 | 0 | yes | same |
| 10,000 | 7,000 | 2,000 | 1,000 | 10,000 | 0 | yes | same |
| 100,000 | 70,000 | 20,000 | 10,000 | 100,000 | 0 | yes | same |
| 239,674 | 167,771 | 47,934 | 23,967 | 239,672 | 2 | yes | same — last amount the old form had right |
| **239,675** | **167,772** | 47,935 | 23,967 | 239,674 | 1 | **yes** | leg70 wrapped to 0 → settlement aborted |
| 239,676 | 167,773 | 47,935 | 23,967 | 239,675 | 1 | yes | leg70 = 1 |
| **300,000** | **210,000** | 60,000 | 30,000 | 300,000 | 0 | **yes** | leg70 = 42,227 → settled at wrong amounts |
| 838,860 | 587,202 | 167,772 | 83,886 | 838,860 | 0 | yes | leg70 already wrapped (83,885) |
| **838,861** | **587,202** | **167,772** | 83,886 | 838,860 | 1 | **yes** | leg20 wrapped to 0 → settlement aborted |
| 838,862 | 587,203 | 167,772 | 83,886 | 838,861 | 1 | yes | leg20 = 0 |
| 1,677,721 | 1,174,404 | 335,544 | 167,772 | 1,677,720 | 1 | yes | leg70/leg20 wrapped |
| **1,677,722** | **1,174,405** | **335,544** | **167,772** | 1,677,721 | 1 | **yes** | all three legs 0 → settlement aborted |
| **16,777,215** (bv[24] max) | **11,744,050** | **3,355,443** | **1,677,721** | 16,777,214 | 1 | **yes** | legs summed to 503,314; 16,273,901 unallocated |

Conservation: in every row, sum of legs + residual = amount,
and the residual equals the pure flooring residual of
unbounded math (0–2 across the whole matrix — at most the
dust of three floored legs). Nothing is created, nothing is
lost, at any input in the domain.

Downstream, through the production `legs_from_outputs`
(recorded per row in `item1b-boundary-new.json`): at
239,675, 838,861, and 1,677,722 — the three amounts where
the old form raised `PayoutShapeError` and the arrival
settled nothing — the new form returns all three legs
(totals 239,674 / 838,860 / 1,677,721). At 300,000, where
the old form passed the checks and settled 132,227 at wrong
amounts, the new form returns legs totalling exactly
300,000. At amounts 0 and 1 the legs floor to 0 and
`legs_from_outputs` raises, exactly as it does for the old
form — dust behaviour unchanged (and proven identical by
the regression below).

## 4. Regression against the old form, ≤ 10,000

Both forms stepped on the same engine path over **1,401
amounts**: every amount 0..1,000, plus a deterministic
sample of 400 in 1,001..10,000 (seed 20261208, identical
list for both forms). Compared per amount: leg70, leg20,
leg10, leg count (o20), verdict (o37), leg sum.

**Result: 0 differing amounts.** The decomposed form is
leg-for-leg identical to the old form over the entire range
the shipped trace has ever exercised (its install caps are
10,000 / 10,000), and both forms match unbounded floor math
on all 1,401 amounts (`item1b-compare.json`).

## 5. Screen figures for the decomposed text (same counter)

Measured with the 2026-12-07 lab's counter (chk-main
`parse_rule_unit` on the preprocessed text;
`item1b-measure-facts.json`). The counter reproduces the old
clause's known figures exactly (139 nodes / depth 15 /
31 comparisons / 1,419 bytes), which validates the run.

| figure | old clause | decomposed clause | screen |
|---|---:|---:|---|
| bytes | 1,419 | **1,809** | ≤ 8,192 (offer path) — passes, 22% of cap |
| comparisons | 31 | **31** (unchanged) | ≤ 32 (clause screen) — passes |
| nodes (shared-spec counter) | 139 | 175 | registry path sets no node limit |
| depth (shared-spec counter) | 15 | 19 | registry path; not the clause-screen measure |

The decomposed text, like the old one, does not pass the
op-0 shared-spec node screen (175 > 32) — unchanged in kind:
this design is registry-first and never took the op-0 path
(design §2, Rulings 3–5). What the fix costs on the path the
design actually takes is +390 bytes against an 8,192 cap and
zero added comparisons.

## 6. Scope, stated exactly

- Proven for the **arrival branch** of COMPOSITION_CLAUSE_V2
  — the only branch that computes share legs. The clock and
  draw branches pass amounts through (o21 = i1 / i31) and
  are byte-identical outside the arrival branch.
- **Not covered:** the locked percentage-route template
  (`TEMPLATE_PERCENTAGE_ROUTE_CLAUSE`, 20/100) still uses
  the single-product form and still wraps ≥ 838,861. The
  same decomposition applies to it mechanically, but it was
  **not run** in this item and is not claimed here.
- The proof is at the clause-evaluation level (the Item 1
  path), plus the production `legs_from_outputs` read of the
  outputs. A full two-node lifecycle re-run with the
  decomposed clause installed was **not run** in this item.

## Verdict — Item 1b

**TERBUKTI.** The decomposed form, stepped on the real
engine through the production input map, is exact against
unbounded floor math at every boundary amount in the
bv[24] domain — including all three former wrap points and
the maximum input — with remainder conservation holding
everywhere (residual 0–2, pure flooring dust). It is
leg-for-leg identical to the old form on all 1,401 amounts
in the previously safe range ≤ 10,000, so nothing that
works today changes. The Item 1 defect is closed at the
clause level, at a measured cost of +390 bytes and zero
added comparisons.

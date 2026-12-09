#!/usr/bin/env python3
"""Item 1b comparison pass (pure file work, no engine):
1. Harness comparability: today's old-form rows vs item1-facts.json
   on the overlapping amounts -- must be identical, or today's
   numbers are not comparable to item1's.
2. Boundary (new form): every row exact vs unbounded floor math,
   residual == expected residual (conservation, dust only).
3. Regression: old vs new leg-for-leg on all 1,401 amounts
   (0..1000 all + deterministic sample of 400 in 1001..10000),
   including o20 count and o37 verdict; plus each form vs floor
   math on the same set.
Writes item1b-compare.json.
"""
import json
import os

LAB = os.path.dirname(os.path.abspath(__file__))


def load(name):
    with open(os.path.join(LAB, name)) as fh:
        return json.load(fh)


def legs(r):
    return [r["leg70_owner_free_o21"], r["leg20_held_o23"],
            r["leg10_collab_o25"]]


item1 = {r["amount"]: r for r in load("item1-facts.json")["rows"]}
bnew = load("item1b-boundary-new.json")["rows"]
rold = {r["amount"]: r for r in load("item1b-regression-old.json")["rows"]}
rnew = {r["amount"]: r for r in load("item1b-regression-new.json")["rows"]}

# 1. comparability on overlap (regression-old covers 0,1,99,100,101,
#    2000,8388,8389,8390,10000 of the item1 set)
overlap = sorted(set(item1) & set(rold))
comp_diffs = [a for a in overlap if legs(item1[a]) != legs(rold[a])]

# 2. boundary exactness
b_bad = [r["amount"] for r in bnew
         if not r["matches_floor_math"]
         or r["residual_amount_minus_sum_legs"] != r["expected_residual"]]
b_resid_max = max(r["residual_amount_minus_sum_legs"] for r in bnew)

# 3. regression identity + floor checks
assert set(rold) == set(rnew)
reg_amounts = sorted(rold)
reg_diffs = []
for a in reg_amounts:
    o, n = rold[a], rnew[a]
    if (legs(o) != legs(n) or o["o20_count"] != n["o20_count"]
            or o["o37_verdict"] != n["o37_verdict"]
            or o["sum_legs"] != n["sum_legs"]):
        reg_diffs.append(a)
old_floor_bad = [a for a in reg_amounts if not rold[a]["matches_floor_math"]]
new_floor_bad = [a for a in reg_amounts if not rnew[a]["matches_floor_math"]]

out = {
    "comparability_item1_vs_today_old": {
        "overlap_amounts": overlap,
        "differing_amounts": comp_diffs,
    },
    "boundary_new": {
        "rows": len(bnew),
        "non_exact_amounts": b_bad,
        "max_residual": b_resid_max,
    },
    "regression": {
        "amounts_compared": len(reg_amounts),
        "range": "0..1000 (all) + sample of 400 in 1001..10000, "
                 "seed 20261208",
        "old_vs_new_differing_amounts": reg_diffs,
        "old_form_floor_mismatches": old_floor_bad,
        "new_form_floor_mismatches": new_floor_bad,
    },
}
with open(os.path.join(LAB, "item1b-compare.json"), "w") as fh:
    json.dump(out, fh, indent=1)
print(json.dumps(out, indent=1))

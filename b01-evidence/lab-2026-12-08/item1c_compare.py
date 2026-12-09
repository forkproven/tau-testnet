#!/usr/bin/env python3
"""Item 1c compare: old vs new template form, leg-for-leg.

Reads item1c-regression-old.json / item1c-regression-new.json
and item1c-boundary-old.json / item1c-boundary-new.json; writes
item1c-compare.json. Pure JSON work, no engine.
"""
import json
import os

LAB = os.path.dirname(os.path.abspath(__file__))


def load(name):
    with open(os.path.join(LAB, name)) as fh:
        return json.load(fh)


def key(row):
    return (row["o20_count"], row["o37_verdict"],
            row["leg20_route_o21"], row["idx_o22"])


out = {}

for mode in ("regression", "boundary"):
    old = {r["amount"]: r for r in load(f"item1c-{mode}-old.json")["rows"]}
    new = {r["amount"]: r for r in load(f"item1c-{mode}-new.json")["rows"]}
    assert set(old) == set(new), mode
    diffs = []
    old_floor_bad = []
    new_floor_bad = []
    for amt in sorted(old):
        if key(old[amt]) != key(new[amt]):
            diffs.append({"amount": amt,
                          "old": key(old[amt]),
                          "new": key(new[amt])})
        if not old[amt]["matches_floor_math"]:
            old_floor_bad.append(amt)
        if not new[amt]["matches_floor_math"]:
            new_floor_bad.append(amt)
    out[mode] = {
        "amounts": len(old),
        "differing_amounts": diffs,
        "old_form_floor_mismatches": old_floor_bad,
        "new_form_floor_mismatches": new_floor_bad,
    }
    print(mode, "amounts", len(old), "diffs", len(diffs),
          "old floor-bad", old_floor_bad,
          "new floor-bad", new_floor_bad)

with open(os.path.join(LAB, "item1c-compare.json"), "w") as fh:
    json.dump(out, fh, indent=1)
print("WROTE item1c-compare.json")

#!/usr/bin/env python3
"""Queue-capacity model for the Bounty 01 clock in B01-CONSOLIDATED-DESIGN-2026-12-10.md (forkproven).
Spec parameters (B01-CONSOLIDATED-DESIGN-2026-12-10.md §4-§5):
- Clock sweep: at most 128 due rules stepped per block, persisted cursor,
  deferral never skipping, owner-lexicographic resume order.
- Refused/insufficient/malformed due rule consumes 1 attempt, cursor advances
  (rotation, not head-blocking). Ordinary due wake = 1 step, succeeds.
- NO distinct-text service penalty in the sweep: service capacity per block
  is 128 regardless of how many distinct texts the due rules use.
- Resident distinct-text cap (PROPOSAL, §4): 2 aggregate (p90 rule);
  4 under median/CPU rule, stated for maintainer. A text beyond the cap is
  refused at install, fail-closed, until a slot frees. Identical texts share.
- Book cap 4,096 rules, one per owner.
Assumptions stated: each due wake is one rule instance due that block, 1 step,
funded/ordinary (succeeds when stepped); arrivals join pending before sweep;
cursor serves pending in owner order (instance order here), up to 128/block;
unserved remain pending (never skipped/dropped); missed period counted only
if a wake waits past its arrival block (age>=1 at service) -- tracked, and
lost = dropped without service (spec: none), duplicated = served twice (none).
"""
from collections import Counter, deque
import json

ATTEMPTS = 128
CHECKPOINTS = [6, 2880, 86400]

def run(arrivals_fn, blocks=86400, attempts=ATTEMPTS):
    pending = deque()  # (text, arrival_block, seq)
    seq = 0; served = 0; lost = 0; dup = 0; missed = 0; max_age = 0
    seen_served = set(); out = {}
    for b in range(1, blocks+1):
        for t in arrivals_fn(b):
            pending.append((t, b, seq)); seq += 1
        n = min(attempts, len(pending))
        for _ in range(n):
            t, ab, s = pending.popleft()
            if s in seen_served: dup += 1
            seen_served.add(s); served += 1
            age = b - ab; max_age = max(max_age, age)
            if age >= 1: missed += 1
        if b in CHECKPOINTS:
            per = Counter(t for t,_,_ in pending)
            oldest = (b - pending[0][1]) if pending else 0
            out[b] = dict(pending=len(pending), per_text=dict(sorted(per.items())),
                          oldest_age_blocks=oldest, served=served, missed=missed,
                          lost=lost, duplicated=dup, max_age_at_service=max_age)
    return out

# Adversarial: 6 texts, 15 due/block cycling ABCDEFABCDEFABC
adv = lambda b: list("ABCDEFABCDEFABC")
# Paired: same per-text totals over 2 blocks, <=5 distinct texts per block.
# Totals/block avg: A3 B3 C3 D2 E2 F2 =15. Pair F with A-block, E with B-block:
# odd block: A3 B3 C3 D2 F2 E2 -> use ABCDF (13) +E moved; construct exact:
# odd:  A3 B3 C3 D3 F3 =15 (5 texts); even: A3 B3 C3 D1 E4 F1=15 -> 6 texts, no.
# Exact paired with <=5/block and same 2-block totals (A6 B6 C6 D4 E4 F4):
# odd: A3 B3 C3 D2 E2 F2 is 6 texts. Instead alternate which text rests:
# odd rests F: A3 B3 C3 D3 E3=15; even rests E: A3 B3 C3 D1 F5=15.
# 2-block totals A6 B6 C6 D4 E3 F5 (close, not exact). Exact construction:
# odd: A4 B4 C4 D2 E1=15 (rests F); even: A2 B2 C2 D2 F7=15 (rests E)
# totals A6 B6 C6 D4 E1 F7. To keep exact totals use 6-block cycle resting
# one text per block with 18/block avg -- exceeds 15. Conclusion: exact
# same-total pairing at 15/block with <=5 texts is impossible when all six
# texts have positive totals every 2 blocks unless a text's 2-block total is
# concentrated: odd A3B3C3D2E4=15 rests F; even A3B3C3D2F4=15 rests E.
# Totals: A6 B6 C6 D4 E4 F4 -- EXACT. 
paired = lambda b: list("AAABBBCCCDDEEEE") if b % 2 == 1 else list("AAABBBCCCDDFFFF")
assert len(paired(1)) == 15 and len(paired(2)) == 15
assert Counter(paired(1)) + Counter(paired(2)) == Counter(adv(1)) + Counter(adv(2))
# Negative control: 16 due on 5 texts
neg = lambda b: list("AAAABBBCCCDDDEEE")[:16]
# Breaking-point probe: arrivals = attempts+1 on 6 texts (capacity boundary)
over = lambda b: (list("ABCDEF") * 22)[:129]

results = {
 "spec": {"attempts_per_block": ATTEMPTS, "distinct_text_service_penalty": None,
          "resident_distinct_cap_proposed": 2, "resident_cap_median_rule": 4},
 "admission_readings": {
   "cap2_proposed": "6 distinct texts inadmissible: texts 3-6 refused at install fail-closed; schedule cannot form",
   "cap4_median": "6 distinct texts inadmissible: texts 5-6 refused at install; schedule cannot form",
   "cap_rejected_or_raised>=6": "schedule forms; sweep model below applies"},
 "S_of_D": {str(d): ATTEMPTS for d in range(1, 13)},
 "adversarial_6texts_15due": run(adv),
 "paired_le5texts_15due": run(paired),
 "negative_control_5texts_16due": run(neg),
 "boundary_129due": run(over),
}
print(json.dumps(results, indent=1))
with open("results.json", "w") as f: json.dump(results, f, indent=1)

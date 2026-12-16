#!/usr/bin/env python3
"""Queue-capacity model at the proposed resident-text cap of 2.

Mechanics: deterministic FIFO count model of the
128-attempts-per-block service bound. Unserved events are held in an
in-memory FIFO queue between simulated blocks and served in arrival
order, at most 128 per block. This model does not implement a
persisted owner-key cursor, owner rotation, or restart/replay; it
tests the count bound under two text labels and the proposed cap-2
admission assumption, and it neither executes nor validates the
node's sweep or cursor implementation.
- Every case here uses exactly 2 resident texts, matching the proposed
  aggregate cap of 2; a third distinct text is refused at install,
  fail-closed, until a slot frees (identical texts share one slot).
- The 4,096-rule book cap is a separate architectural cap; this
  experiment does not instantiate a 4,096-rule population. Arrivals
  are synthetic funded one-step events under two text labels.
Assumptions stated: each due wake is one rule instance due that block,
1 step, funded/ordinary (succeeds when stepped); arrivals join pending
before the service pass; pending is served in FIFO arrival order, up
to 128 per block; unserved wakes remain pending (the model has no
drop transition); a wake
served in a later block than it arrived counts as deferred (age >= 1);
lost = dropped without service, duplicated = served twice. Zero
lost and zero duplicated are properties of the model's construction
(arrivals = served + pending is maintained, each sequence number is
created once and served at most once), not a test of node duplicate
prevention. The 21 checks are script assertions.
This is a count bound, not a wall-time bound.
"""
from collections import Counter, deque
import hashlib
import json

ATTEMPTS = 128
BLOCKS = 43200
CHECKPOINTS = [6, 21600, 43200]
RESIDENT_CAP = 2


def install(resident, text):
    """Proposed cap-2 admission: a third distinct text is refused."""
    if text in resident:
        return True
    if len(resident) >= RESIDENT_CAP:
        return False
    resident.add(text)
    return True


def run(arrivals_fn, blocks=BLOCKS, attempts=ATTEMPTS):
    pending = deque()  # (text, arrival_block, seq)
    seq = 0
    served = lost = duplicated = deferred = 0
    max_age = 0
    max_pending_after_sweep = 0
    seen_served = set()
    texts_seen = set()
    out = {}
    for b in range(1, blocks + 1):
        for t in arrivals_fn(b):
            texts_seen.add(t)
            pending.append((t, b, seq))
            seq += 1
        n = min(attempts, len(pending))
        for _ in range(n):
            t, ab, s = pending.popleft()
            if s in seen_served:
                duplicated += 1
            seen_served.add(s)
            served += 1
            age = b - ab
            max_age = max(max_age, age)
            if age >= 1:
                deferred += 1
        max_pending_after_sweep = max(max_pending_after_sweep, len(pending))
        if b in CHECKPOINTS:
            per = Counter(t for t, _, _ in pending)
            oldest = (b - pending[0][1]) if pending else 0
            out[str(b)] = dict(
                pending=len(pending),
                per_text=dict(sorted(per.items())),
                oldest_age_blocks=oldest,
                served=served,
                deferred=deferred,
                lost=lost,
                duplicated=duplicated,
                max_age_at_service=max_age,
            )
    out["summary"] = dict(
        resident_texts=sorted(texts_seen),
        arrivals=seq,
        served=served,
        pending_end=len(pending),
        deferred=deferred,
        lost=lost,
        duplicated=duplicated,
        max_age_at_service=max_age,
        max_pending_after_sweep=max_pending_after_sweep,
    )
    return out


# Case A: 20 due per block, 10 per text.
case_a = lambda b: ["A"] * 10 + ["B"] * 10
# Case B: exactly at the floor, 128 due per block, 64 per text.
case_b = lambda b: ["A"] * 64 + ["B"] * 64
# Case C: one past the floor, 129 due per block (65 + 64).
case_c = lambda b: ["A"] * 65 + ["B"] * 64
# Case D: burst, alternating 256 due (128 per text) and 0 due per block;
# average 128 per block. Odd blocks carry the burst.
case_d = lambda b: (["A"] * 128 + ["B"] * 128) if b % 2 == 1 else []

CASES = {
    "A_20due": case_a,
    "B_128due_at_floor": case_b,
    "C_129due_over_floor": case_c,
    "D_burst_256_0": case_d,
}


def build_results():
    resident = set()
    admission = {
        "install_A": install(resident, "A"),
        "install_B": install(resident, "B"),
        "install_C_third_distinct_refused": not install(resident, "C"),
        "install_A_again_shares_slot": install(resident, "A"),
        "resident_after": sorted(resident),
    }
    return {
        "spec": {
            "attempts_per_block": ATTEMPTS,
            "blocks": BLOCKS,
            "checkpoints": CHECKPOINTS,
            "resident_text_cap_proposed": RESIDENT_CAP,
            "book_cap_rules": 4096,
        },
        "admission_cap2": admission,
        "cases": {name: run(fn) for name, fn in CASES.items()},
    }


def checks(r):
    c = r["cases"]
    a, b, cc, d = (c[k] for k in
                   ("A_20due", "B_128due_at_floor",
                    "C_129due_over_floor", "D_burst_256_0"))
    cp = [str(x) for x in CHECKPOINTS]
    tests = [
        ("admission third distinct text refused",
         r["admission_cap2"]["install_C_third_distinct_refused"] is True),
        ("admission identical text shares slot",
         r["admission_cap2"]["install_A_again_shares_slot"] is True),
        ("all cases use exactly 2 resident texts",
         all(v["summary"]["resident_texts"] == ["A", "B"]
             for v in c.values())),
        ("A pending 0 at every checkpoint",
         all(a[k]["pending"] == 0 for k in cp)),
        ("A served = 20 x blocks", a["summary"]["served"] == 20 * BLOCKS),
        ("A deferred 0", a["summary"]["deferred"] == 0),
        ("B pending 0 at every checkpoint",
         all(b[k]["pending"] == 0 for k in cp)),
        ("B served = 128 x blocks", b["summary"]["served"] == 128 * BLOCKS),
        ("B deferred 0", b["summary"]["deferred"] == 0),
        ("C pending grows exactly +1 per block",
         cc["6"]["pending"] == 6
         and cc["21600"]["pending"] == 21600
         and cc["43200"]["pending"] == 43200),
        ("C served = 128 x blocks",
         cc["summary"]["served"] == 128 * BLOCKS),
        ("C arrivals = served + pending_end",
         cc["summary"]["arrivals"]
         == cc["summary"]["served"] + cc["summary"]["pending_end"]),
        ("D pending 0 at every checkpoint (even blocks)",
         all(d[k]["pending"] == 0 for k in cp)),
        ("D max pending after sweep = 128",
         d["summary"]["max_pending_after_sweep"] == 128),
        ("D served = 128 x blocks on average",
         d["summary"]["served"] == 128 * BLOCKS),
        ("D deferred = half of served (one-block deferral)",
         d["summary"]["deferred"] == 128 * (BLOCKS // 2)),
        ("D max age at service = 1 block",
         d["summary"]["max_age_at_service"] == 1),
        ("lost 0 in every case",
         all(v["summary"]["lost"] == 0 for v in c.values())),
        ("duplicated 0 in every case",
         all(v["summary"]["duplicated"] == 0 for v in c.values())),
        ("arrivals = served + pending_end in every case",
         all(v["summary"]["arrivals"]
             == v["summary"]["served"] + v["summary"]["pending_end"]
             for v in c.values())),
    ]
    return tests


if __name__ == "__main__":
    results = build_results()
    rerun = build_results()
    digest = hashlib.sha256(
        json.dumps(results, sort_keys=True).encode()).hexdigest()
    rerun_digest = hashlib.sha256(
        json.dumps(rerun, sort_keys=True).encode()).hexdigest()
    tests = checks(results)
    tests.append(("rerun identical", digest == rerun_digest))
    passed = sum(1 for _, ok in tests if ok)
    results["verification"] = {
        "checks_passed": passed,
        "checks_total": len(tests),
        "failed": [name for name, ok in tests if not ok],
        "results_sha256": digest,
        "rerun_identical": digest == rerun_digest,
    }
    print(json.dumps(results, indent=1))
    print(f"CHECKS {passed}/{len(tests)}")
    with open("results.json", "w") as f:
        json.dump(results, f, indent=1)

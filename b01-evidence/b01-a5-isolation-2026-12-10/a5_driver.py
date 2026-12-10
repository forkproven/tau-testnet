#!/usr/bin/env python3
"""A5 adversarial two-owner isolation, two-node rig, tree-a5.

Four fresh chains. ALICE 30% route -> MALLORY, BOB 20% route ->
CAROL, CAROL clock-only skip clause, MALLORY composition clause
(case A/B). Credits DAVE->BOB 100 and DAVE->ALICE 100.
Isolation verdict per case: CAROL +20 and MALLORY +30 across the
leg step (book spent BOB 20 / ALICE 30), full DB parity.
  A r5c3-control : seed skip, comp, bob20, alice30 (original
                   R5c3 order; unguarded both paid 30); arrivals
                   bob then alice.
  B reverse+skip-last: seed alice30, bob20, comp, skip LAST
                   (unguarded: 0/0); arrivals alice then bob.
  C same-block   : seed bob20, alice30, skip last; both credits
                   in ONE block.
  D skip-last    : seed bob20, alice30, skip last; arrivals
                   alice then bob, sequential blocks.
Every rig step reboots both nodes from persisted DB/spec, so the
leg step also proves the guarded unit survives restart/replay.
Lab only. Nothing posted or pushed.
"""
from __future__ import annotations
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, "/home/hatch/workspace/audit-tau/b01-scenarios-2026-12-09")
import rig as _rig
_rig.WORK = HERE
_rig.SRC_TREE = os.path.join(HERE, "tree-a5")
from rig import KEYS, Scenario

FT_PRE = "2026-11-20 12:00:00"
FT_P3 = "2026-12-16 12:00:00"
SKIP_CLAUSE = (
    "always ( (i30[t]:bv[16] = { #x0003 }:bv[16] -> ("
    "o20[t]:bv[24] = { #x000000 }:bv[24]"
    " && o37[t]:bv[24] = { #x000000 }:bv[24]))"
    " && (i30[t]:bv[16] != { #x0003 }:bv[16] -> ("
    "o20[t]:bv[24] = { #x000000 }:bv[24]"
    " && o37[t]:bv[24] = { #x000000 }:bv[24])) )."
)
with open("/home/hatch/workspace/audit-tau/b01-revision-runs-2026-12-10/r5c/composition-clause.txt") as fh:
    COMP_CLAUSE = fh.read().strip()
sys.path.insert(0, os.path.join(HERE, "tree-a5"))
from consensus.payouts import TEMPLATE_PERCENTAGE_ROUTE_CLAUSE
ROUTE30 = TEMPLATE_PERCENTAGE_ROUTE_CLAUSE.replace(
    "{ #x000014 }:bv[24]", "{ #x00001e }:bv[24]")
assert "{ #x00001e }" in ROUTE30

CLAUSES = {
    "carol-skip": ("carol", SKIP_CLAUSE,
                   {"due": True, "max_fires": 10, "period_kind": 1,
                    "anchor_ts": 1798761600,
                    "recipients": [KEYS["mallory"][1]]}),
    "mallory-comp": ("mallory", COMP_CLAUSE,
                     {"recipients": [KEYS["carol"][1], KEYS["dave"][1]]}),
    "bob-route20": ("bob", TEMPLATE_PERCENTAGE_ROUTE_CLAUSE,
                    {"on_arrival": True, "recipients": [KEYS["carol"][1]]}),
    "alice-route30": ("alice", ROUTE30,
                      {"on_arrival": True, "recipients": [KEYS["mallory"][1]]}),
}

def send_fast(prop, payload, label):
    resp = prop.rpc("sendtx '" + json.dumps(payload, separators=(",", ":")) + "'")
    tx_hash = (resp.get("data") or {}).get("tx_hash")
    out = {"label": label, "sendtx_status": resp.get("status"),
           "sendtx_error": resp.get("error"), "tx_hash": tx_hash}
    if resp.get("status") != "ok" or not tx_hash:
        return out
    t0 = time.time()
    for _ in range(8):
        st = prop.rpc(f"gettxstatus {tx_hash}", timeout=15).get("data") or {}
        if st.get("status") in ("confirmed", "expired", "evicted", "rejected"):
            out["fast_status"] = st
            out["fast_wait_s"] = round(time.time() - t0, 1)
            return out
        prop.rpc("createblock")
        time.sleep(3)
    out["fast_status"] = None
    out["fast_wait_s"] = round(time.time() - t0, 1)
    return out

def book_rows(db):
    return [{"owner_pubkey": r["owner_pubkey"], "spent_in_period": r.get("spent_in_period"),
             "total_spent": r.get("total_spent"), "settlements": r.get("settlements"),
             "fires": r.get("fires"), "held": r.get("held")}
            for r in db.get("payout_rules_v1", [])]

def run_case(name, ports, seed_order, arrival_order, same_block=False):
    sc = Scenario(name, name,
                  {"dave": 1000000, "bob": 10000, "alice": 10000,
                   "carol": 10000, "mallory": 10000, "miner": 0},
                  ports=ports)
    seeded = []
    def setup_clause(label):
        owner, clause, extra = CLAUSES[label]
        def act(prop, foll, rec):
            oid, tx = sc.offer(prop, "dave", owner, clause)
            rec["offer"] = send_fast(prop, tx, f"offer-{label}")
            rec["accept"] = send_fast(prop, sc.accept(prop, owner, oid, clause),
                                      f"accept-{label}")
            if (rec["accept"].get("fast_status") or {}).get("status") == "confirmed":
                seeded.append(label)
            rec["install"] = send_fast(prop, sc.install(prop, owner, extra),
                                       f"install-{label}")
        return act
    r = None
    for i, label in enumerate(seed_order):
        r = sc.step(f"{i+1}-setup-{label}", FT_PRE, setup_clause(label),
                    f"seed {label}")
    sc.fact({"step": "seed-order", "kind": "book",
             "seed_order_accepted": list(seeded),
             "parity": (r or {}).get("parity")})

    def legs(prop, foll, rec):
        if same_block:
            txs = []
            for who in arrival_order:
                txs.append(sc.credit(prop, "dave", who, 100,
                                     f"{name}-credit-{who}-100"))
            # second tx from DAVE needs the next sequence number
            txs[1]["sequence_number"] = txs[0]["sequence_number"] + 1
            txs[1] = sc.sign(txs[1], KEYS["dave"][0])
            rec["send"] = []
            for who, tx in zip(arrival_order, txs):
                resp = prop.rpc("sendtx '" + json.dumps(
                    tx, separators=(",", ":")) + "'")
                rec["send"].append({"label": who, "status": resp.get("status"),
                                    "error": resp.get("error"),
                                    "tx_hash": (resp.get("data") or {}).get("tx_hash")})
            rec["createblock"] = prop.rpc("createblock")
            for s in rec["send"]:
                for _ in range(10):
                    st = prop.rpc(f"gettxstatus {s['tx_hash']}",
                                  timeout=15).get("data") or {}
                    if st.get("status") in ("confirmed", "rejected",
                                            "expired", "evicted"):
                        s["final_status"] = st
                        break
                    prop.rpc("createblock"); time.sleep(3)
            heads = prop.rpc("getblocks")["data"]
            rec["head_after"] = heads
        else:
            for who in arrival_order:
                rec[f"credit_{who}"] = send_fast(
                    prop, sc.credit(prop, "dave", who, 100,
                                    f"{name}-credit-{who}-100"),
                    f"credit-{who}")
    r = sc.step("legs", FT_P3, legs,
                f"arrivals {arrival_order} same_block={same_block}; "
                "expect CAROL +20, MALLORY +30")
    pre, post = r.get("pre_balances_prop", {}), r.get("post_balances_prop", {})
    def _int(v):
        try: return int(v)
        except (TypeError, ValueError): return None
    deltas = {}
    for k in ("alice", "bob", "carol", "mallory", "dave", "miner"):
        a, b = _int(pre.get(k)), _int(post.get(k))
        if a is not None and b is not None:
            deltas[k] = b - a
    rows = book_rows(r.get("db_proposer", {}))
    spent = {}
    for row in rows:
        for label, (owner, _c, _e) in CLAUSES.items():
            if row["owner_pubkey"] == KEYS[owner][1]:
                spent[owner] = row["spent_in_period"]
    verdict = {
        "carol_delta_20": deltas.get("carol") == 20,
        "mallory_delta_30": deltas.get("mallory") == 30,
        "bob_spent_20": spent.get("bob") == 20,
        "alice_spent_30": spent.get("alice") == 30,
        "parity_accounts": (r.get("parity") or {}).get("accounts_equal"),
        "parity_rules": (r.get("parity") or {}).get("rules_equal"),
        "parity_blocks": (r.get("parity") or {}).get("blocks_equal"),
    }
    verdict["PASS"] = all(v is True for v in verdict.values())
    sc.fact({"step": "verdict", "kind": "verdict", "case": name,
             "seed_order": seed_order, "arrival_order": arrival_order,
             "same_block": same_block, "deltas": deltas, "spent": spent,
             "book_rows_prop": rows,
             "book_rows_foll": book_rows(r.get("db_follower", {})),
             "parity": r.get("parity"), "verdict": verdict})
    print(name, json.dumps(verdict), "deltas", deltas, "spent", spent, flush=True)
    return verdict["PASS"]

def main():
    cases = [
        ("a5-a-r5c3-control", (20611, 20621, 4751, 4752),
         ["carol-skip", "mallory-comp", "bob-route20", "alice-route30"],
         ["bob", "alice"], False),
        ("a5-b-reverse-skiplast", (20631, 20641, 4761, 4762),
         ["alice-route30", "bob-route20", "mallory-comp", "carol-skip"],
         ["alice", "bob"], False),
        ("a5-c-same-block", (20651, 20661, 4771, 4772),
         ["bob-route20", "alice-route30", "carol-skip"],
         ["bob", "alice"], True),
        ("a5-d-skiplast", (20671, 20681, 4781, 4782),
         ["bob-route20", "alice-route30", "carol-skip"],
         ["alice", "bob"], False),
    ]
    only = sys.argv[1] if len(sys.argv) > 1 else None
    results = {}
    for name, ports, seeds, arrivals, same in cases:
        if only and only not in name:
            continue
        results[name] = run_case(name, ports, seeds, arrivals, same)
    print("ALL", json.dumps(results), flush=True)

if __name__ == "__main__":
    main()

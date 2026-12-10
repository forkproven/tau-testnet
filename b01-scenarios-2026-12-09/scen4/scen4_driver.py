#!/usr/bin/env python3
"""Scenario 4 (named case 4): a monthly standing payment
anchored on the 31st follows the last day of shorter months,
including February -- run on two live nodes under controlled
wall time, the item6b matrix re-run on the K-05 tree:

  ALICE's rule, anchored 2027-01-31: fires Jan 31, Feb 28
  (2027, not a leap year), Mar 31; silent Feb 27 23:59 and
  Mar 30 23:59. No drift back to the 28th.
  The 2028 jump: ALICE's rule fires exactly once for its
  then-current period (skip semantics, measured live in
  item6b and re-measured here).
  BOB's rule, anchored 2028-01-31 (leap year): fires Jan 31
  2028; the Feb 28 23:59 probe does NOT fire (leap February
  has a 29th); fires Feb 29 and Mar 31 2028.

The clause is the tree's TEMPLATE_STANDING_PAYMENT_CLAUSE leg
(500 to recipient 0) behind the trigger-kind guard item6b
measured as necessary (the policy worker refuses a clause
that reads no input stream). CAROL's balance is the firing
ledger (+500 per firing), checked on both nodes per phase,
with post-stop DB parity per phase.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import KEYS, Scenario  # noqa: E402

CLAUSE = (
    "always ( ( i30[t]:bv[16] = { #x0001 }:bv[16]"
    " || i30[t]:bv[16] = { #x0002 }:bv[16]"
    " || i30[t]:bv[16] = { #x0003 }:bv[16] )"
    " -> ( o20[t]:bv[24] = { #x000001 }:bv[24]"
    " && o21[t]:bv[24] = { #x0001f4 }:bv[24]"
    " && o22[t]:bv[24] = { #x000000 }:bv[24] ) ).")


def TS(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


A_ANCHOR, B_ANCHOR = TS(2027, 1, 31), TS(2028, 1, 31)

# (faketime, action, expected CAROL, expected A fires, B fires)
PHASES = [
    ("2027-01-30 12:00:00", "install_a", 0, 0, None),
    ("2027-01-31 00:01:00", "probe", 500, 1, None),
    ("2027-02-27 23:59:00", "probe", 500, 1, None),
    ("2027-02-28 00:01:00", "probe", 1000, 2, None),
    ("2027-03-30 23:59:00", "probe", 1000, 2, None),
    ("2027-03-31 00:01:00", "probe", 1500, 3, None),
    ("2028-01-30 12:00:00", "install_b", 2000, 4, 0),
    ("2028-01-31 00:01:00", "probe", 3000, 5, 1),
    ("2028-02-28 23:59:00", "probe", 3000, 5, 1),
    ("2028-02-29 00:01:00", "probe", 4000, 6, 2),
    ("2028-03-31 00:01:00", "probe", 5000, 7, 3),
]


def fires_of(db: dict, owner_pk: str):
    for r in db.get("payout_rules_v1", []):
        if r.get("owner_pubkey") == owner_pk or \
                r.get("owner") == owner_pk:
            return r.get("fires")
    return None


def main() -> None:
    sc = Scenario("scen4", "s4", {
        "alice": 10000, "bob": 10000, "carol": 0, "dave": 0,
        "mallory": 0, "miner": 0},
        ports=(20231, 20241, 4451, 4452))
    st: dict = {}

    def install_action(owner, offerer, anchor, key):
        def act(prop, foll, rec):
            oid, tx = sc.offer(prop, offerer, owner, CLAUSE)
            st[key] = oid
            rec["offer"] = sc.send(prop, foll, tx)
            rec["accept"] = sc.send(
                prop, foll, sc.accept(prop, owner, oid, CLAUSE))
            tx = sc.install(prop, owner, {
                "max_per_execution": 1000, "max_per_period": 1500,
                "recipients": [KEYS["carol"][1]], "period_kind": 2,
                "anchor_ts": anchor, "due": True, "max_fires": 10})
            rec["install"] = sc.send(prop, foll, tx)
        return act

    def probe_action(label):
        def act(prop, foll, rec):
            tx = sc.credit(prop, "bob", "alice", 1,
                           f"s4-probe-{label}")
            rec["probe"] = sc.send(prop, foll, tx)
        return act

    for i, (ft, action, want_carol, want_a, want_b) in \
            enumerate(PHASES):
        if action == "install_a":
            act = install_action("alice", "bob", A_ANCHOR, "oid_a")
        elif action == "install_b":
            act = install_action("bob", "alice", B_ANCHOR, "oid_b")
        else:
            act = probe_action(f"{i}")
        rec = sc.step(f"{i}-{action}", ft, act,
                      f"phase {i}: expect CAROL={want_carol}, "
                      f"alice fires={want_a}, bob fires={want_b}")
        pdb = rec.get("db_proposer") or {}
        got = {
            "carol": (rec.get("post_balances_prop") or {}).get(
                "carol"),
            "alice_fires": fires_of(pdb, KEYS["alice"][1]),
            "bob_fires": fires_of(pdb, KEYS["bob"][1]),
        }
        exp = {"carol": want_carol, "alice_fires": want_a,
               "bob_fires": want_b}
        par = rec.get("parity") or {}
        ok = (got == exp and rec.get("postsync_ok")
              and all(v for k, v in par.items()
                      if k.endswith("_equal")))
        sc.fact({"step": f"{i}-{action}", "kind": "phase_verdict",
                 "expect": exp, "got": got, "ok": bool(ok)})
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

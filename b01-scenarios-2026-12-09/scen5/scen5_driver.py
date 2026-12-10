#!/usr/bin/env python3
"""Scenario 5 (named case 5): the 5,000 grant -- partial draws
under a per-period cap, then at expiry the exact remainder
returns to the grantor with NO grantor action.

Shape (the tree's own worked example, consensus/grants.py):
ALICE grants BOB 5,000, cap 500 per week, draws open
2026-12-01, deadline 2026-12-22 (three weekly windows).
ALICE registers the CANONICAL_GRANT_CLAUSE on the grant
stream (29) through the production offer/accept path, then
creates the grant. After creation ALICE sends NOTHING: her
sequence number is checked unchanged at the end.

Draws: 500 in week 0 (must pass), 1 more in week 0 (must
refuse: period cap), 500 in week 1 (must pass). Total drawn
1,000, remainder 4,000.

Expiry: past the deadline, an unrelated CAROL -> DAVE
transfer carries the block; the block-end refund sweep must
return exactly 4,000 to ALICE in that block. A draw after
expiry must refuse, and a second post-deadline block must
NOT refund again.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import KEYS, Scenario  # noqa: E402


def TS(y, m, d, hh=0):
    return int(datetime(y, m, d, hh, tzinfo=timezone.utc)
               .timestamp())


OPENS = TS(2026, 12, 1)
DEADLINE = TS(2026, 12, 22)


def main() -> None:
    sc = Scenario("scen5", "s5", {
        "alice": 100000, "bob": 10000, "carol": 10000, "dave": 0,
        "mallory": 0, "miner": 0},
        ports=(20251, 20261, 4471, 4472))
    from consensus.grants import (
        CANONICAL_GRANT_CLAUSE, GrantTerms, compute_grant_id)
    st: dict = {}

    def do_register(prop, foll, rec):
        oid, tx = sc.offer(prop, "bob", "alice",
                           CANONICAL_GRANT_CLAUSE)
        st["oid"] = oid
        rec["offer"] = sc.send(prop, foll, tx)
        rec["accept"] = sc.send(prop, foll, sc.accept(
            prop, "alice", oid, CANONICAL_GRANT_CLAUSE))
        try:
            rec["ruleoffers_alice"] = prop.rpc(
                f"getruleoffers {KEYS['alice'][1]}")
        except Exception as exc:
            rec["ruleoffers_alice"] = {"error": str(exc)}

    def do_create(prop, foll, rec):
        tx = sc.base_tx(prop, "alice", {
            "tx_type": "grant_create",
            "recipient_pubkey": KEYS["bob"][1],
            "total": 5000, "cap_per_period": 500,
            "opens_at": OPENS, "deadline": DEADLINE})
        st["create_seq"] = tx["sequence_number"]
        terms = GrantTerms(
            sender=KEYS["alice"][1], recipient=KEYS["bob"][1],
            total=5000, cap_per_period=500, opens_at=OPENS,
            deadline=DEADLINE,
            sequence_number=tx["sequence_number"])
        st["grant_id"] = compute_grant_id(terms)
        rec["grant_id"] = st["grant_id"]
        rec["send"] = sc.send(prop, foll, tx)
        try:
            rec["getgrants_alice"] = prop.rpc(
                f"getgrants {KEYS['alice'][1]}")
        except Exception as exc:
            rec["getgrants_alice"] = {"error": str(exc)}

    def draw(amount, label):
        def act(prop, foll, rec):
            tx = sc.base_tx(prop, "bob", {
                "tx_type": "grant_draw",
                "grant_id": st["grant_id"], "amount": amount})
            rec["send"] = sc.send(prop, foll, tx)
        return act

    def probe(label):
        def act(prop, foll, rec):
            tx = sc.credit(prop, "carol", "dave", 1,
                           f"s5-probe-{label}")
            rec["probe"] = sc.send(prop, foll, tx)
        return act

    sc.step("1-register", "2026-11-30 12:00:00", do_register,
            "BOB offers the canonical grant clause to ALICE; "
            "ALICE accepts (registers (alice, 29))")
    sc.step("2-create", "2026-11-30 12:05:00", do_create,
            "ALICE creates the 5,000 grant to BOB (cap 500/week, "
            "opens 2026-12-01, deadline 2026-12-22). ALICE sends "
            "nothing after this step.")
    sc.step("3-draw-week0", "2026-12-01 12:00:00", draw(500, "w0"),
            "BOB draws 500 in week 0: must pass")
    sc.step("4-draw-week0-over", "2026-12-01 13:00:00",
            draw(1, "w0over"),
            "BOB draws 1 more in week 0: must refuse (period cap "
            "500 already used)")
    sc.step("5-draw-week1", "2026-12-08 12:00:00", draw(500, "w1"),
            "BOB draws 500 in week 1: must pass. Drawn total "
            "1,000; remainder 4,000")
    sc.step("6-expiry-probe", "2026-12-22 00:01:00", probe("exp"),
            "Past the deadline: an unrelated CAROL -> DAVE 1 "
            "transfer carries the block; the refund sweep must "
            "return exactly 4,000 to ALICE in this block, with "
            "no ALICE transaction")
    sc.step("7-draw-after-expiry", "2026-12-22 01:00:00",
            draw(100, "late"),
            "BOB draws 100 after expiry: must refuse (refund won)")
    sc.step("8-second-probe", "2026-12-23 12:00:00", probe("exp2"),
            "Another post-deadline block: no second refund "
            "(ALICE balance unchanged)")
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

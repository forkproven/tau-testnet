#!/usr/bin/env python3
"""Scenario 5d (diagnostic variant 4): the grant clause with
its approval-slot typings corrected.

Built from the tree's CANONICAL_GRANT_CLAUSE by changing
ONLY the bv width of the two approval-slot streams it
reads: i24 and i25 go from bv[64] to bv[384] (streams
18..25 are co-signature approval slots; any offered rule
must type them bv[384] -- consensus/approvals.py
screen_slot_widths). Every value, guard and the o29 output
are byte-identical to the canonical text.

Measured questions:
  1. Does the offer pass the slot screen now?
  2. Does the accept register (alice, 29)?
  3. Does a draw evaluate -- the engine reads the verdict
     (o29) from the RESIDENT spec, and the accept path
     composes only stream-24 clauses into it. If the draw
     is refused, the exact refusal (admission
     NO_GRANT_CLAUSE vs an in-block receipt reason) locates
     the remaining blocker.
  4. Does the expiry refund still run exactly?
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
    sc = Scenario("scen5e", "s5e", {
        "alice": 100000, "bob": 10000, "carol": 10000, "dave": 0,
        "mallory": 0, "miner": 0},
        ports=(20351, 20361, 4571, 4572))
    from consensus.grants import (
        CANONICAL_GRANT_CLAUSE, GrantTerms, compute_grant_id)
    clause = CANONICAL_GRANT_CLAUSE.replace(
        "i24[t]:bv[64]", "i24[t]:bv[384]").replace(
        "i25[t]:bv[64]", "i25[t]:bv[384]").replace(
        "i27[t]:bv[64]", "i27[t]:bv[384]").replace(
        "i26[t]:bv[64]", "i26[t]:bv[384]")
    assert clause != CANONICAL_GRANT_CLAUSE
    st: dict = {}

    def do_register(prop, foll, rec):
        oid, tx = sc.offer(prop, "bob", "alice", clause)
        st["oid"] = oid
        rec["offer_id"] = oid
        rec["offer"] = sc.send(prop, foll, tx)
        rec["accept"] = sc.send(prop, foll, sc.accept(
            prop, "alice", oid, clause))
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
        terms = GrantTerms(
            sender=KEYS["alice"][1], recipient=KEYS["bob"][1],
            total=5000, cap_per_period=500, opens_at=OPENS,
            deadline=DEADLINE,
            sequence_number=tx["sequence_number"])
        st["grant_id"] = compute_grant_id(terms)
        rec["grant_id"] = st["grant_id"]
        rec["send"] = sc.send(prop, foll, tx)

    def do_draw(prop, foll, rec):
        tx = sc.base_tx(prop, "bob", {
            "tx_type": "grant_draw",
            "grant_id": st["grant_id"], "amount": 500})
        rec["send"] = sc.send(prop, foll, tx)

    def probe(label):
        def act(prop, foll, rec):
            tx = sc.credit(prop, "carol", "dave", 1,
                           f"s5e-probe-{label}")
            rec["probe"] = sc.send(prop, foll, tx)
        return act

    sc.step("1-register-corrected", "2026-11-30 12:00:00",
            do_register,
            "BOB offers the slot-typing-corrected grant clause "
            "(i24/i25/i26/i27 as bv[384]); ALICE accepts")
    sc.step("2-create", "2026-11-30 12:05:00", do_create,
            "ALICE creates the 5,000 grant (same terms). "
            "ALICE sends nothing after this step.")
    sc.step("3-draw-week0", "2026-12-01 12:00:00", do_draw,
            "BOB draws 500 in week 0: record exactly what the "
            "node does (admission error or in-block refusal, "
            "balances, grant row)")
    sc.step("4-expiry-probe", "2026-12-22 00:01:00", probe("exp"),
            "Past the deadline: unrelated CAROL -> DAVE 1 "
            "transfer; refund sweep must return the exact "
            "remainder to ALICE")
    sc.step("5-second-probe", "2026-12-23 12:00:00", probe("exp2"),
            "Second post-deadline block: no second refund")
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

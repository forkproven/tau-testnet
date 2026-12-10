#!/usr/bin/env python3
"""Scenario 5b (diagnostic variant): the grant with a
typing-corrected clause.

In scen5 the shipped CANONICAL_GRANT_CLAUSE was refused at
OFFER time on the live node: "Shared rules: i24 is an
approval slot and must be typed bv[384], found bv[64]" --
the canonical text types the draws-counter input i24 as
bv[64], the shared spec types stream 24 as bv[384].

This variant changes ONLY that typing: i24 becomes bv[384]
with 384-bit literals for the same three counter values
(0, 1, 2). Every other stream, value and guard is byte-for-
byte the canonical text. Questions measured, in order:
  1. Does the offer pass the shared-spec typing now?
  2. Does the accept register (alice, 29)?
  3. Does a draw then evaluate -- or refuse, and with which
     exact reason? (The engine seeds only stream-24 clauses
     into the resident spec, and the draw verdict is read
     from the resident spec's o29.)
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

Z = "0" * 96
CORRECTED_CLAUSE = (
    "( i5[t]:bv[24] = { #x0001f4 }:bv[24]"
    " && i28[t]:bv[24] = { #x0001f4 }:bv[24]"
    " && i29[t]:bv[64] = { #x0000000000000001 }:bv[64]"
    f" && ( i24[t]:bv[384] = {{ #x{Z} }}:bv[384]"
    f" || i24[t]:bv[384] = {{ #x{Z[:-1]}1 }}:bv[384]"
    f" || i24[t]:bv[384] = {{ #x{Z[:-1]}2 }}:bv[384] )"
    " -> o29[t]:bv[64] = { #x0000000000000001 }:bv[64] )")


def main() -> None:
    sc = Scenario("scen5b", "s5b", {
        "alice": 100000, "bob": 10000, "carol": 10000, "dave": 0,
        "mallory": 0, "miner": 0},
        ports=(20291, 20301, 4511, 4512))
    from consensus.grants import GrantTerms, compute_grant_id
    st: dict = {}

    def do_register(prop, foll, rec):
        oid, tx = sc.offer(prop, "bob", "alice", CORRECTED_CLAUSE)
        st["oid"] = oid
        rec["offer_id"] = oid
        rec["offer"] = sc.send(prop, foll, tx)
        rec["accept"] = sc.send(prop, foll, sc.accept(
            prop, "alice", oid, CORRECTED_CLAUSE))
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
                           f"s5b-probe-{label}")
            rec["probe"] = sc.send(prop, foll, tx)
        return act

    sc.step("1-register-corrected", "2026-11-30 12:00:00",
            do_register,
            "BOB offers the typing-corrected grant clause "
            "(i24 as bv[384]); ALICE accepts")
    sc.step("2-create", "2026-11-30 12:05:00", do_create,
            "ALICE creates the 5,000 grant (same terms as "
            "scen5). ALICE sends nothing after this step.")
    sc.step("3-draw-week0", "2026-12-01 12:00:00", do_draw,
            "BOB draws 500 in week 0: record exactly what the "
            "node does (admission, receipt, balances, grant row)")
    sc.step("4-expiry-probe", "2026-12-22 00:01:00", probe("exp"),
            "Past the deadline: unrelated CAROL -> DAVE 1 "
            "transfer; the refund sweep must return the exact "
            "remainder to ALICE")
    sc.step("5-second-probe", "2026-12-23 12:00:00", probe("exp2"),
            "Second post-deadline block: no second refund")
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

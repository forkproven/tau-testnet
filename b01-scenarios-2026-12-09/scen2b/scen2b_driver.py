#!/usr/bin/env python3
"""Scenario 2b (follow-up to scen2 steps 10-11): the
once-per-period royalty in its installable form.

In scen2 the capped rule (max_per_period 5 with the default
max_per_execution 10000) was refused at install by the
node's own shape check: "max_per_period must cover one
execution". The installable capped form sets BOTH caps to
the royalty amount: max_per_execution 5, max_per_period 5.

Fresh chain: MALLORY holds that rule (recipient CAROL).
  credit 101 (distinct id 1) -> royalty +5 to CAROL,
                                MALLORY keeps 96
  credit 101 (distinct id 2, same weekly period)
                             -> royalty +0 (period cap full;
                                settlement refused), MALLORY
                                keeps the whole 101
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import KEYS, Scenario  # noqa: E402

FT = "2026-12-16 12:00:00"


def main() -> None:
    sc = Scenario("scen2b", "s2b", {
        "dave": 1000000, "mallory": 10000, "carol": 0,
        "alice": 0, "bob": 0, "miner": 0},
        ports=(20271, 20281, 4491, 4492))
    from consensus.payouts import TEMPLATE_ROYALTY_5PCT_CLAUSE
    clause = TEMPLATE_ROYALTY_5PCT_CLAUSE
    st: dict = {}

    def do_offer(prop, foll, rec):
        st["oid"], tx = sc.offer(prop, "dave", "mallory", clause)
        rec["offer_id"] = st["oid"]
        rec["send"] = sc.send(prop, foll, tx)

    def do_accept(prop, foll, rec):
        rec["send"] = sc.send(prop, foll, sc.accept(
            prop, "mallory", st["oid"], clause))

    def do_install(prop, foll, rec):
        tx = sc.install(prop, "mallory", {
            "on_arrival": True,
            "recipients": [KEYS["carol"][1]],
            "max_per_execution": 5, "max_per_period": 5})
        rec["send"] = sc.send(prop, foll, tx)

    def credit(tx_id):
        def act(prop, foll, rec):
            tx = sc.credit(prop, "dave", "mallory", 101, tx_id)
            rec["send"] = sc.send(prop, foll, tx)
        return act

    sc.step("1-offer", FT, do_offer,
            "DAVE offers the 5% royalty template to MALLORY")
    sc.step("2-accept", FT, do_accept, "MALLORY accepts")
    sc.step("3-install-capped", FT, do_install,
            "MALLORY installs royalty rule with BOTH caps at 5 "
            "(max_per_execution 5, max_per_period 5)")
    sc.step("4-credit-1", FT, credit("scen2b-credit-1"),
            "DAVE credits MALLORY 101: royalty pays CAROL 5")
    sc.step("5-credit-2", FT, credit("scen2b-credit-2"),
            "Second DISTINCT 101 credit, same period: the "
            "period cap already holds 5, so the settlement must "
            "be refused and the credit land whole (+101)")
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

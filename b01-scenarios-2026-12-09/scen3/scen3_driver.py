#!/usr/bin/env python3
"""Scenario 3 (named case 3): a routed share never re-routes.

BOB and CAROL both hold 20% arrival route rules: BOB's target
is CAROL, CAROL's target is MALLORY. A direct 100 credit to
BOB fires BOB's route: CAROL receives the 20 leg as a
payout-class settlement leg, which must NOT fire CAROL's own
route (MALLORY +0, CAROL's settlements stay empty, CAROL keeps
the whole 20). A subsequent direct 50 credit to CAROL must
fire her route normally (MALLORY +10, CAROL keeps 40) --
proving the guard is the credit's class, not the rule.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import KEYS, Scenario  # noqa: E402

FT = "2026-12-16 12:00:00"


def main() -> None:
    sc = Scenario("scen3", "s3", {
        "dave": 1000000, "bob": 10000, "carol": 10000,
        "mallory": 0, "alice": 0, "miner": 0})
    from consensus.payouts import TEMPLATE_PERCENTAGE_ROUTE_CLAUSE
    clause = TEMPLATE_PERCENTAGE_ROUTE_CLAUSE
    st: dict = {}

    def offer_to(owner):
        def act(prop, foll, rec):
            st[f"oid_{owner}"], tx = sc.offer(
                prop, "dave", owner, clause)
            rec["offer_id"] = st[f"oid_{owner}"]
            rec["send"] = sc.send(prop, foll, tx)
        return act

    def accept_of(owner):
        def act(prop, foll, rec):
            rec["send"] = sc.send(prop, foll, sc.accept(
                prop, owner, st[f"oid_{owner}"], clause))
        return act

    def install_of(owner, target):
        def act(prop, foll, rec):
            tx = sc.install(prop, owner, {
                "on_arrival": True,
                "recipients": [KEYS[target][1]]})
            rec["send"] = sc.send(prop, foll, tx)
        return act

    def credit_to(owner, amount, tx_id):
        def act(prop, foll, rec):
            tx = sc.credit(prop, "dave", owner, amount, tx_id)
            rec["send"] = sc.send(prop, foll, tx)
        return act

    sc.step("1-offer-bob", FT, offer_to("bob"),
            "DAVE offers the 20% route template to BOB")
    sc.step("2-accept-bob", FT, accept_of("bob"), "BOB accepts")
    sc.step("3-install-bob", FT, install_of("bob", "carol"),
            "BOB installs route rule, recipients [CAROL]")
    sc.step("4-offer-carol", FT, offer_to("carol"),
            "DAVE offers the 20% route template to CAROL")
    sc.step("5-accept-carol", FT, accept_of("carol"),
            "CAROL accepts")
    sc.step("6-install-carol", FT, install_of("carol", "mallory"),
            "CAROL installs route rule, recipients [MALLORY]")
    sc.step("7-credit-bob-100", FT,
            credit_to("bob", 100, "scen3-credit-bob-100"),
            "DAVE credits BOB 100: BOB's route pays CAROL 20 as "
            "a payout leg; CAROL's route must NOT fire on it "
            "(MALLORY +0, CAROL settlements stay [])")
    sc.step("8-credit-carol-50", FT,
            credit_to("carol", 50, "scen3-credit-carol-50"),
            "DAVE credits CAROL 50 directly: her route fires "
            "normally (MALLORY +10, CAROL keeps 40)")
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

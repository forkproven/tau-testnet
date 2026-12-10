#!/usr/bin/env python3
"""Scenario 2 (named case 2): a 5% royalty on a 101 credit pays
exactly 5, once -- tested in the three forms the word "once"
can mean on this design:

  A. plain royalty rule (generous caps), owner BOB:
     - credit 101            -> royalty +5 (settlement
                                arrival:<tx id>)
     - REPLAY of the same crediting tx id (fresh sequence,
       credit lands again)   -> royalty +0, settlements
                                unchanged (settlement-id
                                idempotency, the named case)
     - a second DISTINCT credit of 101 in the SAME period
                             -> whatever the design does,
                                recorded exactly
  B. royalty rule with the period cap set to the royalty
     amount (max_per_period = 5), owner MALLORY:
     - credit 101            -> royalty +5
     - second distinct credit, same period
                             -> whatever the design does,
                                recorded exactly

All steps sit inside one weekly period (anchor 2026-11-25,
frozen clock 2026-12-16 12:00 UTC = period 3) so "same period"
is exact, not approximate.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import KEYS, Scenario  # noqa: E402

FT = "2026-12-16 12:00:00"


def main() -> None:
    sc = Scenario("scen2", "s2", {
        "dave": 1000000, "bob": 10000, "mallory": 10000,
        "carol": 0, "alice": 0, "miner": 0})
    from consensus.payouts import TEMPLATE_ROYALTY_5PCT_CLAUSE
    clause = TEMPLATE_ROYALTY_5PCT_CLAUSE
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

    def install_of(owner, extra):
        def act(prop, foll, rec):
            tx = sc.install(prop, owner, {
                "on_arrival": True,
                "recipients": [KEYS["carol"][1]], **extra})
            rec["send"] = sc.send(prop, foll, tx)
        return act

    def credit_to(owner, amount, tx_id):
        def act(prop, foll, rec):
            tx = sc.credit(prop, "dave", owner, amount, tx_id)
            rec["send"] = sc.send(prop, foll, tx)
        return act

    sc.step("1-offer-bob", FT, offer_to("bob"),
            "DAVE offers the 5% royalty template to BOB")
    sc.step("2-accept-bob", FT, accept_of("bob"),
            "BOB accepts; royalty clause registered for (bob, 24)")
    sc.step("3-install-bob", FT, install_of("bob", {}),
            "BOB installs royalty rule, recipients [CAROL], caps "
            "10000/10000")
    sc.step("4-offer-mallory", FT, offer_to("mallory"),
            "DAVE offers the same royalty template to MALLORY")
    sc.step("5-accept-mallory", FT, accept_of("mallory"),
            "MALLORY accepts")
    sc.step("6-install-mallory", FT,
            install_of("mallory", {"max_per_period": 5}),
            "MALLORY installs royalty rule, recipients [CAROL], "
            "max_per_execution 10000, max_per_period 5 (the "
            "royalty amount itself)")
    sc.step("7-credit-bob-1", FT,
            credit_to("bob", 101, "scen2-credit-a1"),
            "DAVE credits BOB 101: royalty must pay CAROL 5")
    sc.step("8-replay-bob-1", FT,
            credit_to("bob", 101, "scen2-credit-a1"),
            "REPLAY: same crediting tx id, fresh sequence. The "
            "credit may land again; the royalty must NOT pay a "
            "second time (settlements unchanged)")
    sc.step("9-credit-bob-2", FT,
            credit_to("bob", 101, "scen2-credit-a2"),
            "A second DISTINCT 101 credit to BOB in the same "
            "period: record exactly what the plain template does")
    sc.step("10-credit-mallory-1", FT,
            credit_to("mallory", 101, "scen2-credit-b1"),
            "DAVE credits MALLORY 101: royalty pays CAROL 5")
    sc.step("11-credit-mallory-2", FT,
            credit_to("mallory", 101, "scen2-credit-b2"),
            "Second distinct 101 credit to MALLORY, same period, "
            "period cap already holding the first royalty's 5: "
            "record exactly what happens")
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Scenario 1 (named case 1): a 101 credit routed at 20% pays
exactly 20 onward and keeps 81, with exactly ONE fee charged in
the block -- plus the determinism battery (D1 two-node final
state hash, D2 fresh-node replay from genesis, D3 restart
mid-sequence).

Chain: BOB offers the shipped 20% route template to ALICE;
ALICE accepts and installs an arrival-only rule (recipients
[CAROL]); BOB credits ALICE 101. The rig boots both nodes
fresh for every step, so the install->credit sequence already
crosses cold restarts of both processes; step 4 is an explicit
extra restart with no transaction.

Expected (from the named case, F3 form): CAROL +20, ALICE +81,
BOB -(101 + one fee), the block proposer's gain exactly one
fee of 10 (genesis base fee), settlement
`arrival:scen1-credit-101` recorded once.
"""
from __future__ import annotations

import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import KEYS, Node, Scenario, db_reads, wait_sync  # noqa: E402

FT = "2026-12-16 12:00:00"


def main() -> None:
    sc = Scenario("scen1", "s1", {
        "bob": 1000000, "alice": 10000, "carol": 0, "dave": 0,
        "mallory": 0, "miner": 0})
    from consensus.payouts import TEMPLATE_PERCENTAGE_ROUTE_CLAUSE
    clause = TEMPLATE_PERCENTAGE_ROUTE_CLAUSE
    st: dict = {}

    def do_offer(prop, foll, rec):
        st["oid"], tx = sc.offer(prop, "bob", "alice", clause)
        rec["offer_id"] = st["oid"]
        rec["send"] = sc.send(prop, foll, tx)

    def do_accept(prop, foll, rec):
        rec["send"] = sc.send(
            prop, foll, sc.accept(prop, "alice", st["oid"], clause))

    def do_install(prop, foll, rec):
        tx = sc.install(prop, "alice", {
            "on_arrival": True,
            "recipients": [KEYS["carol"][1]]})
        rec["send"] = sc.send(prop, foll, tx)

    def do_credit(prop, foll, rec):
        tx = sc.credit(prop, "bob", "alice", 101, "scen1-credit-101")
        rec["send"] = sc.send(prop, foll, tx)

    sc.step("1-offer", FT, do_offer,
            "BOB offers the 20% route template to ALICE")
    sc.step("2-accept", FT, do_accept,
            "ALICE accepts; clause registered for (alice, 24)")
    sc.step("3-install", FT, do_install,
            "ALICE installs arrival-only route rule, recipients "
            "[CAROL], caps 10000/10000")
    sc.step("4-restart-noop", FT, None,
            "D3: explicit cold restart of both nodes mid-sequence "
            "(no transaction); heads must re-sync identically")
    last = sc.step("5-credit-101", FT, do_credit,
                   "BOB credits ALICE 101; the route must settle "
                   "20 to CAROL, 81 stays with ALICE, one fee total")

    # ---- determinism battery on this chain ---------------------
    pdb = last["db_proposer"]
    fdb = last["db_follower"]
    ph = (pdb.get("blocks") or [{}])[-1]
    fh = (fdb.get("blocks") or [{}])[-1]
    sc.fact({"step": "D1-two-node-hash", "kind": "determinism",
             "proposer_head": ph, "follower_head": fh,
             "state_hash_equal":
             ph.get("state_hash") == fh.get("state_hash"),
             "block_hash_equal": ph.get("hash") == fh.get("hash")})
    sc.statehash_recompute("proposer", sc.prop_tree, FT)
    sc.statehash_recompute("follower", sc.foll_tree, FT)

    # D2: a third node with a FRESH data directory (genesis only)
    # syncs the whole chain from the proposer and must land on
    # the same head state hash.
    replay_tree = os.path.join(sc.dir, "replay-tree")
    if os.path.exists(replay_tree):
        shutil.rmtree(replay_tree)
    shutil.copytree(
        sc.prop_tree, replay_tree,
        ignore=shutil.ignore_patterns("__pycache__", ".git",
                                      "*.pyc"))
    # wipe its data back to genesis only
    data_dir = os.path.join(replay_tree, "data")
    shutil.rmtree(data_dir)
    os.makedirs(data_dir)
    shutil.copy(os.path.join(sc.dir, "genesis.json"),
                os.path.join(data_dir, "genesis.json"))
    prop = Node(sc.dir, "s1-d2", "proposer", sc.prop_tree,
                sc.prop_rpc, sc.prop_p2p, FT, None)
    okp = prop.wait_ready()
    pid = prop.peer_id() or sc.state["peer_id"]
    bootstrap = json.dumps([{
        "peer_id": pid,
        "addrs": [f"/ip4/127.0.0.1/tcp/{sc.prop_p2p}"]}])
    repl = Node(sc.dir, "s1-d2", "follower", replay_tree,
                20221, 4423, FT, bootstrap)
    okr = repl.wait_ready()
    ok, el, ph2, rh = wait_sync(repl, prop, 300)
    repl.stop()
    prop.stop()
    rdb = db_reads(os.path.join(replay_tree, "data", "node.db"))
    rhead = (rdb.get("blocks") or [{}])[-1]
    sc.fact({"step": "D2-replay-from-genesis", "kind": "determinism",
             "prop_ready": okp, "replay_ready": okr,
             "sync_ok": ok, "sync_s": el,
             "proposer_head": ph2, "replay_head": rhead,
             "state_hash_equal":
             rhead.get("state_hash") == ph.get("state_hash"),
             "blocks_replayed": len(rdb.get("blocks") or []),
             "accounts_equal": rdb.get("accounts")
             == pdb.get("accounts")})
    sc.statehash_recompute("replay", replay_tree, FT)
    sc.fact({"step": "end", "kind": "done"})


if __name__ == "__main__":
    main()

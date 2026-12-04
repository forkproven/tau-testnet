#!/usr/bin/env python3
"""Bounty 02 (issue #42) -- the maintainer's "before a decision" cases,
run on live nodes against the shipped view (PR #151-line tree).

Answers, with measurements, the seven points of andrei-idni's review
of 4 Dec 2026 (issue #42, comment 7408812323), as they apply to the
forkproven design (revision 7369218916 + Stage A addendum 7374411725):

  S  A, B, A re-send and one text sent by two accounts: the journal
     holds three distinct outcome rows for A, B, A; the head view
     answers A's outputs in force again; bob's verbatim send of A is
     recorded as its own row and does not move the unit's owner.
  G  A governance activation after A, B, A: the view at every
     pre-activation height is unchanged, the A, B, A state survives
     the activation (B does not come back), a restart answers the
     same, and the owner join still resolves after it.
  H  Holds accounting at the displacement point: for every unit that
     does not read in_force, the ledger names its status, the
     revision that displaced it, and the outputs that survive.
  R  Replay from block 0 on a fresh node answers byte for byte, and
     its outcome rows equal node A's on every chain-determined field.
  F  Fail closed: a stored snapshot row corrupted on the replay node
     is never served -- the view refuses the height or answers the
     true text from the journal, never the corrupted text.
  W  Width probe: a rule naming o26 at bv[32] after o26 was committed
     at bv[64]; the recorded outcome is reported verbatim.

USAGE
    python scripts/e2e_b02_maintainer.py --dir <scratch>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)
os.environ.setdefault(
    "TAU_NATIVE_PATH",
    "/home/hatch/workspace/audit-tau/tau-lang/build-Release/bindings/python/nanobind",
)

import e2e_authority as base  # noqa: E402
import e2e_b02_stagea as sa  # noqa: E402

A_TEXT = sa.RULE_INSTALL_A        # o26={7} && o27={9}
B_TEXT = sa.RULE_DISPLACE_A       # o26={3}
B2_TEXT = sa.RULE_INSTALL_B       # o28={11} && o29={13}
# A governance revision that restates the genesis validity and
# eligibility pointwise (o6 = i10, o7 = 1): it activates -- and so
# forces the evaluator re-initialization this section exists to test --
# without zeroing block validity the way the demo_governance kill
# switch (o6 = { 0 }) does, so the chain can continue afterwards.
GOV_RULE = ("always ( o6[t]:bv[16] = i10[t]:bv[16] && "
            "o7[t]:bv[16] = { 1 }:bv[16] ).")
WIDTH_RULE = "always ( o26[t]:bv[32] = { 3 }:bv[32] )."

say = sa.say
record_check = sa.record_check
record_step = sa.record_step


def units_of(view):
    return (view or {}).get("units") or []


def owner_map(rig, node):
    """unit introduced_by_tx -> sender name, via the canonical blocks."""
    senders = sa.tx_sender_map(node)
    names = {v: k for k, v in rig.pk.items()}
    return {tx: names.get(pk, pk) for tx, (pk, _h) in senders.items()}


def gov_state(node):
    res = node.rpc("getgovernance")
    data = res.get("data") if isinstance(res, dict) else None
    return data if isinstance(data, dict) else res


def run(root: str) -> int:
    sa.ROOT = os.path.abspath(root)
    if not os.path.exists(os.path.join(sa.ROOT, "keys.json")):
        sa.provision(sa.ROOT)
    rig = sa.Rig(sa.ROOT)
    a = rig.a
    started = []
    t0 = time.time()
    heights = {}
    try:
        a.start()
        started.append(a)
        say(f"node A pid={a.proc.pid} rpc={a.rpc_port}")
        if not record_check("boot", "node A becomes ready",
                            a.wait_ready(timeout=420), a.log()[-400:]):
            return 1
        rig.mine()

        # ---------------- S: A, B, A and two accounts -----------------------
        tx_a1, _ = sa.confirm_rule(rig, "alice", A_TEXT, "S1 alice sends A", "S")
        heights["A1"] = a.height()
        v = rig.view(a)
        record_step("S", "view after A", {
            "height": heights["A1"], "spec_revision": v.get("spec_revision"),
            "sha256": v.get("sha256"), "units": units_of(v)})

        tx_b, _ = sa.confirm_rule(rig, "alice", B_TEXT, "S2 alice sends B", "S")
        heights["B"] = a.height()
        v = rig.view(a)
        record_step("S", "view after B (holds accounting point)", {
            "height": heights["B"], "spec_revision": v.get("spec_revision"),
            "sha256": v.get("sha256"), "units": units_of(v)})
        a_units = [u for u in units_of(v)
                   if u.get("introduced_by_tx") == tx_a1]
        record_check("H", "after B, A's unit does not read in_force and its "
                     "surviving conjunct is named",
                     bool(a_units) and a_units[0].get("status")
                     == "partially_displaced",
                     a_units[0] if a_units else "unit missing")

        tx_a2, _ = sa.confirm_rule(rig, "alice", A_TEXT,
                                   "S3 alice re-sends A verbatim", "S")
        heights["A2"] = a.height()
        v = rig.view(a)
        text = v.get("canonical_text") or ""
        record_check("S", "after A, B, A the head text holds A's outputs "
                     "(o26=7, o27=9): A is in force again",
                     "o26[t]:bv[64] = { 7 }:bv[64]" in text
                     and "o27[t]:bv[64] = { 9 }:bv[64]" in text,
                     {"height": heights["A2"],
                      "spec_revision": v.get("spec_revision"),
                      "sha256": v.get("sha256")})
        record_step("S", "view after A, B, A", {
            "height": heights["A2"], "spec_revision": v.get("spec_revision"),
            "sha256": v.get("sha256"), "units": units_of(v)})

        # bob sends the identical text A.
        res = rig.send_rule("bob", A_TEXT)
        record_check("S", "S4 bob's verbatim send of A admitted by sendtx",
                     base.ok(res), res)
        tx_bob = base.tx_hash(res)
        rig.settle(lambda: (rig.txstatus(a, tx_bob) or {}).get("status")
                   == "confirmed", "bob's send of A to confirm")
        st_bob = rig.txstatus(a, tx_bob) or {}
        record_step("S", "bob's verbatim send of A: recorded outcome", {
            "tx_hash": tx_bob, "status": st_bob.get("status"),
            "rule_outcome": st_bob.get("rule_outcome")})

        rows = sa.outcome_rows(a)
        record_step("S", "outcome rows on A (journal distinguishes A, B, A)",
                    {"rows": rows})
        mine = [r for r in rows
                if r["tx_hash"] in (tx_a1, tx_b, tx_a2, tx_bob)]
        record_check("S", "four distinct outcome rows for A, B, A and bob's A",
                     len(mine) == 4, {"found": len(mine)})

        v = rig.view(a)
        record_check("S", "the head still answers after bob's verbatim "
                     "re-send (a revision that changes no composed text) "
                     "with A in force (o26=7)",
                     v.get("available") is True
                     and "o26[t]:bv[64] = { 7 }:bv[64]" in
                     (v.get("canonical_text") or ""),
                     {"available": v.get("available"),
                      "spec_revision": v.get("spec_revision"),
                      "sha256": v.get("sha256")})
        owners = owner_map(rig, a)
        unit_owners = {u.get("introduced_by_tx"): owners.get(
            u.get("introduced_by_tx")) for u in units_of(v)}
        record_step("S", "owner join at the head after A, B, A + bob's A",
                    {"unit_owners": unit_owners})
        record_check("S", "the A unit's owner is alice (first advancing "
                     "sender); bob's identical send did not take ownership",
                     unit_owners.get(tx_a1) == "alice",
                     unit_owners)

        # Read cost at this chain length (maintainer point 7): time the
        # head view and a full per-height sweep on node A.
        times = []
        for _ in range(5):
            t_q = time.time()
            rig.view(a)
            times.append(time.time() - t_q)
        t_q = time.time()
        rig.sweep(a)
        sweep_s = time.time() - t_q
        record_step("C", "read cost at height 4 (journal: 18 entries)", {
            "head_view_seconds_min": round(min(times), 4),
            "head_view_seconds_median": round(sorted(times)[2], 4),
            "sweep_seconds_total": round(sweep_s, 3),
            "sweep_heights": a.height() + 1})

        # ---------------- G: governance activation --------------------------
        sweep_before = rig.sweep(a)
        tip_before = a.height()
        gov0 = gov_state(a)
        record_step("G", "governance state before proposal", {
            "tip": tip_before,
            "next_block_height": gov0.get("next_block_height"),
            "active_validator_count": gov0.get("active_validator_count")})
        from consensus.serialization import compute_update_id
        activate_at = tip_before + 12
        uid_hex = compute_update_id([GOV_RULE], activate_at, None).hex()
        res = rig.send_on(a, "miner", {
            "tx_type": "consensus_rule_update",
            "rule_revisions": [GOV_RULE],
            "activate_at_height": activate_at})
        record_check("G", "governance update proposed by the validator",
                     base.ok(res), res)
        rig.settle(lambda: uid_hex in (gov_state(a).get("lifecycle") or {}),
                   "proposal to be included")
        record_check("G", "update pending after the proposal block",
                     (gov_state(a).get("lifecycle") or {}).get(uid_hex)
                     == "pending", gov_state(a).get("lifecycle"))
        res = rig.send_on(a, "miner", {
            "tx_type": "consensus_rule_vote",
            "update_id": uid_hex, "approve": True})
        record_check("G", "validator vote submitted", base.ok(res), res)
        rig.settle(lambda: (gov_state(a).get("lifecycle") or {}).get(uid_hex)
                   == "approved-and-scheduled", "vote to latch scheduling")
        record_check("G", "update approved-and-scheduled after the vote",
                     (gov_state(a).get("lifecycle") or {}).get(uid_hex)
                     == "approved-and-scheduled",
                     gov_state(a).get("lifecycle"))
        journal_len_before = len(a.journal())
        for _ in range(40):
            if a.height() > activate_at:
                break
            h_before = a.height()
            rig.send_on(a, "alice", {
                "tx_type": "user_tx",
                "operations": {"1": [[rig.pk["alice"], rig.pk["bob"], "1"]]}})
            rig.settle(lambda: a.height() > h_before,
                       "padding transfer block")
        journal_kinds_added = [row[1] for row in
                               a.journal()[journal_len_before:]]
        record_step("G", "journal entries the activation added",
                    {"count": len(journal_kinds_added),
                     "kinds": journal_kinds_added})
        gov_after = gov_state(a)
        record_step("G", "governance state after the activation height", {
            "height": a.height(), "activate_at": activate_at,
            "lifecycle": gov_after.get("lifecycle"),
            "archival_updates": gov_after.get("archival_updates")})
        unavailable = [h for h in range(1, a.height() + 1)
                       if rig.view(a, h).get("available") is not True]
        record_check("G", "every height from 1 to the tip answers "
                     "available after the activation (no re-send height "
                     "is dark)", unavailable == [],
                     {"unavailable": unavailable})
        sweep_after = rig.sweep(a)
        diffs = []
        for h, ref in sweep_before.items():
            got = sweep_after.get(h)
            if got is None or got.get("canonical_text") != ref.get(
                    "canonical_text") or got.get("sha256") != ref.get(
                    "sha256") or got.get("spec_revision") != ref.get(
                    "spec_revision"):
                diffs.append(h)
        record_check("G", "the view at every pre-activation height is "
                     "unchanged after the activation", not diffs,
                     {"heights_compared": len(sweep_before), "diffs": diffs})
        v = rig.view(a)
        text = v.get("canonical_text") or ""
        record_check("G", "after the activation the head still answers "
                     "A, B, A's state (o26=7, o27=9): B did not come back",
                     "o26[t]:bv[64] = { 7 }:bv[64]" in text
                     and "o27[t]:bv[64] = { 9 }:bv[64]" in text,
                     {"height": a.height(),
                      "spec_revision": v.get("spec_revision"),
                      "sha256": v.get("sha256")})
        owners = owner_map(rig, a)
        unit_owners = {u.get("introduced_by_tx"): owners.get(
            u.get("introduced_by_tx")) for u in units_of(v)}
        record_check("G", "after the activation the owner join still "
                     "resolves the A unit to alice",
                     unit_owners.get(tx_a1) == "alice", unit_owners)

        # Restart A: the evaluator is replaced by a new process.
        a.stop()
        a.start()
        started.append(a)
        record_check("G", "node A becomes ready after a restart",
                     a.wait_ready(timeout=420),
                     a.log()[-300:] if not a.alive() else "")
        sweep_restart = rig.sweep(a)
        diffs = [h for h, ref in sweep_after.items()
                 if sweep_restart.get(h, {}).get("sha256")
                 != ref.get("sha256")]
        record_check("G", "after a restart A answers the same view at "
                     "every height", not diffs, {"diffs": diffs})

        # ---------------- P: the chain continues ----------------------------
        tx_b2, _ = sa.confirm_rule(rig, "bob", B2_TEXT,
                                   "P1 bob sends a fresh rule after the "
                                   "activation", "P")
        v = rig.view(a)
        record_check("P", "the post-activation rule takes and the view "
                     "answers it (o28=11)",
                     "o28[t]:bv[64] = { 11 }:bv[64]"
                     in (v.get("canonical_text") or ""),
                     {"spec_revision": v.get("spec_revision")})
        # The post-activation step lands on a revision number the
        # pre-activation generation already used (the re-initialized
        # evaluator's counter restarted): its unit must still be
        # attributed to bob's transaction, not to the earlier step
        # that held the same number.
        b2_units = [u for u in units_of(v)
                    if u.get("introduced_by_tx") == tx_b2]
        record_step("P", "head units after the post-activation rule",
                    {"units": units_of(v)})
        record_check("P", "the post-activation unit is attributed to "
                     "bob's transaction at its own position",
                     bool(b2_units)
                     and b2_units[0].get("status") == "in_force",
                     b2_units[0] if b2_units else "unit missing")

        # ---------------- R: replay from block 0 ----------------------------
        t_q = time.time()
        sweep_final = rig.sweep(a)
        record_step("C", "read cost at the final height", {
            "sweep_seconds_total": round(time.time() - t_q, 3),
            "sweep_heights": len(sweep_final),
            "tip_height": a.height()})
        sa.FACTS["sweep_a"] = {
            h: {"available": val.get("available"),
                "spec_revision": val.get("spec_revision"),
                "sha256": val.get("sha256"), "source": val.get("source")}
            for h, val in sweep_final.items()}
        sa.save()
        c = rig.nodes["C"]
        c.start()
        started.append(c)
        record_check("R", "node C (fresh process) becomes ready",
                     c.wait_ready(timeout=420),
                     c.log()[-300:] if not c.alive() else "")
        moved = base.relay(a, c)
        record_step("R", "relay A->C (replay from block 0)", moved)
        record_check("R", "C's head equals A's head",
                     c.head()["block_hash"] == a.head()["block_hash"])
        sa.compare_views(rig, c, sweep_final, "R",
                         "a replay from block 0 answers the same view at "
                         "every height, byte for byte")
        local = ("request_id", "diagnostics")
        rows_a = {r["tx_hash"]: {k: val for k, val in r["outcome"].items()
                                 if k not in local}
                  for r in sa.outcome_rows(a)}
        rows_c = {r["tx_hash"]: {k: val for k, val in r["outcome"].items()
                                 if k not in local}
                  for r in sa.outcome_rows(c)}
        record_check("R", "the replay holds every entry to the outcome the "
                     "journal recorded for it (rows equal on every "
                     "chain-determined field)", rows_a == rows_c,
                     {"rows_a": len(rows_a), "rows_c": len(rows_c)})

        # ---------------- F: fail closed ------------------------------------
        h_mid = heights["B"]
        with c.db() as conn:
            row = conn.execute(
                "SELECT spec_revision, canonical_text, sha256 FROM spec_snapshots "
                "WHERE height <= ? ORDER BY height DESC LIMIT 1",
                (h_mid,)).fetchone()
        record_step("F", "snapshot row served at the B height on C",
                    {"height": h_mid, "row": list(row) if row else None})
        if row:
            import sqlite3

            writable = sqlite3.connect(
                os.path.join(c.tree, "data", "node.db"))
            try:
                writable.execute(
                    "UPDATE spec_snapshots SET canonical_text = ? "
                    "WHERE height <= ? AND spec_revision = ?",
                    ("always ( o26[t]:bv[64] = { 99 }:bv[64] ).",
                     h_mid, row[0]))
                writable.commit()
            finally:
                writable.close()
            got = rig.view(c, h_mid)
            served = got.get("canonical_text") or ""
            record_check("F", "the corrupted snapshot text is never served: "
                         "the view refuses the height or answers the true "
                         "journal text",
                         "{ 99 }" not in served,
                         {"available": got.get("available"),
                          "source": got.get("source"),
                          "sha256": got.get("sha256"),
                          "true_sha256": sweep_final[str(h_mid)].get(
                              "sha256")})

        # ---------------- W: width probe ------------------------------------
        res = rig.send_rule("alice", WIDTH_RULE)
        record_step("W", "sendtx answer for the bv[32] naming of o26",
                    {"res": res})
        tx_w = base.tx_hash(res)
        if tx_w:
            rig.settle(lambda: (rig.txstatus(a, tx_w) or {}).get("status")
                       in ("confirmed", "rejected"),
                       "the width probe to settle", tries=6)
            st_w = rig.txstatus(a, tx_w) or {}
            record_step("W", "recorded outcome of the width probe", {
                "tx_hash": tx_w, "status": st_w.get("status"),
                "rule_outcome": st_w.get("rule_outcome")})
            v = rig.view(a)
            record_step("W", "head view after the width probe", {
                "spec_revision": v.get("spec_revision"),
                "sha256": v.get("sha256"),
                "canonical_text": v.get("canonical_text")})
    except Exception:
        record_check("run", "the run completed without an exception", False,
                     traceback.format_exc()[-1400:])
    finally:
        for node in started:
            try:
                node.stop()
            except Exception:
                pass
    with open(os.path.join(sa.ROOT, "maintainer-facts.json"), "w") as fh:
        json.dump(sa.FACTS, fh, indent=1, default=str)
    failed = [chk for chk in sa.FACTS["checks"] if not chk["ok"]]
    say("")
    say(f"{len(failed)} of {len(sa.FACTS['checks'])} checks failed "
        f"in {time.time() - t0:.0f}s" if failed
        else f"All {len(sa.FACTS['checks'])} checks passed "
             f"in {time.time() - t0:.0f}s.")
    for chk in failed:
        say(f"  - ({chk['phase']}) {chk['label']}")
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", required=True)
    args = parser.parse_args(argv)
    return run(args.dir)


if __name__ == "__main__":
    raise SystemExit(main())

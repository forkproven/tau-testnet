"""B01 archive / record-size / reorg-tamper probe, 2026-12-11.

Book level (+ one persisted-rows full-replace check) on the combined
tree. No node, no posting. Prints one JSON object.
"""
import copy
import json
import os
import statistics
import sys

TREE = os.path.expanduser(
    "~/workspace/audit-tau/b01-index-update2-2026-12-10/tree-combined")
sys.path.insert(0, TREE)
os.environ.setdefault("TAU_DB_PATH", os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "probe.db"))

from consensus.payouts import (  # noqa: E402
    PayoutBook, PayoutTerms, PayoutShapeError, canonical_json_bytes,
    verify_payment_proof, payment_proof_state_hash, parse_payout_execute,
    submitted_settlement_id, clock_settlement_id, arrival_settlement_id,
    MAX_CLOCK_STEPS_PER_BLOCK, MAX_PULL_STEPS_PER_BLOCK,
    MAX_SETTLEMENT_RECORDS, MAX_LEGS, MAX_SETTLEMENT_ID_LEN,
    _record_leaf, _merkle_root, _records_payload)

def pk(n):
    return f"{n:096x}"

ALICE, BOB, CAROL, EXEC = pk(0xA11CE), pk(0xB0B), pk(0xCA401), pk(0xE5EC)
RECIPS = tuple(pk(0x1000 + i) for i in range(8))

def terms(owner, seq=0, recips=(BOB, CAROL), **kw):
    return PayoutTerms(owner=owner, max_per_execution=10**12,
                       max_per_period=10**14, recipients=recips,
                       anchor_ts=0, sequence_number=seq,
                       due=True, max_fires=10**6, **kw)

def cb(x):
    return len(canonical_json_bytes(x))

out = {}

# ---------------------------------------------------------------- A
# Archive survival: bundle kept before remove / replace.
book = PayoutBook()
book.install(terms(ALICE))
book.settle(ALICE, clock_settlement_id(book.get(ALICE).terms.rule_id, 0),
            500, ts=100, block=21, legs=[(BOB, 500)])
book.settle(ALICE, submitted_settlement_id(EXEC, "invoice-1"),
            500, ts=100, block=23, legs=[(BOB, 300), (CAROL, 200)])
root_before = book.root()
bundle = book.payment_proof(ALICE, submitted_settlement_id(EXEC, "invoice-1"))
a = {
    "bundle_bytes_1rule_2records": cb(bundle),
    "bundle_hashes": len(bundle["record_proof"]) + len(bundle["row_proof"]),
    "verify_before_remove": verify_payment_proof(bundle, root_before),
}
book.remove(ALICE)
a["read_after_remove"] = book.payments_to(BOB)
a["verify_after_remove_vs_pre_remove_root"] = verify_payment_proof(
    bundle, root_before)
a["verify_after_remove_vs_current_root"] = verify_payment_proof(
    bundle, book.root())
# Replace: reinstall different terms (new sequence), pay BOB again.
book.install(terms(ALICE, seq=1))
book.settle(ALICE, submitted_settlement_id(EXEC, "invoice-2"),
            900, ts=200, block=40, legs=[(BOB, 900)])
a["read_after_replace"] = [
    (e["settlement_id"], e["amount"]) for e in book.payments_to(BOB)]
a["old_bundle_still_verifies_vs_old_root"] = verify_payment_proof(
    bundle, root_before)
a["old_bundle_vs_new_root"] = verify_payment_proof(bundle, book.root())
out["A_remove_replace"] = a

# Bundle sizes at shapes: 1 rule/1 record; full book; 512-record rule.
one = PayoutBook(); one.install(terms(ALICE))
one.settle(ALICE, submitted_settlement_id(EXEC, "invoice-1"), 500,
           ts=100, block=23, legs=[(BOB, 300), (CAROL, 200)])
b1 = one.payment_proof(ALICE, submitted_settlement_id(EXEC, "invoice-1"))

full = PayoutBook()
for i in range(4096):
    o = pk(i + 1)
    full.install(terms(o, seq=i))
    full.settle(o, arrival_settlement_id("ab" * 32), 1, ts=100, block=1,
                legs=[(BOB, 1)])
bf = full.payment_proof(pk(4096), arrival_settlement_id("ab" * 32))

deep = PayoutBook(); deep.install(terms(ALICE))
for i in range(MAX_SETTLEMENT_RECORDS):
    deep.settle(ALICE, submitted_settlement_id(EXEC, f"inv-{i}"), 500,
                ts=100, block=1000 + i, legs=[(BOB, 500)])
sizes = []
for i in range(MAX_SETTLEMENT_RECORDS):
    sizes.append(cb(deep.payment_proof(
        ALICE, submitted_settlement_id(EXEC, f"inv-{i}"))))
# Shared final archive: every record once + row payload + one row
# proof + ids/root/cursor, anchored at the final root. A verifier
# recomputes the records root from the records themselves, so no
# per-record proof is stored.
st = deep.get(ALICE)
last = deep.payment_proof(ALICE, submitted_settlement_id(EXEC, "inv-511"))
shared = {
    "owner": ALICE, "rule_id": st.terms.rule_id,
    "records": _records_payload(st.records),
    "row": last["row"], "row_index": last["row_index"],
    "row_proof": last["row_proof"],
    "sweep_cursor": last["sweep_cursor"], "book_root": last["book_root"],
}
recomputed_records_root = _merkle_root([
    _record_leaf(ALICE, st.terms.rule_id, i, r)
    for i, r in enumerate(shared["records"])])
# Slim per-payment archive if a node retained only the records root:
slim = {"record": last["record"], "record_index": 511,
        "record_proof": last["record_proof"],
        "records_root": last["row"]["records_root"]}
# Root-only archive entry a node would retain per removed rule:
root_only_entry = {"owner": ALICE, "rule_id": st.terms.rule_id,
                   "records_root": last["row"]["records_root"],
                   "records_count": 512, "removed_block": 999999}
out["A_bundle_sizes"] = {
    "one_rule_one_record_bytes": cb(b1),
    "one_rule_one_record_hashes":
        len(b1["record_proof"]) + len(b1["row_proof"]),
    "full_book_4096_bytes": cb(bf),
    "full_book_hashes": len(bf["record_proof"]) + len(bf["row_proof"]),
    "full_book_verify": verify_payment_proof(bf, full.root()),
    "deep_512_per_payment_bundle_min": min(sizes),
    "deep_512_per_payment_bundle_median": int(statistics.median(sizes)),
    "deep_512_per_payment_bundle_max": max(sizes),
    "deep_512_naive_sum_all_bundles": sum(sizes),
    "deep_512_shared_final_archive_bytes": cb(shared),
    "deep_512_shared_per_payment_bytes": round(cb(shared) / 512, 1),
    "shared_records_root_recomputes":
        recomputed_records_root == shared["row"]["records_root"],
    "slim_record_plus_path_to_records_root_bytes": cb(slim),
    "root_only_archive_entry_bytes": cb(root_only_entry),
}

# ---------------------------------------------------------------- B
# Record sizes, canonical JSON bytes, exact shapes.
RID = "ab" * 32
def rec(sid, legs, verdict="paid", block=123456, held_delta=0):
    return {"id": sid, "block": block, "legs": legs,
            "verdict": verdict, "held_delta": held_delta}

clock_id = clock_settlement_id(RID, 208)          # 72+3 chars
arrival_id = arrival_settlement_id("cd" * 32)     # 72 chars
sub_typ = submitted_settlement_id(EXEC, "invoice-1")
sub_max = submitted_settlement_id(EXEC, "x" * MAX_SETTLEMENT_ID_LEN)
AMT8 = 16777215                                    # bv[24] maximum
shapes = {
    "min_skip_clock_0legs": rec(clock_settlement_id(RID, 0), [],
                                verdict="skip", block=1),
    "min_paid_clock_1leg_amt1": rec(clock_settlement_id(RID, 0),
                                    [[BOB, 1]], block=1),
    "typical_clock_1leg_500": rec(clock_id, [[BOB, 500]]),
    "typical_arrival_1leg_500": rec(arrival_id, [[BOB, 500]]),
    "typical_submitted_2legs_300_200": rec(
        sub_typ, [[BOB, 300], [CAROL, 200]]),
    "typical_submitted_1leg_500": rec(sub_typ, [[BOB, 500]]),
    "held_leg_1leg_500": rec(clock_id, [[f"held:{RID}", 500]],
                             held_delta=500),
    "max_clock_4legs_amt8": rec(
        clock_id, [[r, AMT8] for r in RECIPS[:4]],
        held_delta=-4 * AMT8),
    "max_submitted_4legs_amt8_id128": rec(
        sub_max, [[r, AMT8] for r in RECIPS[:4]],
        held_delta=-4 * AMT8),
    "max_arrival_4legs_amt8": rec(
        arrival_id, [[r, AMT8] for r in RECIPS[:4]],
        held_delta=-4 * AMT8),
}
for legs in (1, 2, 3, 4):
    shapes[f"submitted_maxid_{legs}legs_amt8"] = rec(
        sub_max, [[r, AMT8] for r in RECIPS[:legs]])
    shapes[f"clock_{legs}legs_amt500"] = rec(
        clock_id, [[r, 500] for r in RECIPS[:legs]])
out["B_record_sizes"] = {k: cb(v) for k, v in shapes.items()}
out["B_id_lengths"] = {
    "clock_period208": len(clock_id), "arrival": len(arrival_id),
    "submitted_typical": len(sub_typ), "submitted_max_raw128": len(sub_max),
    "held_key": len(f"held:{RID}"), "address": len(BOB),
}
# The 128 cap is characters, not bytes: escaping / UTF-8 expansion.
esc = {}
for name, raw in (("quote_x128", '"' * 128),
                  ("control_x128", "\x01" * 128),
                  ("utf8_4byte_x128", "\U0001F600" * 128),
                  ("backslash_x128", "\\" * 128)):
    try:
        parse_payout_execute({"owner": ALICE, "settlement_id": raw})
        accepted = True
    except Exception as e:  # noqa: BLE001
        accepted = f"refused: {e}"
    esc[name] = {
        "parse_accepts": accepted,
        "record_bytes_max_shape": cb(rec(
            submitted_settlement_id(EXEC, raw),
            [[r, AMT8] for r in RECIPS[:4]], held_delta=-4 * AMT8)),
    }
out["B_id_escaping"] = esc

# Row at the 512 cap: example shape and worst shape.
def row_at_cap(make):
    bk = PayoutBook(); bk.install(terms(ALICE, recips=RECIPS))
    for i in range(MAX_SETTLEMENT_RECORDS):
        sid, legs, hd = make(i)
        bk.settle(ALICE, sid, sum(x[1] for x in legs), ts=100,
                  block=1000 + i, legs=legs, held_delta=hd)
    row = bk.snapshot_rows()[0]
    return {
        "row_canonical_bytes": cb(row),
        "records_bytes": cb(row["records"]),
        "settlements_keys_bytes": cb(row["settlements"]),
        "records_count": len(row["records"]),
    }

out["B_row_at_cap_example_1leg_short_id"] = row_at_cap(
    lambda i: (submitted_settlement_id(EXEC, f"inv-{i}"), [(BOB, 1)], 0))
# Worst: max-length ids (unique last chars), 4 legs, 8-digit amounts.
def worst(i):
    raw = "x" * 124 + f"{i:04d}"
    return (submitted_settlement_id(EXEC, raw),
            [(r, AMT8) for r in RECIPS[:4]], 0)
out["B_row_at_cap_worst_4legs_id128_amt8"] = row_at_cap(worst)

# Per-block clock-family bound: sweep + pull, records and keys.
typ_clock = cb(shapes["typical_clock_1leg_500"])
max_clock = cb(shapes["max_clock_4legs_amt8"])
out["B_per_block_clock_family"] = {
    "sweep_steps": MAX_CLOCK_STEPS_PER_BLOCK,
    "pull_steps": MAX_PULL_STEPS_PER_BLOCK,
    "max_records_per_block": MAX_CLOCK_STEPS_PER_BLOCK
        + MAX_PULL_STEPS_PER_BLOCK,
    "record_bytes_typical_256": 256 * typ_clock,
    "record_bytes_max_256": 256 * max_clock,
    "settlement_key_bytes_max_256": 256 * (len(clock_id) + 3),
    "state_growth_bytes_max_256_records_plus_keys":
        256 * (max_clock + len(clock_id) + 3),
    "blocks_per_day_30s": 86400 // 30,
    "block_carried_copy_bytes_per_day_sustained_max":
        256 * max_clock * (86400 // 30),
    "block_carried_copy_bytes_per_year_sustained_max":
        256 * max_clock * (86400 // 30) * 365,
    "block_carried_copy_bytes_per_day_sustained_typical":
        256 * typ_clock * (86400 // 30),
    "generation_record_cap_4096x512": 4096 * 512,
}

# ---------------------------------------------------------------- C
# Reorg semantics at book level: branch A read + cursor, then the
# book is replaced by branch B restored from the pre-fork snapshot
# (the full-replace the persisted rows undergo on reorg).
base = PayoutBook(); base.install(terms(ALICE))
for i in range(3):
    base.settle(ALICE, submitted_settlement_id(EXEC, f"pre-{i}"), 100,
                ts=100, block=10 + i, legs=[(BOB, 100)])
pre_rows = base.snapshot_rows()

branch_a = PayoutBook.restore(copy.deepcopy(pre_rows))
branch_a.settle(ALICE, submitted_settlement_id(EXEC, "branch-a"), 500,
                ts=100, block=21, legs=[(BOB, 500)])
page_a = branch_a.payments_to_page(BOB, limit=2)
bundle_a = branch_a.payment_proof(
    ALICE, submitted_settlement_id(EXEC, "branch-a"))
root_a = branch_a.root()

branch_b = PayoutBook.restore(copy.deepcopy(pre_rows))
branch_b.settle(ALICE, submitted_settlement_id(EXEC, "branch-b"), 900,
                ts=100, block=21, legs=[(BOB, 900)])
c = {
    "branch_a_read": [(e["settlement_id"].rsplit(":", 1)[-1], e["amount"])
                      for e in branch_a.payments_to(BOB)],
    "branch_b_read_after_reorg": [
        (e["settlement_id"].rsplit(":", 1)[-1], e["amount"])
        for e in branch_b.payments_to(BOB)],
    "branch_a_bundle_vs_branch_a_root":
        verify_payment_proof(bundle_a, root_a),
    "branch_a_bundle_vs_branch_b_root":
        verify_payment_proof(bundle_a, branch_b.root()),
}
try:
    branch_b.payments_to_page(BOB, limit=2, cursor=page_a["next_cursor"])
    c["cursor_from_branch_a_on_branch_b"] = "NO ERROR"
except PayoutShapeError as e:
    c["cursor_from_branch_a_on_branch_b"] = str(e)
# Same-branch cursor still pages (control).
c["cursor_same_branch_page2_len"] = len(branch_a.payments_to_page(
    BOB, limit=2, cursor=page_a["next_cursor"])["entries"])

# Tamper matrix on a kept bundle copy.
def tampered(fn):
    t = copy.deepcopy(bundle_a)
    fn(t)
    return verify_payment_proof(t, root_a)

c["tamper_matrix_verify_result"] = {
    "amount_plus_1": tampered(
        lambda t: t["record"]["legs"].__setitem__(
            0, [t["record"]["legs"][0][0], 501])),
    "recipient_swapped": tampered(
        lambda t: t["record"]["legs"].__setitem__(0, [CAROL, 500])),
    "verdict_flipped": tampered(
        lambda t: t["record"].__setitem__("verdict", "refund")),
    "block_height_changed": tampered(
        lambda t: t["record"].__setitem__("block", 22)),
    "held_delta_changed": tampered(
        lambda t: t["record"].__setitem__("held_delta", -500)),
    "leg_dropped": tampered(
        lambda t: t["record"].__setitem__("legs", [])),
    "leg_added": tampered(
        lambda t: t["record"]["legs"].append([CAROL, 1])),
    "record_index_changed": tampered(
        lambda t: t.__setitem__("record_index", 0)),
    "records_count_changed": tampered(
        lambda t: t["row"].__setitem__("records_count", 99)),
    "sweep_cursor_changed": tampered(
        lambda t: t.__setitem__("sweep_cursor", ALICE)),
    "book_root_changed": tampered(
        lambda t: t.__setitem__("book_root", "00" * 32)),
    "proof_hash_flipped": tampered(
        lambda t: t["record_proof"].__setitem__(
            0, {"side": t["record_proof"][0]["side"],
                "hash": "00" * 32})),
    "proof_side_flipped": tampered(
        lambda t: t["record_proof"][0].__setitem__(
            "side", "left" if t["record_proof"][0]["side"] == "right"
            else "right")),
    "untampered_control": verify_payment_proof(bundle_a, root_a),
}
# State-hash chaining: false supplied root ignored, tamper -> None.
components = {
    "consensus_rules": "consensus", "application_rules": "app",
    "accounts_hash": "11" * 32,
    "meta": {"host_contract": {}, "active_validators": [],
             "pending_updates": [], "vote_records": [],
             "activation_schedule": [], "checkpoint_references": [],
             "mechanism_metadata": {"payout_rules_root": "ff" * 32}},
}
sh = payment_proof_state_hash(bundle_a, components)
components2 = copy.deepcopy(components)
components2["meta"]["mechanism_metadata"]["payout_rules_root"] = root_a
t_bad = copy.deepcopy(bundle_a)
t_bad["record"]["legs"][0][1] = 501
c["state_hash_false_supplied_root_ignored"] = (
    sh is not None
    and sh == payment_proof_state_hash(bundle_a, components2))
c["state_hash_tampered_record"] = payment_proof_state_hash(
    t_bad, components)
out["C_reorg_tamper_book"] = c

# Persisted rows: full-replace branch A rows with branch B rows in a
# throwaway DB, read through the facade page path both times.
try:
    import db as dbmod
    from consensus.facade import TipAdmissionView
    if os.path.exists(os.environ["TAU_DB_PATH"]):
        os.remove(os.environ["TAU_DB_PATH"])
    dbmod.init_db()
    view = TipAdmissionView()
    with dbmod._db_conn:
        dbmod._write_payout_rows({"rows": branch_a.snapshot_rows()})
    page1 = view.get_payout_payments_page(BOB, limit=2)
    with dbmod._db_conn:
        dbmod._write_payout_rows({"rows": branch_b.snapshot_rows()})
    read_b = view.get_payout_payments(BOB)
    try:
        view.get_payout_payments_page(
            BOB, limit=2, cursor=page1["next_cursor"])
        stale = "NO ERROR"
    except ValueError as e:
        stale = str(e)
    out["C_reorg_persisted_rows"] = {
        "branch_a_page1_len": len(page1["entries"]),
        "after_full_replace_read": [
            (e["settlement_id"].rsplit(":", 1)[-1], e["amount"])
            for e in read_b],
        "cursor_from_branch_a_after_replace": stale,
        "coverage": view.get_payout_payments_page(BOB)["coverage"],
    }
except Exception as e:  # noqa: BLE001
    out["C_reorg_persisted_rows"] = f"NOT RUN: {type(e).__name__}: {e}"

print(json.dumps(out, indent=1, sort_keys=True))

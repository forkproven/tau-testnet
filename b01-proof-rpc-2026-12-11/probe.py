"""B01 payment-proof RPC exposure probe, 2026-12-11.

Facade + getpayouts handler level on the combined tree, throwaway
SQLite DB beside this file. Prints one JSON object; every check is
asserted, so a clean exit is the pass.
"""
import copy
import json
import os
import sys

TREE = os.path.expanduser(
    "~/workspace/audit-tau/b01-index-update2-2026-12-10/tree-combined")
sys.path.insert(0, TREE)
os.environ["TAU_DB_PATH"] = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "probe.db")
if os.path.exists(os.environ["TAU_DB_PATH"]):
    os.remove(os.environ["TAU_DB_PATH"])

import db  # noqa: E402
from commands import getpayouts  # noqa: E402
from consensus.facade import TipAdmissionView  # noqa: E402
from consensus.payouts import (  # noqa: E402
    MAX_PAYMENT_PROOF_BYTES, PayoutBook, PayoutTerms,
    canonical_json_bytes, verify_payment_proof)

A, B, C = "aa" * 48, "bb" * 48, "cc" * 48
SETTLEMENT = "submitted:" + "dd" * 48 + ":invoice 1 (final)"
out = {}


def write(book):
    db.init_db()
    with db._db_lock:
        db._write_payout_rows(
            {"rows": book.snapshot_rows(), "root": book.root()})
        db._db_conn.commit()


def rpc(cmd):
    return json.loads(getpayouts.execute(cmd, None))


# --- fetch via facade and RPC handler, verify offline, tamper ---
book = PayoutBook()
state = book.install(PayoutTerms(
    owner=A, max_per_execution=10000, max_per_period=10000,
    recipients=(B, C), period_kind=1, anchor_ts=1795564800,
    sequence_number=1))
state.records.append({"id": SETTLEMENT, "block": 23,
                      "legs": [[B, 300], [C, 200]], "verdict": "paid",
                      "held_delta": 0})
state.settlements.append(SETTLEMENT)
write(book)
view = TipAdmissionView()
facade_bundle = view.get_payout_payment_proof(A, SETTLEMENT)
reply = rpc(f"getpayouts {A} proof {SETTLEMENT}")
assert reply["status"] == "ok", reply
rpc_bundle = reply["data"]["payment_proof"]
out["facade_equals_book_bundle"] = facade_bundle == book.payment_proof(
    A, SETTLEMENT)
out["rpc_equals_facade_bundle"] = rpc_bundle == facade_bundle
out["bundle_bytes_typical"] = len(canonical_json_bytes(rpc_bundle))
out["rpc_reported_bytes"] = reply["data"]["payment_proof_bytes"]
out["verify_offline"] = verify_payment_proof(rpc_bundle, book.root())
forged = copy.deepcopy(rpc_bundle)
forged["record"]["legs"][0] = [B, 301]
out["tamper_leg_rejected"] = not verify_payment_proof(forged, book.root())
assert out["facade_equals_book_bundle"] and out["rpc_equals_facade_bundle"]
assert out["verify_offline"] and out["tamper_leg_rejected"]
assert out["bundle_bytes_typical"] == out["rpc_reported_bytes"]

# --- named errors: missing record, then removal ---
reply = rpc(f"getpayouts {A} proof submitted:nope")
out["missing_record_code"] = reply["error"]["code"]
assert reply["error"]["code"] == "PAYOUT_RECORD_NOT_FOUND"
kept, old_root = rpc_bundle, rpc_bundle["book_root"]
write(PayoutBook())  # rule removed: persisted book no longer has it
reply = rpc(f"getpayouts {A} proof {SETTLEMENT}")
out["after_remove_code"] = reply["error"]["code"]
out["after_remove_message"] = reply["error"]["message"]
assert reply["error"]["code"] == "PAYOUT_RULE_NOT_INSTALLED"
assert "before removal" in reply["error"]["message"]
out["kept_bundle_verifies_after_remove"] = verify_payment_proof(
    kept, old_root)
assert out["kept_bundle_verifies_after_remove"]

# --- stored-root mismatch refused by name ---
write(book)
with db._db_lock:
    db._db_conn.execute(
        "UPDATE payout_book_meta SET value = ? WHERE key = 'book_root'",
        ("00" * 32,))
    db._db_conn.commit()
reply = rpc(f"getpayouts {A} proof {SETTLEMENT}")
out["stored_root_mismatch_code"] = reply["error"]["code"]
assert reply["error"]["code"] == "PAYOUT_PROOF_UNAVAILABLE"

# --- worst-shape bundle size vs the enforced bound ---
big = PayoutBook()
owners = [f"{i:096x}" for i in range(4096)]
recips = tuple(f"{0xf000 + i:096x}" for i in range(8))
target = None
for i, owner in enumerate(owners):
    st = big.install(PayoutTerms(
        owner=owner, max_per_execution=16777215,
        max_per_period=16777215, recipients=recips, period_kind=1,
        anchor_ts=1795564800, sequence_number=999999))
    if i == 0:
        target = st
worst_id = "submitted:" + "ab" * 48 + ":" + "\x01" * 128
for j in range(512):
    target.records.append({
        "id": worst_id if j == 511 else f"submitted:{'ab' * 48}:inv-{j}",
        "block": 999999, "legs": [[r, 16777215] for r in recips[:4]],
        "verdict": "paid", "held_delta": -67108860})
    target.settlements.append(target.records[-1]["id"])
big.sweep_cursor = owners[-1]
bundle = big.payment_proof(owners[0], worst_id)
out["bundle_bytes_worst_shape"] = len(canonical_json_bytes(bundle))
out["worst_hashes"] = len(bundle["record_proof"]) + len(bundle["row_proof"])
out["bound_bytes"] = MAX_PAYMENT_PROOF_BYTES
out["worst_within_bound"] = (
    out["bundle_bytes_worst_shape"] <= MAX_PAYMENT_PROOF_BYTES)
out["worst_verifies"] = verify_payment_proof(bundle, bundle["book_root"])
assert out["worst_within_bound"] and out["worst_verifies"]

# --- bound enforcement trips by name, never truncates ---
huge = PayoutBook()
st = huge.install(PayoutTerms(
    owner=A, max_per_execution=10 ** 3000,
    max_per_period=10 ** 3000, recipients=(B, C), period_kind=1,
    anchor_ts=1795564800, sequence_number=1, due=True,
    max_total=10 ** 3000))
st.records.append({"id": "clock:x:0", "block": 1, "legs": [[B, 1]],
                   "verdict": "paid", "held_delta": 0})
st.settlements.append("clock:x:0")
try:
    huge.payment_proof(A, "clock:x:0")
    out["oversize_code"] = None
except Exception as exc:  # named PayoutProofTooLarge
    out["oversize_code"] = getattr(exc, "code", type(exc).__name__)
assert out["oversize_code"] == "PAYOUT_PROOF_TOO_LARGE"

# --- expensive tier (same command, same bucket) ---
import server  # noqa: E402
out["getpayouts_expensive"] = "getpayouts" in server._EXPENSIVE_COMMANDS
limiter = server._RpcLimiter(1000.0)
out["expensive_burst_allowed_of_12"] = sum(
    limiter.allow("getpayouts", 1000.0) for _ in range(12))
assert out["getpayouts_expensive"]
assert out["expensive_burst_allowed_of_12"] == 2

print(json.dumps(out, indent=2, sort_keys=True))
print("ALL CHECKS PASSED")

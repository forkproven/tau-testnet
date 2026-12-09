#!/usr/bin/env python3
"""Diagnose the item6b rule_offer sendtx error: boot one proposer
from the item6b tree, send the standing-payment offer, print the
FULL response; then the same with the composition clause."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util
spec = importlib.util.spec_from_file_location(
    "i6b", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "item6b_driver.py"))
i6b = importlib.util.module_from_spec(spec)
sys.modules["i6b"] = i6b
# prevent main() from running: the module guards with __main__ check
spec.loader.exec_module(i6b)

Node, ALICE_SK, ALICE_PK, BOB_SK, BOB_PK = (
    i6b.Node, i6b.ALICE_SK, i6b.ALICE_PK, i6b.BOB_SK, i6b.BOB_PK)
PROP_TREE = i6b.PROP_TREE

node = Node("proposer", PROP_TREE, i6b.PROP_RPC, i6b.PROP_P2P,
            "2027-01-30 12:00:00", None)
print("ready:", node.wait_ready())
try:
    import hashlib
    sys.path.insert(0, PROP_TREE)
    sys.path.insert(0, os.path.join(PROP_TREE, "tests"))
    import chain_state  # noqa: F401
    from commands.sendtx import _get_signing_message_bytes
    from consensus.tx_signing import set_network_binding
    from consensus.payouts import TEMPLATE_STANDING_PAYMENT_CLAUSE
    import test_stage_b_composition as COMP
    from py_ecc.bls import G2Basic

    gdb = i6b.db_reads(os.path.join(PROP_TREE, "data", "node.db"))
    set_network_binding(gdb["genesis_hash"])
    print("binding:", gdb["genesis_hash"][:16])

    def sign(payload, sk):
        digest = hashlib.sha256(
            _get_signing_message_bytes(payload)).digest()
        payload["signature"] = G2Basic.Sign(sk, digest).hex()
        return payload

    def base_tx(sender_pk, sk, tx):
        seq = node.rpc(f"getsequence {sender_pk}")["data"][
            "sequence_number"]
        tx.setdefault("tx_id", f"diag-{sender_pk[:6]}-{seq}-"
                               f"{tx['tx_type']}")
        tx["sender_pubkey"] = sender_pk
        tx["sequence_number"] = seq
        tx["expiration_time"] = i6b.FAR
        tx.setdefault("expire_at_height", 1000)
        tx.setdefault("fee_limit", "1000")
        return sign(tx, sk)

    GUARDED = (
        "always ( ( i30[t]:bv[16] = { #x0001 }:bv[16]"
        " || i30[t]:bv[16] = { #x0002 }:bv[16]"
        " || i30[t]:bv[16] = { #x0003 }:bv[16] )"
        " -> ( o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = { #x0001f4 }:bv[24]"
        " && o22[t]:bv[24] = { #x000000 }:bv[24] ) ).")
    for label, clause in (
            ("standing", TEMPLATE_STANDING_PAYMENT_CLAUSE),
            ("guarded", GUARDED),
            ("composition", COMP.COMPOSITION_CLAUSE_V2)):
        oid_resp = node.rpc("getofferid '" + json.dumps({
            "sender_pubkey": BOB_PK, "recipient_pubkey": ALICE_PK,
            "rule_text": clause, "expire_at_height": 1000,
        }, separators=(",", ":")) + "'")
        print(label, "getofferid:", json.dumps(oid_resp)[:300])
        tx = base_tx(BOB_PK, BOB_SK, {
            "tx_type": "rule_offer", "recipient_pubkey": ALICE_PK,
            "rule_text": clause, "expire_at_height": 1000})
        resp = node.rpc("sendtx '" + json.dumps(
            tx, separators=(",", ":")) + "'")
        print(label, "sendtx:", json.dumps(resp)[:600])
finally:
    node.stop()

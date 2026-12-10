"""Proof bundle -> book root -> meta hash -> state_hash -> block hash,
on a real apply_block run (scripted evaluator harness)."""
import copy, hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tree"))
sys.path.insert(0, os.path.join(HERE, "tree", "tests"))
from test_payouts_apply import (Chain, ALICE, BOB, CAROL, MALLORY, PROPOSER,
    SK_BOB, install_tx, _ts, _sign)
from block import Block, sha256_hex
from chain_state import compute_accounts_hash
from consensus.governance import build_mechanism_metadata
from consensus.payouts import (PAYOUT_STREAM_INDEX, canonical_json_bytes,
    clock_settlement_id, parse_payout_install, payment_proof_state_hash,
    verify_payment_proof)

JAN15, FEB1, FEB15 = _ts(2026,1,15,12), _ts(2026,2,1), _ts(2026,2,15,12)
ch = Chain({ALICE: 10_000, BOB: 1_000, CAROL: 0, MALLORY: 0, PROPOSER: 0})
ch.lm.rule_offers.accepted_clauses[(ALICE, PAYOUT_STREAM_INDEX)] = \
    "always (o20[t] = 1)."
tx = install_tx(recipients=[BOB], anchor_ts=FEB1, max_per_execution=1000,
                max_per_period=10_000, extra={"due": True, "max_fires": 12})
ch.block([tx], height=20, ts=JAN15)
assert ch.accepted(tx)
terms = parse_payout_install(tx)
ch.legs = {20: "1", 21: "100", 22: "0"}
pull = {"tx_id": "pull-proof", "tx_type": "payout_execute",
        "sender_pubkey": BOB, "sequence_number": 0,
        "expiration_time": 9_999_999_999, "expire_at_height": 1000,
        "fee_limit": "100", "owner": ALICE, "settlement_id": "",
        "gross": 0, "pull_clock": True}
pull = _sign(pull, SK_BOB)
result = ch.block([pull], height=21, ts=FEB15)
assert ch.accepted(pull), ch.receipt(pull)
sid = clock_settlement_id(terms.rule_id, 0)
bundle = ch.book.payment_proof(ALICE, sid)
lm = ch.lm
meta_snap = result.next_snapshot.metadata
# Node-supplied components, mirroring ConsensusLifecycleManager.
# consensus_meta_hash exactly; payout root deliberately omitted.
mech = build_mechanism_metadata(
    lm.effective_quorum_policy(), lm.effective_eligibility_mode(),
    lm.effective_fee_beneficiary(),
    rule_offers_root=("" if lm.rule_offers.is_empty()
                      else lm.rule_offers.offers_root().hex()),
    rule_clauses_root=("" if lm.rule_offers.is_empty()
                       else lm.rule_offers.clauses_root().hex()),
    max_rule_txs_per_block=lm.max_rule_txs_per_block,
    approval_requests_root=("" if lm.approval_requests.is_empty()
                            else lm.approval_requests.requests_root().hex()),
    approval_slots_active=lm.approval_slots_active,
    retractable_transfers_root=lm.retractable_transfers.root().hex(),
    payout_rules_root="",  # omitted: verifier derives it from bundle
    grants_root=("" if lm.grants.is_empty() else lm.grants.root()),
    faucet_amount=lm.faucet_amount)
def _hex(v):
    return v.hex() if isinstance(v, (bytes, bytearray)) else str(v)
components = {
    "consensus_rules": meta_snap["consensus_rules_state"],
    "application_rules": result.next_snapshot.tau_bytes.decode("utf-8"),
    "accounts_hash": compute_accounts_hash(ch.bal, ch.seq).hex(),
    "meta": {
        "host_contract": {},
        "active_validators": [_hex(v) for v in lm.active_validators],
        "pending_updates": [_hex(v) for v in lm.pending_updates],
        "vote_records": [[_hex(uid), _hex(voter)]
                         for uid, voters in lm.votes.items()
                         for voter in voters],
        "activation_schedule": [[int(h), _hex(v)]
                                for h, v in lm.scheduled_updates],
        "checkpoint_references": [],
        "mechanism_metadata": mech,
    },
}
derived = payment_proof_state_hash(bundle, components)
header_state = result.next_snapshot.state_hash
# The header the proposer publishes: createblock sets header.state_hash
# from the apply result and recomputes block_hash over canonical bytes.
blk = Block.create(block_number=21, previous_hash="00" * 32,
                   transactions=[pull], proposer_pubkey=PROPOSER,
                   timestamp=FEB15, state_hash=header_state)
out = {
    "settlement_id": sid,
    "record": bundle["record"],
    "bundle_bytes": len(canonical_json_bytes(bundle)),
    "bundle_hashes": len(bundle["record_proof"]) + len(bundle["row_proof"]),
    "book_root": bundle["book_root"],
    "verify_to_book_root": verify_payment_proof(bundle, bundle["book_root"]),
    "components_bytes": len(canonical_json_bytes(components)),
    "consensus_rules_bytes": len(components["consensus_rules"].encode()),
    "application_rules_bytes": len(components["application_rules"].encode()),
    "mechanism_metadata_keys": sorted(mech),
    "derived_state_hash": derived,
    "header_state_hash": header_state,
    "state_hash_matches": derived == header_state,
    "block_hash": blk.block_hash,
    "block_hash_recomputed": sha256_hex(blk.header.canonical_bytes()),
    "block_hash_matches": blk.block_hash == sha256_hex(blk.header.canonical_bytes()),
    "bob": ch.bal[BOB], "fires": ch.book.get(ALICE).fires,
}
# Withholding / tampering: every case must fail to reach header state.
def attempt(mut_bundle=None, mut_components=None):
    b = copy.deepcopy(bundle); c = copy.deepcopy(components)
    if mut_bundle: mut_bundle(b)
    if mut_components: mut_components(c)
    got = payment_proof_state_hash(b, c)
    return {"derived": got, "reaches_header": got == header_state}
out["withhold_consensus_rules"] = attempt(
    mut_components=lambda c: c.pop("consensus_rules"))
out["withhold_application_rules"] = attempt(
    mut_components=lambda c: c.pop("application_rules"))
out["withhold_accounts_hash"] = attempt(
    mut_components=lambda c: c.pop("accounts_hash"))
out["withhold_meta"] = attempt(mut_components=lambda c: c.pop("meta"))
out["withhold_mechanism_metadata"] = attempt(
    mut_components=lambda c: c["meta"].pop("mechanism_metadata"))
out["withhold_active_validators"] = attempt(
    mut_components=lambda c: c["meta"].pop("active_validators"))
out["false_accounts_hash"] = attempt(
    mut_components=lambda c: c.update(accounts_hash="00" * 32))
out["false_vote_quorum"] = attempt(mut_components=lambda c:
    c["meta"]["mechanism_metadata"].update(vote_quorum="unanimity"))
out["false_payout_root_supplied_ignored"] = attempt(mut_components=lambda c:
    c["meta"]["mechanism_metadata"].update(payout_rules_root="00" * 32))
out["tamper_record_amount_plus1"] = attempt(
    mut_bundle=lambda b: b["record"]["legs"].__setitem__(
        0, [b["record"]["legs"][0][0], b["record"]["legs"][0][1] + 1]))
out["tamper_bundle_book_root"] = attempt(
    mut_bundle=lambda b: b.update(book_root="00" * 32))
out["empty_components"] = {"derived": payment_proof_state_hash(bundle, {}),
                           "reaches_header": False}
out["loadavg"] = os.getloadavg()
print(json.dumps(out, indent=1, default=str))

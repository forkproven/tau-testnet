#!/usr/bin/env python3
"""Packet-shape / canonicalization / tx-envelope / getpayouts-bound probe.

Run from the copied tree:  python ../probe.py
Prints outcomes only; run before and after the patch and diff.
No rival names, no posting. Exact hashes/byte counts; timings labelled.
"""
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tree"))

from consensus import periods
from consensus.fees import MAX_FEE_VALUE, parse_fee_limit
from consensus.payouts import (
    LEG_STREAMS, MAX_LEGS, PayoutBook, PayoutShapeError, PayoutTerms,
    fire_verdict, legs_from_outputs, parse_payout_execute,
    parse_payout_install, parse_payout_pull, parse_payout_remove,
    parse_payout_source, validate_payout_shape,
)
from consensus.rule_offers import (
    MAX_CLAUSE_COMPARISONS, MAX_OFFER_RULE_BYTES, RuleOfferShapeError,
    canonicalize_clause_v1, clause_body_v1, clause_comparison_count,
    clause_output_streams, clause_paren_depth, normalize_offer_rule_text,
    screen_clause_structure, validate_clause_target,
)
from consensus.serialization import (
    clause_entry_vector, compute_clause_registry_root, compute_offer_id,
    encode_clause_entry, encode_rule_offer,
)
from consensus.tx_signing import signing_message_bytes

A, B, C, D = "aa" * 48, "bb" * 48, "cc" * 48, "dd" * 48
JAN1 = 1767225600
TERMS = PayoutTerms(owner=A, max_per_execution=1000, max_per_period=1500,
                    recipients=(B, C), period_kind=periods.PERIOD_MONTH,
                    anchor_ts=JAN1, sequence_number=1)


def show(label, fn):
    try:
        print(f"{label}: {fn()!r}")
    except Exception as exc:  # noqa: BLE001 - probe prints refusal class
        print(f"{label}: RAISES {type(exc).__name__}: {exc}")


print("== 1. packet shape: legs_from_outputs staging ==")
print(f"MAX_LEGS={MAX_LEGS} LEG_STREAMS={LEG_STREAMS}")
CASES = {
    "count0_absent_beyond": {20: "0", 37: "0"},
    "count0_zero_beyond": {20: "0", 21: "0", 22: "0", 23: "0", 24: "0",
                           25: "0", 26: "0", 27: "0", 28: "0", 37: "0"},
    "count0_stray_amount_o21": {20: "0", 21: "500", 22: "0", 37: "0"},
    "count0_stray_index_o22": {20: "0", 21: "0", 22: "1", 37: "1"},
    "count0_stray_held_index": {20: "0", 21: "0", 22: "255", 37: "0"},
    "count1_clean": {20: "1", 21: "10", 22: "0", 37: "1"},
    "count1_stray_pair2": {20: "1", 21: "10", 22: "0",
                           23: "999", 24: "1", 37: "1"},
    "count1_stray_pair4_index_only": {20: "1", 21: "10", 22: "0",
                                      28: "255", 37: "1"},
    "count3_stray_pair4": {20: "3", 21: "10", 22: "0", 23: "10",
                           24: "1", 25: "10", 26: "255",
                           27: "7", 28: "0", 37: "1"},
    "count4_full": {20: "4", 21: "10", 22: "0", 23: "10", 24: "1",
                    25: "10", 26: "255", 27: "10", 28: "0", 37: "1"},
    "count_absent_stray": {21: "500", 22: "0", 37: "1"},
    "count_absent_clean": {37: "0"},
    "empty": {},
    "count0_garbage_stray": {20: "0", 21: "garbage", 37: "0"},
    "count0_negative_stray": {20: "0", 21: "-5", 37: "0"},
    "count1_o29_nonzero": {20: "1", 21: "10", 22: "0", 29: "1", 37: "1"},
    "count1_o30_o36_nonzero": {20: "1", 21: "10", 22: "0",
                               30: "9", 36: "9", 37: "1"},
    "count5_over_max": {20: "5", 21: "10", 22: "0"},
    "count1_zero_amount": {20: "1", 21: "0", 22: "0"},
    "verdict0_with_legs": {20: "1", 21: "10", 22: "0", 37: "0"},
    "verdict2_no_legs": {20: "0", 37: "2"},
    "verdict1_no_legs": {20: "0", 37: "1"},
    "count_garbage": {20: "garbage", 21: "500", 22: "0", 37: "1"},
    "index_garbage": {20: "1", 21: "10", 22: "garbage", 37: "1"},
    "amount_garbage": {20: "1", 21: "garbage", 22: "0", 37: "1"},
    "verdict_garbage": {20: "1", 21: "10", 22: "0", 37: "garbage"},
    "count_empty_string": {20: "", 21: "500", 22: "0"},
    "leg_literal_forms": {20: "{ #x01 }:bv[24]", 21: "result: { #x0a }:bv[24]",
                          22: "{ 0 }:bv[24]", 37: "{ #b1 }:bv[24]"},
}
for name, outputs in CASES.items():
    show(name, lambda o=outputs: (fire_verdict(o),
                                  legs_from_outputs(o, TERMS)))

print("\n-- evidence clause appendix vs own rule --")
ev_path = (Path(__file__).resolve().parents[1]
           / "b01-consolidation-audit-2026-12-10" / "evidence-clause.txt")
ev = ev_path.read_bytes().decode()
print(f"evidence bytes={len(ev.encode())} "
      f"sha256={hashlib.sha256(ev.encode()).hexdigest()}")
body = clause_body_v1(ev)
canon = canonicalize_clause_v1(ev)
print(f"canonical==submitted: {canon == ev}")
print(f"body bytes={len(body.encode())} "
      f"body sha256={hashlib.sha256(body.encode()).hexdigest()}")
print(f"comparisons={clause_comparison_count(body)} "
      f"depth={clause_paren_depth(body)} "
      f"streams={clause_output_streams(body)} "
      f"target={validate_clause_target(body)} "
      f"screen={screen_clause_structure(body)!r}")
# Branch packets exactly as the appendix text writes them (amounts
# instantiated); fields a branch does not write are absent, then zero.
BRANCHES = {
    "arrival_kind1_count3": {20: "3", 21: "70", 22: "0", 23: "20",
                             24: "255", 25: "10", 26: "1", 37: "1"},
    "submitted_kind2_count1": {20: "1", 21: "100", 22: "0", 37: "1"},
    "skip_count0_verdict0": {20: "0", 37: "0"},
    "refund_kind3_count1_verdict2": {20: "1", 21: "250", 22: "0", 37: "2"},
}
for name, outputs in BRANCHES.items():
    show(name + "_absent_beyond",
         lambda o=outputs: legs_from_outputs(o, TERMS))
    zeroed = {s: outputs.get(s, "0") for s in range(20, 29)}
    zeroed[37] = outputs[37]
    show(name + "_zero_beyond",
         lambda o=zeroed: legs_from_outputs(o, TERMS))

print("\n== 6. canonicalize_clause_v1 / clause_body_v1 byte-exact ==")
print(f"MAX_OFFER_RULE_BYTES={MAX_OFFER_RULE_BYTES} "
      f"MAX_CLAUSE_COMPARISONS={MAX_CLAUSE_COMPARISONS}")
BASE = ("always (o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = { #x00000a }:bv[24]"
        " && o22[t]:bv[24] = { #x000000 }:bv[24]"
        " && o37[t]:bv[24] = { #x000001 }:bv[24]).")
VARIANTS = {
    "base": BASE,
    "spaced_tokens": ("always ( o20 [t] : bv[24] = { #x000001 } : bv[24]"
                      " && o21 [t] : bv[24] = { #x00000a } : bv[24]"
                      " && o22 [t] : bv[24] = { #x000000 } : bv[24]"
                      " && o37 [t] : bv[24] = { #x000001 } : bv[24] ) ."),
    "tight_braces": BASE.replace("{ #x000001 }", "{#x000001}")
                        .replace("{ #x00000a }", "{#x00000a}")
                        .replace("{ #x000000 }", "{#x000000}"),
    "short_hex": BASE.replace("#x000001", "#x01").replace("#x00000a", "#x0a")
                     .replace("#x000000", "#x00"),
    "binary_literal": BASE.replace("{ #x000001 }", "{ #b00000001 }"),
    "comments_directive_lines": (
        "#tau payout\n# a comment\n" + BASE.replace(" && ", "\n  && ")
        + " # trailing\n"),
    "extra_whitespace": "  always   (  " + BASE[len("always ("):-2] + "  )  .  ",
    "no_trailing_period": BASE[:-1],
    "double_period": BASE + ".",
    "always_no_space": "always(" + BASE[len("always ("):-1] + ".",
}
bodies = {}
for name, text in VARIANTS.items():
    def _v(t=text):
        b, target = normalize_offer_rule_text(t)
        bodies[name] = b
        return {
            "submitted_bytes": len(t.encode()),
            "canonical_bytes": len(canonicalize_clause_v1(t).encode()),
            "body_bytes": len(b.encode()),
            "body_sha256": hashlib.sha256(b.encode()).hexdigest(),
            "offer_id": compute_offer_id(
                offerer_pubkey=B, recipient_pubkey=A, rule_text=t,
                expire_at_height=1000).hex(),
            "registry_root_1entry": compute_clause_registry_root(
                {(A, 24): b}).hex(),
            "entry_bytes": len(encode_clause_entry(A, 24, b)),
            "comparisons": clause_comparison_count(b),
            "depth": clause_paren_depth(b),
            "streams": clause_output_streams(b),
            "target": target,
        }
    show(name, _v)
print(f"distinct_bodies={len(set(bodies.values()))} of {len(bodies)} variants")
print(f"distinct_offer_ids_note: offer_id hashes the RAW submitted "
      f"rule_text (encode_rule_offer bytes for base="
      f"{len(encode_rule_offer(B, A, BASE, 1000))})")
for name, text in {
    "two_units": BASE + " " + BASE,
    "nested_always": "always (always (o20[t]:bv[24] = { #x01 }:bv[24])).",
    "sometimes": "always (sometimes (o20[t]:bv[24] = { #x01 }:bv[24])).",
    "i12_reference": ("always (i12[t]:bv[384] = { #x00 }:bv[384]"
                      " -> o20[t]:bv[24] = { #x01 }:bv[24])."),
    "unbalanced": "always ((o20[t]:bv[24] = { #x01 }:bv[24]).",
    "empty_body": "always ( ).",
    "not_always": "o20[t]:bv[24] = { #x01 }:bv[24].",
    "comment_eats_literal_hash": BASE + " #x comment",
}.items():
    show("reject_" + name, lambda t=text: clause_body_v1(t))
# Comparison count under spaced spelling: total-count regex, no
# condition/assignment split exists to move between.
for name in ("base", "spaced_tokens"):
    print(f"comparisons[{name}]={clause_comparison_count(bodies[name])} "
          f"equals_signs={bodies[name].count('=')}")

print("\n== 7. signed tx envelope allowlists ==")
COMMON = {"sender_pubkey": A, "sequence_number": 7,
          "expiration_time": 1893456000, "fee_limit": 10,
          "expire_at_height": 5000, "signature": "00" * 96}
TXS = {
    "install": {**COMMON, "tx_type": "payout_rule_install",
                "max_per_execution": 1000, "max_per_period": 1500,
                "recipients": [B, C], "period_kind": 2,
                "anchor_ts": JAN1, "due": True, "on_arrival": False,
                "locked": False, "end_period_index": 100,
                "max_fires": None, "max_total": None, "clock_retries": 2,
                "destination_signature": "11" * 96},
    "remove": {**COMMON, "tx_type": "payout_rule_remove",
               "rule_id": "ab" * 32, "destination_signature": "11" * 96},
    "submitted": {**COMMON, "tx_type": "payout_execute", "owner": A,
                  "settlement_id": "inv-1", "gross": 100,
                  "source": "free"},
    "pull": {**COMMON, "tx_type": "payout_execute", "owner": A,
             "settlement_id": "", "gross": 0, "source": "free",
             "pull_clock": True},
}
MUTATIONS = {
    "operations": {"1": [[A, B, 5]]}, "custom_inputs": {"26": ["9"]},
    "amount": 999, "event_id": "x", "holding_id": "y", "tx_id": "z",
    "due": False, "on_arrival": True, "end_period_index": 3,
    "max_fires": 1, "max_total": 1, "clock_retries": 0,
    "locked": True, "source": "held", "pull_clock": True,
    "destination_signature": "22" * 96, "rule_id": "cd" * 32,
    "settlement_id": "inv-2", "gross": 101, "owner": B,
    "max_per_execution": 1001, "recipients": [C, B],
    "fee_limit": 11, "sequence_number": 8,
}
for name, tx in TXS.items():
    signed = signing_message_bytes(tx)
    keys = sorted(json.loads(signed))
    print(f"{name}: signing_bytes={len(signed)} keys={keys}")
    unchanged, changed = [], []
    for field, value in MUTATIONS.items():
        mutated = {**tx, field: value}
        (changed if signing_message_bytes(mutated) != signed
         else unchanged).append(field)
    print(f"{name}: mutation_changes_signing_bytes={changed}")
    print(f"{name}: mutation_leaves_signing_bytes={unchanged}")
# Type coercion in the parsers (envelope strictness).
show("install_due_string_false",
     lambda: parse_payout_install({**TXS["install"], "due": "false"}).due)
show("install_clock_retries_float",
     lambda: parse_payout_install(
         {**TXS["install"], "clock_retries": 2.9}).clock_retries)
show("install_max_string",
     lambda: parse_payout_install(
         {**TXS["install"], "max_per_execution": "1000"}).max_per_execution)
show("install_validate_now",
     lambda: validate_payout_shape(
         parse_payout_install(TXS["install"]), now_ts=JAN1))
show("execute_gross_bool",
     lambda: parse_payout_execute({**TXS["submitted"], "gross": True}))
show("execute_settlement_id_int",
     lambda: parse_payout_execute({**TXS["submitted"], "settlement_id": 42}))
show("pull_clock_string",
     lambda: parse_payout_pull({"pull_clock": "true"}))
show("source_uppercase", lambda: parse_payout_source({"source": "FREE"}))
show("remove_rule_id_int", lambda: parse_payout_remove(
    {"sender_pubkey": A, "rule_id": 42}))
print(f"MAX_FEE_VALUE={MAX_FEE_VALUE}")
for raw in (10, "10", "+10", " 10 ", "010", 0, -1, "-1", MAX_FEE_VALUE,
            MAX_FEE_VALUE + 1, str(MAX_FEE_VALUE + 1), True, 10.0,
            "0x10", "", None):
    tx = {**TXS["submitted"], "fee_limit": raw}
    print(f"fee_limit {raw!r}: parse={parse_fee_limit(raw)!r} "
          f"signing_sha256="
          f"{hashlib.sha256(signing_message_bytes(tx)).hexdigest()[:16]}")

print("\n== 8. getpayouts request bound ==")
import server  # noqa: E402  (tree module; import cost is the point of tiers)
print(f"expensive_commands={sorted(server._EXPENSIVE_COMMANDS)}")
print(f"getpayouts_expensive={'getpayouts' in server._EXPENSIVE_COMMANDS}")
print(f"general burst={server._RPC_BURST} refill={server._RPC_REFILL_PER_SEC}/s "
      f"expensive burst={server._EXPENSIVE_BURST} "
      f"refill={server._EXPENSIVE_REFILL_PER_SEC}/s "
      f"concurrency={server._EXPENSIVE_RPC_CONCURRENCY}")
for cmd in ("getpayouts", "getblocks"):
    limiter = server._RpcLimiter(1000.0)
    allowed = [limiter.allow(cmd, 1000.0) for _ in range(12)]
    print(f"limiter_same_instant[{cmd}] allowed={sum(allowed)} of 12 "
          f"pattern={''.join('1' if x else '0' for x in allowed)}")
    limiter = server._RpcLimiter(1000.0)
    allowed = [limiter.allow(cmd, 1000.0 + 2.0 * i) for i in range(12)]
    print(f"limiter_every_2s[{cmd}] allowed={sum(allowed)} of 12")

# Scan cost (machine figures, medians): full book, 1 record/rule;
# and a 256-rule x 512-record shape (x16 = full-book cap arithmetic).
def _book(n_rules, n_records):
    book = PayoutBook()
    for i in range(n_rules):
        owner = f"{i:096x}"
        terms = PayoutTerms(owner=owner, max_per_execution=1000,
                            max_per_period=1500, recipients=(B,),
                            period_kind=periods.PERIOD_MONTH,
                            anchor_ts=JAN1, sequence_number=1)
        state = book.install(terms)
        state.records = [
            {"id": f"s{j}", "block": j, "legs": [[B, 1]],
             "verdict": "paid", "held_delta": 0}
            for j in range(n_records)]
    return book

for n_rules, n_records in ((4096, 1), (256, 512)):
    book = _book(n_rules, n_records)
    times = []
    for _ in range(5):
        t0 = time.perf_counter()
        page = book.payments_to_page(B, limit=100)
        times.append(time.perf_counter() - t0)
    print(f"scan rules={n_rules} records/rule={n_records} "
          f"records_scanned={page['coverage']['records_scanned']} "
          f"entries_page={len(page['entries'])} "
          f"median_s={statistics.median(times):.4f} "
          f"times={[round(t, 4) for t in times]}")
# RPC-path shape (facade): rows fetched once for the digest, fetched
# and JSON-parsed again in get_payout_payments, parsed a third time
# for records_scanned. Simulate the parse/digest/scan work over
# records_json strings (no DB lock held during parsing in facade).
import hashlib as _hl
for n_rules, n_records in ((4096, 1), (256, 512)):
    rows = [(f"{i:064x}", f"{i:096x}", json.dumps(
        [{"id": f"s{j}", "block": j, "legs": [[B, 1]],
          "verdict": "paid", "held_delta": 0}
         for j in range(n_records)])) for i in range(n_rules)]
    times = []
    for _ in range(3):
        t0 = time.perf_counter()
        digest = _hl.sha256(json.dumps(
            [[r[0], r[1], r[2]] for r in rows],
            sort_keys=True).encode()).hexdigest()
        entries = 0
        for _rid, _owner, records_json in rows:
            for record in json.loads(records_json):
                if sum(int(a) for recipient, a in record["legs"]
                       if recipient == B):
                    entries += 1
        scanned = sum(len(json.loads(r[2])) for r in rows)
        times.append(time.perf_counter() - t0)
    print(f"rpc_scan_sim rules={n_rules} records/rule={n_records} "
          f"records_scanned={scanned} entries={entries} "
          f"digest={digest[:16]} median_s={statistics.median(times):.4f} "
          f"times={[round(t, 4) for t in times]}")
print("probe done")

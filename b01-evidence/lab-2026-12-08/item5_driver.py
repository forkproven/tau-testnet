#!/usr/bin/env python3
"""Item 5 (2026-12-08 lab): ONE production block apply stepping 128
REAL composition clauses -- the run Item 2 could not do.

Item 2 measured the K-05 saturated sweep with a SCRIPTED evaluator
(Chain._multi returning fixed legs) and measured the real clause's
native evaluation cost separately; the combined block figure was a
labelled derivation. This driver removes the script: the same K-05
Chain harness (gap-widen-2026-12-07/b01-k05/tree @ 5b5e7e4), the
same saturated construction, but Chain._multi routes every payout
evaluation (stream-3 marker present) to the REAL native Tau
interpreter, seeded exactly as item1b_driver.py seeds it (transfer
rule + genesis consensus rules + ONE composition clause -- here the
DECOMPOSED clause, the design's current text, item1b-texts.json).

What is production code here: consensus/engine.py apply_block,
the block-end clock sweep with the 128 budget + consensus cursor,
consensus/payouts.py book (settle_clock / snapshot_rows / root),
and the native interpreter's evaluation of the real clause.
What is harness: the Chain parent snapshot (metadata dict), the
base outputs for non-payout evaluations (identical to the scripted
harness), and the seeding of the book facts held=500 /
held_drawn_total=250 per owner after install -- the state an
organic arrival+draw history leaves (that organic provenance is
proven on live nodes in Items 4/4b; this run seeds the identical
fact values to isolate the block-apply measurement). With held
500 and drawn 250 the
clause's clock branch returns verdict 2 (refund): one leg of the
full held balance to recipient 0. So every stepped rule FIRES --
this is not a skip-shaped sweep.

Modes:
  --smoke    3 owners, 1 sweep block (routing validation)
  --full     300 owners x NREPS fresh chains; sweep blocks at
             JAN1 step 128 / 128 / 44, cursor checked per block

Lab only. Writes item5-facts.json (full) / prints facts (smoke).
"""
import argparse
import json
import os
import statistics
import sys
import time

LAB = os.path.dirname(os.path.abspath(__file__))
TREE = "/home/hatch/workspace/audit-tau/gap-widen-2026-12-07/b01-k05/tree"
NATIVE = ("/home/hatch/workspace/audit-tau/tau-lang/build-Release/"
          "bindings/python/nanobind")
os.environ.setdefault("TAU_NATIVE_PATH", NATIVE)
sys.path.insert(0, NATIVE)
sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)

ap = argparse.ArgumentParser()
ap.add_argument("--smoke", action="store_true")
ap.add_argument("--full", action="store_true")
ap.add_argument("--reps", type=int, default=3)
args = ap.parse_args()

import chain_state  # noqa: E402
import tau_manager  # noqa: E402
import tau_native  # noqa: E402
from consensus import periods  # noqa: E402
from consensus.payouts import PAYOUT_STREAM_INDEX, PayoutBook  # noqa: E402
from test_payout_triggers import JAN1, WEEK, Chain, _key, install_tx  # noqa: E402

# ------------------------------------------------------------------
# Seed the native spec (item1b discipline, on the k05 tree).
# ------------------------------------------------------------------
texts = json.load(open(os.path.join(LAB, "item1b-texts.json")))
CLAUSE = texts["new_decomposed_clause"]

t_seed0 = time.perf_counter()
iface = tau_native.TauInterface(os.path.join(TREE, "genesis.tau"))
tau_manager.tau_direct_interface = iface
tau_manager.tau_test_mode = False
tau_manager.tau_ready.set()
chain_state.save_application_rules_state("")
with open(os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")) as fh:
    tau_manager.communicate_with_tau(
        rule_text=fh.read(), target_output_stream_index=0,
        apply_rules_update=False, source="item5-seed-transfer")
with open(os.path.join(TREE, "data", "genesis.json")) as fh:
    consensus_rules = json.load(fh)["consensus_rules"]
tau_manager.communicate_with_tau(
    rule_text=chain_state._preprocess_tau_spec_text(consensus_rules),
    target_output_stream_index=0, apply_rules_update=False,
    source="item5-seed-genesis-consensus")
tau_manager.communicate_with_tau(
    rule_text=CLAUSE, target_output_stream_index=0,
    apply_rules_update=True, source="item5-seed-decomposed-clause")
SEED_S = time.perf_counter() - t_seed0

REAL_MULTI = tau_manager.communicate_with_tau_multi

# ------------------------------------------------------------------
# Native-backed Chain._multi with instrumentation.
# ------------------------------------------------------------------
STATS = {"native_calls": 0, "native_s": 0.0, "native_each": [],
         "base_calls": 0, "errors": []}


def native_multi(self, **kwargs):
    vals = kwargs.get("input_stream_values") or {}
    out = {1: str(vals.get(1, "0")), 8: "0", 9: str(self.fee), 5: "1"}
    marker = vals.get(3)
    if isinstance(marker, str) and marker.startswith("{ #x"):
        kw = dict(kwargs)
        kw["wait_for_ready"] = False
        t0 = time.perf_counter()
        try:
            res = REAL_MULTI(**kw)
        except Exception as exc:  # recorded, then re-raised
            STATS["errors"].append(f"{type(exc).__name__}: {exc}")
            raise
        dt = time.perf_counter() - t0
        STATS["native_calls"] += 1
        STATS["native_s"] += dt
        STATS["native_each"].append(dt)
        merged = dict(out)
        for k, v in (res or {}).items():
            merged[int(k)] = v
        return merged
    STATS["base_calls"] += 1
    return out


Chain._multi = native_multi

_orig_settle_clock = PayoutBook.settle_clock
SETTLE = {"calls": 0, "s": 0.0}


def timed_settle_clock(self, *a, **kw):
    t0 = time.perf_counter()
    r = _orig_settle_clock(self, *a, **kw)
    SETTLE["calls"] += 1
    SETTLE["s"] += time.perf_counter() - t0
    return r


PayoutBook.settle_clock = timed_settle_clock

SK_SINK, SINK = _key(77777)
PROPOSER = "d4" * 48


def pct(data, q):
    s = sorted(data)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]

def dist(data):
    if not data:
        return None
    return {"n": len(data), "min": min(data),
            "median": statistics.median(data), "p95": pct(data, 0.95),
            "max": max(data), "mean": statistics.mean(data),
            "sum": sum(data)}


def build_chain(n_owners):
    pairs = [_key(20_000 + i) for i in range(n_owners)]
    balances = {pk: 10_000 for _, pk in pairs}
    balances[SINK] = 0
    balances[PROPOSER] = 0
    ch = Chain(balances)
    txs = []
    for sk, pk in pairs:
        ch.lm.rule_offers.accepted_clauses[(pk, PAYOUT_STREAM_INDEX)] = (
            "always (o20[t] = 1).")
        txs.append(install_tx(
            owner=pk, sk=sk, seq=0, recipients=[SINK],
            period_kind=periods.PERIOD_WEEK,
            extra={"due": True, "max_fires": 10}))
    t0 = time.perf_counter()
    ch.block(txs, height=20, ts=JAN1 - 3600)
    install_s = time.perf_counter() - t0
    for tx in txs:
        assert ch.accepted(tx), ch.receipt(tx)
    owners = ch.book.owners()
    assert len(owners) == n_owners
    return ch, owners, install_s


def seed_book_facts(ch, owners, held=500, drawn=250):
    for pk in owners:
        st = ch.book.get(pk)
        st.held = held
        st.held_drawn_total = drawn


def sweep_block(ch, height, ts=JAN1):
    STATS.update({"native_calls": 0, "native_s": 0.0, "native_each": [],
                  "base_calls": 0, "errors": []})
    SETTLE.update({"calls": 0, "s": 0.0})
    t0 = time.perf_counter()
    ch.block([], height=height, ts=ts)
    total_s = time.perf_counter() - t0
    return {
        "height": height, "block_total_s": total_s,
        "native_eval_calls": STATS["native_calls"],
        "native_eval_s": STATS["native_s"],
        "native_eval_each": dist(STATS["native_each"]),
        "base_calls": STATS["base_calls"],
        "settle_clock_calls": SETTLE["calls"],
        "settle_clock_s": SETTLE["s"],
        "errors": list(STATS["errors"]),
        "cursor": ch.book.sweep_cursor,
        "sink_balance": ch.bal[SINK],
    }


def book_summary(ch, owners):
    fires = {}
    for pk in owners:
        st = ch.book.get(pk)
        fires[pk] = (st.fires, st.held, st.total_spent,
                     len(st.settlements))
    return fires


if args.smoke:
    ch, owners, install_s = build_chain(3)
    rec = {"mode": "smoke",
           "seed_spec_s": SEED_S, "install_block_s": install_s,
           "owners": owners}
    seed_book_facts(ch, owners)
    blk = sweep_block(ch, height=21)
    rec["sweep"] = blk
    rec["book"] = {pk[-6:]: v for pk, v in book_summary(ch, owners).items()}
    print(json.dumps(rec, indent=1, default=str))
    sys.exit(0)

# ------------------------------------------------------------------
# Full run: 300 due rules, three sweep blocks, NREPS fresh chains.
# ------------------------------------------------------------------
runs = []
for rep in range(args.reps):
    ch, owners, install_s = build_chain(300)
    seed_book_facts(ch, owners)
    blocks = []
    for h in (21, 22, 23):
        blocks.append(sweep_block(ch, height=h))
    t0 = time.perf_counter()
    rows = ch.book.snapshot_rows()
    root = ch.book.root()
    snap_s = time.perf_counter() - t0
    summary = book_summary(ch, owners)
    all_fired_once = all(v[0] == 1 and v[1] == 0 and v[2] == 500
                         and v[3] == 1 for v in summary.values())
    run = {"rep": rep, "install_block_s": install_s,
           "blocks": blocks, "snapshot_rows": len(rows),
           "snapshot_plus_root_s": snap_s, "root_prefix": root[:16],
           "total_fires": sum(v[0] for v in summary.values()),
           "sink_final": ch.bal[SINK],
           "all_owners_fired_once_held0_spent500": all_fired_once}
    runs.append(run)
    print(json.dumps(run, indent=1, default=str), flush=True)

facts = {"tree": TREE, "python": sys.executable,
         "clause": "decomposed composition clause (item1b-texts.json "
                   "new_decomposed_clause), seeded once into the "
                   "native resident spec",
         "seed_spec_s": SEED_S, "reps": args.reps, "runs": runs}
with open(os.path.join(LAB, "item5-facts.json"), "w") as fh:
    json.dump(facts, fh, indent=1)
print("WROTE item5-facts.json")

#!/usr/bin/env python3
"""Population curve worker: one trial per process.
cold: fresh process -> baseline seeds -> N distinct clause seeds -> evals.
warm: same, then fresh TauInterface in SAME process -> reseed all -> evals.
Clause construction identical to R5b clause_k (threshold 250-k, pct 70-(k%20)).
Facts flushed after every seed so a driver timeout leaves partial data."""
import argparse, hashlib, json, os, resource, statistics, sys, time
T_PROC0 = time.perf_counter(); CPU0 = time.process_time()
TREE = "/home/hatch/workspace/audit-tau/b01-scenarios-2026-12-09/tree-src"
TEXTS = "/home/hatch/workspace/audit-tau/lab-2026-12-08/item1b-texts.json"
NATIVE = "/home/hatch/workspace/audit-tau/tau-lang/build-Release/bindings/python/nanobind"
OUT = os.path.abspath(sys.argv[sys.argv.index("--out")+1])
os.environ.setdefault("TAU_NATIVE_PATH", NATIVE)
sys.path.insert(0, NATIVE); sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests")); os.chdir(TREE)
ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, required=True)
ap.add_argument("--mode", choices=["cold", "warm"], required=True)
ap.add_argument("--out", required=True); args = ap.parse_args()

def loadavg(): return [round(x, 2) for x in os.getloadavg()]
def meminfo():
    d = {}
    for line in open("/proc/meminfo"):
        k, _, v = line.partition(":")
        if k in ("MemTotal", "MemAvailable"): d[k] = int(v.split()[0]) // 1024
    return d
def rss_mb(): return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)

facts = {"n": args.n, "mode": args.mode, "tree": TREE,
         "load_start": loadavg(), "mem_start_mb": meminfo(),
         "cpu_count": os.cpu_count(), "phases": []}
def flush(): json.dump(facts, open(OUT, "w"), indent=1)
flush()

import chain_state, tau_manager, tau_native
from consensus.payouts import PayoutTerms, payout_values, fire_verdict
REAL = json.load(open(TEXTS))["new_decomposed_clause"]
def clause_k(k):
    c = REAL.replace("{ #x00000000000000fa }", "{ #x%016x }" % (250 - k))
    return c.replace("{ #x000046 }", "{ #x%06x }" % (70 - (k % 20)))
GENESIS_TAU = os.path.join(TREE, "genesis.tau")
TRANSFER_RULE = os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")
GENESIS_JSON = os.path.join(TREE, "networks", "tau-testnet-v2", "genesis.json")
OWNER, ZERO, TS = "aa" * 48, "00" * 48, 1796467200

def _save_effective_no_db(text):
    unit = chain_state._preprocess_tau_spec_text(text)
    if not unit: return
    with chain_state._rules_lock:
        units = [u for u in (chain_state._application_rules_state or "").split("\n") if u.strip()]
        if unit not in units: units.append(unit)
        chain_state._application_rules_state = "\n".join(units)
tau_manager.set_rules_handler(_save_effective_no_db)

terms = PayoutTerms(owner=OWNER, recipients=[OWNER, "bb" * 48],
    max_per_execution=16777215, max_per_period=16777215, period_kind=2,
    anchor_ts=1795564800, on_arrival=True)
def refund_values():
    return payout_values({2: "16777215", 5: str(TS)}, terms, executor=ZERO,
        gross=0, trigger_kind=3, period_index=0, settled_in_period=0,
        firings=0, total_paid=0, held_balance=500, held_drawn_total=250)

def build_phase(label):
    """Fresh interface + baseline + N clause seeds + evals. Returns phase dict."""
    ph = {"label": label, "load_start": loadavg(), "seeds": []}
    t0 = time.perf_counter(); c0 = time.process_time()
    iface = tau_native.TauInterface(GENESIS_TAU)
    tau_manager.tau_direct_interface = iface
    tau_manager.tau_test_mode = False; tau_manager.tau_ready.set()
    chain_state.save_application_rules_state("")
    tau_manager.communicate_with_tau(rule_text=open(TRANSFER_RULE).read(),
        target_output_stream_index=0, apply_rules_update=False, source="seed-transfer")
    consensus = json.load(open(GENESIS_JSON))["consensus_rules"]
    tau_manager.communicate_with_tau(
        rule_text=chain_state._preprocess_tau_spec_text(consensus),
        target_output_stream_index=0, apply_rules_update=False, source="seed-consensus")
    ph["baseline_s"] = time.perf_counter() - t0
    facts["phases"].append(ph); flush()
    for k in range(args.n):
        ts = time.perf_counter(); err = None
        try:
            tau_manager.communicate_with_tau(rule_text=clause_k(k),
                target_output_stream_index=0, apply_rules_update=True,
                source=f"seed-clause-k{k}")
        except Exception as exc: err = f"{type(exc).__name__}: {exc}"
        ph["seeds"].append({"k": k, "seconds": time.perf_counter() - ts, "error": err})
        flush()
        if err: break
    ph["clause_build_s"] = sum(s["seconds"] for s in ph["seeds"])
    ph["construction_s"] = ph["baseline_s"] + ph["clause_build_s"]
    ph["n_seeded"] = len(ph["seeds"])
    ph["rss_after_build_mb"] = rss_mb()
    # warm evaluation, no rebuild: 3 warmup + up to 16 timed refund evals
    vals = refund_values(); times = []; verdicts = []
    try:
        for _ in range(3):
            tau_manager.communicate_with_tau_multi(input_stream_values=vals,
                source="pop-eval", apply_rules_update=False)
        for _ in range(min(args.n, 16)):
            te = time.perf_counter()
            out = tau_manager.communicate_with_tau_multi(input_stream_values=vals,
                source="pop-eval", apply_rules_update=False)
            times.append(time.perf_counter() - te); verdicts.append(fire_verdict(out))
    except Exception as exc:
        ph["eval_error"] = f"{type(exc).__name__}: {exc}"
    if times:
        ph["eval_s"] = {"n": len(times), "median": statistics.median(times),
                        "min": min(times), "max": max(times), "times": times}
        ph["eval_verdicts"] = verdicts
    ph["wall_s"] = time.perf_counter() - t0
    ph["cpu_s"] = time.process_time() - c0
    ph["load_end"] = loadavg(); ph["rss_peak_mb"] = rss_mb()
    flush(); return ph

build_phase("cold-construction")
if args.mode == "warm":
    build_phase("warm-construction")
facts["process_wall_s"] = time.perf_counter() - T_PROC0
facts["process_cpu_s"] = time.process_time() - CPU0
facts["rss_peak_mb"] = rss_mb(); facts["load_end"] = loadavg()
facts["mem_end_mb"] = meminfo(); facts["complete"] = True
flush()
print(f"DONE n={args.n} mode={args.mode} wall={facts['process_wall_s']:.1f}s", flush=True)

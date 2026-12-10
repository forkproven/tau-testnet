#!/usr/bin/env python3
"""A5 probe: guarded co-resident clauses, in-process native eval."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
TREE = os.path.join(HERE, "tree-a5")
NATIVE = "/home/hatch/workspace/audit-tau/tau-lang/build-Release/bindings/python/nanobind"
os.environ.setdefault("TAU_NATIVE_PATH", NATIVE)
sys.path.insert(0, NATIVE); sys.path.insert(0, TREE)
sys.path.insert(0, os.path.join(TREE, "tests"))
os.chdir(TREE)
import chain_state, tau_manager, tau_native, tau_session
from consensus import engine as E
from consensus.payouts import TEMPLATE_PERCENTAGE_ROUTE_CLAUSE
from consensus.rule_offers import canonicalize_clause_v1
from py_ecc.bls import G2Basic
PK = {n: G2Basic.SkToPk(s).hex() for n, s in
      {"alice":11111,"bob":44444,"carol":55555}.items()}

def _save(text):
    unit = chain_state._preprocess_tau_spec_text(text)
    if not unit: return
    with chain_state._rules_lock:
        units = [u for u in (chain_state._application_rules_state or "").split("\n") if u.strip()]
        if unit not in units: units.append(unit)
        chain_state._application_rules_state = "\n".join(units)
tau_manager.set_rules_handler(_save)
tau_manager.tau_direct_interface = tau_native.TauInterface(os.path.join(TREE, "genesis.tau"))
tau_manager.tau_test_mode = False
tau_manager.tau_ready.set()
chain_state.save_application_rules_state("")
with open(os.path.join(TREE, "rules", "04_handle_valid_transfer.tau")) as fh:
    tau_manager.communicate_with_tau(rule_text=fh.read(), target_output_stream_index=0,
        apply_rules_update=False, source="seed-transfer")
with open(os.path.join(TREE, "networks", "tau-testnet-v2", "genesis.json")) as fh:
    cons = json.load(fh)["consensus_rules"]
tau_manager.communicate_with_tau(
    rule_text=chain_state._preprocess_tau_spec_text(cons),
    target_output_stream_index=0, apply_rules_update=False, source="seed-consensus")
sess = tau_session.InProcessSession(manager=tau_manager)
route30 = TEMPLATE_PERCENTAGE_ROUTE_CLAUSE.replace("{ #x000014 }:bv[24]", "{ #x00001e }:bv[24]")
SKIP = ("always ( (i30[t]:bv[16] = { #x0003 }:bv[16] -> ("
        "o20[t]:bv[24] = { #x000000 }:bv[24] && o37[t]:bv[24] = { #x000000 }:bv[24]))"
        " && (i30[t]:bv[16] != { #x0003 }:bv[16] -> ("
        "o20[t]:bv[24] = { #x000000 }:bv[24] && o37[t]:bv[24] = { #x000000 }:bv[24])) ).")
# seed order: bob20, alice30, carol-skip LAST (R5c2 suppression order)
for label, clause, owner in [("bob20", TEMPLATE_PERCENTAGE_ROUTE_CLAUSE, "bob"),
                             ("alice30", route30, "alice"),
                             ("carol-skip", SKIP, "carol")]:
    unit = E._owner_scoped_clause_unit(canonicalize_clause_v1(clause), PK[owner])
    t0 = time.perf_counter()
    err = E._seed_payout_clause_unit(sess, unit)
    print(label, "seed err=", err, f"{time.perf_counter()-t0:.2f}s", flush=True)
for owner in ("bob", "alice", "carol"):
    vals = {1: "100", 2: "10000", 5: "1797000000", 30: "1",
            3: "{ #x" + "00"*48 + " }:bv[384]",
            12: "{ #x" + PK[owner] + " }:bv[384]"}
    with tau_manager.tau_comm_lock:
        out = sess.evaluate(vals, multi=True, apply_rules_update=False)
    print(owner, "outputs o20/o21/o22/o37 =",
          out.get(20), out.get(21), out.get(22), out.get(37), flush=True)
print("PROBE DONE")

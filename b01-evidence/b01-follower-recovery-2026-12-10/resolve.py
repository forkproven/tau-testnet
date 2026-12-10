#!/usr/bin/env python3
"""Resolving experiment: in-process maybe_update_canonical_head() once
against a COPY of the preserved R3 follower DB (canonical 6, stored 9).
Init exactly as server.py: db.init_db, initialize_persistent_state
(authority=True), tau_authority owner initialize. No node, no ports."""
import json, logging, os, sys, time, traceback

logging.basicConfig(level=logging.DEBUG,
                    format="%(levelname)s %(name)s %(message)s")
sys.path.insert(0, os.getcwd())

result = {"experiment": "resolving-maybe_update_canonical_head"}
t0 = time.time()
try:
    import db as db_module
    db_module.init_db()
    import chain_state
    chain_state.initialize_persistent_state(authority=True)
    result["init_s"] = round(time.time() - t0, 2)
    head = db_module.get_canonical_head_block()
    result["head_after_init"] = {
        "number": head["header"]["block_number"],
        "hash": head["block_hash"],
        "state_hash": head["header"].get("state_hash")}
    import tau_authority
    baseline = tau_authority.program_baseline()
    tau_authority.owner().initialize(
        baseline=baseline,
        rebuild=tau_authority.rebuild_mode_from_env(
            os.environ.get("TAU_REBUILD_JOURNAL")))
    result["authority_state"] = str(tau_authority.owner().state)
    result["authority_init_s"] = round(time.time() - t0, 2)

    t1 = time.time()
    ret = chain_state.maybe_update_canonical_head()
    result["maybe_update_return"] = repr(ret)
    result["maybe_update_s"] = round(time.time() - t1, 2)

    head = db_module.get_canonical_head_block()
    result["head_after_call"] = {
        "number": head["header"]["block_number"],
        "hash": head["block_hash"],
        "state_hash": head["header"].get("state_hash")}
    from consensus.state import compute_consensus_state_hash
    cons = chain_state._consensus_rules_state or ""
    app = chain_state._application_rules_state or ""
    acc_hash = chain_state.compute_accounts_hash(
        chain_state._balances, chain_state._sequence_numbers)
    meta_hash = chain_state._lifecycle_manager.consensus_meta_hash()
    recomputed = compute_consensus_state_hash(
        cons.encode("utf-8"), app.encode("utf-8"), acc_hash, meta_hash)
    result["recomputed_state_hash"] = recomputed
    result["recomputed_matches_head_header"] = (
        recomputed == head["header"].get("state_hash"))
    result["engine_state_hash"] = chain_state._tau_engine_state_hash
    result["balances"] = {k: str(v) for k, v in
                          sorted(chain_state._balances.items())}
except Exception:
    result["exception"] = traceback.format_exc()
result["total_s"] = round(time.time() - t0, 2)
print("RESULT_JSON " + json.dumps(result, default=str))

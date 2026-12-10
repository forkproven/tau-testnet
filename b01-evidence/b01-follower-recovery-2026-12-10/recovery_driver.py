#!/usr/bin/env python3
"""Recovery paths on a stuck follower (payout tree, fresh chain):
proposer advances 6 blocks offline; follower boots, is stopped as
soon as stored tip == proposer tip while canonical < tip (the R3
step-boundary shape). Then, on copies of that stuck state:
  R1 restart without DB modification, proposer present (reconnect
     re-drive via gossip announce) -- canonical after boot + window
  R2 restart without DB modification, proposer ABSENT (boot only:
     does boot itself scan stored blocks?)
  R3 fresh-node replay: wipe follower data to genesis only, sync
     from proposer (R6 operator remedy / oracle)
Each arm starts from an identical copy of the stuck follower data.
Roots compared exactly at tip height vs proposer."""
from __future__ import annotations
import json, os, shutil, sqlite3, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIT = os.path.dirname(HERE)
SCEN = os.path.join(AUDIT, "b01-scenarios-2026-12-09")
sys.path.insert(0, SCEN)
from rig import KEYS, Node, parity, VENV_PY, NATIVE, NETWORK_ID, MINER_PRIV_HEX
def db_reads(db_path):
    out = {}
    if not os.path.exists(db_path):
        return {"missing": db_path}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = []
        try:
            for r in conn.execute("SELECT * FROM payout_rules_v1"):
                d = dict(r)
                for k in ("recipients_json", "settlements_json"):
                    if k in d and isinstance(d[k], str):
                        d[k.replace("_json", "")] = json.loads(d.pop(k))
                rows.append(d)
        except Exception:
            pass
        out["payout_rules_v1"] = rows
        try:
            out["payout_events"] = [dict(r) for r in conn.execute(
                "SELECT entry_id, block_number, outcome FROM"
                " payout_events ORDER BY block_number, entry_id")]
        except Exception:
            out["payout_events"] = []
        try:
            out["grants_v1"] = [dict(r) for r in conn.execute(
                "SELECT * FROM grants_v1")]
        except Exception:
            out["grants_v1"] = []
        out["accounts"] = {r[0]: [r[1], r[2]] for r in conn.execute(
            "SELECT address, balance, sequence_number FROM accounts")}
        blocks = []
        for r in conn.execute(
                "SELECT block_number, block_hash, timestamp, block_data"
                " FROM blocks ORDER BY block_number"):
            sh = None
            try:
                sh = (json.loads(r[3]).get("header") or {}).get("state_hash")
            except Exception:
                pass
            blocks.append({"number": r[0], "hash": r[1],
                           "timestamp": r[2], "state_hash": sh})
        out["blocks"] = blocks
        gen = conn.execute("SELECT block_hash FROM blocks"
                           " WHERE block_number = 0 LIMIT 1").fetchone()
        if gen:
            out["genesis_hash"] = gen[0]
    finally:
        conn.close()
    return out

def canon_and_stored(db_path):
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True,
                               timeout=5)
        try:
            kv = dict(conn.execute(
                "SELECT key, value FROM chain_state WHERE key IN"
                " ('canonical_head_number','canonical_head_hash')"))
            tip = conn.execute(
                "SELECT block_number, block_hash FROM blocks"
                " ORDER BY block_number DESC LIMIT 1").fetchone()
            return {"canonical_number": int(kv.get(
                        "canonical_head_number") or -1),
                    "canonical_hash": kv.get("canonical_head_hash"),
                    "stored_tip_number": tip[0] if tip else None,
                    "stored_tip_hash": tip[1] if tip else None}
        finally:
            conn.close()
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}

ARM = os.environ.get("ARM", "payout")
RUN = os.path.join(HERE, "recovery" if ARM == "payout" else f"recovery-{ARM}")
PROP_TREE = os.path.join(RUN, "prop-tree")
FOLL_TREE = os.path.join(RUN, "foll-tree")
PORTS = (20711, 20721, 4931, 4932)
FT = "2026-11-20 12:00:00"
ACCOUNTS = {"bob": 1000000, "alice": 10000, "carol": 0, "dave": 10000,
            "mallory": 0, "miner": 0}
CLAUSE = open(os.path.join(
    AUDIT, "b01-revision-runs-2026-12-10", "r3",
    "composition-clause.txt")).read().strip()

facts = open(os.path.join(HERE, "recovery-facts.jsonl" if ARM == "payout" else f"recovery-{ARM}-facts.jsonl"), "w")
def fact(rec):
    rec.setdefault("ts_wall", round(time.time(), 3))
    facts.write(json.dumps(rec, default=str) + "\n"); facts.flush()
    print(f"[recovery {rec.get('step')}]", rec.get("kind", ""),
          rec.get("abort", ""), flush=True)

def setup_trees():
    if os.path.exists(RUN):
        shutil.rmtree(RUN)
    os.makedirs(RUN)
    src = (os.path.join(SCEN, "tree-src") if ARM == "payout"
           else os.path.join(AUDIT, "b02-rerun-569", "main-569"))
    for tree in (PROP_TREE, FOLL_TREE):
        shutil.copytree(src, tree, ignore=shutil.ignore_patterns(
            "__pycache__", "data", ".git", "*.pyc"))
        os.makedirs(os.path.join(tree, "data"), exist_ok=True)
    genesis_out = os.path.join(RUN, "genesis.json")
    args = [VENV_PY, os.path.join("scripts", "gen_genesis.py"),
            "--out", genesis_out, "--base-fee", "10",
            "--network-id", NETWORK_ID,
            "--validator-privkey", MINER_PRIV_HEX]
    for label, bal in ACCOUNTS.items():
        args += ["--account", f"{KEYS[label][1]}:{bal}"]
    g = subprocess.run(args, cwd=PROP_TREE, capture_output=True,
                       text=True, env={**os.environ, "PYTHONPATH": NATIVE})
    assert g.returncode == 0, g.stderr
    for tree in (PROP_TREE, FOLL_TREE):
        shutil.copy(genesis_out, os.path.join(tree, "data", "genesis.json"))
    fact({"step": "genesis", "kind": "setup", "rc": g.returncode})

def boot_prop():
    prop = Node(RUN, "recovery", "proposer", PROP_TREE,
                PORTS[0], PORTS[2], FT, None)
    assert prop.wait_ready(), "proposer not ready"
    return prop

def boot_foll(prop):
    bootstrap = json.dumps([{
        "peer_id": prop.peer_id(),
        "addrs": [f"/ip4/127.0.0.1/tcp/{PORTS[2]}"]}]) if prop else "[]"
    foll = Node(RUN, "recovery", "follower", FOLL_TREE,
                PORTS[1], PORTS[3], FT, bootstrap)
    return foll

def poll_adoption(foll, target, window_s, stop_early_stuck=False):
    """Poll canonical vs stored. Returns dict with times + final."""
    t0 = time.time(); series = []
    t_stored = t_canon = None
    while time.time() - t0 < window_s:
        st = canon_and_stored(os.path.join(FOLL_TREE, "data", "node.db"))
        el = round(time.time() - t0, 1)
        series.append({"t_s": el, **st})
        if t_stored is None and st.get("stored_tip_number") == target:
            t_stored = el
            if stop_early_stuck and (st.get("canonical_number") or -1) < target:
                break
        if st.get("canonical_number") == target:
            t_canon = el
            break
        if foll.proc.poll() is not None:
            break
        time.sleep(1 if stop_early_stuck else 3)
    return {"target": target, "t_stored_s": t_stored,
            "t_canonical_s": t_canon, "window_s": window_s,
            "final_state": canon_and_stored(
                os.path.join(FOLL_TREE, "data", "node.db")),
            "series_tail": series[-5:]}

def snapshot_pair(step):
    pdb = db_reads(os.path.join(PROP_TREE, "data", "node.db"))
    fdb = db_reads(os.path.join(FOLL_TREE, "data", "node.db"))
    fact({"step": step, "kind": "db_parity", "parity": parity(pdb, fdb),
          "proposer_head": (pdb.get("blocks") or [{}])[-1],
          "follower_head": (fdb.get("blocks") or [{}])[-1],
          "follower_canonical": canon_and_stored(
              os.path.join(FOLL_TREE, "data", "node.db"))})
    return pdb, fdb

def main():
    setup_trees()
    sys.path.insert(0, PROP_TREE)
    sys.path.insert(0, os.path.join(PROP_TREE, "tests"))
    import hashlib
    from py_ecc.bls import G2Basic
    try:
        from consensus.tx_signing import set_network_binding
    except ImportError:
        def set_network_binding(_h):
            pass
    from commands.sendtx import _get_signing_message_bytes

    def sign(payload, sk):
        digest = hashlib.sha256(
            _get_signing_message_bytes(payload)).digest()
        payload["signature"] = G2Basic.Sign(sk, digest).hex()
        return payload

    def base_tx(node, sender, tx):
        sk, pk = KEYS[sender]
        seq = node.rpc(f"getsequence {pk}")["data"]["sequence_number"]
        tx.setdefault("tx_id", f"tx-{pk[:6]}-{seq}-{tx['tx_type']}")
        tx["sender_pubkey"] = pk; tx["sequence_number"] = seq
        tx["expiration_time"] = 9999999999
        tx.setdefault("expire_at_height", 1000)
        tx.setdefault("fee_limit", "1000")
        return sign(tx, sk)

    def send_fast(prop, payload, label):
        resp = prop.rpc("sendtx '" + json.dumps(
            payload, separators=(",", ":")) + "'")
        tx_hash = (resp.get("data") or {}).get("tx_hash")
        if not tx_hash:
            raise RuntimeError(f"{label}: {resp}")
        for _ in range(10):
            st = prop.rpc(f"gettxstatus {tx_hash}",
                          timeout=15).get("data") or {}
            if st.get("status") == "confirmed":
                return {"label": label, "tx_hash": tx_hash,
                        "block": st.get("block_number")}
            prop.rpc("createblock"); time.sleep(3)
        raise RuntimeError(f"{label}: never confirmed")

    # Proposer advances 6 payout blocks offline.
    prop = boot_prop()
    genesis_hash = db_reads(os.path.join(
        PROP_TREE, "data", "node.db")).get("genesis_hash")
    set_network_binding(genesis_hash)
    if ARM == "ordinary":
        txs = []
        for i, amt in enumerate([100, 200, 300, 400, 500, 600]):
            txs.append(send_fast(prop, base_tx(prop, "bob", {
                "tx_type": "user_tx", "tx_id": f"ord-{i}-{amt}",
                "operations": {"1": [[KEYS["bob"][1], KEYS["alice"][1],
                                       str(amt)]]}}), f"ord-{i}"))
    else:
        oid = prop.rpc("getofferid '" + json.dumps({
            "sender_pubkey": KEYS["bob"][1],
            "recipient_pubkey": KEYS["alice"][1],
            "rule_text": CLAUSE, "expire_at_height": 1000},
            separators=(",", ":")) + "'")["data"]["offer_id"]
        txs = [send_fast(prop, base_tx(prop, "bob", {
                    "tx_type": "rule_offer",
                    "recipient_pubkey": KEYS["alice"][1],
                    "rule_text": CLAUSE, "expire_at_height": 1000}), "offer"),
               send_fast(prop, base_tx(prop, "alice", {
                    "tx_type": "rule_offer_accept", "offer_id": oid,
                    "rule_text": CLAUSE}), "accept"),
               send_fast(prop, base_tx(prop, "alice", {
                    "tx_type": "payout_rule_install",
                    "max_per_execution": 10000, "max_per_period": 10000,
                    "recipients": [KEYS["carol"][1], KEYS["dave"][1]],
                    "period_kind": 1, "anchor_ts": 1795564800,
                    "on_arrival": True, "due": True, "max_fires": 10}),
                    "install")]
        for i, amt in enumerate([2000, 1000, 500]):
            txs.append(send_fast(prop, base_tx(prop, "bob", {
                "tx_type": "user_tx", "tx_id": f"rec-credit-{i}-{amt}",
                "operations": {"1": [[KEYS["bob"][1], KEYS["alice"][1],
                                       str(amt)]]}}), f"credit-{i}"))
    prop_state = canon_and_stored(os.path.join(PROP_TREE, "data", "node.db"))
    target = prop_state["stored_tip_number"]
    fact({"step": "advance", "kind": "proposer_advanced", "txs": txs,
          "proposer_state": prop_state, "genesis_hash": genesis_hash})

    # Follower boots; stop at first stored==tip with canonical<tip.
    foll = boot_foll(prop)
    res = poll_adoption(foll, target, 240, stop_early_stuck=True)
    foll.stop()
    stuck_state = canon_and_stored(os.path.join(FOLL_TREE, "data", "node.db"))
    fact({"step": "stuck", "kind": "early_stop", **res,
          "stuck_state": stuck_state,
          "stuck_reproduced": (stuck_state.get("stored_tip_number") == target
                               and (stuck_state.get("canonical_number")
                                    or -1) < target)})
    snapshot_pair("stuck-parity")
    # Preserve identical stuck copies for each recovery arm.
    stuck_copy = os.path.join(RUN, "stuck-foll-data")
    if os.path.exists(stuck_copy):
        shutil.rmtree(stuck_copy)
    shutil.copytree(os.path.join(FOLL_TREE, "data"), stuck_copy)

    def restore_stuck():
        data = os.path.join(FOLL_TREE, "data")
        shutil.rmtree(data)
        shutil.copytree(stuck_copy, data)

    # R2 first (boot only, proposer absent): stop proposer.
    prop.stop()
    restore_stuck()
    foll = boot_foll(None)
    ready = foll.wait_ready(timeout=120)
    res = poll_adoption(foll, target, 90)
    fact({"step": "R2-restart-no-peer", "kind": "recovery",
          "ready": ready, **res})
    foll.stop()
    snapshot_pair("R2-parity")

    # R1 restart with proposer present (reconnect re-drive).
    prop = boot_prop()
    restore_stuck()
    foll = boot_foll(prop)
    ready = foll.wait_ready(timeout=120)
    res = poll_adoption(foll, target, 240)
    fact({"step": "R1-restart-reconnect", "kind": "recovery",
          "ready": ready, **res})
    foll.stop()
    snapshot_pair("R1-parity")

    # R3 fresh replay: wipe follower to genesis only, sync (oracle).
    data = os.path.join(FOLL_TREE, "data")
    shutil.rmtree(data); os.makedirs(data)
    shutil.copy(os.path.join(PROP_TREE, "data", "genesis.json"),
                os.path.join(data, "genesis.json"))
    foll = boot_foll(prop)
    ready = foll.wait_ready(timeout=120)
    res = poll_adoption(foll, target, 240)
    fact({"step": "R3-fresh-replay", "kind": "recovery",
          "ready": ready, **res})
    foll.stop(); prop.stop()
    snapshot_pair("R3-parity")
    fact({"step": "end", "kind": "done"})

if __name__ == "__main__":
    main()

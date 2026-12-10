#!/usr/bin/env python3
"""Classification attempt: proposer advances 6 blocks while follower is
offline; follower then boots and syncs. Measure stored-tip vs
canonical-head adoption over a 240 s window.
Arm A: ordinary transfers only, unchanged main-569 tree.
Arm B: payout offer/accept/install + arrival credits, K-05 tree.
One attempt per process; fresh trees + genesis every attempt."""
from __future__ import annotations
import json, os, shutil, sqlite3, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIT = os.path.dirname(HERE)
SCEN = os.path.join(AUDIT, "b01-scenarios-2026-12-09")
sys.path.insert(0, SCEN)
import rig as _rig
from rig import KEYS, Node, parity, VENV_PY, NATIVE, NETWORK_ID, MINER_PRIV_HEX

def db_reads(db_path):
    """rig.db_reads but tolerant of main tree (no payout tables)."""
    out = {}
    if not os.path.exists(db_path):
        return {"missing": db_path}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        def table(name):
            try:
                return [dict(r) for r in conn.execute(f"SELECT * FROM {name}")]
            except Exception as exc:
                return {"error": f"{type(exc).__name__}: {exc}"}
        rows = table("payout_rules_v1")
        if isinstance(rows, list):
            parsed = []
            for r in rows:
                d = dict(r)
                for k in ("recipients_json", "settlements_json"):
                    if k in d and isinstance(d[k], str):
                        d[k.replace("_json", "")] = json.loads(d.pop(k))
                parsed.append(d)
            out["payout_rules_v1"] = parsed
        else:
            out["payout_rules_v1"] = []
        try:
            out["payout_events"] = [dict(r) for r in conn.execute(
                "SELECT entry_id, block_number, outcome FROM"
                " payout_events ORDER BY block_number, entry_id")]
        except Exception:
            out["payout_events"] = []
        grows = table("grants_v1")
        out["grants_v1"] = grows if isinstance(grows, list) else []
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

ARM = sys.argv[1]          # ordinary | payout
ATTEMPT = sys.argv[2]      # 1..3
SRC = (os.path.join(AUDIT, "b02-rerun-569", "main-569") if ARM == "ordinary"
       else os.path.join(SCEN, "tree-src"))
RUN = os.path.join(HERE, f"class-{ARM}-{ATTEMPT}")
PROP_TREE = os.path.join(RUN, "prop-tree")
FOLL_TREE = os.path.join(RUN, "foll-tree")
PORTS = (20711, 20721, 4931, 4932)
FT = "2026-11-20 12:00:00"
ACCOUNTS = {"bob": 1000000, "alice": 10000, "carol": 0, "dave": 10000,
            "mallory": 0, "miner": 0}
CLAUSE = open(os.path.join(
    AUDIT, "b01-revision-runs-2026-12-10", "r3",
    "composition-clause.txt")).read().strip()

facts = open(os.path.join(HERE, f"class-{ARM}-{ATTEMPT}-facts.jsonl"), "w")
def fact(rec):
    rec.setdefault("arm", ARM); rec.setdefault("attempt", ATTEMPT)
    rec.setdefault("ts_wall", round(time.time(), 3))
    facts.write(json.dumps(rec, default=str) + "\n"); facts.flush()
    print(f"[{ARM}-{ATTEMPT} {rec.get('step')}]", rec.get("kind", ""),
          rec.get("abort", ""), flush=True)

def setup_trees():
    if os.path.exists(RUN):
        shutil.rmtree(RUN)
    os.makedirs(RUN)
    for tree in (PROP_TREE, FOLL_TREE):
        shutil.copytree(SRC, tree, ignore=shutil.ignore_patterns(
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
    fact({"step": "genesis", "kind": "setup", "rc": g.returncode,
          "src_tree": SRC, "stderr_tail": g.stderr[-300:]})
    assert g.returncode == 0, g.stderr
    for tree in (PROP_TREE, FOLL_TREE):
        shutil.copy(genesis_out, os.path.join(tree, "data", "genesis.json"))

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

def main():
    setup_trees()
    sys.path.insert(0, PROP_TREE)
    sys.path.insert(0, os.path.join(PROP_TREE, "tests"))
    import hashlib
    from py_ecc.bls import G2Basic
    try:
        from consensus.tx_signing import set_network_binding
    except ImportError:  # unchanged main: no network binding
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
        tx["sender_pubkey"] = pk
        tx["sequence_number"] = seq
        tx["expiration_time"] = 9999999999
        tx.setdefault("expire_at_height", 1000)
        tx.setdefault("fee_limit", "1000")
        return sign(tx, sk)

    def send_fast(prop, payload, label):
        resp = prop.rpc("sendtx '" + json.dumps(
            payload, separators=(",", ":")) + "'")
        tx_hash = (resp.get("data") or {}).get("tx_hash")
        out = {"label": label, "sendtx_status": resp.get("status"),
               "sendtx_error": resp.get("error"), "tx_hash": tx_hash}
        if not tx_hash:
            raise RuntimeError(f"{label}: sendtx failed {resp}")
        for _ in range(10):
            st = prop.rpc(f"gettxstatus {tx_hash}",
                          timeout=15).get("data") or {}
            if st.get("status") == "confirmed":
                out["fast_status"] = st
                return out
            if st.get("status") in ("expired", "evicted", "rejected"):
                raise RuntimeError(f"{label}: tx {st}")
            prop.rpc("createblock")
            time.sleep(3)
        raise RuntimeError(f"{label}: never confirmed")

    # Phase 1: proposer alone advances 6 blocks.
    prop = Node(RUN, f"class-{ARM}-{ATTEMPT}", "proposer", PROP_TREE,
                PORTS[0], PORTS[2], FT, None)
    if not prop.wait_ready():
        fact({"step": "advance", "kind": "abort",
              "abort": "proposer not ready"})
        prop.stop(); return
    genesis_hash = db_reads(os.path.join(
        PROP_TREE, "data", "node.db")).get("genesis_hash")
    set_network_binding(genesis_hash)
    txs = []
    if ARM == "ordinary":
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
        txs.append(send_fast(prop, base_tx(prop, "bob", {
            "tx_type": "rule_offer",
            "recipient_pubkey": KEYS["alice"][1],
            "rule_text": CLAUSE, "expire_at_height": 1000}), "offer"))
        txs.append(send_fast(prop, base_tx(prop, "alice", {
            "tx_type": "rule_offer_accept", "offer_id": oid,
            "rule_text": CLAUSE}), "accept"))
        txs.append(send_fast(prop, base_tx(prop, "alice", {
            "tx_type": "payout_rule_install",
            "max_per_execution": 10000, "max_per_period": 10000,
            "recipients": [KEYS["carol"][1], KEYS["dave"][1]],
            "period_kind": 1, "anchor_ts": 1795564800,
            "on_arrival": True, "due": True, "max_fires": 10}),
            "install"))
        for i, amt in enumerate([2000, 1000, 500]):
            txs.append(send_fast(prop, base_tx(prop, "bob", {
                "tx_type": "user_tx", "tx_id": f"pay-credit-{i}-{amt}",
                "operations": {"1": [[KEYS["bob"][1], KEYS["alice"][1],
                                       str(amt)]]}}), f"credit-{i}"))
    prop_state = canon_and_stored(os.path.join(PROP_TREE, "data", "node.db"))
    fact({"step": "advance", "kind": "proposer_advanced",
          "genesis_hash": genesis_hash, "txs": txs,
          "proposer_state": prop_state})
    peer_id = prop.peer_id()

    # Phase 2: follower boots fresh and syncs; poll adoption 240 s.
    bootstrap = json.dumps([{"peer_id": peer_id,
                             "addrs": [f"/ip4/127.0.0.1/tcp/{PORTS[2]}"]}])
    t0 = time.time()
    foll = Node(RUN, f"class-{ARM}-{ATTEMPT}", "follower", FOLL_TREE,
                PORTS[1], PORTS[3], FT, bootstrap)
    series = []
    t_stored = t_canon = None
    target = prop_state["stored_tip_number"]
    while time.time() - t0 < 240:
        st = canon_and_stored(os.path.join(FOLL_TREE, "data", "node.db"))
        el = round(time.time() - t0, 1)
        series.append({"t_s": el, **st})
        if t_stored is None and st.get("stored_tip_number") == target:
            t_stored = el
        if st.get("canonical_number") == target:
            t_canon = el
            break
        if foll.proc.poll() is not None:
            break
        time.sleep(3)
    foll_ready = foll.proc.poll() is None
    final_state = canon_and_stored(os.path.join(FOLL_TREE, "data", "node.db"))
    fact({"step": "adoption", "kind": "follower_sync",
          "target_tip": target, "t_stored_s": t_stored,
          "t_canonical_s": t_canon, "window_s": 240,
          "follower_alive": foll_ready,
          "final_state": final_state,
          "series_tail": series[-5:],
          "adopted": t_canon is not None})
    foll.stop(); prop.stop()
    pdb = db_reads(os.path.join(PROP_TREE, "data", "node.db"))
    fdb = db_reads(os.path.join(FOLL_TREE, "data", "node.db"))
    fact({"step": "parity", "kind": "db_parity",
          "parity": parity(pdb, fdb),
          "proposer_head": (pdb.get("blocks") or [{}])[-1],
          "follower_head": (fdb.get("blocks") or [{}])[-1]})
    fact({"step": "end", "kind": "done"})

if __name__ == "__main__":
    main()

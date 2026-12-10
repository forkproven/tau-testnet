#!/usr/bin/env python3
"""Follow-up: stuck follower (canonical 1, stored 6, identical copy)
reconnected to proposer; confirm still stuck 60 s, then proposer
seals ONE new block (ordinary credit). Does the announce re-drive
adoption through the stored backlog to the new tip?"""
from __future__ import annotations
import json, os, shutil, sqlite3, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIT = os.path.dirname(HERE)
SCEN = os.path.join(AUDIT, "b01-scenarios-2026-12-09")
sys.path.insert(0, SCEN)
from rig import KEYS, Node, parity

RUN = os.path.join(HERE, "recovery")
PROP_TREE = os.path.join(RUN, "prop-tree")
FOLL_TREE = os.path.join(RUN, "foll-tree")
PORTS = (20711, 20721, 4931, 4932)
FT = "2026-11-20 12:00:00"
facts = open(os.path.join(HERE, "newblock-facts.jsonl"), "w")
def fact(rec):
    rec.setdefault("ts_wall", round(time.time(), 3))
    facts.write(json.dumps(rec, default=str) + "\n"); facts.flush()
    print(f"[newblock {rec.get('step')}]", rec.get("kind", ""), flush=True)

def canon(db_path):
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        kv = dict(conn.execute(
            "SELECT key, value FROM chain_state WHERE key IN"
            " ('canonical_head_number','canonical_head_hash')"))
        tip = conn.execute("SELECT block_number, block_hash FROM blocks"
                           " ORDER BY block_number DESC LIMIT 1").fetchone()
        return {"canonical_number": int(kv.get("canonical_head_number") or -1),
                "canonical_hash": kv.get("canonical_head_hash"),
                "stored_tip_number": tip[0] if tip else None,
                "stored_tip_hash": tip[1] if tip else None}
    finally:
        conn.close()

def db_reads(db_path):
    out = {}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = []
        for r in conn.execute("SELECT * FROM payout_rules_v1"):
            d = dict(r)
            for k in ("recipients_json", "settlements_json"):
                if k in d and isinstance(d[k], str):
                    d[k.replace("_json", "")] = json.loads(d.pop(k))
            rows.append(d)
        out["payout_rules_v1"] = rows
        out["payout_events"] = [dict(r) for r in conn.execute(
            "SELECT entry_id, block_number, outcome FROM payout_events"
            " ORDER BY block_number, entry_id")]
        out["grants_v1"] = [dict(r) for r in conn.execute(
            "SELECT * FROM grants_v1")]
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

def poll(foll, target, window):
    t0 = time.time(); series = []
    t_stored = t_canon = None
    while time.time() - t0 < window:
        st = canon(os.path.join(FOLL_TREE, "data", "node.db"))
        el = round(time.time() - t0, 1)
        series.append({"t_s": el, **st})
        if t_stored is None and st["stored_tip_number"] == target:
            t_stored = el
        if st["canonical_number"] == target:
            t_canon = el; break
        if foll.proc.poll() is not None:
            break
        time.sleep(3)
    return {"target": target, "t_stored_s": t_stored,
            "t_canonical_s": t_canon, "window_s": window,
            "final_state": canon(os.path.join(FOLL_TREE, "data", "node.db")),
            "series_tail": series[-5:]}

def main():
    # restore identical stuck follower data
    data = os.path.join(FOLL_TREE, "data")
    shutil.rmtree(data)
    shutil.copytree(os.path.join(RUN, "stuck-foll-data"), data)
    fact({"step": "restore-stuck", "kind": "setup",
          "state": canon(os.path.join(data, "node.db"))})
    prop = Node(RUN, "newblock", "proposer", PROP_TREE,
                PORTS[0], PORTS[2], FT, None)
    assert prop.wait_ready()
    bootstrap = json.dumps([{"peer_id": prop.peer_id(),
                             "addrs": [f"/ip4/127.0.0.1/tcp/{PORTS[2]}"]}])
    foll = Node(RUN, "newblock", "follower", FOLL_TREE,
                PORTS[1], PORTS[3], FT, bootstrap)
    ready = foll.wait_ready(timeout=120)
    res = poll(foll, 6, 60)
    fact({"step": "reconnect-confirm-stuck", "kind": "recovery",
          "ready": ready, **res})
    # seal one new ordinary block on proposer
    sys.path.insert(0, PROP_TREE)
    sys.path.insert(0, os.path.join(PROP_TREE, "tests"))
    import hashlib
    from py_ecc.bls import G2Basic
    from consensus.tx_signing import set_network_binding
    from commands.sendtx import _get_signing_message_bytes
    genesis_hash = db_reads(os.path.join(
        PROP_TREE, "data", "node.db")).get("genesis_hash")
    set_network_binding(genesis_hash)
    sk, pk = KEYS["bob"]
    seq = prop.rpc(f"getsequence {pk}")["data"]["sequence_number"]
    payload = {"tx_type": "user_tx", "tx_id": "newblock-credit-100",
               "operations": {"1": [[pk, KEYS["carol"][1], "100"]]},
               "sender_pubkey": pk, "sequence_number": seq,
               "expiration_time": 9999999999, "expire_at_height": 1000,
               "fee_limit": "1000"}
    digest = hashlib.sha256(_get_signing_message_bytes(payload)).digest()
    payload["signature"] = G2Basic.Sign(sk, digest).hex()
    resp = prop.rpc("sendtx '" + json.dumps(
        payload, separators=(",", ":")) + "'")
    tx_hash = (resp.get("data") or {}).get("tx_hash")
    sealed = None
    for _ in range(10):
        st = prop.rpc(f"gettxstatus {tx_hash}", timeout=15).get("data") or {}
        if st.get("status") == "confirmed":
            sealed = st; break
        prop.rpc("createblock"); time.sleep(3)
    fact({"step": "seal-block7", "kind": "action", "tx_hash": tx_hash,
          "sealed": sealed,
          "proposer_state": canon(os.path.join(PROP_TREE, "data", "node.db"))})
    res = poll(foll, 7, 240)
    fact({"step": "adopt-after-new-block", "kind": "recovery", **res})
    foll.stop(); prop.stop()
    pdb = db_reads(os.path.join(PROP_TREE, "data", "node.db"))
    fdb = db_reads(os.path.join(FOLL_TREE, "data", "node.db"))
    fact({"step": "parity", "kind": "db_parity", "parity": parity(pdb, fdb),
          "proposer_head": (pdb.get("blocks") or [{}])[-1],
          "follower_head": (fdb.get("blocks") or [{}])[-1]})
    fact({"step": "end", "kind": "done"})

if __name__ == "__main__":
    main()

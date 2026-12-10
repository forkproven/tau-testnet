#!/usr/bin/env python3
"""Bounded drain follow-up: N=64 identical skip-clause rules, live
two-node, decomposed admission/settlement/end-to-end. Adapted from
r7a_driver.py (same workload/clause/terms; N and batching staged at
16-checkpoints, per-send admission latency + load recorded).
Usage: drain_driver.py <run_dir> <N>"""
from __future__ import annotations
import hashlib, json, os, sqlite3, sys, time

RUN = os.path.abspath(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 64
SCEN = "/home/hatch/workspace/audit-tau/b01-scenarios-2026-12-09"
PROP_TREE = os.path.join(RUN, "prop-tree"); FOLL_TREE = os.path.join(RUN, "foll-tree")
sys.path.insert(0, SCEN)
from rig import KEYS, Node, db_reads, parity, wait_sync  # noqa
from rig import _pk as rig_pk  # noqa
from py_ecc.bls import G2Basic  # noqa
sys.path.insert(0, os.path.join(SCEN, "tree-src")); sys.path.insert(0, os.path.join(SCEN, "tree-src", "tests"))
from consensus.tx_signing import set_network_binding  # noqa
from commands.sendtx import _get_signing_message_bytes  # noqa

BATCH = 16
PROP_RPC, FOLL_RPC, PROP_P2P, FOLL_P2P = 20611, 20621, 4741, 4742
FT_PRE, FT_DRAIN, ANCHOR = "2026-11-20 12:00:00", "2026-12-16 12:00:00", 1795564800
SKIP_CLAUSE = ("always ( (i30[t]:bv[16] = { #x0003 }:bv[16] -> ("
    "o20[t]:bv[24] = { #x000000 }:bv[24] && o37[t]:bv[24] = { #x000000 }:bv[24]))"
    " && (i30[t]:bv[16] != { #x0003 }:bv[16] -> ("
    "o20[t]:bv[24] = { #x000000 }:bv[24] && o37[t]:bv[24] = { #x000000 }:bv[24])) ).")
OWNERS = [(f"r{i:03d}", 30000 + i, rig_pk(30000 + i)) for i in range(N)]
N_OFF = 8  # 8 offerers x 8 pending (<=16 cap); offerer = first owner of previous group
PER = (N + N_OFF - 1) // N_OFF
def offerer_of(idx): return OWNERS[(((idx // PER) - 1) % N_OFF) * PER]
OFFERER_OF = {OWNERS[i][0]: offerer_of(i) for i in range(N)}
FACTS = open(os.path.join(RUN, "facts.jsonl"), "a")
def load():
    la = os.getloadavg(); mem = {}
    for line in open("/proc/meminfo"):
        if line.startswith(("MemAvailable", "MemTotal")):
            mem[line.split(":")[0]] = int(line.split()[1]) // 1024
    return {"load1": round(la[0], 2), "load5": round(la[1], 2), "load15": round(la[2], 2), "mem_avail_mb": mem.get("MemAvailable")}
def fact(rec):
    rec.setdefault("ts_wall", round(time.time(), 3)); rec.setdefault("env", load())
    FACTS.write(json.dumps(rec, default=str) + "\n"); FACTS.flush()
    print(f"[{rec.get('step')}]", rec.get("kind", ""), rec.get("note", ""), flush=True)
def sign(payload, sk):
    payload["signature"] = G2Basic.Sign(sk, hashlib.sha256(_get_signing_message_bytes(payload)).digest()).hex(); return payload
def base_tx(node, sk, pk, tx):
    seq = node.rpc(f"getsequence {pk}")["data"]["sequence_number"]
    tx.setdefault("tx_id", f"tx-{pk[:6]}-{seq}-{tx['tx_type']}")
    tx.update(sender_pubkey=pk, sequence_number=seq, expiration_time=9999999999)
    tx.setdefault("expire_at_height", 1000); tx.setdefault("fee_limit", "1000")
    return sign(tx, sk)

def batch_send(prop, txs, label, phase, pop_before):
    """Sequential sends; per-send admission latency recorded.
    Hard abort on first send error (returned, not retried)."""
    hashes, lat = [], []
    for j, tx in enumerate(txs):
        t0 = time.time()
        resp = prop.rpc("sendtx '" + json.dumps(tx, separators=(",", ":")) + "'", timeout=180)
        dt = round(time.time() - t0, 2); lat.append(dt)
        h = (resp.get("data") or {}).get("tx_hash")
        if resp.get("status") != "ok" or not h:
            return {"label": label, "phase": phase, "pop_before": pop_before,
                    "send_error": resp.get("error"), "admitted": len(hashes),
                    "unconfirmed": len(txs) - len(hashes), "send_failed": True,
                    "latencies_s": lat, "failed_at_index": j}
        hashes.append(h)
    t0 = time.time(); confirmed = set(); blocks = 0
    for _ in range(8):
        for h in hashes:
            if h not in confirmed:
                st = prop.rpc(f"gettxstatus {h}", timeout=15).get("data") or {}
                if st.get("status") == "confirmed": confirmed.add(h)
        if len(confirmed) == len(hashes): break
        bt = time.time(); prop.rpc("createblock", timeout=300); blocks += 1
        fact({"step": f"{label}-block{blocks}", "kind": "block", "phase": phase,
              "createblock_s": round(time.time() - bt, 2), "confirmed_so_far": len(confirmed)})
        time.sleep(2)
    return {"label": label, "phase": phase, "pop_before": pop_before,
            "admitted": len(hashes), "confirmed": len(confirmed),
            "unconfirmed": len(hashes) - len(confirmed), "latencies_s": lat,
            "confirm_s": round(time.time() - t0, 1), "blocks_sealed": blocks}

def boot_pair(tag, faketime):
    prop = Node(RUN, tag, "proposer", PROP_TREE, PROP_RPC, PROP_P2P, faketime, None)
    if not prop.wait_ready(): raise SystemExit(f"{tag}: proposer never ready")
    pid = prop.peer_id()
    bootstrap = json.dumps([{"peer_id": pid, "addrs": [f"/ip4/127.0.0.1/tcp/{PROP_P2P}"]}])
    foll = Node(RUN, tag, "follower", FOLL_TREE, FOLL_RPC, FOLL_P2P, faketime, bootstrap)
    if not foll.wait_ready(): foll.stop(); prop.stop(); raise SystemExit(f"{tag}: follower never ready")
    ok, el, ph, fh = wait_sync(foll, prop, 300)
    return prop, foll, ok, ph, fh

def book_counts(db):
    settled = repeats = total = 0
    for row in db.get("payout_rules_v1", []):
        s = row.get("settlements", []) or []; total += len(s)
        if any(x.startswith("clock:") and x.endswith(":3") for x in s): settled += 1
        if len(s) > 1: repeats += 1
    heads = db.get("blocks", [])
    return {"n_rules": len(db.get("payout_rules_v1", [])), "rules_settled_p3": settled,
            "rules_with_gt1_settlement": repeats, "total_settlements": total,
            "tip": heads[-1] if heads else None,
            "offers_by_status": _offer_status(db)}
def _offer_status(db):
    out = {}
    for row in db.get("rule_offers_v1", []) or []:
        st = row.get("status", "?"); out[st] = out.get(st, 0) + 1
    return out

def run_phase(prop, phase, make_txs):
    """make_txs(start,end)->txs. Returns totals; raises SystemExit on abort after recording."""
    tot = {"confirmed": 0, "admitted": 0, "latencies_s": []}; t0 = time.time()
    for b in range(0, N, BATCH):
        txs = make_txs(b, min(b + BATCH, N))
        r = batch_send(prop, txs, f"{phase}-{b}", phase, b)
        tot["latencies_s"] += r["latencies_s"]; tot["admitted"] += r["admitted"]
        tot["confirmed"] += r.get("confirmed", 0)
        fact({"step": f"{phase}-checkpoint-{b + len(txs)}", "kind": "checkpoint", **r})
        if r.get("send_failed") or r.get("unconfirmed"):
            fact({"step": f"{phase}-ABORT", "kind": "abort", "at_population": b + r["admitted"],
                  "detail": r, "totals_so_far": {k: tot[k] for k in ("confirmed", "admitted")}})
            raise SystemExit(f"{phase} aborted at {b + r['admitted']}")
    tot["seconds"] = round(time.time() - t0, 1)
    lat = sorted(tot["latencies_s"])
    tot["latency_median_s"] = lat[len(lat) // 2]; tot["latency_max_s"] = lat[-1]
    fact({"step": f"{phase}-done", "kind": "step", **tot})
    return tot

def main():
    fact({"step": "run-start", "kind": "setup", "N": N, "batch": BATCH,
          "offerers": N_OFF, "pending_per_offerer_max": PER, "clause": "identical SKIP_CLAUSE (distinct=1)"})
    prop, foll, ok, ph, fh = boot_pair("drain", FT_PRE)
    fact({"step": "boot-pre", "kind": "setup", "sync_ok": ok, "head": ph})
    pdb0 = db_reads(os.path.join(PROP_TREE, "data", "node.db"))
    set_network_binding(pdb0.get("genesis_hash"))
    def offer_txs(b, e):
        txs, seq_track = [], {}
        for idx in range(b, e):
            name, _sk, pk = OWNERS[idx]; _on, off_sk, off_pk = OFFERER_OF[name]
            tx = base_tx(prop, off_sk, off_pk, {"tx_type": "rule_offer", "recipient_pubkey": pk,
                                                "rule_text": SKIP_CLAUSE, "expire_at_height": 1000})
            if off_pk in seq_track:
                first, cnt = seq_track[off_pk]; tx["sequence_number"] = first + cnt
                tx["tx_id"] = f"tx-{off_pk[:6]}-{first + cnt}-{tx['tx_type']}"
                tx.pop("signature", None); sign(tx, off_sk); seq_track[off_pk][1] = cnt + 1
            else: seq_track[off_pk] = [tx["sequence_number"], 1]
            txs.append(tx)
        return txs
    def accept_txs(b, e):
        txs = []
        for name, sk, pk in OWNERS[b:e]:
            oid = prop.rpc("getofferid '" + json.dumps(
                {"sender_pubkey": OFFERER_OF[name][2], "recipient_pubkey": pk,
                 "rule_text": SKIP_CLAUSE, "expire_at_height": 1000},
                separators=(",", ":")) + "'")["data"]["offer_id"]
            txs.append(base_tx(prop, sk, pk, {"tx_type": "rule_offer_accept",
                                              "offer_id": oid, "rule_text": SKIP_CLAUSE}))
        return txs
    def install_txs(b, e):
        return [base_tx(prop, sk, pk, {"tx_type": "payout_rule_install",
                "max_per_execution": 10000, "max_per_period": 10000,
                "recipients": [KEYS["carol"][1]], "period_kind": 1,
                "anchor_ts": ANCHOR, "due": True, "max_fires": 10})
                for _n, sk, pk in OWNERS[b:e]]
    try:
        run_phase(prop, "offers", offer_txs)
        run_phase(prop, "accepts", accept_txs)
        run_phase(prop, "installs", install_txs)
    except SystemExit:
        pdb = db_reads(os.path.join(PROP_TREE, "data", "node.db"))
        fact({"step": "abort-state", "kind": "abort", "counts_prop": book_counts(pdb)})
        foll.stop(); prop.stop(); raise
    ok2, _el, ph2, fh2 = wait_sync(foll, prop, 300)
    pdb = db_reads(os.path.join(PROP_TREE, "data", "node.db"))
    fdb = db_reads(os.path.join(FOLL_TREE, "data", "node.db"))
    fact({"step": "installed-book", "kind": "book", "sync_ok": ok2, "head_prop": ph2,
          "head_foll": fh2, "counts_prop": book_counts(pdb), "counts_foll": book_counts(fdb),
          "parity": parity(pdb, fdb)})
    foll.stop(); prop.stop()
    # Settlement: reboot at drain faketime, dummy blocks.
    prop, foll, ok, ph, fh = boot_pair("drain-settle", FT_DRAIN)
    fact({"step": "boot-drain", "kind": "setup", "sync_ok": ok, "head": ph})
    dave_sk, dave_pk = KEYS["dave"]
    seq = prop.rpc(f"getsequence {dave_pk}")["data"]["sequence_number"]
    for label in ("settle-1", "settle-2"):
        tx = sign({"tx_type": "user_tx", "tx_id": f"drain-dummy-{label}",
                   "operations": {"1": [[dave_pk, KEYS["miner"][1], "1"]]},
                   "sender_pubkey": dave_pk, "sequence_number": seq,
                   "expiration_time": 9999999999, "expire_at_height": 1000,
                   "fee_limit": "1000"}, dave_sk); seq += 1
        t0 = time.time()
        resp = prop.rpc("sendtx '" + json.dumps(tx, separators=(",", ":")) + "'", timeout=300)
        send_s = round(time.time() - t0, 2)
        h = (resp.get("data") or {}).get("tx_hash"); status = None; blocks = 0
        bt_total = 0.0
        for _ in range(6):
            st = prop.rpc(f"gettxstatus {h}", timeout=15).get("data") or {}
            if st.get("status") in ("confirmed", "expired", "evicted", "rejected"):
                status = st; break
            bt = time.time(); prop.rpc("createblock", timeout=600); blocks += 1
            bt_total += time.time() - bt; time.sleep(2)
        ok3, _e, ph3, fh3 = wait_sync(foll, prop, 300); time.sleep(5)
        pdb = db_reads(os.path.join(PROP_TREE, "data", "node.db"))
        fdb = db_reads(os.path.join(FOLL_TREE, "data", "node.db"))
        fact({"step": label, "kind": "settlement", "dummy_send_s": send_s,
              "dummy_status": status, "blocks_sealed": blocks,
              "createblock_total_s": round(bt_total, 2), "sync_ok": ok3,
              "head_prop": ph3, "head_foll": fh3,
              "counts_prop": book_counts(pdb), "counts_foll": book_counts(fdb),
              "parity": parity(pdb, fdb)})
    foll.stop(); prop.stop()
    fact({"step": "run-end", "kind": "done"})

if __name__ == "__main__":
    main()

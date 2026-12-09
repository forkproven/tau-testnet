#!/usr/bin/env python3
"""Tau Bounty 01 -- K-01b: two-node proposer/follower run of the
section-4 composition trace (the trace K-01a ran proposer-side).

Two real node processes (server.py, composition tree, tau-lang
6ea436e8) on ONE host, loopback libp2p, own genesis
(tau-livenode-k01b). The proposer holds the genesis validator key
with mining ON; the follower has mining OFF and bootstraps to the
proposer. The trace (S1-S9 + L1-L5, identical steps/timestamps to
livenode_comp_driver.py) is submitted as signed transactions to
the PROPOSER only; every step then waits for the follower to
confirm the same transaction and reach the same head, and both
databases are read back and compared. A cold-restart step (both
nodes stopped and rebooted, then a fresh transfer) follows.

This run exists because the follower side was blocked in every
prior live run: in venv314 the top-level `multihash` module
resolves to pymultihash 0.8.2 (no `encode`), so py-libp2p's
ID.from_pubkey raised AttributeError at NetworkService boot and
no node could serve. This driver runs ONLY under
venv314-twonode (py-multihash 3.0.0 + py-cid 0.5.0, no
pymultihash); venv314 and all prior trees are untouched.

Scope, stated plainly: two processes, one host, own genesis --
not the public testnet, and not two physical machines.

Facts go to k01b-twonode-facts.jsonl, one JSON object per record.
Nothing here asserts except setup invariants; every measurement
is recorded, including failures.

ITEM4B (2026-12-08, decomposed-fix lifecycle): identical harness
to item4_driver.py with exactly three changes -- (1) the served
composition clause is the DECOMPOSED form proven in item 1b
(item1b-texts.json, asserted != canonical); (2) genesis funds
BOB with 1,000,000 (item4: 10,000) so a 300,000 arrival -- an
amount whose 70% leg the old form wrapped to 42,227 -- can run
as lifecycle stages BIG1..BIG4 under a CAROL composition rule
with 1,000,000 caps; (3) the reorg phases are omitted (not
re-tested; the follower defect stands as documented). Facts go
to item4b-facts.jsonl.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time

RUN = os.path.dirname(os.path.abspath(__file__))
AUDIT = os.path.dirname(RUN)
SRC_TREE = os.path.join(AUDIT, "b01-f2f3-run", "tree")
PROP_TREE = os.path.join(RUN, "item4b-proposer-tree")
FOLL_TREE = os.path.join(RUN, "item4b-follower-tree")
VENV_PY = os.path.join(AUDIT, "venv314-twonode", "bin", "python")
NATIVE = os.path.join(AUDIT, "tau-lang", "build-Release", "bindings",
                      "python", "nanobind")
FAKETIME_SO = os.path.join(AUDIT, "ft-shim", "libfaketimeMT.so.1")
FACTS_PATH = os.path.join(RUN, "item4b-facts.jsonl")
NETWORK_ID = "tau-livenode-k01b"
PROP_RPC, FOLL_RPC = 19971, 19981
PROP_P2P, FOLL_P2P = 4241, 4242
FAR = 9_999_999_999

FACTS_FH = open(FACTS_PATH, "a")


def fact(rec: dict) -> None:
    rec.setdefault("ts_wall", round(time.time(), 3))
    FACTS_FH.write(json.dumps(rec, default=str) + "\n")
    FACTS_FH.flush()
    print(f"[{rec.get('step')}]", rec.get("kind", ""),
          rec.get("abort", ""), flush=True)


# --- keys: the harness's own seeds (never printed) -------------------
from py_ecc.bls import G2Basic  # noqa: E402


def _pk(seed: int) -> str:
    return G2Basic.SkToPk(seed).hex()


ALICE_SK, ALICE_PK = 11111, _pk(11111)
BOB_SK, BOB_PK = 44444, _pk(44444)
CAROL_SK, CAROL_PK = 55555, _pk(55555)
MINER_SK, MINER_PK = 99999, _pk(99999)
MINER_PRIV_HEX = MINER_SK.to_bytes(32, "big").hex()
ANCHOR = 1795564800  # 2026-11-25 00:00 UTC, weekly periods


class Node:
    """One boot of server.py in a role tree, under a frozen clock."""

    def __init__(self, role: str, tree: str, rpc_port: int,
                 p2p_port: int, faketime: str,
                 bootstrap_peers: str | None):
        self.role = role
        self.tree = tree
        self.url_port = rpc_port
        self.log_path = os.path.join(RUN, f"item4b-{role}.log")
        self.log_offset = (os.path.getsize(self.log_path)
                           if os.path.exists(self.log_path) else 0)
        env = dict(os.environ)
        env.update({
            "TAU_NETWORK_ID": NETWORK_ID,
            "TAU_MINER_PUBKEY": MINER_PK,
            "TAU_GOVERNANCE_OPEN_ADMISSION": "false",
            "TAU_PORT": str(rpc_port),
            "TAU_DB_PATH": os.path.join("data", "node.db"),
            "TAU_NETWORK_LISTEN": f"/ip4/127.0.0.1/tcp/{p2p_port}",
            "TAU_ANNOUNCE_ADDRS": f"/ip4/127.0.0.1/tcp/{p2p_port}",
            "PYTHONPATH": NATIVE,
            "LD_PRELOAD": FAKETIME_SO,
            "FAKETIME": faketime,
            "FAKETIME_NO_CACHE": "1",
        })
        if role == "proposer":
            env.update({
                "TAU_MINER_PRIVKEY": MINER_PRIV_HEX,
                "TAU_MINING_ENABLED": "true",
                "TAU_BOOTSTRAP_PEERS": "[]",
            })
        else:
            env.update({
                "TAU_MINING_ENABLED": "false",
                "TAU_BOOTSTRAP_PEERS": bootstrap_peers or "[]",
            })
        self.log = open(self.log_path, "ab")
        self.log.write(
            f"\n===== boot role={role} faketime={faketime} =====\n"
            .encode())
        self.log.flush()
        self.proc = subprocess.Popen(
            [VENV_PY, "server.py"], cwd=tree, env=env,
            stdout=self.log, stderr=subprocess.STDOUT,
            start_new_session=True)

    def rpc(self, cmd: str, timeout: float = 180.0):
        s = socket.create_connection(("127.0.0.1", self.url_port),
                                     timeout=timeout)
        try:
            s.sendall((cmd + "\r\n").encode())
            s.shutdown(socket.SHUT_WR)
            out = []
            while True:
                b = s.recv(65536)
                if not b:
                    break
                out.append(b)
            return json.loads(b"".join(out).decode(errors="replace")
                              .strip())
        finally:
            s.close()

    def wait_ready(self, timeout: float = 240.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                return False
            try:
                out = self.rpc(f"getbalance {ALICE_PK}", timeout=5)
                if out.get("status") == "ok":
                    return True
            except Exception:
                pass
            time.sleep(2)
        return False

    def log_segment(self) -> str:
        try:
            with open(self.log_path, "rb") as fh:
                fh.seek(self.log_offset)
                return fh.read().decode(errors="replace")
        except OSError:
            return ""

    def peer_id(self) -> str | None:
        m = re.search(r"NetworkService listening peer_id=(\S+)",
                      self.log_segment())
        return m.group(1) if m else None

    def stop(self) -> None:
        if self.proc.poll() is None:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
            except Exception:
                pass
            try:
                self.proc.wait(timeout=20)
            except Exception:
                try:
                    os.killpg(os.getpgid(self.proc.pid),
                              signal.SIGKILL)
                except Exception:
                    pass
                self.proc.wait(timeout=20)
        self.log.close()
        time.sleep(1)


def head_of(node: Node):
    """(block_number, block_hash) of the node's head via RPC."""
    try:
        resp = node.rpc("getblocks 1", timeout=15)
    except Exception as exc:
        return ("ERR", f"{type(exc).__name__}: {exc}")
    blocks = (resp.get("data") or {}).get("blocks") or []
    if not blocks:
        return None
    b = blocks[-1]
    hdr = b.get("header") or {}
    num = hdr.get("block_number", b.get("block_number"))
    h = b.get("block_hash") or hdr.get("block_hash")
    return (num, h)


def wait_tx(node: Node, tx_hash: str, timeout: float):
    """Poll gettxstatus until confirmed (or dropped). Returns
    (data_dict_or_None, elapsed_seconds)."""
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        if node.proc.poll() is not None:
            return None, round(time.time() - t0, 1)
        try:
            resp = node.rpc(f"gettxstatus {tx_hash}", timeout=15)
            last = resp.get("data") or {}
            if last.get("status") == "confirmed":
                return last, round(time.time() - t0, 1)
            if last.get("status") in ("expired", "evicted",
                                      "rejected"):
                return last, round(time.time() - t0, 1)
        except Exception:
            pass
        time.sleep(3)
    return last, round(time.time() - t0, 1)


def wait_sync(follower: Node, proposer: Node, timeout: float):
    """Poll both heads until the follower's equals the proposer's."""
    t0 = time.time()
    ph = fh = None
    while time.time() - t0 < timeout:
        ph = head_of(proposer)
        fh = head_of(follower)
        if ph is not None and fh == ph and not (
                isinstance(ph, tuple) and ph and ph[0] == "ERR"):
            return True, round(time.time() - t0, 1), ph, fh
        time.sleep(3)
    return False, round(time.time() - t0, 1), ph, fh


def rpc_reads(node: Node, owners=("alice",)) -> dict:
    out: dict = {}

    def call(key, cmd):
        try:
            out[key] = node.rpc(cmd)
        except Exception as exc:  # recorded, never hidden
            out[key] = {"error": f"{type(exc).__name__}: {exc}"}

    call("timestamp", "gettimestamp")
    out["balances"] = {}
    for label, pk in (("alice", ALICE_PK), ("bob", BOB_PK),
                      ("carol", CAROL_PK), ("miner", MINER_PK)):
        try:
            out["balances"][label] = node.rpc(
                f"getbalance {pk}")["data"]["balance"]
        except Exception as exc:
            out["balances"][label] = f"ERR {exc}"
    if "alice" in owners:
        call("payouts_alice", f"getpayouts {ALICE_PK}")
        call("registry_alice", f"getruleoffers {ALICE_PK}")
    if "carol" in owners:
        call("payouts_carol", f"getpayouts {CAROL_PK}")
        call("registry_carol", f"getruleoffers {CAROL_PK}")
    return out


def db_reads(db_path: str) -> dict:
    out: dict = {}
    if not os.path.exists(db_path):
        return {"missing": db_path}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM payout_rules_v1").fetchall()
        parsed = []
        for r in rows:
            d = dict(r)
            for k in ("recipients_json", "settlements_json"):
                if k in d and isinstance(d[k], str):
                    d[k.replace("_json", "")] = json.loads(d.pop(k))
            parsed.append(d)
        out["payout_rules_v1"] = parsed
        out["payout_events"] = [dict(r) for r in conn.execute(
            "SELECT entry_id, block_number, outcome FROM"
            " payout_events ORDER BY block_number, entry_id")]
        out["accounts"] = {r[0]: [r[1], r[2]] for r in conn.execute(
            "SELECT address, balance, sequence_number FROM accounts")}
        blocks = []
        for r in conn.execute(
                "SELECT block_number, block_hash, timestamp,"
                " block_data FROM blocks ORDER BY block_number"):
            state_hash = None
            try:
                bd = json.loads(r[3])
                state_hash = (bd.get("header") or {}).get("state_hash")
            except Exception:
                pass
            blocks.append({"number": r[0], "hash": r[1],
                           "timestamp": r[2], "state_hash": state_hash})
        out["blocks"] = blocks
        cs = {}
        try:
            rows = {r[0]: r[1] for r in conn.execute(
                "SELECT key, value FROM chain_state WHERE key IN"
                " ('full_tau_spec', 'application_rules',"
                " 'canonical_head_number', 'canonical_head_hash')")}
            cs["canonical_head_number"] = rows.get(
                "canonical_head_number")
            cs["canonical_head_hash"] = rows.get("canonical_head_hash")
            for key in ("full_tau_spec", "application_rules"):
                cs[key + "_chars"] = len(rows.get(key) or "")
        except Exception as exc:
            cs["error"] = f"{type(exc).__name__}: {exc}"
        out["chain_state"] = cs
        gen = conn.execute(
            "SELECT block_hash FROM blocks WHERE block_number = 0"
            " LIMIT 1").fetchone()
        if gen:
            out["genesis_hash"] = gen[0]
    finally:
        conn.close()
    return out


def parity(prop_db: dict, foll_db: dict) -> dict:
    def norm_rules(db):
        return sorted(
            (json.dumps(r, sort_keys=True, default=str)
             for r in db.get("payout_rules_v1", [])))
    return {
        "blocks_equal": prop_db.get("blocks") == foll_db.get("blocks"),
        "accounts_equal": prop_db.get("accounts")
        == foll_db.get("accounts"),
        "rules_equal": norm_rules(prop_db) == norm_rules(foll_db),
        "events_equal": prop_db.get("payout_events")
        == foll_db.get("payout_events"),
        "genesis_equal": prop_db.get("genesis_hash")
        == foll_db.get("genesis_hash"),
        "head": (prop_db.get("blocks") or [{}])[-1],
        "follower_head": (foll_db.get("blocks") or [{}])[-1],
    }


def main() -> None:
    # Supplement to item4b (resume pattern of item 4): the main
    # run's BIG3 install was rejected at admission --
    # "an end condition requires the clock trigger" -- because
    # it set end_period_index without due. This driver boots the
    # SAME pair of databases, first completes the UR phase the
    # main run never reached, and installs CAROL's composition
    # rule with due=True (the shape ALICE's install uses), then
    # repeats the 300,000 credit. CAROL's registration of the
    # decomposed clause from BIG2 of the main run still stands.
    import hashlib

    sys.path.insert(0, PROP_TREE)
    sys.path.insert(0, os.path.join(PROP_TREE, "tests"))
    import chain_state  # noqa: F401
    import test_stage_b_composition as COMP  # noqa: F401
    from commands.sendtx import _get_signing_message_bytes
    from consensus.tx_signing import set_network_binding

    _texts = json.load(open(os.path.join(
        RUN, "item1b-texts.json")))
    CLAUSE = _texts["new_decomposed_clause"]
    fact({"step": "resume2", "kind": "resume_setup",
          "why": "BIG3F install by CAROL was rejected at apply: "
                 "her installed rule is LOCKED, and replacing a "
                 "locked rule needs the destination signature "
                 "(one installed rule per owner on this path). "
                 "The big split therefore moves to BOB, who holds "
                 "no installed rule: CAROL offers him the "
                 "decomposed clause, BOB accepts and installs it, "
                 "CAROL credits BOB 300,000.",
          "clause_sha256": hashlib.sha256(
              CLAUSE.encode()).hexdigest()})

    def sign(payload: dict, sk: int) -> dict:
        digest = hashlib.sha256(
            _get_signing_message_bytes(payload)).digest()
        payload["signature"] = G2Basic.Sign(sk, digest).hex()
        return payload

    def base_tx(node: Node, sender_pk: str, sk: int, tx: dict) -> dict:
        seq = node.rpc(f"getsequence {sender_pk}")["data"][
            "sequence_number"]
        tx.setdefault("tx_id", f"tx-{sender_pk[:6]}-{seq}-"
                               f"{tx['tx_type']}")
        tx["sender_pubkey"] = sender_pk
        tx["sequence_number"] = seq
        tx["expiration_time"] = FAR
        tx.setdefault("expire_at_height", 1000)
        tx.setdefault("fee_limit", "1000")
        return sign(tx, sk)

    from consensus.payouts import (
        TEMPLATE_PERCENTAGE_ROUTE_CLAUSE as _PCT)

    def offer(node, frm_sk, frm_pk, to_pk, clause):
        expire = 1000
        oid = node.rpc("getofferid '" + json.dumps({
            "sender_pubkey": frm_pk, "recipient_pubkey": to_pk,
            "rule_text": clause, "expire_at_height": expire,
        }, separators=(",", ":")) + "'")["data"]["offer_id"]
        tx = base_tx(node, frm_pk, frm_sk, {
            "tx_type": "rule_offer", "recipient_pubkey": to_pk,
            "rule_text": clause, "expire_at_height": expire})
        return oid, tx

    def accept(node, actor_sk, actor_pk, oid, clause):
        return base_tx(node, actor_pk, actor_sk, {
            "tx_type": "rule_offer_accept", "offer_id": oid,
            "rule_text": clause})

    def install(node, sk, pk, extra):
        tx = {
            "tx_type": "payout_rule_install",
            "max_per_execution": 10000, "max_per_period": 10000,
            "recipients": [ALICE_PK, CAROL_PK], "period_kind": 1,
            "anchor_ts": ANCHOR,
        }
        tx.update(extra)
        return base_tx(node, pk, sk, tx)

    def credit(node, amount, to_pk, tx_id, frm_sk=BOB_SK,
               frm_pk=BOB_PK):
        return base_tx(node, frm_pk, frm_sk, {
            "tx_type": "user_tx", "tx_id": tx_id,
            "operations": {"1": [[frm_pk, to_pk, str(amount)]]}})

    prop_db_path = os.path.join(PROP_TREE, "data", "node.db")
    foll_db_path = os.path.join(FOLL_TREE, "data", "node.db")
    spec = "2026-12-16 12:35:00"
    state = {"peer_id": None, "binding": None, "oid_bob_comp": None}
    fatal = False

    steps = [
        ("B3G1-offer-bob-comp", "offer-bob-comp",
         "CAROL offers the (decomposed) composition clause to "
         "BOB"),
        ("B3G2-accept-bob-comp", "accept-bob-comp",
         "BOB accepts; the decomposed clause is registered for "
         "BOB"),
        ("B3G3-install-bob-comp", "install-bob-comp",
         "BOB installs the composition rule (due + on_arrival, "
         "end_period_index 5, caps 1,000,000/1,000,000, "
         "recipients BOB/ALICE)"),
        ("B3G4-credit-300000", "credit-bob-big",
         "CAROL credits BOB 300,000: the decomposed split must "
         "settle 210,000 free / 60,000 held / 30,000 to ALICE "
         "(the old single-product form settled the 70% leg as "
         "42,227 at this amount)"),
    ]
    for name, builder, note in steps:
        rec: dict = {"step": name, "kind": "step",
                     "faketime": spec, "note": note}
        t0 = time.time()
        prop = Node("proposer", PROP_TREE, PROP_RPC, PROP_P2P,
                    spec, None)
        prop_ready = prop.wait_ready()
        rec["proposer_boot_ready"] = prop_ready
        rec["proposer_boot_seconds"] = round(time.time() - t0, 1)
        pid = prop.peer_id()
        if pid:
            state["peer_id"] = pid
        rec["proposer_peer_id"] = state["peer_id"]
        if not prop_ready:
            rec["abort"] = "proposer did not become ready"
            rec["proposer_log_tail"] = prop.log_segment()[-3000:]
            prop.stop()
            fact(rec)
            fatal = True
            break
        if state["binding"] is None:
            for attempt in range(10):
                try:
                    g = db_reads(prop_db_path).get("genesis_hash")
                except Exception:
                    g = None
                if g:
                    set_network_binding(g)
                    state["binding"] = g
                    break
                time.sleep(2)
        bootstrap = json.dumps([{
            "peer_id": state["peer_id"],
            "addrs": [f"/ip4/127.0.0.1/tcp/{PROP_P2P}"]}])
        foll = Node("follower", FOLL_TREE, FOLL_RPC, FOLL_P2P,
                    spec, bootstrap)
        foll_ready = foll.wait_ready()
        rec["follower_boot_ready"] = foll_ready
        if not foll_ready:
            rec["abort"] = "follower did not become ready"
            rec["follower_log_tail"] = foll.log_segment()[-3000:]
            foll.stop()
            prop.stop()
            fact(rec)
            fatal = True
            break
        ok, elapsed, ph, fh = wait_sync(foll, prop, 300)
        rec["presync_ok"] = ok
        rec["presync_seconds"] = elapsed
        if not ok:
            rec["abort"] = "follower did not sync to proposer head"
            foll.stop()
            prop.stop()
            fact(rec)
            fatal = True
            break
        owners = ("alice", "carol")
        rec["pre_proposer"] = rpc_reads(prop, owners)
        rec["pre_follower"] = rpc_reads(foll, owners)
        if builder == "offer-bob-comp":
            state["oid_bob_comp"], payload = offer(
                prop, CAROL_SK, CAROL_PK, BOB_PK, CLAUSE)
            rec["offer_id"] = state["oid_bob_comp"]
        elif builder == "accept-bob-comp":
            payload = accept(prop, BOB_SK, BOB_PK,
                             state["oid_bob_comp"], CLAUSE)
        elif builder == "install-bob-comp":
            payload = install(prop, BOB_SK, BOB_PK, {
                "due": True, "on_arrival": True,
                "end_period_index": 5})
            payload["recipients"] = [BOB_PK, ALICE_PK]
            payload["max_per_execution"] = 1000000
            payload["max_per_period"] = 1000000
            payload = sign(payload, BOB_SK)
        elif builder == "credit-bob-big":
            payload = credit(prop, 300000, BOB_PK,
                             "big-credit-300000-v3",
                             frm_sk=CAROL_SK, frm_pk=CAROL_PK)
        rec["tx_payload"] = payload
        rec["sendtx"] = prop.rpc(
            "sendtx '" + json.dumps(payload,
                                    separators=(",", ":")) + "'")
        tx_hash = (rec["sendtx"].get("data") or {}).get("tx_hash")
        rec["tx_hash"] = tx_hash
        mined_via = None
        pdata = None
        if tx_hash:
            pdata, pwait = wait_tx(prop, tx_hash, 150)
            if pdata and pdata.get("status") == "confirmed":
                mined_via = "miner"
            else:
                rec["createblock_fallback"] = prop.rpc("createblock")
                pdata, pwait2 = wait_tx(prop, tx_hash, 90)
                pwait += pwait2
                if pdata and pdata.get("status") == "confirmed":
                    mined_via = "createblock"
            rec["proposer_tx_status"] = pdata
            rec["proposer_tx_wait_seconds"] = pwait
            rec["mined_via"] = mined_via
            fdata, fwait = wait_tx(foll, tx_hash, 300)
            rec["follower_tx_status"] = fdata
            rec["follower_tx_wait_seconds"] = fwait
            ok2, el2, ph2, fh2 = wait_sync(foll, prop, 120)
            rec["postsync_ok"] = ok2
            rec["postsync_seconds"] = el2
            rec["postsync_proposer_head"] = ph2
            rec["postsync_follower_head"] = fh2
        rec["post_proposer"] = rpc_reads(prop, owners)
        rec["post_follower"] = rpc_reads(foll, owners)
        foll.stop()
        prop.stop()
        pdb = db_reads(prop_db_path)
        fdb = db_reads(foll_db_path)
        rec["db_proposer"] = pdb
        rec["db_follower"] = fdb
        rec["parity"] = parity(pdb, fdb)
        fact(rec)
        if not rec.get("postsync_ok", True):
            fatal = True
            break

    if not fatal:
        for role, tree in (("proposer", PROP_TREE),
                           ("follower", FOLL_TREE)):
            dst = os.path.join(RUN, f"item4b-{role}-data-final")
            if os.path.exists(dst):
                shutil.rmtree(dst)
            shutil.copytree(os.path.join(tree, "data"), dst)
        last_spec = "2026-12-17 16:00:00"
        for role, tree in (("proposer", PROP_TREE),
                           ("follower", FOLL_TREE)):
            env = {**os.environ,
                   "PYTHONPATH": NATIVE + os.pathsep + tree,
                   "TAU_DB_PATH": os.path.join("data", "node.db"),
                   "LD_PRELOAD": FAKETIME_SO,
                   "FAKETIME": last_spec, "FAKETIME_NO_CACHE": "1"}
            out = subprocess.run(
                [VENV_PY, os.path.join(RUN, "item4b-statehash.py")],
                cwd=tree, capture_output=True, text=True, env=env,
                timeout=600)
            rec = {"step": "statehash", "kind": "statehash_recompute",
                   "role": role, "rc": out.returncode,
                   "stdout_tail": out.stdout[-1500:],
                   "stderr_tail": out.stderr[-1500:]}
            try:
                rec["result"] = json.loads(
                    out.stdout.strip().splitlines()[-1])
            except Exception:
                pass
            fact(rec)
    fact({"step": "end", "kind": "done_supplement2", "fatal": fatal})


if __name__ == "__main__":
    main()

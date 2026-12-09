#!/usr/bin/env python3
"""Item 6 part C (2026-12-08 lab): the February calendar
boundary on TWO LIVE NODES -- the maintainer's canonical form.

Rig machinery copied from item3_driver.py (the proven K-01b
two-node rig): two server.py processes (composition tree
b01-f2f3-run, tau-lang pin via PYTHONPATH), one host, loopback,
own genesis (tau-livenode-k01b), libfaketime boots, proposer
mines, follower bootstraps. Ports differ from item3's
(19991/20001 RPC, 4225/4226 P2P) so nothing collides.

Scenario: a monthly standing payment -- the legs of the
tree's own TEMPLATE_STANDING_PAYMENT_CLAUSE (one unconditional
leg of 500 to recipient 0 = CAROL), registered behind a
trigger-kind guard because the policy worker refuses to
register a clause that reads no input stream (measured;
see the clause note in main) -- stepped across the boundary
at controlled wall times:

  ALICE's rule, anchored 2027-01-31 (31st anchor, short month):
  install 2027-01-30; fires Jan 31 (p0), Feb 28 (p1), Mar 31
  (p2). No fire on the Feb 27 23:59 or Mar 30 23:59 probes.
  The clamp returns to the 31st -- no drift.
  The rig then jumps to 2028: on the first 2028 block ALICE's
  rule fires exactly ONCE, for its then-current period (p11);
  the periods with no blocks are skipped, never caught up
  (the documented skip semantics, measured live).
  BOB's rule, anchored 2028-01-31 (leap year): fires Jan 31
  2028 (p0); the 2028-02-28 23:59 probe does NOT fire (leap
  February has a 29th); fires Feb 29 (p1) and Mar 31 (p2).

CAROL's balance is the firing ledger (+500 per firing),
checked on both nodes after every phase, with post-stop DB
parity (blocks / accounts / rules / events) per phase and
the rules' own fires counters read from payout_rules_v1.

Lab only. Nothing posted, pushed, or emailed.
Facts: item6b-facts.jsonl.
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
PROP_TREE = os.path.join(RUN, "item6b-proposer-tree")
FOLL_TREE = os.path.join(RUN, "item6b-follower-tree")
VENV_PY = os.path.join(AUDIT, "venv314-twonode", "bin", "python")
NATIVE = os.path.join(AUDIT, "tau-lang", "build-Release",
                      "bindings", "python", "nanobind")
FAKETIME_SO = os.path.join(AUDIT, "ft-shim", "libfaketimeMT.so.1")
FACTS_PATH = os.path.join(RUN, "item6b-facts.jsonl")
NETWORK_ID = "tau-livenode-k01b"
PROP_RPC, FOLL_RPC = 19991, 20001
PROP_P2P, FOLL_P2P = 4225, 4226
FAR = 9_999_999_999

FACTS_FH = open(FACTS_PATH, "w")


def fact(rec: dict) -> None:
    rec.setdefault("ts_wall", round(time.time(), 3))
    FACTS_FH.write(json.dumps(rec, default=str) + "\n")
    FACTS_FH.flush()
    print(f"[{rec.get('step')}]", rec.get("kind", ""),
          rec.get("abort", ""), flush=True)


from py_ecc.bls import G2Basic  # noqa: E402


def _pk(seed: int) -> str:
    return G2Basic.SkToPk(seed).hex()


ALICE_SK, ALICE_PK = 11111, _pk(11111)
BOB_SK, BOB_PK = 44444, _pk(44444)
CAROL_SK, CAROL_PK = 55555, _pk(55555)
MINER_SK, MINER_PK = 99999, _pk(99999)
MINER_PRIV_HEX = MINER_SK.to_bytes(32, "big").hex()


class Node:
    """One boot of server.py in a role tree, under a frozen clock.
    (Verbatim rig machinery from item3_driver.py.)"""

    def __init__(self, role: str, tree: str, rpc_port: int,
                 p2p_port: int, faketime: str,
                 bootstrap_peers: str | None, extra_env=None):
        self.role = role
        self.tree = tree
        self.url_port = rpc_port
        self.log_path = os.path.join(RUN, f"item6b-{role}.log")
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
        if extra_env:
            env.update(extra_env)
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
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        if node.proc.poll() is not None:
            return None, round(time.time() - t0, 1)
        try:
            resp = node.rpc(f"gettxstatus {tx_hash}", timeout=15)
            last = resp.get("data") or {}
            if last.get("status") in ("confirmed", "expired",
                                     "evicted", "rejected"):
                return last, round(time.time() - t0, 1)
        except Exception:
            pass
        time.sleep(3)
    return last, round(time.time() - t0, 1)


def wait_sync(follower: Node, proposer: Node, timeout: float):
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
                           "timestamp": r[2],
                           "state_hash": state_hash})
        out["blocks"] = blocks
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
    }


def fires_of(db: dict, owner_pk: str):
    for r in db.get("payout_rules_v1", []):
        if r.get("owner_pubkey") == owner_pk or \
                r.get("owner") == owner_pk:
            return r.get("fires")
    return None


def main() -> None:
    for tree in (PROP_TREE, FOLL_TREE):
        if os.path.exists(tree):
            shutil.rmtree(tree)
        shutil.copytree(
            SRC_TREE, tree,
            ignore=shutil.ignore_patterns("__pycache__", "data",
                                          ".git", "*.pyc"))
        os.makedirs(os.path.join(tree, "data"), exist_ok=True)
    genesis_out = os.path.join(RUN, "item6b-genesis.json")
    genesis = subprocess.run(
        [VENV_PY, os.path.join("scripts", "gen_genesis.py"),
         "--out", genesis_out,
         "--base-fee", "10", "--network-id", NETWORK_ID,
         "--validator-privkey", MINER_PRIV_HEX,
         "--account", f"{ALICE_PK}:10000",
         "--account", f"{BOB_PK}:10000",
         "--account", f"{CAROL_PK}:0"],
        cwd=PROP_TREE, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": NATIVE})
    fact({"step": "genesis", "kind": "gen_genesis",
          "rc": genesis.returncode,
          "stderr_tail": genesis.stderr[-400:]})
    assert genesis.returncode == 0, genesis.stderr
    for tree in (PROP_TREE, FOLL_TREE):
        shutil.copy(genesis_out, os.path.join(tree, "data",
                                              "genesis.json"))

    sys.path.insert(0, PROP_TREE)
    sys.path.insert(0, os.path.join(PROP_TREE, "tests"))
    import hashlib

    import chain_state  # noqa: F401  (import-order guard)
    from commands.sendtx import _get_signing_message_bytes
    from consensus.payouts import TEMPLATE_STANDING_PAYMENT_CLAUSE
    from consensus.tx_signing import set_network_binding

    # The shipped template text cannot be registered through
    # the live offer path: the policy worker refuses a clause
    # that reads no input stream (measured in item6b_diag.py:
    # "clause cannot be evaluated: it reads no input stream";
    # the tree's own native tests note the same refusal,
    # test_apply_lifecycle_branch_native.py:62). A vacuous
    # read does not survive the worker's probe either (i1 >= 0
    # is decided without asking). The clause below guards the
    # template's legs on the trigger kind i30 being one of
    # the three values the engine itself feeds on every
    # payout evaluation (1 arrival / 2 submitted / 3 clock,
    # consensus/payouts.py) -- true on every real step, and
    # the probe must ask for i30 to decide it. The legs are
    # the template's, unchanged: fire, pay 500 to recipient
    # 0, no verdict stream. Registration of this text is
    # verified in item6b_diag.py ("Transaction queued").
    CLAUSE = (
        "always ( ( i30[t]:bv[16] = { #x0001 }:bv[16]"
        " || i30[t]:bv[16] = { #x0002 }:bv[16]"
        " || i30[t]:bv[16] = { #x0003 }:bv[16] )"
        " -> ( o20[t]:bv[24] = { #x000001 }:bv[24]"
        " && o21[t]:bv[24] = { #x0001f4 }:bv[24]"
        " && o22[t]:bv[24] = { #x000000 }:bv[24] ) ).")
    assert "#x0001f4" in TEMPLATE_STANDING_PAYMENT_CLAUSE
    fact({"step": "setup", "kind": "clause_note",
          "shipped_template": TEMPLATE_STANDING_PAYMENT_CLAUSE,
          "registered_clause": CLAUSE,
          "reason": "policy worker refuses a clause that reads "
                    "no input stream (item6b_diag.py)"})

    def sign(payload: dict, sk: int) -> dict:
        digest = hashlib.sha256(
            _get_signing_message_bytes(payload)).digest()
        payload["signature"] = G2Basic.Sign(sk, digest).hex()
        return payload

    def base_tx(node: Node, sender_pk: str, sk: int,
                tx: dict) -> dict:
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

    def offer(node, frm_sk, frm_pk, to_pk):
        expire = 1000
        oid = node.rpc("getofferid '" + json.dumps({
            "sender_pubkey": frm_pk, "recipient_pubkey": to_pk,
            "rule_text": CLAUSE, "expire_at_height": expire,
        }, separators=(",", ":")) + "'")["data"]["offer_id"]
        tx = base_tx(node, frm_pk, frm_sk, {
            "tx_type": "rule_offer", "recipient_pubkey": to_pk,
            "rule_text": CLAUSE, "expire_at_height": expire})
        return oid, tx

    def accept(node, actor_sk, actor_pk, oid):
        return base_tx(node, actor_pk, actor_sk, {
            "tx_type": "rule_offer_accept", "offer_id": oid,
            "rule_text": CLAUSE})

    def install(node, sk, pk, anchor_ts):
        tx = {
            "tx_type": "payout_rule_install",
            "max_per_execution": 1000, "max_per_period": 1500,
            "recipients": [CAROL_PK], "period_kind": 2,
            "anchor_ts": anchor_ts, "due": True, "max_fires": 10,
        }
        return base_tx(node, pk, sk, tx)

    def send(prop, foll, payload):
        resp = prop.rpc("sendtx '" + json.dumps(
            payload, separators=(",", ":")) + "'")
        tx_hash = (resp.get("data") or {}).get("tx_hash")
        out = {"sendtx_status": resp.get("status"),
               "tx_hash": tx_hash,
               "sendtx_error": resp.get("error")}
        if tx_hash:
            pdata, _ = wait_tx(prop, tx_hash, 150)
            if not (pdata and pdata.get("status") == "confirmed"):
                prop.rpc("createblock")
                pdata, _ = wait_tx(prop, tx_hash, 90)
            out["prop_status"] = (pdata or {}).get("status")
            fdata, _ = wait_tx(foll, tx_hash, 300)
            out["foll_status"] = (fdata or {}).get("status")
        return out

    def balance(node, pk):
        return node.rpc(f"getbalance {pk}")["data"]["balance"]

    def probe_tx(node, label):
        # createblock refuses an empty mempool ("Create block
        # skipped: Mempool is empty"), so a probe block is
        # carried by a 1-unit BOB -> ALICE transfer. ALICE's
        # rule has on_arrival = 0, so the credit cannot fire
        # it; CAROL's balance stays a pure clock-firing ledger.
        return base_tx(node, BOB_PK, BOB_SK, {
            "tx_type": "user_tx", "tx_id": f"i6b-probe-{label}",
            "operations": {"1": [[BOB_PK, ALICE_PK, "1"]]}})

    from datetime import datetime, timezone

    def TS(y, m, d):
        return int(datetime(y, m, d,
                            tzinfo=timezone.utc).timestamp())

    A_ANCHOR, B_ANCHOR = TS(2027, 1, 31), TS(2028, 1, 31)
    # (faketime, action, expected CAROL, expected A fires, B fires)
    PHASES = [
        ("2027-01-30 12:00:00", "install_a", 0, 0, None),
        ("2027-01-31 00:01:00", "probe", 500, 1, None),
        ("2027-02-27 23:59:00", "probe", 500, 1, None),
        ("2027-02-28 00:01:00", "probe", 1000, 2, None),
        ("2027-03-30 23:59:00", "probe", 1000, 2, None),
        ("2027-03-31 00:01:00", "probe", 1500, 3, None),
        ("2028-01-30 12:00:00", "install_b", 2000, 4, 0),
        ("2028-01-31 00:01:00", "probe", 3000, 5, 1),
        ("2028-02-28 23:59:00", "probe", 3000, 5, 1),
        ("2028-02-29 00:01:00", "probe", 4000, 6, 2),
        ("2028-03-31 00:01:00", "probe", 5000, 7, 3),
    ]
    prop_db_path = os.path.join(PROP_TREE, "data", "node.db")
    foll_db_path = os.path.join(FOLL_TREE, "data", "node.db")
    state = {"peer_id": None, "binding": None, "oid_a": None,
             "oid_b": None}
    for ft, action, want_carol, want_a, want_b in PHASES:
        rec: dict = {"step": f"{action}@{ft}", "kind": "phase",
                     "faketime": ft, "action": action}
        prop = Node("proposer", PROP_TREE, PROP_RPC, PROP_P2P, ft,
                    None)
        if not prop.wait_ready():
            rec["abort"] = "proposer not ready"
            rec["log_tail"] = prop.log_segment()[-2000:]
            prop.stop()
            fact(rec)
            return
        pid = prop.peer_id()
        if pid:
            state["peer_id"] = pid
        rec["peer_id"] = state["peer_id"]
        if state["binding"] is None:
            for _ in range(10):
                try:
                    g = db_reads(prop_db_path).get("genesis_hash")
                except Exception:
                    g = None
                if g:
                    set_network_binding(g)
                    state["binding"] = g
                    break
                time.sleep(2)
            if state["binding"] is None:
                rec["abort"] = "no genesis hash"
                prop.stop()
                fact(rec)
                return
        bootstrap = json.dumps([{
            "peer_id": state["peer_id"],
            "addrs": [f"/ip4/127.0.0.1/tcp/{PROP_P2P}"]}])
        foll = Node("follower", FOLL_TREE, FOLL_RPC, FOLL_P2P, ft,
                    bootstrap)
        if not foll.wait_ready():
            rec["abort"] = "follower not ready"
            rec["log_tail"] = foll.log_segment()[-2000:]
            foll.stop()
            prop.stop()
            fact(rec)
            return
        ok, el, ph, fh = wait_sync(foll, prop, 300)
        rec["presync_ok"] = ok
        rec["presync_seconds"] = el
        if not ok:
            rec["abort"] = "presync failed"
            foll.stop()
            prop.stop()
            fact(rec)
            return
        if action == "install_a":
            oid, tx = offer(prop, BOB_SK, BOB_PK, ALICE_PK)
            state["oid_a"] = oid
            rec["offer_a"] = send(prop, foll, tx)
            rec["accept_a"] = send(
                prop, foll, accept(prop, ALICE_SK, ALICE_PK, oid))
            rec["install_a"] = send(
                prop, foll, install(prop, ALICE_SK, ALICE_PK,
                                    A_ANCHOR))
        elif action == "install_b":
            oid, tx = offer(prop, ALICE_SK, ALICE_PK, BOB_PK)
            state["oid_b"] = oid
            rec["offer_b"] = send(prop, foll, tx)
            rec["accept_b"] = send(
                prop, foll, accept(prop, BOB_SK, BOB_PK, oid))
            rec["install_b"] = send(
                prop, foll, install(prop, BOB_SK, BOB_PK,
                                    B_ANCHOR))
        else:
            rec["probe"] = send(prop, foll, probe_tx(
                prop, ft.replace(" ", "T").replace(":", "")))
        ok2, el2, ph2, fh2 = wait_sync(foll, prop, 180)
        rec["postsync_ok"] = ok2
        rec["head"] = ph2
        rec["carol_prop"] = balance(prop, CAROL_PK)
        rec["carol_foll"] = balance(foll, CAROL_PK)
        foll.stop()
        prop.stop()
        pdb, fdb = db_reads(prop_db_path), db_reads(foll_db_path)
        rec["parity"] = parity(pdb, fdb)
        rec["alice_fires"] = fires_of(pdb, ALICE_PK)
        rec["bob_fires"] = fires_of(pdb, BOB_PK)
        rec["expect"] = {"carol": want_carol, "alice_fires": want_a,
                         "bob_fires": want_b}
        rec["ok"] = bool(
            ok2 and rec["carol_prop"] == want_carol
            and rec["carol_foll"] == want_carol
            and rec["alice_fires"] == want_a
            and rec["bob_fires"] == want_b
            and all(rec["parity"].values()))
        fact(rec)
    fact({"step": "done", "kind": "done"})


if __name__ == "__main__":
    main()

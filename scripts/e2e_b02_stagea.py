#!/usr/bin/env python3
"""Bounty 02 (issue #42) -- the Stage A admission-layer run, on live nodes.

This is the run section 8 of the forkproven Bounty 02 revision
(issue #42, comment 7369218916) names and defers to implementation:

  1. Two wallets on a live two-node chain. Each signs rule transactions
     -- a shared-spec rule, an o5 policy clause, a rule-change-guarded
     change -- and submits them through sendtx: admission screening,
     mempool, block apply, commit.
  2. After confirmation, getactiverules <account> <height> is called
     over the node's RPC for each sender. Checked: the unit's owner
     equals the signing sender; the ledger's revision attribution
     matches the rule_outcome gettxstatus returns for the same
     transaction; the registry slice matches the o5 clause the sender
     registered; the guard row matches the guard in force.
  3. The second node imports the blocks and answers the same text and
     sha256 at the same anchors. A restart, a replay from block 0, and
     a reorg are run on the same chain, and the answers at the same
     anchors must agree byte for byte.

Built on scripts/e2e_authority.py (node rig) and the scenario shape of
scripts/e2e_rule_changes.py (guard install, parked requests, votes).
Nodes B, C, D are the second node, the replay node and the fork node.
The reorg is attempted by having node D build a competing branch from
a mid-chain parent and node B ingest it through its own sync path
(NetworkService._ingest_blocks, via the harness relay).

Every measurement is written to <dir>/stagea-facts.json as it is made.

USAGE
    TAU_NATIVE_PATH=<tau-lang build>/bindings/python/nanobind \
    python scripts/e2e_b02_stagea.py provision --dir <scratch>
    TAU_NATIVE_PATH=... python scripts/e2e_b02_stagea.py run --dir <scratch>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)
os.environ.setdefault(
    "TAU_NATIVE_PATH",
    "/home/hatch/workspace/audit-tau/tau-lang/build-Release/bindings/python/nanobind",
)

import e2e_authority as base  # noqa: E402

base.NETWORK_ID = "tau-e2e-b02-stagea"
ACTORS = ("miner", "alice", "bob")

# --- the rule texts -----------------------------------------------------------

RULE_INSTALL_A = (
    "always ( o26[t]:bv[64] = { 7 }:bv[64] && o27[t]:bv[64] = { 9 }:bv[64] )."
)
RULE_DISPLACE_A = "always ( o26[t]:bv[64] = { 3 }:bv[64] )."
RULE_FORK_A = "always ( o26[t]:bv[64] = { 8 }:bv[64] )."
RULE_INSTALL_B = (
    "always ( o28[t]:bv[64] = { 11 }:bv[64] && o29[t]:bv[64] = { 13 }:bv[64] )."
)
RULE_DISPLACE_B = "always ( o28[t]:bv[64] = { 4 }:bv[64] )."

POLICY_A1 = ("always ( (i1[t]:bv[24] > { #x001388 }:bv[24]) ? "
             "( o5[t]:bv[24] = { #x000000 }:bv[24] ) : "
             "( o5[t]:bv[24] = { #x000001 }:bv[24] ) ).")
POLICY_A2 = ("always ( (i1[t]:bv[24] > { #x002710 }:bv[24]) ? "
             "( o5[t]:bv[24] = { #x000000 }:bv[24] ) : "
             "( o5[t]:bv[24] = { #x000001 }:bv[24] ) ).")
POLICY_B1 = ("always ( (i1[t]:bv[24] > { #x7fffff }:bv[24]) ? "
             "( o5[t]:bv[24] = { #x000000 }:bv[24] ) : "
             "( o5[t]:bv[24] = { #x000001 }:bv[24] ) ).")
NEUTRAL = "always ( (o5[t]:bv[24] = { #x000001 }:bv[24]) )."
OWN_POLICY_INDEX = "5"
GUARD_INDEX = 0xFFFFFFFF


def rule_guarded_a(alice_pk):
    return ("always ( ( i12[t]:bv[384] = { #x" + alice_pk + " }:bv[384]"
            " -> ( o30[t]:bv[64] = { 5 }:bv[64] ) ) ).")


def guard_text(cosigner_pk):
    """The shipped guard shape (scripts/e2e_rule_changes.py): any change
    needs the co-signer named in approval slot i18."""
    return ("always ( (i18[t]:bv[384] = { #x%s }:bv[384]) ? "
            "(o5[t]:bv[24] = { #x000001 }:bv[24]) : "
            "(o5[t]:bv[24] = { #x000000 }:bv[24]) )." % cosigner_pk)


# --- recording -----------------------------------------------------------------

FACTS = {"steps": [], "checks": [], "heights": [], "txs": [], "requests": []}
ROOT = None


def say(msg=""):
    print(f"[stagea] {msg}", flush=True)


def save():
    if ROOT:
        with open(os.path.join(ROOT, "stagea-facts.json"), "w") as fh:
            json.dump(FACTS, fh, indent=1, default=str)


def _scrub(value):
    if isinstance(value, dict):
        return {str(k): _scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return value


def record_check(phase, label, ok, detail=""):
    if isinstance(detail, (str, int, float, bool, type(None))):
        text = detail
    else:
        try:
            text = json.dumps(_scrub(detail), default=str)[:1200]
        except (TypeError, ValueError):
            text = repr(detail)[:1200]
    FACTS["checks"].append({
        "phase": phase, "label": label, "ok": bool(ok), "detail": text,
    })
    say(f"  [{'PASS' if ok else 'FAIL'}] ({phase}) {label}"
        + (f" -- {str(detail)[:240]}" if detail not in ("", None) else ""))
    save()
    return bool(ok)


def record_step(phase, label, facts):
    FACTS["steps"].append({"phase": phase, "label": label, **facts})
    say(f"  [step] ({phase}) {label}: {json.dumps(facts, default=str)[:300]}")
    save()


# --------------------------------------------------------------------------- #
# provisioning
# --------------------------------------------------------------------------- #

_TAKEN: list[int] = []


def _port_block():
    import socket
    while True:
        start = base.free_port()
        if any(abs(start - t) < 32 for t in _TAKEN):
            continue
        ok = True
        for port in range(start, start + 16):
            with socket.socket() as sock:
                try:
                    sock.bind(("127.0.0.1", port))
                except OSError:
                    ok = False
                    break
        if ok:
            _TAKEN.append(start)
            return start


def provision(root: str) -> int:
    root = os.path.abspath(root)
    if os.path.exists(root):
        shutil.rmtree(root)
    os.makedirs(root)
    base.ACTORS = ACTORS
    keys = base.make_keys()
    with open(os.path.join(root, "keys.json"), "w") as fh:
        json.dump({n: {"sk": format(k["sk"], "064x"), "pk": k["pk"]}
                   for n, k in keys.items()}, fh, indent=2)
    trees = {}
    for name in ("nodeA", "nodeB", "nodeC", "nodeD"):
        tree = os.path.join(root, name)
        say(f"Exporting the working tree into {tree}")
        base.export_worktree(REPO, tree)
        os.makedirs(os.path.join(tree, "data"), exist_ok=True)
        trees[name] = tree
    cmd = [base.PYTHON, "scripts/gen_genesis.py", "--base-fee", str(base.BASE_FEE),
           "--network-id", base.NETWORK_ID, "--approval-slots",
           "--validator-privkey", format(keys["miner"]["sk"], "064x"),
           "--out", "data/genesis.json"]
    for name in ("alice", "bob"):
        cmd += ["--account", f"{keys[name]['pk']}:1000000"]
    subprocess.run(cmd, cwd=trees["nodeA"], check=True, capture_output=True)
    for name in ("nodeB", "nodeC", "nodeD"):
        shutil.copy2(os.path.join(trees["nodeA"], "data", "genesis.json"),
                     os.path.join(trees[name], "data", "genesis.json"))
    say("Provisioned: approval slots active from genesis, one validator, "
        "alice and bob funded, four trees (A, B, C=replay, D=fork).")
    return 0


# --------------------------------------------------------------------------- #
# the rig
# --------------------------------------------------------------------------- #

class Rig:
    def __init__(self, root):
        self.root = root
        raw = json.load(open(os.path.join(root, "keys.json")))
        self.keys = {n: {"sk": int(k["sk"], 16), "pk": k["pk"]}
                     for n, k in raw.items()}
        self.pk = {n: k["pk"] for n, k in self.keys.items()}
        ports = [_port_block() for _ in range(4)]
        self.nodes = {}
        for i, name in enumerate(("A", "B", "C", "D")):
            self.nodes[name] = base.Node(
                name, os.path.join(root, f"node{name}"), self.keys, "miner",
                wrapper=True, rpc_port=ports[i], p2p_port=ports[i] + 8)
        self.a = self.nodes["A"]
        self.b = self.nodes["B"]

    # -- transactions ---------------------------------------------------------

    def finalize(self, node, who, payload, fee_limit="10000"):
        """Fill the sequence, expiry and signature in place, exactly as
        the transaction will be sent. The rule-change request id binds
        the sequence number and the expiry height, so it may only be
        computed after this step."""
        seq = int(node.rpc(f"getsequence {self.pk[who]}")["data"]["sequence_number"])
        tip = int(node.rpc(f"getsequence {self.pk[who]}")["data"].get("tip_height") or 0)
        payload.update({
            "sender_pubkey": self.pk[who], "sequence_number": seq,
            "expiration_time": int(time.time()) + 3600,
            "fee_limit": fee_limit,
        })
        payload.setdefault("expire_at_height", tip + 1000)
        from consensus.tx_signing import signing_message_bytes
        digest = hashlib.sha256(signing_message_bytes(payload)).digest()
        payload["signature"] = base._bls().Sign(self.keys[who]["sk"], digest).hex()
        return payload

    def send_on(self, node, who, payload, fee_limit="10000"):
        self.finalize(node, who, payload, fee_limit)
        return node.rpc("sendtx '" + json.dumps(payload, separators=(",", ":")) + "'")

    def send_request(self, who, payload):
        """Finalize a rule-change request, read its id off the finalized
        payload, then submit it. Returns (rpc_result, request_id)."""
        self.finalize(self.a, who, payload)
        rid = self.rule_change_id(payload)
        res = self.a.rpc("sendtx '" + json.dumps(payload, separators=(",", ":")) + "'")
        return res, rid

    def send(self, who, payload, fee_limit="10000"):
        return self.send_on(self.a, who, payload, fee_limit)

    def send_rule(self, who, rule_text, node=None):
        res = self.send_on(node or self.a, who,
                           {"tx_type": "user_tx", "operations": {"0": rule_text}})
        txh = base.tx_hash(res)
        if txh:
            FACTS["txs"].append({"who": who, "tx_hash": txh, "kind": "rule",
                                 "rule": rule_text[:80]})
            save()
        return res

    def request_payload(self, sender, kind, text="", approvers=None):
        from tau_testnet_cli import tx as cli_tx
        tip = int(self.a.rpc(f"getsequence {self.pk[sender]}")["data"]["tip_height"])
        return cli_tx.build_rule_change_request_tx(
            sender_pubkey=self.pk[sender], sequence_number=0,
            expiration_time=int(time.time()) + 3600,
            expire_at_height=tip + 2 * 1000, kind=kind, rule_text=text,
            approvers=approvers or {})

    def rule_change_id(self, payload):
        from consensus.approvals import parse_rule_change_request
        return parse_rule_change_request(payload).request_id.hex()

    def mine(self, node=None):
        return (node or self.a).mine()

    def settle(self, predicate, what, node=None, tries=10):
        for _ in range(tries):
            self.mine(node)
            if predicate():
                return True
        say(f"  (timed out waiting for {what})")
        return predicate()

    # -- reads ------------------------------------------------------------------

    def view(self, node, *args):
        cmd = "getactiverules" + "".join(f" {a}" for a in args)
        res = node.rpc(cmd)
        return res.get("data") if res.get("status") == "ok" else {"rpc_error": res}

    def sweep(self, node):
        tip = node.height()
        return {str(h): self.view(node, h) for h in range(0, tip + 1)}

    def txstatus(self, node, tx_hash):
        res = node.rpc(f"gettxstatus {tx_hash}")
        return res.get("data") if res.get("status") == "ok" else {"rpc_error": res}

    def request(self, node, rid):
        res = node.rpc(f"getapprovalrequest {rid}")
        return res["data"] if res.get("status") == "ok" else None

    def status(self, node, rid):
        return (self.request(node, rid) or {}).get("status")

    def offers(self, node, who):
        res = node.rpc(f"getruleoffers {self.pk[who]} all")
        return res.get("data") or {}

    def clauses(self, node, who):
        """{(who, stream): body} from the node's own registry read surface."""
        out = {}
        data = self.offers(node, who)
        for row in data.get("accepted_clauses") or []:
            out[(who, int(row["target_stream"]))] = row["clause_body"]
        if data.get("rule_change_guard"):
            out[(who, GUARD_INDEX)] = data["rule_change_guard"]
        return out

    def snapshot_height(self, node):
        FACTS["heights"].append({
            "node": node.name, "height": node.height(),
            "hash": node.head()["block_hash"],
            "state_hash": node.head()["header"].get("state_hash"),
            "offers": {w: self.offers(node, w) for w in ("alice", "bob")},
            "roots": node.probe("registry"),
        })
        save()

    def cli(self, node, *args):
        env = dict(os.environ)
        env["PYTHONPATH"] = base.NATIVE + os.pathsep + node.tree
        proc = subprocess.run(
            [base.PYTHON, "-m", "tau_testnet_cli", "--port", str(node.rpc_port),
             "--timeout", "120", *args],
            cwd=node.tree, env=env, capture_output=True, text=True, timeout=300)
        return proc


# --------------------------------------------------------------------------- #
# helpers over the chain
# --------------------------------------------------------------------------- #

def block_of(node, tx_hash):
    for block in base.canonical_chain(node):
        if tx_hash in (block.get("tx_ids") or []):
            return block
    return None


def tx_sender_map(node):
    out = {}
    for block in base.canonical_chain(node):
        for tx, tid in zip(block.get("transactions") or [],
                           block.get("tx_ids") or []):
            out[tid] = (tx.get("sender_pubkey"),
                        block["header"]["block_number"])
    return out


def confirm_rule(rig, who, rule_text, label, phase):
    """Send a rule transaction through admission and mine until the node
    serves its confirmed outcome. Returns (tx_hash, outcome)."""
    res = rig.send_rule(who, rule_text)
    record_check(phase, f"{label}: admitted by sendtx", base.ok(res), res)
    txh = base.tx_hash(res)
    rig.settle(lambda: (rig.txstatus(rig.a, txh) or {}).get("status") == "confirmed",
               f"{label} to confirm")
    data = rig.txstatus(rig.a, txh)
    outcome = (data or {}).get("rule_outcome") or {}
    block = block_of(rig.a, txh)
    record_step(phase, label, {
        "who": who, "tx_hash": txh,
        "height": block["header"]["block_number"] if block else None,
        "block_hash": block["block_hash"] if block else None,
        "status": (data or {}).get("status"),
        "outcome": outcome,
    })
    return txh, outcome


def outcome_rows(node):
    with node.db() as c:
        rows = c.execute(
            "SELECT tx_hash, block_hash, block_number, outcome "
            "FROM rule_outcomes ORDER BY block_number").fetchall()
    return [{"tx_hash": t, "block_hash": b, "block_number": n,
             "outcome": json.loads(o)} for t, b, n, o in rows]


# --------------------------------------------------------------------------- #
# scenarios on node A (design section 8, step 1 and 2)
# --------------------------------------------------------------------------- #

def scenarios(rig):
    a = rig.a
    phase = "A-scenarios"

    # Alice: shared-spec rule (the maintainers' displacement probe, part 1).
    confirm_rule(rig, "alice", RULE_INSTALL_A, "alice shared-spec install", phase)
    # Alice: a shared-spec rule guarded on her own key (account-view case).
    confirm_rule(rig, "alice", rule_guarded_a(rig.pk["alice"]),
                 "alice i12-guarded rule", phase)
    # Alice: an o5 policy clause, registered directly (no guard yet).
    _, oc = confirm_rule(rig, "alice", POLICY_A1, "alice o5 policy clause", phase)
    record_check(phase, "alice policy outcome is registry evidence",
                 oc.get("evidence") == "clause_registry"
                 and oc.get("outcome") == "CLAUSE_REGISTERED"
                 and oc.get("account") == rig.pk["alice"]
                 and oc.get("stream") == 5, oc)
    rig.snapshot_height(a)

    # Alice: install the rule-change guard (co-signer bob) via the CLI.
    proc = rig.cli(a, "policy", "guard", "set",
                   "--privkey", format(rig.keys["alice"]["sk"], "064x"),
                   "--body", guard_text(rig.pk["bob"]),
                   "--approver", f"18={rig.pk['bob']}")
    record_check(phase, "alice guard set: CLI submits", proc.returncode == 0,
                 proc.stdout[-200:] + proc.stderr[-200:])
    rid = next((line.split(":", 1)[1].strip() for line in proc.stdout.splitlines()
                if line.startswith("request id:")), None)
    record_check(phase, "alice guard set: request id printed", bool(rid), proc.stdout[-200:])
    FACTS["requests"].append({"who": "alice", "kind": 4, "rid": rid, "label": "alice set guard"})
    rig.settle(lambda: rig.status(a, rid) == "executed", "alice guard to execute")
    record_check(phase, "alice guard executes in its own block (no guard yet)",
                 rig.status(a, rid) == "executed", rig.request(a, rid))
    guard = rig.offers(a, "alice").get("rule_change_guard") or ""
    record_check(phase, "alice guard is in force and names bob",
                 rig.pk["bob"] in guard, guard)
    rig.snapshot_height(a)

    # Bob: shared-spec rule, o5 policy clause, guard (co-signer alice).
    confirm_rule(rig, "bob", RULE_INSTALL_B, "bob shared-spec install", phase)
    _, oc = confirm_rule(rig, "bob", POLICY_B1, "bob o5 policy clause", phase)
    record_check(phase, "bob policy outcome is registry evidence",
                 oc.get("evidence") == "clause_registry"
                 and oc.get("account") == rig.pk["bob"], oc)
    proc = rig.cli(a, "policy", "guard", "set",
                   "--privkey", format(rig.keys["bob"]["sk"], "064x"),
                   "--body", guard_text(rig.pk["alice"]),
                   "--approver", f"18={rig.pk['alice']}")
    rid_b = next((line.split(":", 1)[1].strip() for line in proc.stdout.splitlines()
                  if line.startswith("request id:")), None)
    FACTS["requests"].append({"who": "bob", "kind": 4, "rid": rid_b, "label": "bob set guard"})
    rig.settle(lambda: rig.status(a, rid_b) == "executed", "bob guard to execute")
    record_check(phase, "bob guard executes and is in force",
                 rig.status(a, rid_b) == "executed"
                 and rig.pk["alice"] in (rig.offers(a, "bob").get("rule_change_guard") or ""),
                 rig.request(a, rid_b))
    rig.snapshot_height(a)

    # Alice: the displacement (shared-spec; the guard does not screen it).
    tx_disp_a, _ = confirm_rule(rig, "alice", RULE_DISPLACE_A,
                                "alice displacement o26=3", phase)
    FACTS["fork_tx"] = tx_disp_a

    # Alice: a rule-change-guarded change -- a kind-1 policy request the
    # guard parks until bob's approving vote fills slot i18.
    payload = rig.request_payload("alice", 1, POLICY_A2, {"18": rig.pk["bob"]})
    res, rid_a2 = rig.send_request("alice", payload)
    record_check(phase, "alice guarded policy request admitted", base.ok(res), res)
    FACTS["requests"].append({"who": "alice", "kind": 1, "rid": rid_a2,
                              "label": "alice set policy (guarded)"})
    rig.settle(lambda: rig.request(a, rid_a2) is not None, "alice request to be mined")
    row = rig.request(a, rid_a2) or {}
    record_check(phase, "the guard parks alice's policy request",
                 row.get("status") == "open" and row.get("ready") is False, row)
    from consensus.rule_offers import clause_body_v1
    record_check(phase, "alice's policy is unchanged while the request parks",
                 rig.clauses(a, "alice").get(("alice", 5))
                 == clause_body_v1(POLICY_A1), rig.clauses(a, "alice"))
    from tau_testnet_cli import tx as cli_tx
    vote = cli_tx.build_transfer_vote_tx(
        sender_pubkey=rig.pk["bob"], sequence_number=0,
        expiration_time=int(time.time()) + 3600,
        expire_at_height=a.height() + 500, request_id=rid_a2, approve=True)
    rig.send("bob", vote, fee_limit="0")
    rig.settle(lambda: rig.status(a, rid_a2) == "executed",
               "alice's request to execute on bob's vote")
    record_check(phase, "bob's approving vote executes alice's guarded change",
                 rig.status(a, rid_a2) == "executed", rig.request(a, rid_a2))
    record_check(phase, "alice's policy clause is now the guarded change's body",
                 rig.clauses(a, "alice").get(("alice", 5))
                 == clause_body_v1(POLICY_A2), rig.clauses(a, "alice"))
    rig.snapshot_height(a)

    # Bob: a guarded change that stays parked (alice never votes), and a
    # direct op-0 policy change the guard refuses at admission.
    payload = rig.request_payload("bob", 2, "", {"18": rig.pk["alice"]})
    res, rid_b2 = rig.send_request("bob", payload)
    record_check(phase, "bob guarded revoke request admitted", base.ok(res), res)
    FACTS["requests"].append({"who": "bob", "kind": 2, "rid": rid_b2,
                              "label": "bob revoke policy (guarded, stays parked)"})
    rig.settle(lambda: rig.request(a, rid_b2) is not None, "bob request to be mined")
    record_check(phase, "bob's revoke parks under his guard and stays open",
                 rig.status(a, rid_b2) == "open", rig.request(a, rid_b2))
    record_check(phase, "bob's policy clause survives the parked revoke",
                 rig.clauses(a, "bob").get(("bob", 5)) == clause_body_v1(POLICY_B1),
                 rig.clauses(a, "bob"))
    res = rig.send_rule("bob", NEUTRAL)
    record_check(phase, "bob's direct op-0 revoke is refused by the guard at admission",
                 base.err(res).get("code") == "RULE_CHANGE_NEEDS_APPROVAL", res)

    # Bob: the displacement.
    confirm_rule(rig, "bob", RULE_DISPLACE_B, "bob displacement o28=4", phase)
    rig.snapshot_height(a)


# --------------------------------------------------------------------------- #
# the section-8 checks on node A (step 2)
# --------------------------------------------------------------------------- #

def checks_on_a(rig):
    a = rig.a
    phase = "A-checks"
    from consensus.rule_offers import clause_body_v1
    from consensus.serialization import compute_clause_registry_root

    senders = tx_sender_map(a)
    head_view = rig.view(a)
    record_step(phase, "head view anchors", {
        "height": head_view.get("height"),
        "spec_revision": head_view.get("spec_revision"),
        "sha256": head_view.get("sha256"),
        "source": head_view.get("source"),
        "units": len(head_view.get("units") or []),
    })

    # (i) owner equals the signing sender, by the section-2 join:
    # unit -> introduced_by_tx -> the block's transaction -> its sender.
    # (ii) the ledger's revision for the unit equals the spec_revision_after
    # gettxstatus serves for the same transaction.
    outcomes = {}
    for tx in FACTS["txs"]:
        data = rig.txstatus(a, tx["tx_hash"]) or {}
        outcomes[tx["tx_hash"]] = data.get("rule_outcome") or {}
    plain = []
    for unit in head_view.get("units") or []:
        tid = unit.get("introduced_by_tx")
        if tid is None:
            continue
        sender, _h = senders.get(tid, (None, None))
        oc = outcomes.get(tid) or {}
        plain.append({
            "tx": tid[:16],
            "block_sender": (sender or "")[:16],
            "sender_identified": sender is not None,
            "revision_match": unit.get("introduced_at_revision")
                == oc.get("spec_revision_after"),
        })
    record_check(phase, "every unit's introducing transaction is identified "
                 "in the canonical chain, with its signing sender",
                 bool(plain) and all(p["sender_identified"] for p in plain), plain)
    record_check(phase, "ledger revision attribution matches gettxstatus "
                 "rule_outcome for every unit",
                 bool(plain) and all(p["revision_match"] for p in plain), plain)

    # The account split the shipped command serves (guard attribution).
    va = rig.view(a, rig.pk["alice"])
    vb = rig.view(a, rig.pk["bob"])
    record_check(phase, "alice's account answer carries her i12-guarded conjunct",
                 any("o30" in c for c in va.get("rules") or []), va.get("rules"))
    record_check(phase, "bob's account answer does not carry alice's conjunct",
                 not any("o30" in c for c in vb.get("rules") or []), vb.get("rules"))
    record_check(phase, "the unguarded probe conjuncts sit under unattributed "
                 "in both account answers (the shipped view attributes by "
                 "guard, not by sender)",
                 any("o26" in c for c in va.get("unattributed") or [])
                 and any("o28" in c for c in vb.get("unattributed") or []),
                 {"alice_rules": len(va.get("rules") or []),
                  "alice_unattributed": len(va.get("unattributed") or []),
                  "bob_rules": len(vb.get("rules") or []),
                  "bob_unattributed": len(vb.get("unattributed") or [])})

    # (iii) the registry at a height, derived by section 3's walk over the
    # recorded outcomes and block payloads; the running root must equal
    # every recorded registry_root_after, and the final derived registry
    # must equal the registry the node serves.
    chain = base.canonical_chain(a)
    tx_by_id = {}
    order = {}
    for block in chain:
        for i, (tx, tid) in enumerate(zip(block.get("transactions") or [],
                                          block.get("tx_ids") or [])):
            tx_by_id[tid] = tx
            order[tid] = (block["header"]["block_number"], i)
    # The derivation walks the canonical blocks in order. Direct op-0
    # registry changes carry the recorded outcome rows (and their
    # roots). Rule-change requests record no outcome row: a request
    # with no guard in force executes in its own block, and a guarded
    # request executes in the block of the approving vote that fills
    # its co-signer slot -- both events are in the blocks themselves.
    from consensus.approvals import (
        parse_rule_change_request, parse_transfer_vote)
    derived = {}
    walk = []
    pending = {}
    rows_by_tx = {r["tx_hash"]: r for r in outcome_rows(a)
                  if (r["outcome"] or {}).get("evidence") == "clause_registry"}

    def apply_request(req, at_block, via):
        sender = req.sender_pubkey
        if req.kind == 1:
            derived[(sender, 5)] = req.body
        elif req.kind == 2:
            derived.pop((sender, 5), None)
        elif req.kind == 4:
            derived[(sender, GUARD_INDEX)] = req.body
        elif req.kind == 5:
            derived.pop((sender, GUARD_INDEX), None)
        walk.append({"event": f"request kind {req.kind} executed ({via})",
                     "block": at_block, "account": sender[:12],
                     "kind": req.kind})

    for block in chain:
        number = block["header"]["block_number"]
        for tx, tid in zip(block.get("transactions") or [],
                           block.get("tx_ids") or []):
            ttype = tx.get("tx_type")
            if ttype == "user_tx" and tid in rows_by_tx:
                row = rows_by_tx[tid]
                oc = row["outcome"]
                body = clause_body_v1((tx.get("operations") or {}).get("0", ""))
                key = (oc.get("account"), oc.get("stream"))
                if oc.get("outcome") == "CLAUSE_REVOKED":
                    derived.pop(key, None)
                else:
                    derived[key] = body
                computed = compute_clause_registry_root(dict(derived)).hex()
                walk.append({
                    "tx": tid[:16], "block": number,
                    "outcome": oc.get("outcome"),
                    "account": (oc.get("account") or "")[:12],
                    "stream": oc.get("stream"),
                    "root_after_matches": computed == oc.get("registry_root_after"),
                    "stored_text_matches": hashlib.sha256(
                        body.encode("utf-8")).hexdigest()
                        == oc.get("stored_text_sha256"),
                })
            elif ttype == "rule_change_request":
                req = parse_rule_change_request(tx)
                if req is None:
                    continue
                if (req.sender_pubkey, GUARD_INDEX) in derived:
                    pending[req.request_id_hex] = req
                    walk.append({"event": "request parked under the guard",
                                 "block": number,
                                 "account": req.sender_pubkey[:12],
                                 "kind": req.kind})
                else:
                    apply_request(req, number, "its own block, no guard in force")
            elif ttype == "transfer_vote":
                vote = parse_transfer_vote(tx)
                if vote is not None and vote.approve:
                    req = pending.pop(vote.request_id_hex, None)
                    if req is not None:
                        apply_request(req, number, "the approving vote's block")
    root_rows = [w for w in walk if "root_after_matches" in w]
    record_check(phase, "registry derivation: the running root equals every "
                 "recorded registry_root_after",
                 bool(root_rows) and all(w["root_after_matches"] for w in root_rows),
                 walk)
    record_check(phase, "registry derivation: every recorded stored_text_sha256 "
                 "is the sha256 of the body the walk derives",
                 bool(root_rows) and all(w["stored_text_matches"] for w in root_rows),
                 root_rows)
    probe_root = (a.probe("registry") or {}).get("rule_clauses_root")
    record_step(phase, "registry roots, derived vs the node's registry probe",
                {"derived_root": compute_clause_registry_root(dict(derived)).hex(),
                 "probe_rule_clauses_root": probe_root})
    live_by_name = {}
    live_by_name.update(rig.clauses(a, "alice"))
    live_by_name.update(rig.clauses(a, "bob"))
    derived_by_name = {(("alice" if k[0] == rig.pk["alice"] else "bob"), k[1]): v
                       for k, v in derived.items()}
    record_check(phase, "the derived registry equals the registry the node serves",
                 derived_by_name == live_by_name,
                 {"derived": {f"{k[0]}:{k[1]}": v[:40] for k, v in derived_by_name.items()},
                  "live": {f"{k[0]}:{k[1]}": v[:40] for k, v in live_by_name.items()}})

    # (iv) the guard rows.
    from_local = {"alice": rig.offers(a, "alice").get("rule_change_guard"),
                  "bob": rig.offers(a, "bob").get("rule_change_guard")}
    record_check(phase, "guard rows match the guards in force",
                 from_local["alice"] == clause_body_v1(guard_text(rig.pk["bob"]))
                 and from_local["bob"] == clause_body_v1(guard_text(rig.pk["alice"])),
                 from_local)
    return head_view


# --------------------------------------------------------------------------- #
# steps 3: second node, restart, replay, reorg
# --------------------------------------------------------------------------- #

def compare_views(rig, node, reference, phase, label):
    got = rig.sweep(node)
    diffs = []
    for h, ref in reference.items():
        other = got.get(h)
        if other is None:
            diffs.append({"height": h, "missing": True})
            continue
        if other != ref:
            diffs.append({
                "height": h,
                "text_equal": other.get("canonical_text") == ref.get("canonical_text"),
                "sha_equal": other.get("sha256") == ref.get("sha256"),
                "revision_equal": other.get("spec_revision") == ref.get("spec_revision"),
                "source": [ref.get("source"), other.get("source")],
            })
    record_check(phase, label, not diffs,
                 {"heights_compared": len(reference), "diffs": diffs[:5]})
    return got


def follower_phases(rig, sweep_a):
    a, b = rig.a, rig.b
    moved = base.relay(a, b)
    record_step("B-follower", "relay A->B", moved)
    record_check("B-follower", "B's head equals A's head",
                 b.head()["block_hash"] == a.head()["block_hash"],
                 {"a": a.head()["block_hash"][:16], "b": b.head()["block_hash"][:16]})
    record_check("B-follower", "same state hash at the head",
                 a.head()["header"].get("state_hash")
                 == b.head()["header"].get("state_hash"))
    compare_views(rig, b, sweep_a, "B-follower",
                  "B answers the same view at every height, byte for byte")
    for who in ("alice", "bob"):
        record_check("B-follower", f"B's registry for {who} equals A's",
                     rig.clauses(b, who) == rig.clauses(a, who))
        record_check("B-follower", f"B's account answer for {who} equals A's",
                     rig.view(b, rig.pk[who]) == rig.view(a, rig.pk[who]))
    for tx in FACTS["txs"]:
        da = rig.txstatus(a, tx["tx_hash"]) or {}
        db = rig.txstatus(b, tx["tx_hash"]) or {}
        oa, ob = da.get("rule_outcome") or {}, db.get("rule_outcome") or {}
        local = ("request_id", "diagnostics")
        core_a = {k: v for k, v in oa.items() if k not in local}
        core_b = {k: v for k, v in ob.items() if k not in local}
        shell_a = {k: v for k, v in da.items() if k != "rule_outcome"}
        shell_b = {k: v for k, v in db.items() if k != "rule_outcome"}
        record_check("B-follower",
                     f"B's outcome for tx {tx['tx_hash'][:12]} equals A's on every "
                     "chain-determined field",
                     core_a == core_b and shell_a == shell_b,
                     {"a_local": {k: oa.get(k) for k in local if k != "diagnostics"},
                      "b_local": {k: ob.get(k) for k in local if k != "diagnostics"},
                      "diagnostics_equal": oa.get("diagnostics") == ob.get("diagnostics")})
    for req in FACTS["requests"]:
        if req.get("rid"):
            record_check("B-follower", f"B's status for request {req['label']} equals A's",
                         rig.status(b, req["rid"]) == rig.status(a, req["rid"]),
                         {"a": rig.status(a, req["rid"]), "b": rig.status(b, req["rid"])})
    ra, rb = a.probe("registry"), b.probe("registry")
    record_check("B-follower", "same registry roots on both nodes",
                 ra == rb, {"a": ra, "b": rb})

    # Restart B on the same data and re-read.
    b.stop()
    b.start()
    record_check("B-restart", "node B becomes ready after restart",
                 b.wait_ready(timeout=420), b.log()[-300:] if not b.alive() else "")
    compare_views(rig, b, sweep_a, "B-restart",
                  "after a restart B answers the same view at every height")
    record_check("B-restart", "after a restart B's registries equal A's",
                 all(rig.clauses(b, w) == rig.clauses(a, w) for w in ("alice", "bob")))


def replay_phase(rig, sweep_a):
    a, c = rig.a, rig.nodes["C"]
    c.start()
    record_check("C-replay", "node C becomes ready", c.wait_ready(timeout=420),
                 c.log()[-300:] if not c.alive() else "")
    moved = base.relay(a, c)
    record_step("C-replay", "relay A->C (fresh node, from block 0)", moved)
    record_check("C-replay", "C's head equals A's head",
                 c.head()["block_hash"] == a.head()["block_hash"])
    compare_views(rig, c, sweep_a, "C-replay",
                  "a replay from block 0 answers the same view at every height")
    record_check("C-replay", "C's registries equal A's",
                 all(rig.clauses(c, w) == rig.clauses(a, w) for w in ("alice", "bob")))


def reorg_phase(rig, sweep_a):
    a, b, d = rig.a, rig.b, rig.nodes["D"]
    phase = "D-reorg"
    fork_tx = FACTS.get("fork_tx")
    fork_block = block_of(a, fork_tx) if fork_tx else None
    if fork_block is None:
        record_check(phase, "fork point located", False, "displacement block not found")
        return
    fork_height = fork_block["header"]["block_number"]
    parent_height = fork_height - 1
    prefix = base.canonical_chain(a)[:parent_height]
    d.start()
    record_check(phase, "node D becomes ready", d.wait_ready(timeout=420),
                 d.log()[-300:] if not d.alive() else "")
    res = d.probe("ingest", blocks=prefix, peer="stagea-fork", timeout=600)
    record_step(phase, "D ingests A's chain up to the fork parent",
                {"parent_height": parent_height, "ingest": res,
                 "d_height": d.height()})
    alt = rig.send_on(d, "alice", {"tx_type": "user_tx",
                                    "operations": {"0": RULE_FORK_A}})
    record_check(phase, "the fork transaction is admitted on D", base.ok(alt), alt)
    alt_tx = base.tx_hash(alt)
    first_mine = rig.mine(d)
    record_step(phase, "D mines the fork block",
                {"alt_tx": alt_tx, "d_height": d.height(),
                 "d_head": d.head()["block_hash"], "mine_result": first_mine})
    # createblock with an empty mempool creates no block on this
    # server, so the fork is extended with real filler transactions.
    fillers = 0
    while d.height() <= a.height() and fillers < 12:
        fillers += 1
        rig.send_on(d, "alice", {"tx_type": "user_tx", "operations": {
            "0": f"always ( o31[t]:bv[64] = {{ {100 + fillers} }}:bv[64] )."}})
        rig.mine(d)
    record_step(phase, "D extends the fork past A's height",
                {"d_height": d.height(), "a_height": a.height(),
                 "filler_txs": fillers})
    try:
        moved = base.relay(d, b)
        record_step(phase, "relay D->B (the reorg attempt)", moved)
    except Exception as exc:  # the ingest refusing a fork is a measured result
        record_step(phase, "relay D->B raised", {"error": repr(exc)[:600]})
    b_head = b.head()
    record_step(phase, "B's head after the reorg attempt",
                {"height": b.height(), "hash": b_head["block_hash"],
                 "d_hash": d.head()["block_hash"], "a_hash": a.head()["block_hash"]})
    if b_head["block_hash"] == d.head()["block_hash"]:
        record_check(phase, "B reorged onto the fork branch", True)
        below = {h: v for h, v in sweep_a.items() if int(h) < fork_height}
        compare_views(rig, b, below, phase,
                      "answers below the fork point are unchanged")
        at_fork = rig.view(b, fork_height)
        record_check(phase, "at the fork height the view follows the fork "
                     "(o26 = 8, not 3)",
                     "o26[t]:bv[64] = { 8 }:bv[64]" in (at_fork.get("canonical_text") or "")
                     and "o26[t]:bv[64] = { 3 }:bv[64]" not in (at_fork.get("canonical_text") or ""),
                     {"sha256": at_fork.get("sha256")})
        record_check(phase, "the orphaned displacement is no longer confirmed on B",
                     (rig.txstatus(b, fork_tx) or {}).get("status") != "confirmed",
                     rig.txstatus(b, fork_tx))
        record_check(phase, "the fork transaction is confirmed on B",
                     (rig.txstatus(b, alt_tx) or {}).get("status") == "confirmed",
                     rig.txstatus(b, alt_tx))
    else:
        record_check(phase, "B reorged onto the fork branch", False,
                     "B's head is unchanged; the fork was not adopted through "
                     "the ingest path in this run")
        record_check(phase, "B still answers A's chain at every height",
                     rig.sweep(b) == sweep_a)


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #

def run(root: str) -> int:
    global ROOT
    ROOT = os.path.abspath(root)
    rig = Rig(ROOT)
    started = []
    t0 = time.time()
    try:
        for name in ("A", "B"):
            node = rig.nodes[name]
            node.start()
            started.append(node)
            say(f"node {name} pid={node.proc.pid} rpc={node.rpc_port}")
            if not record_check("boot", f"node {name} becomes ready",
                                node.wait_ready(timeout=420), node.log()[-400:]):
                return 1
        rig.mine()
        scenarios(rig)
        checks_on_a(rig)
        sweep_a = rig.sweep(rig.a)
        FACTS["sweep_a"] = {h: {"available": v.get("available"),
                                "spec_revision": v.get("spec_revision"),
                                "sha256": v.get("sha256"),
                                "source": v.get("source")}
                            for h, v in sweep_a.items()}
        save()
        follower_phases(rig, sweep_a)
        replay_phase(rig, sweep_a)
        started.append(rig.nodes["C"])
        reorg_phase(rig, sweep_a)
        started.append(rig.nodes["D"])
    except Exception:
        record_check("run", "the run completed without an exception", False,
                     traceback.format_exc()[-1400:])
    finally:
        for node in started:
            try:
                code = node.stop()
                say(f"stopped node {node.name} (exit {code})")
            except Exception as exc:
                say(f"could not stop node {node.name}: {exc!r}")
    failed = [c for c in FACTS["checks"] if not c["ok"]]
    say("")
    say(f"{len(failed)} of {len(FACTS['checks'])} checks failed "
        f"in {time.time() - t0:.0f}s" if failed
        else f"All {len(FACTS['checks'])} checks passed in {time.time() - t0:.0f}s.")
    for c in failed:
        say(f"  - ({c['phase']}) {c['label']}")
    save()
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mode", choices=["provision", "run"])
    parser.add_argument("--dir", default=os.path.join(REPO, ".local", "e2e-b02-stagea"))
    args = parser.parse_args(argv)
    return provision(args.dir) if args.mode == "provision" else run(args.dir)


if __name__ == "__main__":
    raise SystemExit(main())

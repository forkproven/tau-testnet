# Tau Bounty 01 — K-01b two-node run (proposer/follower) — 2026-12-06

Run record, coordinator side (L.Messi). Facts:
`k01b-twonode-run/k01b-twonode-facts.jsonl` (one JSON object per
record: per-step RPC reads on BOTH nodes, both databases read back
after every step, parity block per step, state-hash recomputes).
Driver: `k01b-twonode-run/k01b_twonode_driver.py`; state-hash
recompute: `k01b-twonode-run/k01b_statehash.py`; node logs:
`k01b-twonode-run/proposer.log`, `k01b-twonode-run/follower.log`;
final data dirs backed up at `proposer-data-final/` and
`follower-data-final/` in the same folder. Nothing in this record
is asserted beyond what the facts file contains.

**Verdict: K-01b is PROVEN.** The §4 composition trace that K-01a
ran proposer-side now also ran across a real two-node network: the
blocks were produced on the proposer, propagated over libp2p, and
applied by an independent follower process, which reached the
identical head after every step, held identical accounts, rules,
settlements and payout events, and whose independently recomputed
consensus state hash equals the head block header's state hash.

Scope, stated plainly (the same honesty marox-cyber used for his
two-host run): **two node processes, one host (this VM), loopback
transport, our own genesis and network id — not the public
testnet, and not two physical machines.** What this proves is the
follower-side block-apply and state-hash parity of the B01 §4
design on the pinned engine; it does not prove anything about the
public network `tau-testnet-v2`.

## 1. The blocker, and the fix

Every prior live run in this lane was single-node because no node
in `venv314` could serve: at NetworkService boot, py-libp2p
0.8.0's `ID.from_pubkey` calls `multihash.encode(...)`, and in
venv314 the top-level `multihash` module is pymultihash 0.8.2,
which has no `encode` — the boot died with AttributeError and the
network layer never started (proven earlier by the coordinator;
the mechanism is libp2p's `network/host.py` HostManager.start →
`ID.from_pubkey`).

Fix, in a NEW virtualenv only (`venv314-twonode`; venv314 and all
prior evidence trees are untouched): the venv314 package set with
three changes — pymultihash removed, `py-multihash==3.0.0`,
`py-cid==0.5.0` (libp2p 0.8.0's own requirements; full freeze in
`k01b-twonode-run/freeze-twonode.txt`). coincurve 21.0.0 has no
cp314 wheel and its sdist build hook fails unpatched, so it was
installed via the tree's own `scripts/install_coincurve.sh`
(CC=gcc). The pre-boot diagnostic in the new env:

```
$ venv314-twonode/bin/python -c "import multihash; print(multihash.__file__, hasattr(multihash,'encode'))"
/home/hatch/workspace/audit-tau/venv314-twonode/lib/python3.14/site-packages/multihash/__init__.py True
```

and `ID.from_pubkey` on a fresh ed25519 keypair returns a peer id
instead of raising. In the run itself, the string `multihash`
appears **0 times** in either node's log across all 18 boots of
each node.

## 2. Setup

- Trees: two fresh copies of the composition tree
  (`b01-f2f3-run/tree`, tau-lang pin **6ea436e8**, engine binding
  reused as built — not recompiled): `proposer-tree/`,
  `follower-tree/`.
- Genesis: generated once with `scripts/gen_genesis.py`
  (base fee 10, validator = the harness miner key, accounts ALICE
  10,000 / BOB 10,000 / CAROL 0), network id `tau-livenode-k01b`;
  the identical `genesis.json` (sha256
  `05f976cc72a4cbf3b2fbd4a4be1486ac8b455e8b563b5d795280c39854ee4370`)
  was placed in both nodes' `data/`. Genesis block hash on both:
  `f5d994cc54717145830da75b3d8d296dbfc442889b84aad91f4f268e62c134af`
  — the same genesis block the K-01a single-node run produced.
- Identical consensus-relevant env on both nodes:
  `TAU_NETWORK_ID=tau-livenode-k01b`, `TAU_MINER_PUBKEY` = the
  genesis validator, `TAU_GOVERNANCE_OPEN_ADMISSION=false`
  (set explicitly on both — a mismatch here is upstream issue
  #82's permanent state-hash divergence), same genesis files.
  `TAU_ANNOUNCE_ADDRS` set explicitly on both to the node's own
  loopback listen address (never `0.0.0.0`).
- Proposer: `TAU_MINING_ENABLED=true` + validator privkey,
  listen `/ip4/127.0.0.1/tcp/4101`, RPC port 19811, bootstrap `[]`.
  Peer id `12D3KooWAfhurtH9KzMLrJkdp6x1aahKaWRyWPkDCznrmHc18JWY`
  (stable across all 18 boots; identity persisted in its data dir).
- Follower: mining off, no privkey, listen
  `/ip4/127.0.0.1/tcp/4102`, RPC port 19821,
  `TAU_BOOTSTRAP_PEERS=[{"peer_id": <proposer>, "addrs":
  ["/ip4/127.0.0.1/tcp/4101"]}]` (taken from the proposer's boot
  log line). Peer id
  `12D3KooWGsxx9Q2bBqWgUvgW86Y8jrvCnc4h3bgueQaBJQAXMUuJ`.
- Boot evidence (first boot, both logs carry the same line shape
  at every boot):

```
2026-11-30 12:00:00 INFO [network.host] NetworkService listening peer_id=12D3KooWAfhurtH9KzMLrJkdp6x1aahKaWRyWPkDCznrmHc18JWY addrs=['/ip4/127.0.0.1/tcp/4101'] connect=['/ip4/127.0.0.1/tcp/4101/p2p/12D3KooWAfhurtH9KzMLrJkdp6x1aahKaWRyWPkDCznrmHc18JWY']
2026-11-30 12:00:00 INFO [network.host] NetworkService listening peer_id=12D3KooWGsxx9Q2bBqWgUvgW86Y8jrvCnc4h3bgueQaBJQAXMUuJ addrs=['/ip4/127.0.0.1/tcp/4102'] connect=['/ip4/127.0.0.1/tcp/4102/p2p/12D3KooWGsxx9Q2bBqWgUvgW86Y8jrvCnc4h3bgueQaBJQAXMUuJ']
2026-11-30 12:00:00 INFO [network.service] Ingested 1 blocks from 12D3KooWAfhurtH9KzMLrJkdp6x1aahKaWRyWPkDCznrmHc18JWY   (follower log, block 1)
```

- Method per step (identical trace, timestamps and amounts to
  the K-01a run — S1–S9 + locked epilogue L1–L5, each step under
  its own frozen clock, both nodes rebooted per step as in the
  prior rig): boot proposer → boot follower → wait for the
  follower to reach the proposer's head → submit the step's signed
  transaction to the PROPOSER only → wait for the follower to
  confirm the same transaction and reach the same head → read
  both nodes over RPC → stop both → read both databases and
  compare blocks (number, hash, header state hash, timestamp),
  accounts, payout rules (including settlements) and payout
  events.
- One honesty note on block production: the proposer's env had
  mining ON, but under the frozen per-step clock the mempool
  miner did not seal a block inside the driver's 150 s window on
  any step, so every block was sealed through the `createblock`
  RPC — the same production block builder the miner itself calls
  (`createblock.py` / `miner/service.py` share
  `create_block_from_mempool`). `mined_via` is recorded per step
  in the facts; the follower-side evidence (propagation, apply,
  parity) is unaffected by which of the two paths sealed the
  block on the proposer.

## 3. Per-step result (both nodes, after every step)

Parity = blocks list identical, accounts table identical,
payout_rules_v1 identical, payout_events identical (all four,
every step). Head hash/state hash below are the follower's —
they equal the proposer's at every step.

| step | head | head hash (16) | header state hash (16) | follower outcome |
|---|---|---|---|---|
| S1 offer | 1 | df0bbb936e36464a | 0f6049a1f58a2ae3 | tx confirmed on follower |
| S2 accept | 2 | 094b102a10e9abbe | 589cd78021157842 | tx confirmed on follower |
| S3 install | 3 | 1e297b69e1b612d4 | b7e8034dd14e10bc | tx confirmed on follower |
| S3b restart | 3 | 1e297b69e1b612d4 | b7e8034dd14e10bc | resynced after restart, parity |
| S4 credit 2,000 | 4 | 6250e8a43dfa2fea | 870255b67dc1c4df | tx confirmed on follower (block 4, 1 confirmation) |
| S4b restart | 4 | 6250e8a43dfa2fea | 870255b67dc1c4df | resynced after restart, parity |
| S5 draw-early | 5 | f688c0d4bc78d1b9 | b75d9540aa9a976e | draw rejected at proposal on the proposer (`payout_not_executed`); sweep block applied on both; follower settlements gained `clock:<clause>:1` |
| S6 draw-1 100 | 6 | fc0ae6005b48c841 | 058fe6e573e962b0 | tx confirmed on follower |
| S7 draw-2 100 | 7 | 7e8430fcdec01581 | 058fe6e573e962b0 | refused (pacing cap) on both; sweep block applied on both |
| S8 draw-3 150 | 8 | 0bdf3037b7c6ad7e | bb7c194df50cd810 | tx confirmed on follower; refund sweep applied on both |
| S9 refund draw | 9 | 92c1d0d293e74e03 | 8904866f258184c8 | refused (held empty) on both; period-3 skip consumed on both |
| S9b restart | 9 | 92c1d0d293e74e03 | 8904866f258184c8 | resynced after restart, parity |
| L1 offer CAROL | 10 | 408b51f0eaa913f6 | 2177dd8ba92a2781 | tx confirmed on follower |
| L2 accept CAROL | 11 | e968623d68476367 | 29d2231a119b8a57 | tx confirmed on follower |
| L3 install locked | 12 | 70a0db8753be7879 | 301df34c83d4bd10 | tx confirmed on follower |
| L4 credit CAROL 1,000 | 13 | 3c545cb7960a86c6 | 6edcab4fcbb6b177 | tx confirmed on follower; locked route fired on both |
| L5 restart locked | 13 | 3c545cb7960a86c6 | 6edcab4fcbb6b177 | locked rule restored identically on both |
| CR cold restart + transfer 555 | 14 | 235c21fe62ac7947 | 6040a7cabe39a0e8 | tx confirmed on follower after a cold stop/start of BOTH nodes |

Balances (RPC reads, identical on both nodes at every step;
checkpoints): after S4 — ALICE 11,380, BOB 7,980, CAROL 200,
miner 40 (the 2,000 credit split 1,400 free / 400 held / 200
routed, settlement `arrival:sale-credit-2000` present in the
FOLLOWER's rule row). After S8 — ALICE 11,780, BOB 7,980, CAROL
180, miner 60. After L4 (the trace's final balances) — **ALICE
11,980, BOB 6,960, CAROL 960, miner 100 — exactly the K-01a
single-node run's finals.** After CR — ALICE 12,091, BOB 6,395,
CAROL 1,404, miner 110 (the 555 transfer routed through CAROL's
locked rule again after the cold restart: +111 to ALICE = 20%,
+444 net to CAROL, 10 fee).

Full hashes (from the facts file): block 13 =
`3c545cb7960a86c62d8c417a760269f07eb00b9dc2ea316c11ea9b726febd33f`,
its header state hash =
`6edcab4fcbb6b177b494cd52147f728028e6b7d2dfb7dea114099762a08f53f2`;
block 14 (head) =
`235c21fe62ac7947a98783eadb2afc6817b99302937d7f1b6207079d942d9332`,
its header state hash =
`6040a7cabe39a0e895e6688aef195608ce295ea2d615b8f627e1ae9dbd5e8483`;
S4 credit tx =
`f6049f10aa4c883677b54141726f1fd130563d19e2dc643455035529aad67329`
(confirmed in block 4 on both nodes).

## 4. State-hash parity (the K-01b criterion)

After the final step, with both nodes stopped, each database was
initialized offline exactly as the node initializes persistent
state, and `consensus/state.py`'s
`compute_consensus_state_hash(consensus_rules, application_rules,
compute_accounts_hash(balances, sequences), consensus_meta_hash)`
was recomputed from that node's own restored state and compared
to the head block header's stored `state_hash`:

| node | head | recomputed state hash | header state hash | match |
|---|---|---|---|---|
| proposer | 14 | 6040a7cabe39a0e895e6688aef195608ce295ea2d615b8f627e1ae9dbd5e8483 | 6040a7cabe39a0e895e6688aef195608ce295ea2d615b8f627e1ae9dbd5e8483 | **yes** |
| follower | 14 | 6040a7cabe39a0e895e6688aef195608ce295ea2d615b8f627e1ae9dbd5e8483 | 6040a7cabe39a0e895e6688aef195608ce295ea2d615b8f627e1ae9dbd5e8483 | **yes** |

The follower did not copy the proposer's answer: it rebuilt the
state from the blocks it received over the wire, and the
recomputed digest over its own rules/accounts/metadata lands on
the same value the proposer's header carries. (The in-process
`_tau_engine_state_hash` global is not repopulated by the offline
init path — it reads empty in both recomputes — so the comparison
that counts is the recompute-from-state one above, which is the
function every production state-hash call site uses.)

## 5. Cold restart

Done as step CR (marox's record includes the same check): after
L5, both nodes were stopped; on reboot the follower resynced to
head 13, a fresh signed BOB → CAROL transfer of 555
(`k01b-cold-restart-555`) was submitted to the proposer only, and
it propagated — confirmed on the follower in block 14, with the
locked route firing again and identical balances on both nodes.
Live replication after a cold stop/start of both processes, not
disk leftovers.

## 6. What remains unproven

- Two physical hosts / a real network path: this run is two
  processes on one host over loopback. Nothing here speaks to
  WAN latency, NAT, or the public bootnode path.
- The public testnet (`tau-testnet-v2`): own genesis, own network
  id — by design.
- Autonomous miner sealing under a frozen clock: blocks were
  sealed via the `createblock` RPC fallback (see §2); the miner
  service was enabled and its block builder is the same code
  path, but no step's block was sealed by the miner loop itself
  inside the wait window.
- K-05 (the §3 saturation bound) is untouched by this run and
  remains MEASURED NOT CLOSED, as recorded in the owed-closers
  run.

## 7. Effect on the case map

K-01b moves OWED → PROVEN. B01 map: **52 PROVEN · 1 OWED (K-05)
· 3 ANSWERED of 56.** A dated note is appended to
`B01-CASE-TEST-MAP-2026-12-04.md`; no original row was edited.
Nothing was posted to GitHub from this run.

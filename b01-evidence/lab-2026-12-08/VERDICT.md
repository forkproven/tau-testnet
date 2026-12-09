# VERDICT — Tau lab, 2026-12-08 (ChatGPT-lesson items 1–4)

Lab only. Own genesis, loopback, one host. Nothing posted,
pushed, or emailed. B02 `keys.json` never copied or printed.
Engine env: `venv314-twonode` (CPython 3.14.9,
py-multihash==3.0.0, py-cid==0.5.0); `venv314` untouched.

## Item 1 — Split arithmetic: OUR GAP TOO (single-product form)

**VERDICT: the wrap defect class marox-cyber found applies to
our own stage-1 clause, at our own constants.** Full report
`item1-split-arithmetic.md`; facts `item1-facts.json`,
`item1-legcheck.json`; driver `item1_driver.py`.

- Our composition clause (from `item1-texts.json`, arrival case
  i30=1) computes every leg as a single product in bv[24]:
  `((i1 × share) / 100)` — o21 = ×70/100, o23 = ×20/100 (held,
  index 255), o25 = ×10/100. Not decomposed, not capped.
- marox's 8,388/8,389 boundary does **not** hit us (his form is
  /10000 bps; ours is /100 percent) — our 20% leg returns the
  correct 1,677 at both values. Our boundary is higher and is
  ours: legs are exact up to amount **239,674**; at **239,675**
  the 70% leg wraps to 0 (product 16,777,250 mod 2^24 = 34;
  correct leg 167,772). At 300,000 the 70% leg settles 42,227
  instead of 210,000. The 20% leg wraps at **838,861**; at
  **1,677,722** all three legs are 0; at the bv[24] maximum
  input 16,777,215 the legs sum to 503,314 and 16,273,901 is
  left unallocated.
- Downstream effect, measured through the production
  `legs_from_outputs`: a leg wrapped to exactly 0 raises
  `PayoutShapeError` (a leg amount must be positive) and the
  whole arrival settlement is refused; a leg wrapped to a
  positive value settles at the wrong amount.
- Why our own traces never hit it: the composition trace
  installs caps of 10,000/10,000, which keep amounts below the
  wrap region. Caps are install parameters; install validation
  requires only > 0, with no upper bound. The locked 20%
  template uses the same single-product form (wraps ≥ 838,861).
- Regression run on the native engine (the same evaluation
  path as `item1_measure.py`): 21 amounts, exact to 239,674,
  wrong from 239,675 — table in the item report.
- **Fix (design obligation, not yet code):** compute each leg
  in decomposed form so no intermediate product reaches 2^24,
  or carry signed caps that keep every reachable product below
  it; add the boundary set (239,674/239,675, 838,860/838,861,
  1,677,722, max input, remainder conservation) to the native
  suite.

## Item 2 — Worst-case block benchmark: 0.14 s/rule REFUTED

**VERDICT: the ≈0.14 s per stepped rule figure from the
7 Dec record does not survive measurement.** Full report
`item2-benchmark.md`; facts `item2-facts.json`,
`item2-native-facts.json`; drivers `item2_driver.py`,
`item2_native_eval.py`.

- K-05 harness (tree b01-k05 @ 5b5e7e4, 130 owners, 5 runs,
  exactly 128 rules stepped per saturated block): total
  saturated block **0.195–0.405 s, median 0.321 s** — i.e.
  **0.0015–0.0032 s per stepped rule**, ~50–90× below the old
  figure. Components: settlement book 0.0005–0.0011 s/block;
  state serialisation (`snapshot_rows()` + `root()`, 131 rows)
  0.0015–0.0037 s; the rest is per-block engine/snapshot/
  state-hash overhead. The harness's scripted evaluator is a
  stand-in (~3 µs/call) and is labelled as such in the report.
- Native evaluation of the real composition clause, 128
  evaluations per form: arrival median **0.037 s** (p95 0.092),
  clock-skip median **0.023 s**. Derived estimate (labelled
  derived, not a single measured run): a fully native saturated
  block ≈ **5.0 s ≈ 0.039 s/rule** — still ~3.5× below 17.9 s.
- The in-process apply path writes no sqlite DB; there is no
  per-block DB-write component to measure on that path, and
  the report says so instead of reporting zero.
- Likely origin of the old figure: the 7 Dec owed-closers run
  interval (20.35 s) covered **130 separate install blocks**
  plus the sweep block; installs are the expensive operation
  (~0.29 s per install tx measured today), not sweep steps.
- **Not run:** one production block apply stepping 128 real
  composition clauses (the K-05 harness uses a scripted
  evaluator by design); native per-evaluation figures were
  measured separately and the combined figure is a labelled
  derivation.

## Item 3 — PR #255 alignment: closes the defect BY DESIGN,
## not adoptable as-is

Full report `item3-pr255-alignment.md`; diff
`item3-pr255.diff` (147,472 B, one fetch); drivers and facts
`item3_driver.py`, `item3-facts.jsonl`.

#255's mechanism: isolated replay (`_ReplayState` +
ContextVar), all writes to an in-memory `StagedStore` (new
module `tau_staging.py`), then `swap()` publishes journal +
block commits + canonical rows in **one** SQLite transaction.
Failure before swap leaves the prior head untouched; failure
after swap takes the evaluator out of service until restart.

Four sub-tests on our two-node rig (hashes reproduce the
7 Dec livepay run exactly):

- (i) **Restart after a successful reorg: FAIL.** RPC heal
  reaches head 6 (`e44c171ca43a…`), but DB parity is false at
  four layers — the follower keeps the losing branch (held
  300, `draw-x-100` present). A plain cold restart does not
  become ready: fail-closed `AuthorityMismatch` ("committed
  tip 0c51a4557db5…"). Restart with
  `TAU_REBUILD_JOURNAL=discard` boots and stays bootable but
  does **not** converge — canonical head stays at block 5 of
  the losing branch, balances stay on that branch (ALICE
  11,480 · BOB 7,980 · CAROL 190). Bootable ≠ consistent.
- (ii) **Failed reorg/replay keeps the prior head: PASS, in
  the narrow sense.** SIGKILL 4 s into a rebuild leaves
  blocks/accounts byte-identical, head still block 5 of the
  losing branch; boot with `TAU_REBUILD_JOURNAL=bogus-value`
  is refused with the DB unchanged. The prior head is never
  corrupted — but the node stays parked on the losing branch;
  no swap ever resolves it.
- (iii) **Replay from genesis is deterministic: PASS on the
  canonical chain.** Proposer recompute rc 0, state hash
  `a149229ea296…` equals its header; follower recompute also
  matches its own header (`218e9ab377b7…`) — which is block 5
  of the losing branch. Replay is deterministic on both nodes;
  the follower replays the wrong branch because its canonical
  path was never swapped.
- (iv) **No double settlement: PASS on the canonical chain.**
  `draw-y-150` exactly 1×, `draw-x-100` 0×, held 250 =
  400 − 150, finals exact (ALICE 11,530 · BOB 7,870 · CAROL
  290 · miner 60). Measured caveat: the follower's stale book
  still carries `draw-x-100` / held 300.

**Adoption verdict.** #255 closes our defect by design and
cannot be adopted as-is, for three exact reasons: (1) **base
divergence** — #255 is built on main `eb29225258bf`; our tree
(`73d37e88`) has no `tau_staging` at all — its rebuild writes
directly into live globals and `_restore_prior_head` repairs
memory only; a port must also confirm the replay snapshot
carries the composition payout book / registry state.
(2) **Different failure surface** — our defect occurs in
sync-driven head adoption, which never reaches the persistent
rows; a port must route reorg-driven sync through the staged
path, not only the local `reorg_to` call site. (3) **Different
recovery semantics** — our discard path revives the node on
the losing branch (a silent split-brain, measured in (i));
#255 has no such trap.

## Item 4 — Combined lifecycle, two live nodes: PASS except
## the reorg leg, which reproduces the Item 3 defect

Full report `item4-lifecycle.md`; facts `item4-facts.jsonl`;
drivers `item4_driver.py`, `item4_resume_driver.py`. One
continuous chain, head 0→18, one pair of node DBs.

Passed, with two-node parity (blocks/accounts/rules/events)
at every non-reorg step: send 2,000 (head 4,
`6250e8a43dfa…`) → automatic split (ALICE +1,400 free, held
400, CAROL +200) → allowance as the held pot (this tree has
no separate allowance object; held 400 is the allowance
surface) → partial spend 100 (held 300) → time-lock refusal
(draw before the 3 Dec gate rejected, held unchanged) →
pacing-cap refusal → expiry + refund sweep (ALICE
11,480 → 11,780: +150 draw, +150 refund; held 0) → locked
CAROL route across a restart (+200 ALICE / +800 CAROL,
identical after restart) → mid-lifecycle restarts (parity
intact, incl. the 555 transfer) → insufficient funds 999,999
refused at admission (`INSUFFICIENT_FUNDS` verbatim; balance
6,395, required 1,000,009; accounts unchanged) → rule update
by re-offer + accept (head 14→16, only fees moved).

**Reorg in the middle of settlement: MIXED.** The canonical
chain is exactly right — CAROL 2,194 = 1,394 + 700 + 100,
settled once, rules/events parity true — and there is no
double payment on the winning branch. The follower does not
recover: its accounts/blocks stay on the losing branch and
its cold restart fails (follower state-hash recompute rc 1;
proposer rc 0, matches header `a69b27fd7faa…`). Same defect
as Item 3, reproduced inside the lifecycle.

Not run, stated exactly:
- **Refund to the sender while the recipient is offline: not
  run** — this design/tree has no such path; the refund is a
  block-end sweep to the rule owner by the chain, and there
  is no "recipient offline" condition in it.
- **Cancellation of an installed payout rule: not run** — no
  cancel transaction exists for payout rules in the
  composition tree (the only cancel is `rule_change_cancel`
  in the B03 approvals module, for rule-change requests).
- **Month-end boundary: PARTIAL** — the run crosses
  30 Nov → 1 Dec (weekly period anchor 25 Nov) and all
  December settlements are normal, but a period ending
  exactly on a month boundary was not isolated as its own
  test.
- The first item-4 driver was killed by a service restart
  after step L1; the run was **continued, not restarted**,
  via `item4_resume_driver.py` on the same tree/DBs/genesis —
  recorded in the facts (`resume_setup`) and the report.

## Item 1c — Decomposed form of the locked 20% template:
## PROVEN (follow-on run, 2026-12-08)

Full report `item1c-template20-fix.md`; driver
`item1c_driver.py`; facts `item1c-boundary-*.json`,
`item1c-regression-*.json`, `item1c-compare.json`. Closes
the one gap Item 1b left open: the locked percentage-route
template (`TEMPLATE_PERCENTAGE_ROUTE_CLAUSE`, 20/100)
still used the single-product form.

- Old form, measured: exact to 838,860; at **838,861** the
  leg wraps to 0 → `PayoutShapeError`, the route settles
  nothing (same at 838,862 and 1,677,722); at the bv[24]
  maximum it routes **167,771 of the correct 3,355,443**.
- Decomposed form (q = i1/100, r = i1 − 100·q,
  leg = q·20 + (r·20)/100): **exact at all 12 boundary
  amounts**, and `legs_from_outputs` returns the leg at
  all three former abort points.
- Regression: **0 differing amounts** over 1,401 amounts
  ≤ 10,000 (same protocol as Item 1b); both forms match
  floor math on all of them. Cost: 164 → 294 bytes,
  comparisons 3 → 3.

## Item 4b — Lifecycle re-run with the decomposed clause:
## PASS, incl. the 300,000 split end-to-end (follow-on run,
## 2026-12-08)

Full report `item4b-lifecycle-decomposed.md`; drivers
`item4b_driver.py` + recorded resumes `item4b2_driver.py`
/ `item4b3_driver.py`; facts `item4b-facts.jsonl`. Item 4's
harness and stage list, with the decomposed clause
installed (sha256 `85ad0d5a4a92ee…`), genesis BOB funded
1,000,000 so the big stage can run, one continuous chain
head 0→25, **parity all-true after every one of the 30
step records**.

- Every non-reorg Item 4 stage passes again: send → split
  2,000 (1,400 / held 400 / 200) → partial spend → time-lock
  refusal → pacing-cap refusal → expiry refund (held → 0)
  → locked route (+200 / +800) across restarts → cold
  restart + 555 transfer → insufficient funds refused
  verbatim (`INSUFFICIENT_FUNDS`, balance 696,375, required
  1,000,009) → rule update by re-offer + accept. Closing
  offline state-hash recompute: rc 0 both nodes, recomputed
  = header at head 25 `67104298d64e…`.
- **Big split (the point of the item): PASS.** A 300,000
  arrival settled under the decomposed clause on both
  nodes: **210,000 free / 60,000 held / 30,000**,
  settlement `arrival:big-credit-300000-v3` executed at
  block 25 — the amount whose 70% leg the old form settles
  as 42,227 (Item 1). Two failed attempts precede it in
  the same facts and are reported in the item report, not
  hidden: (1) our install carried an end condition without
  the clock trigger → rejected at admission, verbatim;
  (2) the corrected install was refused at apply because
  the owner's installed rule is LOCKED ("changing it needs
  the destination's signature" — one installed rule per
  owner on this path); the proof therefore ran under a
  fresh owner's rule (BOB).
- Not run, as in Item 4: offline-recipient refund (no such
  path), rule cancellation (no such transaction);
  month-end boundary partial. **Reorg leg not re-run** (by
  the item's brief); no recovery claim — the Item 3/4
  follower defect stands untouched.
- Disclosure: the main driver was killed by a service
  restart after the IB phase; the run was completed by two
  recorded resumes on the same trees/DBs/genesis (the
  Item 4 pattern).

## Scoreboard

| Item | Verdict |
|---|---|
| 1. Split arithmetic | OUR GAP — single-product wrap measured on our own clause (exact ≤ 239,674; wraps from 239,675); fix specified |
| 1b. Decomposed fix, composition clause | PROVEN at clause level — exact over the full bv[24] domain; 0-diff regression ≤ 10,000 |
| 1c. Decomposed fix, locked 20% template | PROVEN at clause level — exact over the full domain (shipped form: leg 0 from 838,861; 167,771 of 3,355,443 at max); 0-diff regression ≤ 10,000 |
| 2. Block benchmark | 0.14 s/rule REFUTED — saturated block median 0.321 s (scripted evaluator); native eval median 0.037 s; derived native block ≈ 5.0 s |
| 3. PR #255 alignment | (i) FAIL (ii) PASS narrow (iii) PASS (iv) PASS — adoption: port required, 3 named differences |
| 4. Combined lifecycle | PASS on every non-reorg stage with two-node parity; reorg leg MIXED (canonical exact, follower unrecovered); 2 stages not runnable in this tree, 1 partial |
| 4b. Lifecycle with decomposed clause | PASS on every non-reorg stage with two-node parity, incl. the 300,000 split settling exactly 210,000 / 60,000 / 30,000 on both nodes; reorg leg not re-run (no claim); 2 stages not runnable, 1 partial |
| 5. Production block apply, 128 real clauses | PROVEN — 300 due rules drain 128 / 128 / 44 through the real decomposed clause in the production apply (3 chains, identical shape); saturated block 2.97–4.11 s (median ≈ 3.1 s); Item 2's derivation superseded |
| 6. February / month-end boundary | PROVEN at three levels — period matrix (clamp 28th / leap 29th, returns to the 31st, no drift); apply path 20/20 exact-second steps incl. a period ending exactly on the boundary instant; two live nodes 11/11 phases (skip semantics measured live: one firing for the current period after a ten-month gap) |
| 7. Follower recovery after reorg | MEASURED VERDICT — in-protocol paths fail with mechanisms named (cold restart fail-closed, anchors disagree; discard restart stays on the losing branch even as the chain grows); operator resync + one applied block recovers fully (accounts / rules / events byte-equal, canonical head and state hash matching; resync alone serves the head in 3.3 s but restores no persistent state) |

Consolidated filing: `CONSOLIDATED-PACKAGE.md` in this
directory folds Items 5–7 into the B01 design document;
all three open cells of design §8 are now measured.

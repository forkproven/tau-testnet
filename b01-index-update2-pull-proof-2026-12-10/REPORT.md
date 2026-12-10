# B01 closures — request-pull, proof to block hash, sequential bound, meter arithmetic

Lab only, 2026-12-10. Nothing posted. Tree: supplement-8 tree copied
before modification, plus `fix.patch` (4 files:
`consensus/engine.py`, `consensus/payouts.py`,
`consensus/tx_signing.py`, `consensus/admission.py`). Probes run
through real `apply_block` with the scripted evaluator of
`tests/test_payouts_apply.py` (clause represented by legs chosen per
trigger kind/executor, so what is measured is node machinery: ids,
caps, meters, fees, ordering, hashes — not Tau evaluation; Tau step
costs below are the posted measures, labelled as such). Machine
shared, loadavg ≈ 4.8–6.3 during probes.

Regression: the seven payout/B01 files (`test_payouts.py`,
`test_payouts_apply.py`, `test_payout_triggers.py`,
`test_payout_held_legs.py`, `test_payout_fire_verdict.py`,
`test_payout_calendar_vectors.py`, `test_b01_owed_closers.py`):
**43 passed, 3 skipped** (77.61 s), identical count to supplements
4–8. Admission subset re-run after the admission change:
`test_payouts_grants_admission.py` + `test_payouts_apply.py`,
9 passed.

## 1. Request-pull: pays-once audit, then pull implemented

### Audit finding (pre-existing semantics, measured)

A submitted execution cannot settle the clock period's id: the node
wraps every presenter id as `submitted:<executor>:<raw id>`, so a
raw id naming `clock:<rule>:0` lands in the submitted namespace.
But that does not make the period pay once across paths. Probe A
(`probe-pull.py` → `probe-pull.out`): clause paying 100 on any
trigger kind, period cap 10,000 — a submitted execution with raw id
`clock:<rule>:0` paid 100 in the due block, and the same block's
sweep paid the clock period another 100 (payee +200, fires 1, both
ids on the books). The bounds that exist are the owner's own: the
per-period cap (probe A2, cap 100: submitted paid 100, clock step
refused by the period cap, period stayed due and was then lost to
period roll; next period's clock paid 100), the per-execution cap,
the clause's own trigger-kind input (i30: 1 arrival, 2 submitted,
3 clock) and period-spend feed (i26). A clause that must pay a
period once across paths today has to gate on kind or on i26, or
set the period cap to one payment. That is stated, not hidden, in
the proposed wording.

### Pull design (implemented, measured)

A pull is a `payout_execute` transaction with the signed boolean
field `pull_clock: true`, no settlement id, no gross, free-balance
source (anything else refused at admission and at apply, by name;
non-boolean refused, never coerced). The node — never the
presenter — derives the settlement id: the currently due period's
own `clock:<rule_id>:<period>`, via the same `clock_due_period`
the sweep uses. Consequences, each probed:

- **Pays once across pull and sweep, by construction.** The period
  id is one key; whoever settles it first (pull in the transaction
  loop, or the block-end sweep) leaves `clock_due_period` returning
  None for the other. Probe B: pull at due paid 100, same block's
  sweep found nothing due (exactly one kind-3 evaluation in the
  block, fires 1, total_spent 100, one record, due_after null);
  a second pull the next block and the next period's pull behaved
  as refused-then-paid respectively (payee 1,090 → 1,090 → 1,180
  at fee 10, below). Probe C, same-block race: two pulls from two
  presenters in one block — first accepted, second refused "no
  clock period is due for this rule", one record, fires 1.
  Probe C2, sweep first: pull afterwards refused, payee +100 once.
- **Before due: refused before any evaluation.** Probe B early
  pull: refused, zero evaluations, no settlement, no balance
  change. The same refusal covers past-end-condition and
  already-paid periods, so a pull cannot accelerate a period that
  is not due, revive a finished rule, or re-pay a settled one.
- **The clause sees a clock firing presented by someone.** Trigger
  kind is 3 and gross is 0, exactly as the sweep steps it; the
  executor input (i3) is the presenter, not the zero pubkey, so a
  clause can admit only named presenters, only the payee, or only
  the sweep (executor zero). Probe D: clause skipping unless the
  executor is zero — pull refused on the skip verdict, the due
  point was **not** consumed, and the same block's sweep paid 100.
  A pull therefore cannot burn a period the sweep would have paid:
  skip verdicts, insufficient balance, and malformed legs on a
  pull all refuse the transaction and leave the period due.
- **Insufficient balance:** probe E, owner 50 against a 100 leg —
  pull refused "owner balance cannot cover the legs", no signal
  written by the pull (the sweep in the same block wrote the one
  `insufficient:<rule>:0` signal), period stayed due; after
  funding, a pull in the same period paid 100 late, fires 1.
- **End conditions read the pull as a firing.** Settlement goes
  through `settle_clock`, so `fires` and `total_spent` advance
  exactly as a sweep firing's. Probe F, `max_total` 150: first
  pull paid 100, second period's pull refused "the due firing
  would exceed the rule's maximum total" — the sweep's overrun
  rule, replicated on the pull path (the submitted path has no
  such check today; the pull needed it because it spends the
  clock authorization). `max_fires` and `end_period_index` bind
  through `clock_due_period` itself.
- **Presenter fee.** The pull is a signed transaction and pays the
  standard fee from the presenter, capped by the signed
  `fee_limit`; the clock sweep remains fee-free. Probe B at
  o9 = 10: payee-presenter 1,000 → 1,090 (+100 leg, −10 fee),
  owner −100 for the leg (plus its own install fee), proposer
  credited both fees. A refused pull is a refused transaction
  under the same fee rules as any refused payout execution.
- **Separate meter.** Pull evaluations run in the transaction
  loop and do not consume the 128-step clock meter; they carry
  their own `MAX_PULL_STEPS_PER_BLOCK = 128`, counted only when a
  due period is about to be evaluated (not-due pulls are refused
  before evaluation and cost no step). Probe G (constant patched
  to 2 for the probe, 3 due rules, 3 pulls in one block): first
  two pulls paid, third refused "clock pull meter exhausted for
  this block; the due period is left to the sweep or a later
  block" — and the sweep paid the third period in the same block
  (payee +300, fires 1/1/1). Without the meter, presenters could
  force unbounded clause evaluations per block at one fee each;
  with it, worst-case clock-family evaluation work per block is
  128 pull + 128 sweep steps (section 3).
- **Signed flag.** `pull_clock` joins the signing preimage when
  present (the `locked` pattern), so a proposer cannot flip a
  signed submitted execution into a pull or strip a pull into a
  submitted execution. Probe I: flipped transaction refused on
  signature; pull carrying an id refused by name. Admission
  screens the same shape (`probe-admission.py`): well-formed pull
  admitted; pull with id/gross/held source/non-boolean refused;
  submitted without id still refused.

### Scope limits, stated

- Pays-once is proven for the clock period id across pull and
  sweep. It is not a promise that a period's money moves once
  across every path: probe H, submitted execution after a pull,
  clause ignoring trigger kind, period cap allowing both — both
  paid (payee +200, fires 1). That is the pre-existing submitted
  authorization, bounded by caps and by the clause's kind/i26
  inputs; probe H2, clause gating on kind 3 only: submitted
  refused, clock paid 100 once. Owners who want period-once
  across paths gate the clause or set the period cap to one
  payment, as in the audit finding.
- A verdict-2 held-refund firing cannot be pulled: the submitted
  path already refuses verdict 2 ("the refund firing belongs to
  the clock"), and the pull inherits that refusal. A rule whose
  due firing is the refund waits for the sweep. Stated, not
  worked around.
- A pull pays from the free balance only; held-source pulls are
  refused by shape. Held draws remain submitted executions under
  their own ids and caps.
- The pull does not change delay for rules nobody pulls: the
  sweep bound stands at ceil(N/128) blocks, full book 32 blocks,
  about 16 minutes at 30 s/block. What the pull removes is the
  wait for a presenter willing to pay the fee: a due period can
  settle in the first block that includes the pull transaction,
  including a block whose sweep rotation would not have reached
  the rule.
- Observed while auditing, not changed here: the execute
  transaction's `source` field and the install transaction's
  trigger/end-condition fields (`due`, `on_arrival`,
  `end_period_index`, `max_fires`, `max_total`) are read at apply
  but are not in the signing preimage (only `locked` is, when
  present). A proposer rewriting those fields in flight is not
  stopped by the signature today. The pull flag was added signed
  so the new path does not widen this; closing the older fields
  needs the same signed-when-present treatment and a replay
  decision, and is flagged for the coordinator rather than folded
  into this patch silently.

## 2. Proof to the block hash

Implemented `payment_proof_state_hash(bundle, components)` in
`consensus/payouts.py`; probed in `probe-proof-block.py` on a real
`apply_block` run (install, then a pull settling the due period in
block 21; header built the way `commands/createblock.py` builds
it: `header.state_hash` set from the apply result, `block_hash`
recomputed over the header canonical bytes).

Chain, with the exact components a node must supply:

1. Bundle (payee-kept): record, record proof, row payload, row
   proof, sweep cursor, book root. The verifier recomputes the
   book root from the Merkle paths; a supplied
   `payout_rules_root` in the components is **ignored and
   replaced** by the recomputed root (probe: false root supplied,
   verification still reached the header — the node cannot lie
   about the root, only about the rest, and the rest is bound by
   the hash).
2. Node-supplied meta-hash preimage: `host_contract`,
   `active_validators`, `pending_updates`, `vote_records`,
   `activation_schedule`, `checkpoint_references`, and
   `mechanism_metadata` (every key the node emitted — in the
   probe: `vote_quorum`, `retractable_transfers_root`,
   `rule_offers_root`, `rule_clauses_root`; non-default keys such
   as `eligibility_mode`, `fee_beneficiary`,
   `max_rule_txs_per_block`, approval roots, `faucet_amount`,
   `grants_root` join it when set). Meta hash is BLAKE3 over the
   canonical encoding of those components with the derived
   `payout_rules_root` inserted.
3. Node-supplied state-hash preimage: consensus rules text,
   application rules text, and the 32-byte accounts hash.
   `state_hash = BLAKE3(consensus_rules || application_rules ||
   accounts_hash || meta_hash)`.
4. Header: `state_hash` is a field of the header canonical bytes;
   `block_hash = SHA-256(header canonical bytes)`.

Measured: bundle 1,425 canonical bytes (1 rule, 1 record, 0 proof
hashes at that size; full-book and 512-record bundles measured
before at 2,549 and 2,289 bytes, bound 21 hashes); components 745
canonical bytes in this run, of which the two rules texts were 55
bytes — in a live chain the rules texts are whatever the chain
carries and dominate the component size; no live size is claimed
here. Derived state hash equalled the header `state_hash`
(`33dbd354…dff38d` both), and the block hash recomputed from the
header bytes equalled the published block hash
(`b2abf331…d27c`).

Withholding effect, each case probed: withholding consensus
rules, application rules, accounts hash, the whole meta object,
mechanism metadata, or active validators returns None — no state
hash, verification fails. A false accounts hash or a false
`vote_quorum` yields a state hash that does not match the header.
A one-unit record tamper and a tampered bundle root return None.
So a node that withholds components makes the proof unverifiable
to the block hash; it cannot make a false payment verify, because
every supplied component is bound by the header hash the payee
already holds. The bundle alone still verifies to the book root
offline; the components are needed only for the last hop to the
header. No dedicated header field is built; that remains the
maintainer decision already on record, with its header-format and
activation cost.

## 3. Sequential by design, and the wall bound

Statement: clock stepping is sequential by design, and no parallel
scaling is claimed. The sweep is one loop in owner order rotated
from the persisted cursor; selection is a pure function of parent
book state and the header timestamp. Pulls step in transaction
order in the loop, before the sweep. Every evaluation runs under
the same engine lock. The order is consensus-visible and therefore
fixed: steps read balances, held, period spend, and counters as
left by earlier steps in the same block, record order is settle
order, and the cursor records the last owner stepped. Parallel
stepping would have to prove those reads independent per rule —
shared recipients, an owner balance an earlier step drained, an
insufficient verdict that depends on a prior leg, period caps,
held draws — and that proof is not made here. If a future design
wants worker parallelism, the partition-independence proof and a
determinism run across worker counts are the price; neither is
claimed in this design.

Wall bound from posted measures (arithmetic over the posted step
measures, not a new bound proof): one sweep at the 128 meter
measured worst metered block 7.41 s, p95 basis 13.44 s, evaluation
0.09 s/step at 2 resident texts (11.52 s for 128). With the pull
meter, the clock family can step at most 256 evaluations in one
block (128 pull + 128 sweep), so the same arithmetic gives
14.82 s at the slowest-step median (0.0579 s × 256), 23.04 s at
0.09 s/step, 26.88 s on the p95 basis — inside a 30 s block
interval on those measures, before the other additive budget rows
(root recompute median 0.188 s at a full book, due scan
0.051–0.091 s, rule-change releases at most 8, loop transactions
under their own caps and fees). The slowest admissible text found
is not proof no admissible text steps slower; that limit stands
as already stated.

## 4. Meter raise: arithmetic and one measured point

Scale is a chosen bound, restated: at most 4,096 clock rules
sharing at most 2 resident clause texts, 512 records per
installation fail-closed, horizon 208 periods. Raising the meter
does not raise that scale; it only shortens delay. Today the
meter is a node constant (`MAX_CLOCK_STEPS_PER_BLOCK = 128`), so
raising it is a code change every node takes together; there is
no governance path that names a clause text and grants it its own
step budget, and none is claimed. What can be stated honestly is
the arithmetic if the constant were raised, over the posted step
measures, plus the book machinery measured at meter 512
(`probe-meter.py`, full 4,096-rule book, every rule due, medians
of 5, loadavg ≈ 5):

| Meter | Delay, full book | Slowest-median × meter | 0.09 s/step × meter | p95 basis scaled |
|---|---|---|---|---|
| 128 | 32 blocks, ≈16 min | 7.41 s | 11.52 s | 13.44 s |
| 256 | 16 blocks, ≈8 min | 14.82 s | 23.04 s | 26.88 s |
| 512 | 8 blocks, ≈4 min | 29.64 s | 46.08 s | 53.76 s |
| 1024 | 4 blocks, ≈2 min | 59.29 s | 92.16 s | 107.52 s |

Measured book machinery (Tau evaluation excluded): due scan over
4,096 owners median 0.080 s (meter 128 run) / 0.067 s (512 run);
sweep settle-and-record median 0.0044 s for 128 settlements,
0.0157 s for 512; root recompute after the sweep median 0.182 s /
0.127 s on this shared machine (posted median 0.188 s); snapshot
rows grow 40,286 bytes for 128 settlements and 160,862 bytes for
512 — 314 bytes per settlement of state growth in this shape
(record + settlement key + counters), so a 512-meter block grows
book state by about 161 KB before any pruning question, and the
512-record lifetime cap still binds each rule regardless of
meter. Sustained attempts scale linearly (512 × 2,880 =
1,474,560/day theoretical) and remain cap-bound in practice.

Reading: meter 256 fits inside a 30 s block interval on every
posted basis, though the p95 basis at 26.88 s leaves little room
for the other budget rows; meter 512 exceeds the interval on the
evaluation and p95 bases (46.08 s, 53.76 s) and meets it only on
the slowest-median basis (29.64 s) with nothing left for the rest
of the block. So on current measures the honest raise is at most
256, and even that wants a fresh worst-block run before anyone
promises it. A per-text voted budget would change this only for
texts whose step cost is known and bounded by a work counter in
the engine; without that counter, a budget granted to a named
text is arithmetic over one measured step, not a bound that holds
on every node — stated as arithmetic here, the same standard
applied to any such proposal.

## Proposed wording

> Request-pull, added: a due clock period can be presented early
> by anyone willing to pay the standard transaction fee. The pull
> is a signed execution carrying no settlement id of its own; the
> node derives the due period's own clock settlement id, steps
> the clause as a clock firing (trigger kind 3, gross 0) with the
> presenter as the executor input, and settles through the clock
> path, so the period pays once across pull and sweep and the
> firing counters advance exactly as a sweep firing's. Before the
> period is due, after it has paid, or past the rule's end
> condition, a pull is refused before any evaluation. A skip
> verdict, an insufficient balance, or malformed legs on a pull
> refuse the transaction and leave the period due for the sweep —
> a presenter cannot burn a period. A held-refund firing cannot
> be pulled; it belongs to the sweep. Pull evaluations carry
> their own meter of 128 per block, separate from the sweep's
> 128, so presenter-paid work is bounded exactly like sweep work;
> a pull refused by the meter leaves the period to the sweep or a
> later block. Measured on the node: pull at due paid once with
> the same block's sweep finding nothing due; two pulls in one
> block paid once, in transaction order; sweep-then-pull paid
> once; presenter fee 10 at o9 = 10, leg 100, proposer credited
> the fee. Scope, stated: pays-once covers the clock period id
> across pull and sweep. A submitted execution remains a separate
> authorization bounded by the declared caps and the clause's
> trigger-kind and period-spend inputs; an owner who wants a
> period to pay once across every path gates the clause on
> trigger kind or sets the period cap to one payment — measured
> both ways.
>
> Proof to the block hash, closed: a kept payment bundle plus the
> components only a node can supply — consensus rules text,
> application rules text, accounts hash, and the meta-hash
> preimage (host contract, validator set, pending updates, votes,
> activation schedule, checkpoint references, mechanism metadata)
> — verify to the header `state_hash` and from there to the block
> hash, run on the node. The book root placed in the metadata is
> recomputed from the bundle's own Merkle paths, never taken from
> the node. Withholding any component makes verification fail; a
> false component yields a state hash that does not match the
> header; neither can make a false payment verify. The bundle
> alone verifies to the book root offline. A dedicated header
> field would remove the component supply at header-format and
> activation cost; not built, maintainer's call.
>
> Stepping is sequential by design. Selection is a pure function
> of parent state and header timestamp, pulls step in transaction
> order, the sweep in cursor-rotated owner order, and each step
> reads the state earlier steps left. No parallel scaling is
> claimed; a future parallel design owes a partition-independence
> proof and a determinism run across worker counts. Wall, from
> posted measures: at most 256 clock-family evaluations in a
> block (128 pull + 128 sweep), 14.82 s at the slowest-step
> median, 23.04 s at the measured evaluation rate, 26.88 s on the
> p95 basis, inside the 30 s interval before the other additive
> budget rows.
>
> Scale and the meter: the stated scale — 4,096 clock rules, at
> most 2 resident texts, 512 records per installation — is the
> bound we chose, and raising the 128 meter would shorten delay
> without raising it. Arithmetic over the posted step measures,
> labelled arithmetic: meter 256 drains a full book in 16 blocks
> (about 8 minutes) at 14.82–26.88 s of sweep wall depending on
> basis; meter 512 in 8 blocks (about 4 minutes) at 29.64 s on
> the slowest-median basis but 46.08 s at the measured evaluation
> rate and 53.76 s on the p95 basis, past the block interval.
> Book machinery at meter 512 measured: due scan 0.067 s, settle
> and record 0.016 s, root recompute about 0.13–0.19 s, state
> growth about 161 KB per full-meter block, 314 bytes per
> settlement; the 512-record lifetime cap binds regardless. On
> current measures 256 is the largest raise the arithmetic
> supports, and it wants a fresh worst-block run before it is
> promised. There is no governance path today that names a clause
> text and grants it a step budget; such a budget is a bound only
> with a work counter in the engine, and without one it is
> arithmetic over a measured step, stated as such.

## Limits

- Scripted evaluator: clause behaviour is represented by legs per
  trigger kind/executor. Node machinery is measured; Tau step cost
  is the posted measures, not re-measured here. No live two-node
  run, no native-engine pull run.
- Pull meter probe patched the constant to 2; the shipped
  constant is 128 and the refusal path is the same code.
- Proof components measured with harness-sized rules texts
  (55 bytes); live component size is dominated by the chain's
  rules texts and is not claimed.
- Meter-512 point measures book machinery only; evaluation wall
  at 512 is arithmetic over posted step measures.
- The unsigned-field observation in section 1 (execute `source`,
  install trigger/end fields) is flagged, not fixed, in this
  patch.

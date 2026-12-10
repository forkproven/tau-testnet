# B01 regimes audit — points 2, 3, 4, 5, 9, 10 (2026-12-10)

Read-only audit of the combined tree (copied to `tree-copy/` before any
work; no code changed — every defect found is a design/consensus
decision, not a tiny safe fix) against the consolidated text
(`B01-CONSOLIDATED-DESIGN-PRE-UPDATE2.md` + `section16.md`, §16 wins).
Probe: `probe.py` / `probe.out` (Python 3.14 venv; native engine module
absent in this environment, so no native run is claimed anywhere below;
bv wrap is stated as modulo-2^w arithmetic, which is also how the
pinned engine's own docs describe bv semantics). Nothing posted.

## Verdict

Six statement gaps, three of them factual corrections to the current
text: (a) **remove is not fee-bearing** — §1's "signed interactions
(install, remove, submitted execution) pay main's fee" is wrong for
remove; (b) **a skip verdict at the 512-record cap does not consume
the due point** — §16.5's "a cap refusal including the 512-record cap
consumes" holds for conforming legs, not for verdict 0, which
re-steps and re-wakes every block for the rest of the period;
(c) **the 4,096 book cap is admission-only** — block apply installs
past it, so every "at most 4,096" bound (storage, scan, drain) is an
admission bound, not a consensus bound. Plus: no representability
bound exists anywhere on caps/gross/feeds (point 3 is a real hole,
not a missing paragraph), the delay numbers need regime + span
precision, "three screens bound cost together" overclaims, the
screen's disjunction reading is unstated, and the engine/parser pins
are absent from the consolidated text entirely.

## 2. Debit matrix per failure stage; canonical state

One reading, from `consensus/engine.py` apply order (envelope →
branch staging → fee settlement → commit of staged writes, pending
payout settle, and sequence, all gated on `accepted_in_block and not
hard_reject`). "Debit" = balance/held movement committed.

| Stage | Legs/held debit | Fee debit | Sequence | Record / id |
|---|---|---|---|---|
| Admission refusal (any payout type) | 0 | 0 | not consumed | none; mempool only |
| Envelope hard reject: expiry (time/height), sequence mismatch, bad signature, `apply_tx_error`, malformed `fee_limit` | 0 | 0 (`fee_charged: 0` when a reason is set) | not consumed, even if the number was correct | none, id not burned |
| Clause screen/guard at offer/accept/release (domain, width, structure, guard-blocked, seed failure) | 0 | 0 (soft no-op and hard reject both reach fee settlement only if accepted) | not consumed | clause not registered |
| Install refused: shape, horizon, held > 0 replacement, lock without consent, guard-blocked | 0, existing row intact | 0 | not consumed | `payout_not_installed` |
| Install accepted | 0 | presenter (= owner; owner is read from `sender_pubkey`) pays one fee-query step o9+o8 under `fee_limit` | +1 | row installed; **book-full is not checked at apply** |
| Remove refused: shape, no rule, sender ≠ owner, id mismatch, held > 0, lock, guard | 0 | 0 | not consumed | `payout_not_removed` |
| Remove accepted | 0 | **0 — `payout_rule_remove` is not in `FEE_BEARING_TX_TYPES`** (engine and sendtx agree) | +1 | row deleted, records die with it |
| Submitted/pull refused, every sub-stage: parse (incl. pull shape, id > 128 chars), no rule, no clause, pull not due, pull meter exhausted, skip verdict, verdict 2, malformed legs/verdict, already settled, record cap, submitted cap, per-execution/period cap, pull max-total overrun, held-source pays into held, held < total, owner balance < total | 0 | 0 | not consumed | `payout_not_executed`; settlement id not burned; pull period stays due. Pull meter is counted once a due period with a clause is about to evaluate, so a refused evaluation still spends meter; not-due/no-clause/meter refusals spend none |
| Submitted accepted, source free | owner −total, recipients/held +legs | presenter, one fee-query step; if presenter = owner the fee check reads the post-legs balance | presenter +1 | record `paid`, `held_delta` = held-leg sum ≥ 0 |
| Submitted accepted, source held | held −total, owner free balance untouched by legs | presenter as above | presenter +1 | record `paid`, `held_delta` = −total |
| Pull accepted | owner −total (free only) | presenter as above | presenter +1 | record `paid` under `clock:<rule>:<period>`; fires/total advance as a sweep firing |
| Fee stage after staging: total fee > `fee_limit`, or sender (post-legs if same account) < fee | **0 — whole transaction hard-rejected, staged legs discarded** | 0 | not consumed | none; id/period not burned. Atomic, as §16.1 states |
| Fee model inactive (o9 absent, total 0) | legs as staged | 0, no `fee_charged` field | +1 | record as above — fee 0 with a record is canonical |
| Arrival, crediting tx accepted, route refused/skip/verdict 2/malformed/cap/insufficient | credit stays whole with owner; 0 route debit | crediting sender pays per-transfer o9+o8 (one step per transfer in the tx) | sender +1 | no record, no signal, arrival key not written |
| Arrival settled | owner −total from post-credit balance, recipients/held +legs | as above (fee already settled before the route steps; owner-as-sender balance check includes the fee deduction) | sender +1 | record `paid`, id from crediting tx body hash |
| Clock paid (sweep) | owner −total | 0, no transaction | — | record `paid`, clock key; fires/total advance |
| Clock refund verdict 2 | held −total, owner free untouched | 0 | — | record `refund`, `held_delta` = −total |
| Clock skip verdict 0 | 0 | 0 | — | record `skip`, legs [], `held_delta` 0, clock key — **except at 512 records: `settle_clock_skip` raises, the sweep catches and passes, no key is written, the period stays due and is re-stepped every block** (probe-verified). Verdict 0 is read before legs/caps, so malformed legs under a skip are never examined |
| Clock insufficient | 0 | 0 | — | `insufficient:` signal once/period, no record, no clock key, retry budget untouched |
| Clock refusal (no clause, malformed legs/verdict, cap incl. record cap on conforming legs, max-total overrun, refund paying into held) | 0 | 0 | — | one declared retry spent, or `clock:`+`missed:` ids, no record, no record slot |
| Clock deferred by meter | 0, not evaluated | 0 | — | nothing; cursor persists |
| Engine evaluation raises (refused step / width overflow / unavailable) | **unhandled in both steppers — propagates out of apply; no receipt outcome exists for this stage** | — | — | stated as an open stage, not a debit rule |

Order-of-checks consequences worth one line each: per-execution and
period caps are checked before balance, so over-cap-and-unfunded is a
refusal (§16.5 correct there); **max-total is checked after balance
in the sweep**, so max-total-overrun-and-unfunded reads as
insufficient, not refusal (the pull path checks max-total before
balance and reads refusal — the two paths differ). A leg total
exactly equal to balance fires (§16.1); exactly legs+fee with
presenter = owner settles to zero; legs+fee−1 rejects atomically.

Canonical state combinations (reachable): record verdict ∈
{paid, skip, refund}; paid legs ≥ 1 positive, total ≤ both caps,
`held_delta` = held-leg sum (free) or −total (held/refund); skip
legs [], `held_delta` 0; refund legs ≥ 1, `held_delta` = −total,
held ≥ total before; `missed:` only beside its `clock:` key, no
record; `insufficient:` with no `clock:` key for that period and no
record; attempts ≤ `clock_retries`; held ≥ 0; counters ≥ 0; records
≤ 512; submitted keys ≤ 512; arrival keys ≤ 512. Fee is never in the
record, so fee > 0 with no record (install, arrival refusal) and
fee 0 with a record (clock, inactive fee model) are both canonical;
no outcome/fee combination is non-canonical on its face.

Hydration enforces almost none of it. `PayoutBook.restore` validates
only that `rule_id` recomputes from terms (plus type coercions that
throw on malformed shapes). Probe-verified restorations of
non-canonical rows, each rooting silently: held = −5 and held =
10^30; negative fires/total/spent; record verdict `bogus`; negative
leg amounts; `held_delta` −999 against held 0; record without its
settlement key and key without record; duplicate settlement keys;
`missed:` without `clock:`; `clock:` + `insufficient:` same period;
600 records; `clock_attempts` 99 with retries 0; `installed_period`
−50. A negative cap is refused only because caps are in the id
preimage. So the canonical combinations above are properties of the
apply path, not of hydration; §12.11 already says restore validates
id recompute only, and this list is its payout-specific content.

## 3. Overflow / representability

There is no representability bound in the code; the paragraph the
text needs is a disclosure, not a restatement of a guard.

- **Widths are clause-chosen, not node-prescribed.** The screen
  (`screen_stream_widths`) requires every stream mention to carry one
  explicit width, consistent within the body. It does not require
  bv[24] for i26/i31/o20–o37 or bv[64] for i32. A body typing the leg
  streams bv[64] passes screen, structure, and target checks
  (probe-verified); whether it co-resides depends on process-global
  stream typing order, which is exactly the disjoint-bands boundary
  §1 already states. §1's "i26 (bv[24]), i31 (bv[24]), i32 (bv[64])"
  is the evidence clause's typing, not a screen rule.
- **Feeds are unmasked and unclamped.** `payout_values` feeds plain
  decimal strings: i1 gross, i2 balance (the payout paths feed the
  live balance; the transfer path's i2 clamp to 16,777,215 does not
  apply here), i26 settled-in-period, i29 total paid, i31 held, i32
  held drawn. Probe: settled 16,777,220 and held 16,777,222 are fed
  verbatim; read at bv[24] they are 4 and 6 modulo 2^24. Nothing
  refuses, saturates, or truncates node-side; the clause sees the
  value modulo its declared width, or the step is refused by the
  engine for an over-width literal — which of the two is engine
  behaviour this audit did not run, and the text must not claim
  either until measured. i28 firings is bounded in practice by the
  512-record cap (each firing writes a record); i27 period index by
  the horizon for new installs.
- **Caps, presented gross, held, balances: no upper bound.**
  `validate_payout_shape` requires max_per_execution > 0 and
  max_per_period ≥ it; probe: caps of 16,777,216, 2^63−1, 2^64, and
  10^30 all install. `max_total` likewise any positive int.
  Submitted gross: admission refuses negative, apply does not check
  sign at all; no upper bound either side (probe: 10^30 parses).
  Arrival gross is a transfer amount, bounded only by
  0 < amount < 2^256 (`tx_checks`) and the sender's balance. Held
  grows by leg sums under caps that may exceed 2^24, so held >
  16,777,215 is reachable with a large cap and a funded owner; the
  i31 feed then wraps at bv[24] as above. Staging itself imposes no
  width cap: probe staged 4 legs of 2^64 (total 73,786,976,294,838,206,464);
  caps and balance/held cover are the only checks on the total, and
  they are Python-int exact — staging never wraps, truncates, or
  saturates. With the evidence typing (bv[24] legs), one leg ≤
  16,777,215 and a 4-leg total ≤ 67,108,860; that is a property of
  that clause, not of the node.
- **Clause arithmetic wraps modulo width.** The evidence clause's
  submitted guard `i26 + i1 ≤ 150` at bv[24]: i26 = 16,777,200,
  i1 = 100 gives true sum 16,777,300, modulo 2^24 = 84 ≤ 150 — the
  guard passes on wrapped arithmetic (arithmetic statement; native
  confirmation not run). Node-side caps still bind the actual legs,
  so wrap can mislead clause policy (pacing, thresholds) but cannot
  widen caps, recipients, or cover checks.
- **Fee.** o9 is governance-emitted, not a node constant: absent =
  fee model inactive (0); present must parse to 0..2^63−1 or
  `FeeRuleError` propagates (probe-verified); o8 garbage normalizes
  to 0. At the shipped typing o9 is bv[24], so one step's consensus
  fee ≤ 16,777,215; a multi-transfer tx sums one step per transfer.
  `fee_limit` parses 0..2^63−1 (int or decimal string, sign allowed
  in spelling, negative value malformed), absent = 0, malformed =
  hard reject with no fee/sequence; the signed representation is
  never rewritten. Clock steps have no fee and no `fee_limit`, so an
  unrepresentable or uncovered fee cannot stall the sweep; it can
  only hard-reject signed transactions, each atomically. "o9 = 10"
  in the text is the measured configuration, not a bound.
- **Staging reads are lenient in one place:** `parse_tau_output`
  maps garbage to 0, so a garbage leg index reads as recipient 0 and
  a garbage verdict reads as skip 0 (probe-verified); garbage amount
  reads 0 and is refused as non-positive; absent leg count reads as
  no legs. Native outputs are presumably well-formed; the staging
  contract as coded is "unparseable = 0", and the text should say so
  or the parser should refuse. Stray leg pairs beyond `o20` are
  ignored, not malformed (probe: count 0 with a nonzero pair stages
  no legs; count 1 ignores the second pair) — the packet-shape
  statement belongs to the sibling audit, recorded here because
  staging behaviour is now measured.

Smallest closures, not built: cap install terms and gross at a
declared bound (2^24−1 if bv[24] is the intended amount width, or
2^63−1 to match fee/SQLite), clamp or refuse feeds above the
declared width, prescribe leg/feed widths in the screen, and make
staging refuse unparseable outputs. Each is a consensus decision.

## 4. Wall-clock regimes

Cadence is regime-dependent; "30 s/block" is one regime, not the
chain's clock.

- **Mempool live:** interval 30 s only while pending < threshold
  (10). At or above threshold the miner seals at loop cadence
  (~1 s sleep plus block build/apply), so sustained mempool load is
  a sub-30 s regime with no stated floor in the text.
- **Idle wake:** empty mempool + due clock rule seals at most one
  wake block per `max_block_interval` (default 30 s), scan throttled
  to 2 s. The throttle timestamp is set when the hint fires, before
  eligibility and builder re-check, so a wake attempt that seals
  nothing still consumes the 30 s. Builder re-decides under lock at
  the candidate timestamp.
- **Retractable wake bypasses the clock throttle:** a due
  retractable seals on the 2 s throttle, and the sweep runs in that
  block. A sustained retractable cohort therefore puts the sweep in
  a 2 s regime (43,200 blocks/day) regardless of the clock wake
  bound. This is main's path, unchanged, but it caps what the
  2,880/day figure can claim: it bounds clock-caused wake blocks,
  not blocks in which the sweep steps.
- **Insufficient cohort:** stays due all period, so it holds the
  idle wake open at one block per interval for as long as any rule
  is due and unfunded — 2,880 wake blocks/day at defaults, no
  duration bound inside the period. Per rule: alone, it is
  re-evaluated every wake block (2,880/day); in a full book it is
  attempted once per 32-block rotation (90/day), total attempts
  128 × 2,880 = 368,640/day. The stream ends at period roll,
  funding, removal, or horizon — for new installs the horizon caps
  it at ≤ 209 due periods (≤ 209 signals); pre-amendment rows have
  no horizon and the stream is unbounded in periods. A refusing rule
  stops waking after its retry budget is spent; a skip-at-record-cap
  rule (point 2) wakes like an insufficient one, unbounded within
  the period, and no signal marks it.
- **Retention is settlement-count, not wall-clock** — the stated
  advantage, now exact: 512 records / 512 submitted keys / 512
  arrival keys kept / ≤ 209 clock-family ids per new install, none
  expiring by age; records die only on removal/replacement. In wall
  time that is 512 daily settlements ≈ 1.40 years, weekly ≈ 9.81
  years, monthly ≈ 42.7 years for a clock rule — but submitted and
  arrival settlements are not period-paced, so the same cap can be
  reached in one busy day; count-based retention bounds state, not
  duration, in both directions. Horizon likewise: 208 daily = 208
  days, weekly ≈ 3.99 years, monthly ≈ 17.3 years.
- **Delay per regime, exact:** delay is blocks; wall time is
  (blocks − 1) intervals between first and last seal, at most
  blocks intervals from the due instant. Full book 32 blocks: span
  930 s at 30 s, 62 s at 2 s, 31 s at ~1 s; from-due ≤ 960 / 64 /
  32 s. 512 due = 4 blocks: span 90 / 6 / 3 s. 100,000-rule
  alternative 782 blocks: 23,460 s = 6.52 h at 30 s (span 6.51 h),
  26.1 min at 2 s. "About 16 minutes" and "about 6.5 hours" are
  correct roundings of the from-due bound at 30 s and should be
  labelled with the regime and the span.
- **A4 retry wall time:** retries = 3 means 4 attempts. If the
  rotation reaches the rule every block, first-to-fourth span is 3
  intervals: 90 s idle, 6 s retractable regime. If each attempt
  waits a full 32-block rotation, span is 96 blocks: 2,880 s
  (48 min) idle, 192 s at 2 s — still inside a daily period at
  either cadence, which is the property that matters; on a slow
  chain with no wake (eligibility withheld), attempts are bounded
  by blocks produced, not by time.

## 5. Bounded-by-construction wording audit

Grep of consolidated + §16: "bounded by construction" 0 hits — the
phrase is not used. The overclaim risk is in specific sentences:

- §1 "Three screens bound cost together: 8,192 bytes, 32
  comparisons, depth 32" — **overclaims.** The screens bound text
  shape. Step cost also depends on resident population (the §4
  curve: 0.021 s at 1 text to median 0.884 s replay at 16), width
  choices, and engine behaviour; no screen implies a step-cost
  bound. Replace with shape language (proposed §16.10).
- §4 "node-side cost per attempt is one screen … plus one build,
  bounded per block by the loop rows — a build flood is priced per
  attempt, capped per block" — the per-block cap on clause builds
  is block transaction capacity, which the text nowhere numbers;
  build time itself is unbounded by the screens (population curve).
  "Priced and count-capped per block; build wall time measured, not
  bounded" is the honest form.
- §5/§10 "clock floor 128 attempts/block", "368,640 attempts/day
  theoretical" — a floor on attempts **per produced block**, and
  only while evaluations complete; it is not a wall-clock floor
  (idle chain without an eligible proposer produces no blocks) and
  the daily figure assumes the 30 s regime (2 s regime:
  5,529,600 attempts/day arithmetic). §16.4's wall figures are
  correctly labelled arithmetic over measured steps.
- §9 budget table: rows add, but two rows are unnumbered bounds
  (loop transaction capacity; releases each may build) and the
  due-scan/root rows sit outside the meter. The table is a budget
  sketch, not a worst-block bound; §10 already caveats the slowest
  step as "worst found, not proof". Keep both caveats adjacent.
- §12.5 "the flood bound is the meter itself: at most 128 clock
  evaluations per block" — true for the sweep; pull adds 128,
  submitted/arrival evaluations are per-transaction in the loop,
  and the due-scan (≤ 4,096 owner visits, linear settlement scan
  per owner) is unmetered. §16.4 states the 256 clock-family
  total; §12.5 should cross-refer rather than stand alone.
- Book/resident/scale bounds: 4,096 is admission-only (point 2);
  resident cap 2 is a proposal, not in force; storage envelope
  §16.2 already states its outside-the-bound terms. Every "at most
  4,096" should read "at most 4,096 admitted".
- Correct as written: packet/record/key caps as count bounds,
  meter as count bound, cursor size, proof hash count, horizon in
  periods, "a per-text voted budget is a bound only with a work
  counter in the engine" (§16.4) — that sentence is the model for
  the rest.

Net: what is bounded by construction is shape and counts — text
bytes/comparisons/depth, legs ≤ 4, records/keys ≤ 512, steps ≤ 128
+ 128, owners admitted ≤ 4,096. Engine work per step, build wall
time, root recompute at cap shape, and scan time are measured, not
bounded, until a deterministic work counter/meter exists.

## 9. Always-wrapped / disjunction screen reading

Measured against `clause_body_v1` + `validate_clause_target` +
structure/width screens (probe):

- `always ( a ) || always ( b )` as a submitted unit: **rejected**
  — canonicalization takes one unit; the body is unbalanced and
  contains a nested temporal operator. Two wrappers are never read
  as alternatives; there is no split/normalize step in this tree.
- One wrapper, disjunction of conjunctions
  `always ( (o20…∧o21=5∧o22…) || (o20…∧o21=7∧o22…) )`: **passes**
  screen, target 24, comparisons counted across both alternatives
  (6 in the probe form). The clause is one logical clause whose
  body is a disjunction; staging reads whichever leg values the
  evaluation emits. Which alternative the solver satisfies when
  both are satisfiable is engine behaviour, not screened, not
  pinned in text, and not measured here.
- Single-output disjunction inside a payout body
  (`o20=1 ∧ o22=0 ∧ (o21=5 || o21=7)`): passes likewise (4
  comparisons). A body writing only o21 (no o20) is rejected as an
  unaccepted target — the payout family requires o20 present.
- Conjunction alternatives stay whole: nothing in the screen
  splits, reorders, or normalizes alternatives; the registry stores
  the canonical body byte-for-byte and the owner guard wraps it as
  `always ((i12 = owner) -> (body))`, so a disjunctive body is
  guarded as one implication. For a non-owner evaluation the
  implication is vacuous and the foreign clause constrains nothing;
  the owner's own clause pins the outputs it pins — a disjunctive
  own-clause pins only the disjunction.
- Widths inside alternatives: one width per stream across the
  whole body (mixed bv[24]/bv[64] on o20 rejected); bv[64] leg
  streams pass (point 3).
- o29–o36 writers beside o20 pass and file under target 24, but
  staging reads only o20–o28 (4 leg pairs); o29–o36 outputs are
  written and ignored. §1's "o21–o36 pairs" overstates the staging
  width: 8 pairs screened, 4 pairs staged. (o29 is also the grant
  stream; a payout body writing it is filed as payout, not grant.)
- **Native emission not claimed:** the written form the native
  engine returns for a surviving disjunctive body
  (`get_current_spec()` / canonical spec) has not been measured in
  this audit (no native module in the environment) and is not
  claimed in the consolidated text. The screen reading above is
  pinned in script text; the emitted form, alternative ordering,
  and solver choice among satisfiable alternatives are open
  measurements, stated as such.

## 10. Pin attribution; delay arithmetic exact

- Main `569b09de`: 9 mentions, consistently "base / written
  against"; rebased head `4cf1d00f`, supplement-8 evidence head
  `931b4e6d`, index evidence head `30f95908` — each attributed to
  its own tree in §16.8. Miner verification at `4220e83` is
  explicitly not claimed against `569b09de` (§12.12) — correct
  form, keep.
- **Engine pin absent:** `6ea436e8` occurs 0 times in consolidated
  + §16. In the tree it is `TAU_LANG_REF` in
  `Dockerfile.standalone` / compose (full
  `6ea436e8d3113a7d90635b9d06113e5bc506176c`), i.e. the tau-lang
  checkout the standalone image builds — a Dockerfile build arg,
  not a submodule of this repo (no `.gitmodules` in the tree).
- **Parser pin absent:** `7623ab8d` occurs 0 times. It is the
  `external/parser` git submodule **inside tau-lang at the engine
  pin** (verified in the local tau-lang checkout at `6ea436e8…`:
  submodule `7623ab8ddc19aeb33e1918342092a6d7092c40c4`). It is not
  pinned by this repo's Dockerfile, which pins only `TAU_LANG_REF`;
  the parser pin is inherited transitively through the engine pin
  and moves only when the engine pin moves.
- So the attribution sentence the text owes: main tree
  `569b09de`; engine tau-lang `6ea436e8…` via `TAU_LANG_REF`;
  parser `7623ab8d…` as tau-lang's submodule at that ref; evidence
  heads as §16.8. No pin in the current text is misattributed; two
  are missing.
- Delay arithmetic: 32 blocks × 30 s = 960 s = 16.0 min exactly
  (span 930 s); 4 × 30 = 120 s = 2.0 min (span 90 s); 16 × 30 =
  480 s = 8.0 min; 8 × 30 = 240 s = 4.0 min; 782 × 30 = 23,460 s =
  6.52 h ("about 6.5 hours" correct); 128 × 2,880 = 368,640 exact.
  §16.4 meter arithmetic checks: 256 × 0.0579 = 14.82 s,
  256 × 0.09 = 23.04 s, 256 × 0.105 = 26.88 s (p95 basis
  0.105 s/step implied). Horizon: 208 weekly = 1,456 days ≈ 3.99
  years ("about 4 years" correct); 208 monthly = 17.33 years
  (§16.5 "about 17" correct). Insufficient-signal growth:
  4,096 × 365 × 83 B = 124,088,320 B/year exact at 83 B/signal.

## Proposed §16.10 wording (for the next announced update)

> ### 16.10 Debit matrix, representability, wall-clock regimes,
> screen reading, pins
>
> Debit by stage, one reading. Envelope hard rejects (expiry,
> sequence, signature, structural checks, malformed `fee_limit`),
> admission refusals, clause screen/guard refusals, and every
> payout refusal — install shape/lock/held/guard, remove
> shape/lock/held/guard, submitted and pull refusals at parse,
> no-rule, no-clause, not-due, meter, skip or refund verdict,
> malformed legs, already-settled, record/submitted/per-execution/
> period caps, max-total, held cover, and balance cover — debit
> nothing: no legs, no fee, no sequence consumed, no settlement id
> burned, and a refused pull leaves its period due. The fee stage
> runs after staging, so a fee above `fee_limit` or above the
> sender's post-legs balance rejects the whole transaction
> atomically with the same zero outcome. Accepted install pays one
> fee-query step (o9+o8) under `fee_limit` and consumes its
> sequence; accepted remove pays no fee — it is not a fee-bearing
> type — and consumes its sequence; accepted submitted/pull pays
> the presenter's fee and debits the owner's free balance or the
> held balance by the leg total; an arrival refusal leaves the
> credit whole and writes nothing, the crediting transaction paying
> its own per-transfer fee; clock paid/refund/skip/insufficient/
> missed are fee-free with no sequence, debiting owner or held
> only on paid/refund. Correction to section 1: remove does not
> pay main's fee. Correction to section 16.5: a skip verdict at
> the 512-record cap cannot be recorded and does not consume the
> due point; the rule is re-stepped every block for the rest of
> the period, like an insufficient rule but with no signal.
> Canonical state is a property of the apply path: hydration
> validates rule-id recompute only, and non-canonical rows
> (negative held/counters, bogus verdicts, duplicate keys, records
> past the cap) restore and root silently until they mismatch a
> peer or the next block. The 4,096 book cap is enforced at
> admission, not at apply; every scale bound in this text is an
> admitted-book bound until apply enforces it.
>
> Representability is disclosed, not guarded. Caps, `max_total`,
> presented gross, held, and balances have no upper bound at
> install, admission, or apply; staging checks leg totals in exact
> integer arithmetic against caps and cover and never truncates.
> Book-fact and gross feeds are unmasked: read at bv[24], a settled
> or held value above 16,777,215 is seen modulo 2^24, and clause
> arithmetic wraps modulo its declared width, so a pacing guard
> such as `i26 + i1 ≤ 150` can pass on wrapped arithmetic while
> node caps still bind the legs. Widths are clause-chosen: the
> screen requires one explicit width per stream, not bv[24] for
> the leg streams, so the 16,777,215 leg bound is a property of
> the evidence clause's typing, not of the node. o9 is
> governance-emitted (absent = fee model inactive; present =
> 0..2^63−1 or the step fails), `fee_limit` is 0..2^63−1 with
> absent = 0 and malformed a hard reject, and the clock path has
> no fee to represent. Smallest closures, not built: a declared
> bound on caps/gross, feed clamping or refusal above width,
> prescribed leg/feed widths in the screen, and staging refusal
> of unparseable outputs (today unparseable reads as 0).
>
> Wall clock is regime-dependent. The 30 s interval holds while
> the mempool is below threshold and for clock-caused idle wake
> blocks (at most 2,880/day); sustained mempool load seals faster,
> and a due retractable seals on a 2 s throttle with the sweep
> running in that block, so 2,880/day bounds clock-caused wakes,
> not sweep steps. An insufficient cohort holds the wake open one
> block per interval for the whole period — alone 2,880
> evaluations/day, in a full book 90/day/rule at 368,640
> attempts/day total — ending at funding, period roll, removal,
> or the 208-period horizon (pre-amendment rows unbounded).
> Retention is settlement-count based (512 records/keys, ≤ 209
> clock-family ids), not wall-clock: 512 weekly settlements is
> about 9.8 years, and the same cap can be reached in a busy day
> on the submitted/arrival paths. Delay is blocks; wall time is
> (blocks−1) intervals span, at most blocks intervals from due:
> full book 32 blocks = 930 s span / ≤ 960 s from due at 30 s,
> 62/64 s at 2 s. A4 retries=3 is 4 attempts, spanning 3 intervals
> if reached every block and 96 blocks (48 min idle) under full
> rotation, inside a daily period either way.
>
> Bounded means shape and counts: text 8,192 bytes / 32
> comparisons / depth 32, at most 4 staged legs, 512 records and
> keys, 128 + 128 clock-family evaluations per block, 4,096
> admitted owners. Engine work per step, clause build wall time,
> due-scan, and root recompute are measured, not bounded by the
> screens or the meter, until a deterministic work counter exists;
> the resident-text cap remains a proposal. Section 1's "three
> screens bound cost together" reads as shape only.
>
> Screen reading: a clause is exactly one `always ( body ).` unit;
> two wrappers joined by `||` are rejected, never read as
> alternatives. Inside the one wrapper a disjunction — of
> conjunctions or of single-output assignments — passes the screen
> as one logical clause, comparisons counted across alternatives,
> one width per stream across the body; staging reads the emitted
> leg values, and which satisfiable alternative the engine emits
> is not pinned. Bodies writing o29–o36 beside o20 file as payout
> clauses, but staging reads o20–o28 only. The written form the
> native engine returns for a surviving disjunctive body is not
> measured and not claimed.
>
> Pins: main `569b09de`; engine tau-lang
> `6ea436e8d3113a7d90635b9d06113e5bc506176c` via the standalone
> image's `TAU_LANG_REF`; parser
> `7623ab8ddc19aeb33e1918342092a6d7092c40c4` as tau-lang's
> `external/parser` submodule at that ref, inherited through the
> engine pin and not pinned by this repo's Dockerfile; evidence
> heads as section 16.8.

## Limits

Code-read plus scripted probes on the combined-tree copy; no native
engine run (module absent here), so bv wrap, solver choice among
disjunctive alternatives, native emitted form, and over-width feed
behaviour are stated from arithmetic/docs/screen code, not measured
on the engine. Apply-path debit outcomes are code-read from the
single apply function and its gating, not re-run live; fee figures
assume the shipped o9 typing. No code changed; closures named are
decisions for the maintainer-visible update, not folded in.

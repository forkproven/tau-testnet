# B01 index update 2 lab — A4 integration + idle-wake live run

Lab only, 2026-12-10. Nothing posted or pushed. Base: supplement-8
tree (`b01-supplement8-2026-12-10/tree`, copied before modifying;
the copy is `tree/` here, plus `tree/data/genesis.json` copied from
the R4 amended tree for the miner run — not part of the patch).
Sources read: supplement 9 post, consolidated design §3 + §12,
`b01-consolidation-audit-2026-12-10/` (REPORT, REPORT2,
idle-wake.patch), and the A4 records in
`b01-revision-runs-2026-12-10/r4/` (R4-DESIGN, both A4 patches,
later-fire v2 note). Interpreter `venv314` Python 3.14.9; loadavg
about 5–7 throughout, so wall times are contended-machine numbers.

**Verdict: A4 integrates into the supplement-8 tree safely, with
three stated adaptations (below), and the idle-wake patch runs
live. One real conflict found: the 208-period horizon refuses the
two calendar-flow regression tests that install end periods far
past 208 — regression is 41 passed, 3 skipped, 2 failed, both
failures exactly that refusal, nothing else.**

Deliverables in this directory: `a4-idlewake.patch` (445 lines,
4 files: `consensus/payouts.py`, `consensus/engine.py`,
`miner/service.py`, `commands/createblock.py`; apply-check clean
against a pristine supplement-8 copy, sha256
`18cc58778530eefa8d1a545f085d56844af159cc6c9df829dc5c599c08fe15ef`),
`probe_a4.py` with `probe-a4-before.out` / `probe-a4-after.out`,
`probe_idle_live.py` with `probe-idle-live.out`, `regression.out`,
`regression-miner.out`, and the integrated `tree/`. The idle-wake
miner/builder hunks are the consolidation audit's patch verbatim;
its `has_due_clock` hunk is in `payouts.py` as written there
(`idle-wake-miner-builder.patch` is that patch minus the payouts
hunk, kept for provenance).

## 1. A4 integration — what was adapted, and why

The R4 A4 patches were written against an older tree. Three
adaptations were required to integrate into supplement 8; each is
a deliberate, stated choice, not a silent change:

1. **`missed:` is ids-only, not two structured records.** R4's
   `settle_clock_missed` called `record_settlement` twice. In
   supplement 8 `record_settlement` writes a structured payment
   record and enforces the 512-record cap, so the R4 code as-is
   would write two `paid` records per refusal and fail at the cap.
   Integrated form, mirroring the insufficient signal exactly:
   `clock:<rule>:<period>` + `missed:<rule>:<period>` appended to
   settlements, no structured record, no record-cap slot, root-
   covered through the row leaf's settlements root, never pruned.
   Consequence stated plainly: the payee read shows nothing for a
   missed period and there is no Merkle inclusion proof for it
   (proofs cover payment records); it is verifiable from the
   settlements list under the book root, like the signal.
2. **`clock_retries: 0` keeps the supplement-8 rule id.** R4 put
   `clock_retries` in the id payload unconditionally, changing
   every triggered rule's id. Integrated form omits it from the id
   payload when 0 (present when 1–3), so a retries=0 rule has the
   byte-identical id before and after (measured:
   `69269d260f90462412514dbafdf53c129a045926152ccefea79b54022fb83185`
   both trees) and pre-A4 snapshot rows restore exactly.
   `clock_retries` is always present in the terms payload /
   snapshot row, so the book root does change (new fields are
   root-covered): +85 canonical bytes per snapshot row measured
   (634 → 719 B for the probe rule), about 348 KB at a full
   4,096-rule book.
3. **Pre-anchor install clamps to period 0.** R4 recorded
   `installed_period = -1` for an install one hour before the
   anchor (its own measurements show -1), making the last due
   period 207, and its horizon validation skipped negative
   install periods entirely — a rule installed long before its
   anchor could be born past its horizon. Integrated form:
   install period is `max(0, period_index_at(...))` in both
   validation and install, so pre-anchor and at-anchor installs
   get the same horizon, last due period `install + 208`.

Also tightened: `clock_retries` must be an int (bool rejected)
0–3 and requires the clock trigger. Everything else is R4 as
recorded: constants 208/3, state fields `installed_period` /
`clock_attempts` / `clock_attempts_period` in snapshot + row root,
install call site passes block timestamp, sweep refusal helper on
all four refusal paths (`stepped is None`, max-total overrun,
verdict-2 held leg, verdict-2 total > held).

## 2. A4 measured before/after (engine level, scripted legs)

`probe_a4.py` drives the real apply + sweep + book through the
`test_payout_triggers.Chain` harness; clause legs are scripted
(refusing leg 20,000 vs 10,000 cap; conforming leg 5,000), evals
counted per block. Same probe both trees.

Before (supplement 8): refusing due rule stepped **1 eval in each
of 3 period-0 blocks and again in period 1**, settlements `[]`
throughout, still due — re-stepped every block, as §12.7 states.
`end_period_index` 208 and 209 both **accepted**.

After (integrated):

| Scenario | Result (exact) |
|---|---|
| Refusing, retries 0 | Block 21: 1 eval, settlements `clock:0` + `missed:0`, records 0, fires 0, due cleared. Blocks 22–23: **0 evals**. Period 1 block: 1 eval, `clock:1` + `missed:1` — next due point intact, missed period never caught up |
| Insufficient then funded | Signal once (`insufficient:0`), still due, re-stepped while unfunded (1 eval/block), funded block settles late same period: record 1, fires 1, recipient +5,000. **Unchanged from before** |
| Retries = 2, always refusing | Exactly 3 evals in period 0 (attempts 1, 2, then `clock:0`+`missed:0`), 0 evals in the 4th period-0 block, fresh budget in period 1 (1 eval, attempts 1) |
| Insufficient ×2, then refusal, retries = 1 | Insufficient steps spend **no** retry budget (attempts 0 after both); first refusal spends the retry (attempts 1, still due, signal only); second refusal consumes: `insufficient:0` + `clock:0` + `missed:0` coexist; then 0 evals |
| Horizon validation | `end_period_index` 208 accepted, 209 refused: "end_period_index exceeds the install horizon cap (208 periods)". `clock_retries` -1 and 4 refused by name, 0 and 3 accepted |
| Horizon backstop | Installed pre-anchor (`installed_period` 0), max-fires end condition: period 208 still due (1 eval, `clock:208`+`missed:208`), period 209 **inert, 0 evals**, no settlement |
| Record cap 511 + refusal | Missed written, records stay **511**, due cleared, next block 0 evals — refusal consumes no record slot |
| Record cap 512 + conforming due | The cap refusal itself consumes the due point: `clock:0`+`missed:0`, records stay 512, fires 0, next block 0 evals (before A4 this re-stepped every block forever) |
| Record cap 511 + conforming | Settles as the 512th record, recipient +5,000 — the missed form does not eat the slot the firing needs |
| Book level | Missed: root changed, snapshot/restore root equal, payee read `[]`, due period 0 cleared / period 1 due; ids 72 B (`clock:`) + 73 B (`missed:`) = 145 B per missed period |
| Pre-A4 row restore | Row with A4 fields stripped restores, id recomputes, `installed_period` None — and period 209 is still due for such a row: **the backstop does not apply to pre-A4 installs**, stated limit |

Interactions, stated: refusal is judged before insufficient (a
leg over cap from an unfunded owner is a refusal and consumes;
insufficient is only the conforming-legs-but-unfunded class, as
in supplement 8). A no-clause / malformed due rule is
`stepped is None`, so it now consumes once per period instead of
re-stepping every block — the dormant cohort burden drops to one
attempt per period. The horizon also bounds the §12.2 growth
term for new installs: `missed:` and `insufficient:` ids are at
most one per period over at most 209 due periods from a period-0
install (418 missed-path ids, about 30 KB of ids per rule worst
case), so the unfunded-signal growth is no longer unbounded in
time — except for pre-A4 rows with `installed_period` None, and
except that the bound is in periods of the rule's own kind:
208 daily periods is about 7 months, 208 monthly periods about
17 years. The horizon is a due-point bound, not a wall-clock
bound, and the consolidated text must say so.

## 3. Idle-wake live run

`probe_idle_live.py`: real `SoleMiner` + `createblock` + SQLite
DB + block apply sweep on the integrated tree, empty mempool in
every scenario. Tau evaluation is scripted legs and
eligibility/BLS are stubbed exactly as
`tests/test_miner_retractable_wake.py` does; miner gate, builder
re-check, seal, persistence, and sweep are the tree's own code.
This is a single-node live run, not a two-node/server run, and
not a native-Tau clause evaluation — stated limits.

- **Funded due rule fires on an idle chain.** Daily rule due,
  balance 10,000, leg 5,000, mempool 0, ordinary interval 3,600 s
  (only the clock wake can seal): one `try_mine` sealed block 1
  in 0.161 s wall, sweep settled in that block — `clock:0`,
  1 record, fires 1, owner 10,000 → 5,000, recipient +5,000,
  mempool still 0. Second `try_mine`: no block (no longer due).
- **Not due seals nothing.** Anchor tomorrow: head stays 0,
  settlements `[]`.
- **Builder re-check both ways.** `create_block_from_mempool
  (wake_if_due=True)` with nothing due: refused, head 0. With a
  due rule: sealed, rule fired. The miner hint is not trusted.
- **Unfunded throttle, accelerated.** Wake interval 5 s (the
  throttle is `max_block_interval`), unfunded due rule
  (balance 100, leg 5,000), polling `try_mine` every 0.25 s for
  11 s: **3 blocks sealed, at 0.18 s, 5.44 s, 10.64 s** — spacing
  about 5.2–5.3 s (interval + poll/block time), not the 2 s scan
  cadence (which alone would have sealed about 6). One
  `insufficient:0` signal total, 0 records, recipient 0,
  mempool 0 throughout. No block flood.
- **Default 30 s gate exact.** Unfunded due rule, interval 30 s:
  first `try_mine` sealed block 1 with the signal; three
  immediate retries sealed nothing (head stays 1). Gate probe:
  `_clock_wake_allowed` false at 29 s since last wake, true at
  31 s; immediate second scan refused by the 2 s scan throttle.

Note: `_last_clock_wake` is stamped when the gate passes in
`_should_mine`, before eligibility/build, so a failed wake
attempt also throttles the next 30 s — the flood bound holds
either way; the cost is at most one interval of extra delay
after a failed attempt. With A4 integrated, a refusing rule
consumes its due point in the wake block and stops waking the
chain that period; the sustained wake load is the insufficient
cohort only, at most one wake block per interval (2,880/day at
30 s), as §12.1 states.

## 4. Regression

Seven payout/B01 files (`test_payouts.py`, `test_payouts_apply.py`,
`test_payout_triggers.py`, `test_payout_held_legs.py`,
`test_payout_fire_verdict.py`, `test_payout_calendar_vectors.py`,
`test_b01_owed_closers.py`) on the final integrated tree:
**41 passed, 3 skipped, 2 failed in 60.48 s** (`regression.out`),
against 43 passed, 3 skipped on supplement 8. Both failures are
`test_payout_calendar_vectors.py` flow tests installing
`end_period_index` far past install+208 (a 4,800-period monthly
horizon to Dec 2399 and a 300-period / 25-year dense drive);
install is now refused by name: "end_period_index exceeds the
install horizon cap (208 periods)". The calendar helper vectors
in the same file still pass. This is a genuine design conflict,
not a code defect: a 208-period life cap and a 25-year monthly
standing payment cannot both hold without reinstall. It needs a
maintainer-visible decision — keep the cap and re-scope those
flow tests to within-horizon schedules (calendar arithmetic
unchanged, helper vectors still cover Dec 2399), or scale the
cap by period kind. This lab does not silently edit the tests
to pass. Extra: `tests/test_miner_retractable_wake.py`
**12 passed** on the integrated tree (`regression-miner.out`) —
the retractable wake path is unregressed.

## 5. Proposed consolidated wording (replaces the separation notes)

For §3, replacing the tree-separation paragraph:

> Refusal, missed, retries, and horizon (amendment A4) are
> integrated in the same tree supplements 6–8 cite. A refused
> due step — malformed legs, a cap refusal including the
> 512-record cap, a max-total overrun, a malformed refund, or no
> clause — consumes the period's due point: `clock:<rule>:
> <period>` and `missed:<rule>:<period>` are written to the
> settlements list, root-covered, never pruned, with no
> structured record and no record-cap slot consumed, exactly as
> the insufficient signal is written; the payee read shows
> nothing for a missed period, and the missed period is never
> caught up — the next period's due point is intact. Retries are
> declared at install (`clock_retries`, default 0, max 3): a
> refusing rule is stepped at most 1 + `clock_retries` times in
> a period. Insufficient balance is a different class and is
> unchanged: it consumes neither the due point nor the retry
> budget, writes its signal once per period, and fires late
> when funded in the same period; a leg that is both over cap
> and unfunded is a refusal. Install caps the end horizon at
> 208 periods of the rule's own kind from its install period
> (installing before the anchor counts as period 0; 208
> accepted, 209 refused at install), and the clock is inert
> past install + 208 whatever end condition was declared, so
> `missed:` and `insufficient:` ids are bounded at one per
> period over at most 209 due periods. The bound is in periods,
> not wall time: 208 weekly periods is about 4 years, 208 daily
> periods about 7 months, 208 monthly periods about 17 years;
> a longer-lived payment reinstalls. Rules installed before
> this amendment carry no install period and are not
> horizon-bounded. Measured on the integrated tree: refusing
> rule stepped once, then 0 evaluations until the next period;
> retries=2 stepped exactly 3 times; insufficient-then-refusal
> preserved the retry budget; at 511 and at 512 records a
> refusal still consumed its due point and wrote no record.

For §12.1, replacing "not yet run live":

> The closure is integrated and run live on a single node
> (real miner, builder, database, and sweep; scripted clause
> evaluation, eligibility stubbed as in the retractable-wake
> tests): with an empty mempool a funded due rule sealed one
> wake block and fired in it (recipient +5,000, mempool 0
> throughout); a not-due rule sealed nothing; the builder
> re-check refused an empty block with nothing due and sealed
> with a due rule, miner hint bypassed both ways; an unfunded
> due rule polled every 0.25 s at a 5 s wake interval sealed
> 3 blocks in 11 s (0.18 s, 5.44 s, 10.64 s), one insufficient
> signal total; at the default 30 s interval the first wake
> sealed and immediate retries sealed nothing, gate closed at
> 29 s and open at 31 s, scan throttle 2 s verified. A refusing
> rule now consumes its due point in the wake block (section 3)
> and stops waking the chain that period; the sustained wake
> load is the insufficient cohort, at most one wake block per
> interval. Not claimed: a two-node run, native clause
> evaluation in the wake block, or proposer-eligibility
> behaviour beyond the existing gate.

For §12.7 / §12.9, the refusal sentences become: refusal
consumes with a `missed:` id and bounded declared retries in the
cited tree (no second tree); refusal `F` burdens only that
period's first rotation, at most 1 + `clock_retries` attempts;
the first-rotation formula `ceil((N+F+1)/128)` is unchanged.
And the regression line must change wherever it appears:
41 passed, 3 skipped, 2 calendar-flow failures by horizon
refusal, decision stated — not 43 passed.

## 6. Limits

- Engine probe legs are scripted, not native Tau evaluation;
  A4's native-evaluation numbers remain the R4 records. The
  sweep/book/miner/builder code paths measured here are the
  integrated tree's own.
- Idle live run is single-node with stubbed eligibility/BLS and
  scripted legs; no follower parity, no gossip, no native
  clause build in the wake block.
- Pre-A4 rows are not horizon-bounded (measured); bounding them
  would need a migration decision.
- The 2 regression failures are unresolved by design choice,
  above; everything else in the seven files passes.
- Root changes for every rule (new root-covered fields), so
  state hashes differ from supplement 8 by construction;
  retries=0 rule ids and pre-A4 row restore are preserved.

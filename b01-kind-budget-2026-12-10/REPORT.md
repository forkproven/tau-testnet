# KIOWAY3 closure — kind guard, comparison definition, block budget, resident slot, defer/terminal

Lab only, tree copy of p2-569-publish (base 569b09de). Nothing posted/pushed.
Probe: `probe.py`, outputs `probe-before.out` / `probe-after.out`.
Patch: `fix.patch` (tau_defs.py + consensus/engine.py, 59 lines).

## 1. Latent kind 12/13 guard — CLOSED, measured

Before (probe): `kind_target(12) = kind_target(13) = (0, 'accept')`,
indistinguishable from kind 3 (real accept-offer); a parked entry with
kind 12 or 13 fed to `_write_rule_change` (extracted function, stubbed
lifecycle) took the offer-accept path: `'the offer is no longer open'`.
`escape_eligible(12/13) = True` only by derivation from target 0.

Closure (smallest explicit):
- `kind_target(12) = (0, "install")`, `kind_target(13) = (0, "remove")`.
  Target stays 0 — judged at level 0 like a policy change, stated in
  the docstring; the ops are named so no table consumer can read them
  as an acceptance. Target is not null: the guard evaluation needs a
  level, and 0 is that level.
- `escape_eligible` explicit for 12/13: True (target 0, same rule as
  policy change). They are never parked requests, so no escape delay
  applies in practice; the table value is now stated, not derived.
- `_write_rule_change` refuses kinds 12/13 at entry:
  `"kind 12 is not a parked rule-change request"` — a parked entry
  carrying these kinds can never be written as offer-accept or
  anything else at release.

After (same probe): install/remove ops distinct, parked 12/13 refused
explicitly, parked kind 3 unchanged (`'the offer is no longer open'`).
Only consumers of `kind_target` in tree: engine.py:519 and
`is_authority_set_kind` (op == "set", unaffected). py_compile clean.

Regression honesty: the publish tree is a partial subset —
`pytest tests/test_payouts.py` fails collection on missing
`consensus.serialization`, pre-existing and identical before/after
(not caused by this patch). Full payout regression (43 passed in
supplements 4–6) must be re-run on the full tree before posting;
the change touches no payout path, only the kind table + parked-write
entry.

## 2. clause_comparison_count definition — stated, probed

The 32 limit is `MAX_CLAUSE_COMPARISONS` over main's own
`clause_comparison_count` (rule_offers.py): regex
`!=|<=|>=|(?<![-<])>|<(?!-)|=` over the `#`-comment-stripped body.
Every operator counts, including output assignment; `==` and `<<`
count twice. Probe: `o5 = 1.` = 1; `o5 = i1 > 0.` = 2;
`o5 = i1 == i2.` = 3; `o5 = i1 << 2.` = 3; comment line stripped
(`# o5 = i1 > 0.` + `o5 = 1.` = 1). A 31-condition body counts 32
(31 conditions + 1 assignment) and passes the screen exactly at the
limit. No separate condition-only bound is claimed; depth =
`clause_paren_depth` ≤ 32, bytes = admission text bytes. Screen cost
measured: 1,000 worst-case screens = 0.079–0.087 s (~0.08 ms each) —
the screen is not the flood cost; the build is (see §4).

## 3. Additive worst-case one-block budget — named

At defaults, one block can contain all of these at once; they add:

| Component | Bound | Posted measure |
|---|---|---|
| Clock sweep steps | 128/block (MAX_CLOCK_STEPS_PER_BLOCK) | worst metered block 7.41 s; eval 0.09 s/step at 2 resident texts (supp. 6) |
| Rule-change releases | ≤8/block (MAX_RULE_CHANGE_RELEASES_PER_BLOCK), each may screen+build a clause | build cost per clause, §4 |
| Rule txs in loop | max_rule_txs_per_block, default 8, governance-raisable to 1024 | per-tx guard/fee-query step |
| Payout txs in loop | bounded by block tx capacity, each: 1 fee-query step + guard evaluation | fee capped by signed fee_limit, presenter-paid |
| Arrival/submitted steps | in loop, per tx | drain settle block 4.60–7.33 s at 64 (supp. 3) |

Outside this sum, stated plainly: governance raising
max_rule_txs_per_block above 8 (up to 1024) scales the loop rows;
ordinary transfer/policy work; resident rebuild after restart
(812.8 s replay of 16 clauses, revision §5 — a restart cost, not a
per-block cost, and the reason for the 2-text cap); admission replay
(60 s budget, aborting ~200, supp. 3) is mempool-side, not block
apply. Worst-case block ≠ 7.41 s; 7.41 s is the sweep row alone.

## 4. Resident cap 2 texts — slot consumption and build flood

Cap is still a proposal (supp. 2, lifecycle supp. 5). Stated now:
- Slot consumed from install, not first step: an installed rule
  using a text occupies its slot; compose/seed is paid at
  accept/install (engine.py seed in the same transaction), so a
  never-stepping rule still holds slot + build.
- Failed install consumes no slot (no installed rule), but its build
  was already paid. Who bears it: the presenter — payout txs are
  transfer-less and charged by the fee-query step under the signed
  fee_limit (supp. 5 §3.1); the node-side cost is one screen
  (~0.08 ms measured) + one clause build per attempt, bounded per
  block by the loop rows in §3 (rule txs default 8, releases ≤8).
  A build-flood is therefore priced per attempt and capped per
  block; it cannot consume slots.
- Identical text already resident: shares the slot and is not
  rebuilt — the resident unit exists; only the per-owner seed unit
  (supp. 1 A5 guard composition) still runs per owner.

## 5. Order, same-block step, defer vs terminal

Order in code, now stated: transaction loop (arrival/submitted
settle here) → rule-change release sweep (≤8) → block-end clock
sweep (≤128). A rule installed in this block's loop can step in the
same block's clock sweep if its period is due (book read after the
loop; only the current period is due). That is the behaviour; it is
not "no step in install block".

| Exhaustion | Kind | Consequence |
|---|---|---|
| Clock meter 128 full | defer | cursor persists, ceil(N/128) blocks, never skipped (supp. 6) |
| Release cap 8 full | defer | ready requests wait, lowest id first; expiry can still close window |
| Resident cap 2 texts full | terminal refusal at install | fail-closed, named; retry after a slot frees (supp. 5) |
| Book 4,096 full | terminal refusal, new owner | no eviction/expiry; owners must remove (supp. 5/6) |
| Admission 60 s timeout | terminal per attempt | manual retry; wall measured supp. 3 |
| Submitted cap 512/rule | terminal refusal | fail-closed, named (supp. 4) |
| Parked kind 12/13 | terminal refusal at release | new explicit guard, §1 |

## Verdict

Supplement 7 worthy: one latent functional guard closed+measured,
plus four statement completions (comparison definition, additive
budget + remainder, slot/build-flood pricing, order + defer/terminal
table) from existing constants and posted measures. Limits: probe
extracts `_write_rule_change` with stubbed lifecycle (publish tree
is partial; full-tree regression re-run owed before posting);
budget rows reuse posted measures, no new live block run; resident
cap remains a proposal.

## Addendum — full-tree regression (supplement 7 preparation)

The seven payout/B01 test files (`test_payouts.py`,
`test_payouts_apply.py`, `test_payout_triggers.py`,
`test_payout_held_legs.py`, `test_payout_fire_verdict.py`,
`test_payout_calendar_vectors.py`, `test_b01_owed_closers.py`) were
re-run on the full supplement-6 tree with the explicit parked-kind
guard applied: **43 passed, 3 skipped** (42.39 s,
`regression-full-tree.out`), identical count to supplements 4–6.

Numbering note, stated plainly: on the rebased 569 base the payout
kinds are 12/13 (above `RULE_CHANGE_KIND_MAX = 11`, authority chain
owns 7/8) and `fix.patch` also renames the `kind_target` ops to
install/remove with explicit `escape_eligible`. On the full
supplement-6 tree the same named constants are 7/8 and there is no
`kind_target` table; `fix-full-tree.patch` is the same entry guard
written against the named constants, probed directly: parked kind 7
and kind 8 both refused "kind N is not a parked rule-change
request". The guard is identical in behaviour on both bases; only
the numbering and the table rename differ.

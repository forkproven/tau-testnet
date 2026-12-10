# Replace-install over held > 0 — measured, closed

Lab only, 2026-12-10. Nothing posted, nothing pushed, prior evidence
untouched. Probe `probe.py` at **engine level** (real `apply_block`,
scripted evaluator, harness reused from `tests/test_payouts_apply.py`),
run before (`probe-before.out`, on the supplement-4 tree
`b01-submitted-paysonce-2026-12-10/tree`) and after
(`probe-after.out`, on `tree/` = that tree + this fix). Patch:
`fix.patch`, 1 file (`consensus/engine.py`), 15 added lines, no new
state field. The patch also applies cleanly (dry-run, offset only)
to the canonical rebased-569 engine (`p2-569-publish`, head
`4cf1d00f`), where the defect site is identical: install gates were
lock-consent + guard only, removal alone checked held.

## Defect measured before the fix

Scenario: owner installs a rule, a submitted execution settles one
leg of 300 into the rule's held balance (recipient index 255;
owner balance 10,000 → 9,700, held = 300), then the owner
replace-installs a fresh rule (new rule id, wider period cap).

- **Before:** the whole block raised
  `BlockchainBug: Supply not conserved applying block #22:
  parent_total=10000 minted=0 post_total=9700`. The replacement
  created fresh state with held = 0; the 300 held vanished from
  the supply sum, short by exactly the held amount. Not a clean
  tx refusal — a block-level failure, the twin of the removal
  defect fixed earlier at removal's site only.
- Control, removal over the same held = 300: clean refusal,
  "the rule holds a balance; removal is refused while it holds
  funds", held intact. The two exit paths disagreed.
- This touched a posted promise: supplement 4's exit for the
  512 submitted cap is reinstall, and an owner with held > 0
  taking that exit hit this.

Admission note (code-read): `validate_payout_install_payload`
screens shape, signer, book-full, and the rule-change guard; it
does not check held — same as removal admission. Apply is the
authoritative site for both.

## Fix (smallest consistent change)

In the install branch, before the lock-consent check: if an
existing rule for the owner holds > 0, refuse with the removal
wording adapted — "the installed rule holds a balance;
replacement is refused while it holds funds" — receipt reason
`payout_not_installed`, tx not accepted, block applies. The
refusal is unconditional: destination consent cannot cure held
funds vanishing, so it precedes the lock path. No state field, no
admission change (mirrors removal).

## Measured after the fix (same probe)

1. Replace over held = 300: block applies, tx refused with the
   reason above, held still 300, installed rule id unchanged,
   owner balance 9,700.
2. Removal control unchanged: refused, held 300.
3. Replace with held = 0: accepted, new rule id installed —
   the ordinary reinstall path is untouched.
4. Draw held to zero (held-source execution, 300 to recipient,
   held = 0), then replace-install: accepted. The supplement-4
   reinstall exit works once funds are out; while funds are in,
   it refuses loudly instead of breaking the block.

Regression: the seven payout/B01 test files (`test_payouts.py`,
`test_payouts_apply.py`, `test_payout_triggers.py`,
`test_payout_held_legs.py`, `test_payout_fire_verdict.py`,
`test_payout_calendar_vectors.py`, `test_b01_owed_closers.py`) —
**43 passed, 3 skipped**, identical on the pristine
(supplement-4) tree and the patched tree.

## Statement bundle for the same supplement (audit remainder)

Verified against the canonical 569 tree / posted texts; these are
statement gaps, not code changes, except where noted:

1. **Fee-query map.** Signed payout interactions are transfer-less
   user txs charged by main's one fee-query step
   (`consensus/engine.py:3913`): i1 = 0, i2 = sender's parent
   balance, i3 = i4 = 0, i16 only while the cooldown stream is
   active, i5 = timestamp, i12 = sender; sender custom inputs
   merge last. Custom input can therefore move only the
   presenter's own fee, debited from the presenter and capped by
   the signed `fee_limit`; no owner held/reserve is on that path,
   and canonical inputs cannot be overwritten (reserved operation
   keys). The payout evaluation map stays {i1,i2,i3,i5,i12,
   i26–i32} with no custom input, as already posted.
2. **Activation conditionality.** `COOLDOWN_STREAM_ACTIVE = False`
   in this tree; i16 is fed (transfer + fee-query) only when
   active. Approval slots i18–i25: transfer path feeds zero/overlay
   only when active, not fed when inactive; fee-query never feeds
   slots; payout evaluation never feeds i16 or i18–i25 in either
   activation state, so a clause reading them reads an unfed
   stream deterministically on every node. Install/remove guards
   use main's guard path with its zero-feed of i18–i25 unchanged.
3. **Kind allocation.** Payout install/remove are rule-change
   kinds **12/13**, above main's `RULE_CHANGE_KIND_MAX = 11`
   (2×4+3) in the canonical 569 tree, handled before the 1..11
   range check — no authority kind is aliased. (The older lab
   tree used 7/8; the rebased tree is the posted one.) Other
   allocations checked clean in the audit: o24/o29, leg family
   o20–o37, book facts i26–i32, held leg index 255, settlement
   key prefixes.
4. **Held stranded + deadline.** Removal and now replacement both
   refuse while held > 0; exits are the clause's own verdict-2
   refund clock or held-source draw. A rule without a clock need
   not carry an end condition, and a clause that never draws
   locks held for the rule's life. The 52-weekly-period
   refund-to-origin deadline in supplement 1 decision 5 is a
   **proposal, not implemented** — state that shape plainly.
5. **Book-full lockout.** `MAX_PAYOUT_RULES = 4096`; admission
   refuses a new owner at a full book (`PAYOUT_BOOK_FULL`).
   Non-due rules have no mandatory end condition, expiry, rent,
   or eviction, so 4,096 inert rules lock out new registrations
   until their owners remove them. The cap was posted; the
   lockout consequence was not.
6. **Resident-cap lifecycle.** Supplement 2 proposes an aggregate
   cap of 2 distinct resident clause texts but does not state
   what frees a slot. Proposed statement: a text occupies a slot
   while at least one installed rule uses it; replacing/removing
   the last rule using a text frees the slot; identical texts
   share one slot; a third distinct text is refused at install
   (fail-closed, named) until a slot frees. No expiry — first
   two texts can hold slots indefinitely, stated as the price of
   the aggregate bound, maintainer's call.

## Trade-offs and honest limits

- An owner with held > 0 cannot replace terms until held is
  drawn/refunded to zero — same constraint removal already
  imposed, now symmetric. No funds move on refusal.
- Probe is engine-level with a scripted evaluator on one tree,
  not a live two-node run; the refusal is a pure function of
  book state at apply, parity by construction.
- Statement items 1–3, 5 are code-read against the canonical
  tree (line refs in `KIOWAY2-GAP-AUDIT-2026-12-10.md`); item 6
  is a proposed lifecycle for a proposed cap, not implemented
  behaviour. Item 4's deadline remains unimplemented.

## Verdict: supplement 5 worthy

Yes. One functional defect touching a posted exit promise,
measured at block level and closed with a 15-line refusal,
plus six statement completions that close every remaining
audit point with our own evidence. Post as one supplement:
defect + closure first, statement bundle second, limits plain.

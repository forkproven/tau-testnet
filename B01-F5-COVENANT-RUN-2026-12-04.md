# B01 F5 run — the covenant amendment (§6A) implemented and measured

Date: 2026-12-04 (run 21:47–22:05 WIB). Status: **complete — 9 of
9 new tests passed, 0 failed, 15.27 s** (pytest). Regression over
the F2/F3/F4 evidence family (19 files, identical list before and
after): **249 passed before, 249 passed after, 0 failed either
time** (416.98 s / 513.83 s). Harness:
`b01-f2f3-run/tree/tests/test_b01_f5_covenant.py`. Raw facts:
`b01-f2f3-run/f5-facts.jsonl` (28 JSON lines). Amendment text:
`strategy-drafts/b01-covenant-amendment.md` (draft, not posted).
Nothing in this run was posted anywhere.

## The question

The gap audit's two OPEN items (D-17/D-18) share one root: #35's
binding route is not implemented on the revised map — F4 measured
no lock, no destination signature in the change/removal path, and
no expiry a route can carry. This run implements the amendment
that closes them (draft §6A: a rule may be installed locked; a
locked rule must carry an expiry; while locked and unexpired,
change/removal by the owner alone is refused — admitted only with
the destination's signature, or after expiry), plus the
independent code fix F4d owed: `payout_rule_remove` now refuses
gracefully while the rule's held balance is > 0.

## Run setup

Identical to the F2/F3/F4 runs: same tree
(`b01-f2f3-run/tree`, copy of the published revision snapshot,
branch `b01-revision-2026-12-02`), same interpreter (pinned
tau-lang 6ea436e8), same genesis files, same python
(`~/workspace/audit-tau/venv314/bin/python`). Signed transactions
applied as blocks through the production apply path over the
real interpreter (Stage B Chain idiom); clauses registered
through the production offer lifecycle. Keys: S = ALICE (seed
11111, route owner), B = BOB (44444, payer/offerer), C = CAROL
(55555, destination, recipient index 0), DAVE (77777, stranger),
EVE (88888). Weekly periods anchored 2026-11-25 00:00 UTC.

## What was implemented (exact files)

- `consensus/payouts.py` — `PayoutTerms.locked`; `compute_rule_id`
  (the lock enters the id only when set — see "no id moved"
  below); `validate_payout_shape` (a locked rule must declare
  exactly one end condition; a locked rule without the clock
  trigger expires by period, so its expiry must be
  `end_period_index`; an end condition on an unlocked non-clock
  rule is refused exactly as before); `lock_in_force(terms, ts,
  fires, total_spent)`; the `locked` field in `_terms_payload`,
  `PayoutBook.restore` and `parse_payout_install`;
  `parse_destination_signature`.
- `consensus/tx_signing.py` — the install preimage signs `locked`
  when the field is present (the file's own `expire_at_height`
  pattern: an install written before locks existed keeps its
  preimage bytes); `destination_consent_message` /
  `verify_destination_consent`: a BLS signature, verified with
  the same primitive as transaction signatures, over a dedicated
  preimage naming the network, the owner, the installed rule id,
  the action (`remove` / `replace`), and for a change the
  replacement's rule id. The destination is the installed rule's
  first declared recipient (`recipients[0]`). The consent field
  rides outside the owner's preimage on both transaction types;
  the two signatures verify independently.
- `consensus/engine.py` — install branch: before the rule-change
  guard, if the installed rule's lock is in force, the install is
  refused (`payout_not_installed`, "the installed rule is locked;
  changing it needs the destination's signature") unless the
  transaction carries a verifying destination consent for this
  replacement. Remove branch: after the rule-id match, a remove
  is refused while `held > 0` ("the rule holds a balance; removal
  is refused while it holds funds"), and while the lock is in
  force it is refused without a verifying destination consent
  ("the rule is locked; removal needs the destination's
  signature"). Both refusals are receipt-level: the block
  applies, the rule stands.
- `tests/test_b01_f5_covenant.py` — new harness (below).
- `tests/test_b01_f4_route_binding.py` — ONE pre-existing test
  updated: F4d (see "the F4d change", called out, not silent).

No pre-amendment rule id moved: `compute_rule_id` adds the
`locked` key only when the flag is set, so every rule written
before the amendment recomputes byte-identically. Verified
against the F4 record's three published ids — the F4a route
`f4475ba4…`, the F4a2 plain rule `cf1f219d…`, the F4f clock rule
`4209aa54…` all recompute exactly under the amended code. The
locked route of this run and its unlocked twin (same money
terms, same end) are different rules: `abc2df66…` vs `a31c99e9…`.

## F5a — Consent signature facts; the locked route installs and fires

Pure facts (no chain): CAROL's consent over (ALICE, locked rule
id, `remove`) verifies against CAROL's key. The same bytes signed
by EVE do not verify; CAROL's remove-consent does not verify as a
`replace` consent, nor against the unlocked twin's rule id; an
empty signature does not verify. The consent names one key, one
rule, one action (and, for a change, one replacement — F5e).

On chain: the locked route (arrival trigger, `locked`,
`end_period_index = 2`, recipients [CAROL, ALICE], rule
`abc2df66…`) installs, and a 1,000 credit settles exactly as an
unlocked route's does — CAROL **+200**, ALICE **+800**,
settlement `arrival:f5a-credit-1`. The lock gates change and
removal, never settlement.

## F5b — A locked route without an expiry is refused at install

Four installs, all refused (`payout_not_installed`, no rule in
the book): locked with **no** end condition ("a locked rule must
declare exactly one end condition (its lock expiry)"); locked
with `max_fires = 3` as the end ("a locked rule without the clock
trigger expires by period: end_period_index is required");
locked with **two** end conditions (`end_period_index` +
`max_total` — the exactly-one refusal); locked with
`end_period_index = -1` (the pre-existing non-negativity
refusal). Expiry is mandatory for a locked route, in the one
spelling a route can carry.

## F5c — While locked, the owner alone can neither remove nor re-point

Locked route as in F5a; baseline credit settles (CAROL +200).

1. Owner remove, correct rule id, **no consent**: refused —
   `payout_not_removed`, "the rule is locked; removal needs the
   destination's signature". Rule present.
2. Owner remove carrying a consent signed by **EVE** (not the
   destination): refused, identically. Rule present.
3. Owner re-point (install naming EVE as destination), no
   consent: refused — `payout_not_installed`, "the installed rule
   is locked; changing it needs the destination's signature".
   The book still holds rule `abc2df66…`.

After all three, a credit settles to the ORIGINAL destination:
CAROL **+200**, EVE **+0**, settlements
[`arrival:f5c-credit-baseline`, `arrival:f5c-credit-after-attempts`].

## F5d — A destination-signed remove is admitted

The owner's remove carrying CAROL's consent for (ALICE,
`abc2df66…`, `remove`) is **accepted**: log "Payout rule removed:
abc2df66…", book size 0. An arrival afterwards lands whole —
ALICE **+1,000**, CAROL +0, payout events [] — as if no route
had ever existed (the F4c-6 shape, now reached through the
covenant path).

## F5e — A destination-signed change is admitted, bound to the replacement

1. CAROL's consent naming a DIFFERENT replacement's rule id
   (the [DAVE, ALICE] shape) attached to the [EVE, ALICE]
   install: refused (`payout_not_installed`); the book still
   holds `abc2df66…`. A consent is worth only the replacement
   it names.
2. CAROL's consent naming THIS replacement's id (`ae57f166…` —
   the same id F4b measured for the [EVE, ALICE] shape):
   **accepted**, the book holds `ae57f166…` with fresh state.
   The next credit pays EVE **+200**, CAROL +0, settlement
   `arrival:f5e-credit-v2`.

## F5f — Expiry releases the lock

ALICE's locked route with `end_period_index = 0` (weekly, anchor
25 Nov 2026):

- It fires inside the bound: a 30 Nov credit pays CAROL +200 —
  the lock never stops firing.
- Owner-alone remove on 1 Dec (still period 0): **refused**
  (`payout_not_removed`, the lock reason). Rule present.
- Owner-alone remove on 3 Dec (period 1, past the bound):
  **accepted** — "Payout rule removed: 93174c27…", book size 0.
  No consent anywhere in the test.

EVE's locked route, same expiry: installed 30 Nov; on 3 Dec the
owner re-points it alone (recipients [ALICE, EVE], no consent) —
**accepted**, and the next credit pays ALICE **+200**, CAROL +0.
Expiry releases the lock for change as for removal; the route
itself is the owner's to end from that period on.

## F5g — Remove with held > 0 now refuses gracefully (the F4d fix)

F4d's exact scenario: the composition rule (id `8db19549…` —
unchanged by the amendment), a 2,000 credit splitting ALICE
+1,400 free / CAROL +200 / **held 400** (accounts sum 109,600 of
110,000). The owner's remove, correct rule id:

- **Before the fix (F4, measured):** the block apply RAISED
  `BlockchainBug: Supply not conserved applying block #22:
  parent_total=110000 minted=0 post_total=109600`; the block did
  not apply at all.
- **Now:** the block **applies**; the remove is refused in its
  receipt — `payout_not_removed`, "the rule holds a balance;
  removal is refused while it holds funds". The rule is intact
  (held 400, settlements [`arrival:f5g-credit-1`]) and still
  routes: a second 2,000 credit settles the same way (ALICE
  +1,400, CAROL +200, held **800**).

## F5h — Consent does not override the held refusal

A LOCKED composition rule (recipients [ALICE, CAROL], so the
destination — the first declared recipient — is ALICE herself;
rule `80268d03…`, `end_period_index = 5`) holding 400 after a
2,000 credit. The remove carries a verifying destination
consent (ALICE's second signature, as destination). It is still
**refused** — `payout_not_removed`, the held reason — and the
block applies with the rule intact (held 400). The consent
answers the lock; it does not answer the supply invariant, and
the check order (held before lock) makes that structural.

## F5i — The lock on the clock form

A locked clock rule (`due`, `locked`, `end_period_index = 0`,
rule `bcc210c7…`): the install block (period 0) fires once —
CAROL **+500**, settlement `clock:bcc210c7…:0`, fires 1. An
owner-alone remove inside period 0 (1 Dec) is **refused** (the
lock reason). Past the end (3 Dec, period 1) the owner removes
alone — **accepted**, book empty. On this form the clock's
already-mandatory end condition is the lock's expiry; no second
end is declared or needed.

## Defect / fix section

- **Fixed (from F4 finding 2):** remove-with-held. The refusal
  now sits in the remove branch of block apply, before the book
  row is ever deleted, in the same receipt style as the
  execution refusals. Measured before/after pair: F4d's
  BlockchainBug (block fails, `post_total=109600`) vs F5g's
  graceful refusal (block applies, held intact at 400, then
  800). No other behaviour of the remove path changed: F4c's
  four removal facts (destination-signed, forged-sender,
  wrong-id, owner) re-ran green inside the regression.
- **Closed by implementation (gap audit D-17/D-18):** the
  covenant. The three elements F4 recorded as absent now exist
  and are measured: a lock flag in the signed terms and the rule
  id; a destination signature in the change and removal paths;
  a mandatory expiry for locked rules, with the lock releasing
  at expiry.
- **The F4d change (called out, per the run's terms):**
  `tests/test_b01_f4_route_binding.py::test_f4d_removal_with_held_balance`
  encoded the OLD behaviour unconditionally — it asserted the
  BlockchainBug. That assertion cannot survive the fix it
  demanded, so the test now asserts the amended behaviour (the
  block applies; `payout_not_removed`; held 400 intact; held
  grows to 800), with the before-behaviour stated in the test's
  comments and in the file header, and the fact case renamed
  `F4d-remove-with-held-refused`. Its unused `BlockchainBug`
  import was removed. NO other F4 assertion was touched: F4a,
  F4a2, F4b, F4c, F4e, F4f all encode behaviour of UNLOCKED
  rules (or of the shape layer for unlocked rules) and passed
  unchanged — including F4e's refusal of an end condition on an
  unlocked route and F4b's unilateral re-point of an unlocked
  route, which the amendment deliberately leaves exactly as
  measured.
- **Signature scope, decided:** the amendment folds the `locked`
  flag itself into the install's signing preimage (when present)
  — a locked install's owner signature now authenticates the
  lock, answering the F4a2 observation for the one flag this
  amendment adds. The trigger flags (`due`, `on_arrival`) and
  end conditions remain outside the preimage, exactly as F4a2
  measured; widening that is a separate decision, not folded in
  silently.
- **Admission layer, stated precisely:** the locked-shape
  refusals (F5b's four) also hold at mempool admission, because
  admission parses the same terms through the same
  `validate_payout_shape`. The state-dependent checks (consent,
  held) sit at block apply only: the admission read model
  (`payout_rules_v1`, via the facade) does not persist the
  trigger, lock or held fields — it cannot screen held today
  either — so a consent-less remove of a locked rule passes
  mempool admission and is refused at apply, like other
  apply-layer conditions. Extending that table additively (the
  `grants_v1` cap-group pattern in db.py) is the named
  follow-on; it was not folded into this run.

## Regression

Identical 19-file list, run before the first code edit and
after the last: the F2 harness, the 16 F3 supporting files, the
F4 harness, and `test_apply_signatures.py`.

- Before: **249 passed, 0 failed** (416.98 s).
- After: **249 passed, 0 failed** (513.83 s).
- Standalone re-runs after the change: F5 harness **9 passed**
  (15.27 s); F4 harness **7 passed** (11.77 s, inside the 249
  above as well).

Every previously green check stayed green. The only changed
expectation in the whole set is F4d's, documented above.

## Still unproven

- **Live-node form.** Everything above is the production apply
  path in the harness, as in F2/F3/F4. The `sendtx` form of a
  consent-carrying remove or install was not run against a live
  node process; the consent is verified at apply from the
  transaction dict, which is the same dict sendtx admits, but
  the parity is read, not run (the same open cell as D-06).
- **Restart persistence of locked rules.** The in-memory book
  round-trips the lock (`snapshot_rows` → `PayoutBook.restore`,
  id-validated, covered by the persistence suite in the
  regression). The DB read model (`payout_rules_v1`) does not
  carry the trigger/lock/held columns — pre-existing for the
  trigger fields as well — so a node restart through that table
  is unmeasured for locked rules, as it already was for
  triggered ones.
- **Same-block sequences.** The install lock check reads the
  book as the block opens (the pending-install mechanism), so
  two payout transactions for one owner in a single block see
  the pre-block rule — the same property the rule-change guard
  already has. Not separately measured.
- **The destination when the owner is the first recipient.**
  F5h's shape makes the destination the owner herself, and the
  consent is then her second signature over a different
  preimage. Mechanical and measured; whether a deployment
  should forbid `recipients[0] == owner` on a locked rule is a
  policy question the amendment text does not take.
- **Drawing held to zero, then removing.** Still not re-run
  end-to-end (carried from F4's list): F5g/F5h measure the
  refusal at held 400; the zero-crossing sequence (sweep the
  held balance out, then remove) is unchanged code on the
  success path — F4c's held-0 remove — but the two were not
  chained in one run.

## Reproduce

```
cd ~/workspace/audit-tau/b01-f2f3-run/tree
~/workspace/audit-tau/venv314/bin/python -m pytest tests/test_b01_f5_covenant.py -v
# 9 passed in ~15 s; facts appended to ../f5-facts.jsonl
~/workspace/audit-tau/venv314/bin/python -m pytest tests/test_b01_f4_route_binding.py -q
# 7 passed (F4d asserts the amended behaviour; see the record)
```

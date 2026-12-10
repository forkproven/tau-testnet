# B01 payment-proof RPC exposure — measured

Lab only, 2026-12-11. Nothing posted, nothing pushed. Tree:
`b01-index-update2-2026-12-10/tree-combined` (the DB round-trip fix
already in it is untouched), interpreter `venv314-twonode/bin/python`
(3.14.9). Patch: `fix.patch` (5 files, relative to the tree before
this task; verified to apply cleanly to the pre-task files and
reproduce the tree byte-for-byte). Probe: `probe.py` → `probe.out`
(all checks asserted). New tests:
`tests/test_payout_payment_proof_rpc.py` (5). Regression:
`regression.out`.

Verdict in one line: **an external payee can now fetch one
payment's inclusion bundle from a node — `getpayouts <owner> proof
<settlement_id>` — byte-identical to the book API's bundle,
verifiable offline after removal, in the same expensive rate-limit
tier as the page read, with an enforced 8,192-byte answer bound
(worst legitimate shape measured 5,368 B) and named errors for a
missing record and for a removed rule.**

## 1. The read

Parameter choice: owner + settlement id, because that is what the
payee read already names — every `payments_received` entry carries
`payer` and `settlement_id`, so the fetch needs nothing the payee
does not already hold. (Rule/record index would make the payee
track positions that shift meaning across replacement; the
settlement id is the pays-once key and is stable.) It is a
sub-form of the existing command, not a new command, so it sits in
the expensive tier by construction (`server._EXPENSIVE_COMMANDS`
already holds `getpayouts`; burst 2, refill 0.5/s, concurrency 2 —
probe: 2 of 12 instant calls allowed). That tier is earned:
serving a proof restores the whole persisted book, exactly the
full-book work the page read is metered for.

```
getpayouts <owner_pubkey> proof <settlement_id>
→ {payment_proof: <bundle>, payment_proof_bytes: N,
   archive_before_removal: true, semantics: {...}}
```

The settlement id is the verbatim remainder of the command line,
never lower-cased: a submitted raw id may contain spaces and mixed
case (`submitted:<executor>:invoice 1 (final)` is the probe/test
shape and round-trips). The owner is lower-cased, as in the page
form. Semantics gained `payment_proof_fetch`,
`payment_proof_archive` ("fetch bundle before rule removal;
removed rules not retained"), and `payment_proof_max_bytes: 8192`.

Facade: `TipAdmissionView.get_payout_payment_proof(owner,
settlement_id)` restores the book from the persisted rows
(`db.load_payout_state`) and calls the book API, so the RPC bundle
is byte-identical to `PayoutBook.payment_proof` on the same state
(probe: `facade_equals_book_bundle`, `rpc_equals_facade_bundle`
both true). When a stored book root rides with the rows (the DB
round-trip fix), a restored book that does not reproduce it is
refused (`PAYOUT_PROOF_UNAVAILABLE`, probe-verified by corrupting
the stored root) rather than serving a proof under a root the node
cannot vouch for.

## 2. Named errors, and the archive obligation stated

| Case | Code | Message carries |
|---|---|---|
| Rule installed, no such record | `PAYOUT_RECORD_NOT_FOUND` | "no such settlement record for this rule" |
| No installed rule for the owner | `PAYOUT_RULE_NOT_INSTALLED` | "…removed or replaced rules are not retained, so the archive bundle must be fetched before removal" |
| Bundle over the byte bound | `PAYOUT_PROOF_TOO_LARGE` | actual size and the bound |
| Persisted rows ≠ stored root | `PAYOUT_PROOF_UNAVAILABLE` | proof refused |
| Malformed proof form | `INVALID_PARAMS` | usage with the proof form |

The middle row is the honest limit, stated in the error itself:
the node does not distinguish never-installed from removed or
replaced, and retains nothing past removal — **the archive bundle
must be fetched while the rule is installed, before removal.**
A bundle fetched in time keeps verifying against the pre-removal
root afterwards (probe: `kept_bundle_verifies_after_remove` true;
test pins the same sequence through the handler). The exceptions
are `PayoutProofError` subclasses with a `code` attribute in
`consensus/payouts.py`; the book API raises them too, so every
caller gets the names, and they remain `PayoutShapeError`
subclasses with the old message substrings.

## 3. Bundle size bound

Enforced in `PayoutBook.payment_proof` itself
(`MAX_PAYMENT_PROOF_BYTES = 8192`, canonical-JSON bytes), so no
caller can be handed an unbounded answer; over the bound is the
named error above, never a truncated bundle. Measured shapes:

| Shape | Bytes | Hashes |
|---|---:|---:|
| Typical: 1 rule, 1 record, submitted 2-leg (probe) | 1,770 | 0 |
| Worst legitimate: 4,096 rules, target at 512-record cap, 8 recipients, worst record (submitted, 128 control-char raw id, 4 legs, 8-digit amounts, 6-digit block), sweep cursor set | **5,368** | 21 |
| Enforced bound | 8,192 | — |

8,192 leaves headroom over the worst shape for digit growth
(block height, counters) while keeping one answer three orders of
magnitude under the 900,000-byte transport cap. Enforcement is
probe-demonstrated with a digit-stuffed terms shape (caps and
`max_total` at 10^3000, bundle 10,535 B → `PAYOUT_PROOF_TOO_LARGE`):
terms integers are not digit-capped at install today, so the
bound is what makes the answer size a guarantee rather than an
observation — at the stated price that a rule declaring absurd
integers would have its proofs refused by name. Capping terms
integers at install would close that corner; not done here, named
for the maintainer's call.

## 4. Tests and regression

New `tests/test_payout_payment_proof_rpc.py` (5 passed): facade
fetch equals the book bundle and verifies offline; RPC fetch
verifies and three tampers (inflated leg, swapped record id,
inflated records count) are rejected; missing record is the named
error at facade and handler; after removal the named error fires
at both layers and the kept bundle still verifies against the
pre-removal root; expensive tier and usage error pinned.

Regression, same set as the stated baseline (the seven payout/B01
files + packet-shape + miner wake + livenode persistence + grants
persistence = 82 passed / 3 skipped / 2 failed) plus the 5 new
tests: **87 passed, 3 skipped, 2 failed** (`regression.out`). The
2 failures are the same two calendar horizon failures as the
baseline (`test_monthly_vectors_flow_through_standing_payment_settlement`,
`test_monthly_31st_dense_drive_25_years_through_the_flow`),
unchanged. No consensus change: rule ids, row payload, book root,
and the bundle shape are untouched; this is a read exposure plus
named errors on the existing book API.

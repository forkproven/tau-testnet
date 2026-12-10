# B01 packet shape, clause canonicalization, tx envelope, payee-read bound

Lab audit on a copy of the combined tree (`tree/` here; the combined
tree was copied before any modification). No posting. Records:
`probe.py`, `probe-before.out`, `probe-after.out`, `fix.patch`,
`regression.out`, `regression2.out`, `regression-miner.out`.
Python 3.14.9 (`venv314`). Hashes and byte counts exact; timings are
shared-machine medians and labelled as such.

Implemented in `fix.patch` (4 files): packet-shape malformed
rejection (`consensus/payouts.py`, `consensus/engine.py`),
`getpayouts` expensive-tier bound (`server.py`), 17 new tests
(`tests/test_payout_packet_shape.py`). Canonicalization and the tx
envelope are audit-only: measured, stated, with the open items
named — no consensus bytes changed there.

## 1. Packet shape: no-leg canonical form (implemented)

Staging packet, as coded: `o20` leg count, at most **4 legs** in
pairs `o21/o22, o23/o24, o25/o26, o27/o28` (`MAX_LEGS = 4`), `o37`
verdict. Correction to consolidated section 1: "o21–o36 pairs" is
not what staging reads. The admission screen family is `o20`–`o37`
(`PAYOUT_CLAUSE_STREAMS = range(20, 38)`, filed under stream 24 when
`o20` is present), but `o29` is the grant verdict stream and
`o30`–`o36` are unread by any staging path (probe:
`count1_o29_nonzero` and `count1_o30_o36_nonzero` settle the one
declared leg, before and after). They are reserved/unread, not leg
fields, and the patch does not reject them.

Before the patch, every leg field beyond the `o20` count was
silently ignored, and the field parser
(`tau_manager.parse_tau_output`) mapped anything unparseable to 0.
Measured before (`probe-before.out`):

- count 0 with stray `o21 = 500`, stray `o22 = 1`, or stray held
  index `o22 = 255`: legs `[]`, no error — a no-leg packet carrying
  a leg was indistinguishable from a clean skip packet.
- count 1 with a full stray second pair (`o23 = 999, o24 = 1`), or
  count 3 with a stray fourth pair: declared legs settled, stray
  pair ignored.
- count absent with stray `o21 = 500`: legs `[]`, no error.
- garbage fields read as zero: garbage count → count 0; garbage
  recipient index → **recipient 0** (`index_garbage` settled
  `(recipient0, 10)`); garbage verdict → **verdict 0, an explicit
  skip**; garbage/negative stray field → passed as zero.

Money could not move on a stray field (staging never paid it), so
this was not a theft path; it was a canonical-form hole: two
different packets settled identically, a malformed packet could
consume a due point as a skip, and a garbage index silently named
recipient 0.

Patch: canonical packet shape is now enforced in
`legs_from_outputs` with a strict field parser
(`_parse_packet_output`, same literal forms the fee parser accepts
for `o9`: `result:` prefix, `{ #x0a }:bv[24]` wrappers, `#b`/`#x`
radixes, plain decimals; present-but-garbage is malformed, never
zero), and in both engine paths packet shape is validated before
the verdict branch:

- Every leg field beyond the count must be **absent or zero**;
  nonzero, negative, or unparseable beyond the count raises
  `PayoutShapeError: leg output o<stream> beyond the leg count must
  be absent or zero (malformed packet)`, checked before any declared
  leg is read, so a malformed packet cannot settle its prefix.
- Count absent reads as 0 (clean absent packet still `[]`); count
  garbage/empty/out of `0..4` is malformed.
- Garbage amount/index/verdict is malformed, never zero.
- A skip verdict carrying legs (`o37 = 0`, count ≥ 1) is malformed
  in both the trigger stepper and the submitted/pull path: on the
  clock it is a refusal (missed/retry accounting), never a skip
  consuming the due point; on arrival it settles nothing; submitted
  it is refused `payout_not_executed` with the malformed reason.
- Consequences ride the existing refusal machinery: clock refusal
  consumes under amendment A4, pull refusal leaves the period due,
  submitted refusal charges no fee and burns no settlement id
  (section 7 below).

After (`probe-after.out`): all 9 stray/garbage cases above raise by
name; clean count-0/count-1/count-4, absent-count-clean, literal
forms, and `o29`/`o30`/`o36` cases are unchanged.

Evidence clause appendix against its own rule: the appendix text is
1,809 bytes, sha256
`85ad0d5a4a92eeeaead341cc764237b7e6b4b4f38efa4f4f7d81da594fcbbd0c`,
canonical form byte-identical to the submitted text, body 1,796
bytes (sha256
`e0c81fb2925e60f44de7970928f95f4b86cf2e6e204d3e3f6ac70f6679ab196a`),
31 comparisons, depth 8 on the body (9 counting the outer `always`
parenthesis), output streams `[20, 21, 22, 23, 24, 25, 26, 37]`,
target 24, screen clean. Its four branch packets — arrival count 3,
submitted count 1, skip count 0 verdict 0, refund count 1 verdict 2
— pass staging with fields beyond the count absent and with them
zero (8/8 probe cases, before and after). The clause writes no
`o27`/`o28` at all. One honest caveat: the branches are
implications, so leg fields a branch does not write are textually
unconstrained in that branch; the packet rule binds the evaluated
outputs and relies on unwritten streams materializing as 0, the
same reliance the verdict-scoping code already documents. If a
witness ever arrived nonzero, the packet now refuses fail-closed
instead of settling past it.

## 6. Clause canonicalization, byte-exact (audit only)

Submission form: a payout clause is registered by offer/accept —
`rule_offer` carries raw `rule_text` (offerer ≠ recipient), the
accept repeats the raw text, and the registry stores only the
canonical **body**. Bounds: raw submitted text ≤ 8,192 bytes
(`MAX_OFFER_RULE_BYTES`, comments and whitespace count toward it),
body ≤ 32 comparisons, depth ≤ 32.

`canonicalize_clause_v1` (consensus-frozen, `consensus/rule_offers.py`):
strips `#` comments while preserving `#b`/`#x` literals, drops whole
directive lines (`#tau `/`tau `), strips each line, joins with one
space, collapses whitespace runs to one space, strips trailing
periods, appends ` .`. `clause_body_v1` then requires exactly one
`always ( body ).` unit and rejects: unbalanced parentheses (which
also rejects two units smuggled as one), nested `always`/`sometimes`,
any `i12` reference, empty body. All 8 rejection probes raise by
name. There is no other normalization: token respelling survives
canonicalization byte for byte.

Measured identity (probe section 6, 10 variants of one 4-assignment
clause; base canonical unit 163 bytes, body 152 bytes):

- Comment/directive/line-break, extra-whitespace, missing-period,
  double-period, and `always(` respellings: **same body** (152
  bytes, sha256 `428955cd…fbdf96c8`), same registry root, same
  resident identity — but **different offer ids**, because
  `compute_offer_id` hashes the raw submitted `rule_text`
  (`encode_rule_offer`, 270 bytes for the base), not the body.
- Token respellings — spaced `o20 [t] : bv[24]` (body 172 bytes),
  tight braces `{#x000001}` (144), short hex `#x01` (136), binary
  literal `#b00000001` (156): **different body, different body hash,
  different registry root, different offer id** each.
- Total: 5 distinct bodies of 10 variants. Under the proposed
  2-distinct-resident-text cap (proposal, not implemented — no
  resident cap exists in this tree), the slot identity is the body
  bytes: respelled tokens are distinct resident texts, comment and
  whitespace variants are the same one. The registry root commits
  to the body (`encode_clause_entry`: domain + acceptor + stream +
  body; 227 bytes for the base entry), never to the raw submission.
  At accept, the resident spec is seeded with the owner-guarded
  canonical unit (`_owner_scoped_clause_unit(canonicalize_clause_v1(text), sender)`);
  the guard is node-composed, the registry keeps the body as offered.

Comparison count: `clause_comparison_count` is one regex over the
comment-stripped body (`!=|<=|>=|(?<![-<])>|<(?!-)|=`). There is no
condition/assignment split to move between: base and spaced-token
spellings both count 4 (4 `=` signs). Spacing cannot shift the
count; it can only change the body bytes, hence the identity.

## 7. Signed tx envelope (audit only)

`signing_message_bytes` is a per-type allowlist serialized as
canonical JSON (sorted keys, `,`/`:` separators), hashed sha256 for
BLS. Common signed fields, every payout type: `sender_pubkey`,
`sequence_number`, `expiration_time`, `fee_limit`, `tx_type`,
`expire_at_height` when present, and `network_id` injected from the
chain identity (not a tx field). The `signature` and any `tx_id`
are not signed. Measured signing bytes and keys (probe section 7):

| type | bytes | signed beyond common |
|---|---|---|
| install `payout_rule_install` | 575 | `max_per_execution`, `max_per_period`, `recipients`, `period_kind`, `anchor_ts`, `locked` when present |
| remove `payout_rule_remove` | 337 | `rule_id` |
| submitted `payout_execute` | 399 | `owner`, `settlement_id`, `gross`, `pull_clock` when present |
| pull (same type, `pull_clock: true`) | 410 | same as submitted |

Read at apply but **not** in the signing preimage (mutation leaves
signing bytes unchanged, probe-verified): install `due`,
`on_arrival`, `end_period_index`, `max_fires`, `max_total`,
`clock_retries` (the section 16.7 item, plus `clock_retries`, which
16.7 does not name); execute `source`; install/remove
`destination_signature` (verified on its own consent preimage
naming network, owner, rule id, action, replacement id — by design,
not a gap). `sequence_number` is dual-use on install: the signed
common field is also the terms generation in the rule id.
Representation is signer-bound but not canonical: a pull with
`settlement_id`/`gross` absent signs `null` where `""`/`0` signs
the value; both parse identically.

Stray fields: there is **no structural allowlist rejection** at
admission or apply. `operations`, `custom_inputs`, `amount`,
`event_id`, `holding_id`, `tx_id`, and foreign-type fields on any
payout type leave the signing bytes unchanged and are ignored at
apply (root fields only; `operations` is forced empty for non-
`user_tx`). A proposer can therefore add a stray field to a signed
payout tx: signature still verifies, semantics unchanged, tx body
hash changes. That is envelope malleability, stated, not fixed
here — an allowlist rejection has to decide the injected-`tx_id`
execution copy versus persisted body first, and is a maintainer
call. Type coercion in the parsers is likewise signer-chosen for
signed fields but proposer-chosen for unsigned ones: `due: "false"`
parses **True**, `clock_retries: 2.9` parses 2, `max_per_execution:
"1000"` parses 1000, `gross: true` parses 1, `settlement_id: 42`
parses `"42"`, `rule_id: 42` parses `"42"`; only `pull_clock`
(strict boolean) and `source` (strict enum) refuse coercion.

Sequence and fee, envelope-pass/step-refused versus hard reject —
in this tree the two refusal classes have the **same** fee/sequence
outcome, and it is not the "included tx pays" rule:

- Branch refusal (install/remove/execute reason, receipt
  `payout_not_installed` / `payout_not_removed` /
  `payout_not_executed`): not accepted into the block, **no fee
  charged, no sequence increment**, settlement id not burned. The
  fee-query step runs only for a branch-accepted tx.
- Hard reject (expiry, sequence mismatch, invalid signature,
  `invalid_fee_limit`, `fee_limit_exceeded`,
  `insufficient_funds_for_fee`): same — no fee, no sequence, no
  settlement; the whole tx is refused atomically, including a
  step that would have settled but whose fee exceeds the limit.
- Success: install and execute (submitted and pull) are fee-bearing
  — one fee-query step, `o9 + o8` (10 at `o9 = 10`), debited from
  the sender/presenter under `fee_limit`, credited to proposer or
  fee beneficiary; sequence +1. **Remove is not fee-bearing**
  (`FEE_BEARING_TX_TYPES` has install and execute, not remove):
  sequence +1, fee 0. Clock and arrival firings are fee-free with
  no sequence.

`fee_limit` representation: int or decimal string, whitespace
stripped, optional sign, digits only, range `0 .. 2^63 - 1`
(9,223,372,036,854,775,807). Boolean, float, hex, empty, negative,
and over-max are malformed (`parse_fee_limit` → None); absent at
apply reads as cap 0 (legacy), admission requires the field. The
payload representation is never rewritten and the signature covers
it exactly: `10`, `"10"`, `"+10"`, `" 10 "`, `"010"` all parse to
10 with five distinct signing hashes (probe). A fee above the limit
hard-rejects with no fee, no step settlement, no sequence.

## 8. `getpayouts` request bound (implemented, smallest bound)

Before: general RPC tier only — per-connection bucket burst 10,
refill 5/s, no concurrency cap, no deadline. The page bound
(limit 1..100, cursor) limits the answer, not the work: every call
fetches all persisted rule rows for the cursor digest, fetches and
JSON-parses them again for the scan, and parses a third time for
`records_scanned`; the scan builds every matching entry before
slicing the page. Measured (shared machine, medians): RPC-shaped
scan 4,096 rules × 1 record = 0.033 s; 256 × 512 records (131,072
records) = 0.48–0.51 s; book-path page 4,096 × 1 = 0.036–0.040 s,
256 × 512 = 1.42–1.68 s. At cap shape 4,096 × 512 = 2,097,152
records, ×16 arithmetic on the 256 × 512 shape: about 7.7–8.1 s
RPC-shaped, 22.7–26.9 s book-path, per request, all-match worst
case. An unmetered poller could repeat that at general-tier rate
from each connection.

Patch: `getpayouts` joins `_EXPENSIVE_COMMANDS` in `server.py`.
That is the whole bound, and it is the existing machinery: general
bucket (burst 10, refill 5/s) **plus** expensive bucket (burst 2,
refill 0.5/s) per connection, charged in the transport loop before
the handler runs, excess refused `RATE_LIMITED`; global semaphore
of 2 expensive calls inside `handler.execute()`, excess refused
`BUSY` in `process_command` before the handler runs. Probe: 12
same-instant `getpayouts` on one connection go from 10 allowed to
2 allowed, pattern `110000000000`, identical to `getblocks`.
Buckets are per connection (TCP ≤ 64, WS ≤ 32 connections); the
concurrency semaphore is the aggregate bound. **No read deadline**
is implemented: the scan is synchronous Python over parsed rows,
and a deadline would need a cooperative check inside the scan or a
restructure to an indexed read — stated as the remaining item, not
claimed. The triple parse is likewise left as measured waste
inside the bound.

## Regression

- Payout set (section 16.8 seven files + new packet-shape file):
  **58 passed, 3 skipped, 2 failed** — the same 2 horizon failures
  as section 16.6 (calendar flow tests past install+208), unchanged;
  41 + 17 new = 58 passed.
- Rule offers / signatures / fees / admission / server set
  (`test_rule_offers`, `test_rule_offer_hash_compat`,
  `test_apply_signatures`, `test_fee_model`,
  `test_fee_admission_lifecycle_types`, `test_payouts_grants_admission`,
  `test_payout_facts_feed`, `test_server_wiring`,
  `test_server_tcp_framing`): **336 passed**.
- `test_miner_retractable_wake`: **12 passed**.

## Proposed section 16.9 wording

> ### 16.9 Packet shape, clause identity, tx envelope, payee-read bound
>
> The staging packet is canonical: `o20` is the leg count (0 to 4,
> absent reads as 0), pairs `o21/o22` to `o27/o28` up to the count
> are the legs, `o37` is the verdict, and every leg field beyond
> the count must be absent or zero. A nonzero, negative, or
> unparseable field beyond the count is a malformed packet, checked
> before any declared leg is read, so a no-leg packet carrying a
> stray amount or recipient index is refused as malformed — on the
> clock a refusal under amendment A4, never a skip; on a pull the
> period stays due; submitted, no fee and no settlement id burned.
> A skip verdict carrying legs is likewise malformed. Packet fields
> parse strictly: a garbage count, amount, index, or verdict is
> malformed, never zero. This corrects section 1: staging reads
> four leg pairs, not eight; `o29` is the grant verdict stream and
> `o30`–`o36` are unread. The appendix clause's four branch packets
> pass this rule with fields beyond the count absent or zero. The
> rule binds evaluated outputs and relies on unwritten streams
> materializing as 0; a nonzero witness refuses fail-closed.
>
> Clause identity is the canonical body. A clause is submitted as
> raw `rule_text` by offer and repeated on accept (raw ≤ 8,192
> bytes); `canonicalize_clause_v1` strips comments (preserving
> `#b`/`#x` literals) and directive lines, collapses whitespace,
> and fixes one trailing period, and `clause_body_v1` requires
> exactly one `always ( body ).` unit with balanced parentheses,
> no nested temporal operator, and no `i12` reference. The
> registry stores and its root commits to the body bytes; the
> offer id hashes the raw submission, so comment and whitespace
> variants share a body and a resident identity but not an offer
> id, while token respelling (`o20 [t] : bv[24]`, `{#x01}`, `#x01`
> for `#x000001`) is a different body, hash, root, and — under the
> proposed resident cap — a different resident text. The
> comparison count is a single regex count over the body with no
> condition/assignment split; spacing cannot move it.
>
> The signed envelope is a per-type allowlist in
> `signing_message_bytes`: common fields `sender_pubkey`,
> `sequence_number`, `expiration_time`, `fee_limit`, `tx_type`,
> `expire_at_height` when present, and the injected `network_id`;
> install adds caps, recipients, period kind, anchor, and `locked`
> when present; remove adds `rule_id`; execute adds owner,
> settlement id, gross, and `pull_clock` when present. Read but
> unsigned today: install trigger/end fields and `clock_retries`,
> execute `source` (section 16.7, extended); the destination
> consent signature is verified on its own preimage. Stray fields
> (`operations`, `custom_inputs`, foreign-type fields) are ignored
> at apply and leave the signature valid — envelope malleability
> with unchanged semantics, stated; a structural allowlist
> rejection is a maintainer decision. A branch-refused payout tx
> and a hard-rejected one alike charge no fee and consume no
> sequence; a successful install or execution pays one fee-query
> step (`o9 + o8`) under the signed `fee_limit` and increments the
> sequence, a successful remove increments the sequence fee-free,
> and clock/arrival firings are fee-free. `fee_limit` is an int or
> decimal string in `0 .. 2^63 - 1`, never rewritten, signed in
> its exact representation; a fee above it hard-rejects with no
> fee, settlement, or sequence.
>
> The payee read is request-bounded, not only answer-bounded:
> `getpayouts` sits in the expensive RPC tier — general bucket
> burst 10 refill 5/s plus expensive bucket burst 2 refill 0.5/s
> per connection, at most 2 expensive calls in flight globally,
> excess refused `RATE_LIMITED` or `BUSY` before the handler runs.
> The scan itself remains unindexed (every installed rule's records
> per call, up to 4,096 × 512) and carries no read deadline; an
> indexed read or a cooperative deadline is the remaining closure,
> not built.

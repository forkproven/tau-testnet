Third announced update to the consolidated design file.

The living file is updated in place, as announced in the index
comment (7590301510): same path, no silent change — this comment
states what changed.

File: https://github.com/forkproven/tau-testnet/blob/b01-evidence-2026-12-09/B01-CONSOLIDATED-DESIGN-2026-12-10.md
Evidence branch head: `6b5fe1735cae4d6f0c051fa990f1abf9ce42e2bd`
File blob: `2186f185c161343bc9c8f105a78180176c8943ff`
`2,374` lines, `134,946` bytes,
sha256 `fa0827ffcbdd4375aa7d768d9bbb2a7d9334b47a6cb6f6e7ebb5db9cda33e175`.
Where section 17 conflicts with earlier sections, section 17 wins.

What section 17 adds, built and measured in the lab tree on the
same branch (records `b01-book-start-2026-12-11/`,
`b01-archive-reorg-2026-12-11/`, `b01-cohort-delay-2026-12-11/`,
`b01-db-roundtrip-fix-2026-12-11/`, `b01-proof-rpc-2026-12-11/`,
`b01-p0-horizon-repr-2026-12-11/`,
`b01-p1-adversarial-2026-12-11/`,
`b01-p01-closures-2026-12-11/`,
`b01-payee-completeness-2026-12-11/`,
`b01-payee-completeness-build-2026-12-11/`):

- Book storage and start integrity (17.1): the book stays whole
  in memory, restored whole; a lazy row-keyed book with O(1)
  unverified start is rejected at the 4,096 scale against a
  measured 0.42 s full-verify start at a full book. A defect we
  found by round-trip measurement is stated plainly and fixed:
  the database projection dropped `clock_retries` and the
  install-period counters, so a live-installed rule with retries
  could not restart from its own database and every live-installed
  rule restarted with a silently different root. All four fields
  now persist, the book root and rule/record counts are stored in
  the same transaction as the rows, and start verifies against
  them by default, refusing a tampered held balance at boot.
- Archive and proof read (17.2): a bundle fetched while a rule is
  installed verifies offline against the pre-removal root after
  removal and replacement; archiving all 512 payments of one rule
  is 146,147 B shared, not 1,275,428 B separate. The proof read
  is now exposed to an external payee,
  `getpayouts <owner> proof <settlement_id>`, byte-identical to
  the book bundle, in the expensive RPC tier, with an enforced
  8,192-byte answer bound (worst legitimate shape 5,368 B) and
  named errors, including the archive-before-removal obligation
  stated in the error itself. What a verifying bundle does not
  prove — self-built book, inclusion not validity, uncommitted
  fields — is stated with measurements.
- Delay table (17.3): full book due at once drains in 32 blocks,
  at most 16 min from due at 30 s/block, on the fee-free sweep
  floor; the same formula past the cap, arithmetic only, gives
  782 blocks (6 h 31 min) at 100,000 due and 7,813 blocks
  (2 d 17 h) at 1,000,000. Service rate is stated neutrally: at
  16/block the same cohorts need exactly 8x the blocks of a
  128/block floor. What binds first at 100,000 is resident texts
  and root recompute, not delay.
- Absolute bounds (17.4): worst record 748 B; the 2.08 GB storage
  envelope is corrected from a printable-shape figure to the
  absolute bound by capping the submitted raw id at 128 printable
  ASCII characters (control-character ids previously took the
  same shape to about 4.76 GB arithmetic). Clock-family ids-only
  keys outside the envelope, about 205 MB book-wide, and who pays
  for storage are stated.
- Reorg and tamper semantics (17.5): reads after a reorg return
  the new branch only, stale cursors fail by name, orphan-branch
  bundles verify against the orphan root only, and every measured
  tamper variant is rejected by the root. Pays-once holds across
  crash, restart, and reorg, measured at book and database level;
  no live two-node reorg is claimed.
- One family meter (17.6): submitted and arrival evaluations
  carried no meter, so the heaviest block composed to 1,128
  clause evaluations, about 101.5 s arithmetic. Sweep, pull,
  submitted, and arrival now share 256 evaluations per block,
  loop family bounded at 128 with 128 reserved for the sweep;
  refusals are named, ids unburned, and the arrival refusal
  losing that credit's routing is stated plainly.
- Payee read (17.7): pagination bounded the answer, not the work
  (about 28.4 s arithmetic per page at cap shape). The page now
  slices before building entries — 37.5x measured at the sample,
  about 0.97 s arithmetic per page at cap shape — with a
  462-hex-character cursor length cap checked before decoding.
- Representability (17.8): install, gross, and held-in bounds,
  overflow-refusing pacing, defensive feed clamping, and exact
  division templates close the bv[24] wrap class that defeated
  owner pacing guards and trapped held at exactly 2^24. The
  1,809 B evidence clause is byte-identical; bounds are tested at
  maximum and maximum plus one.
- Horizon and renewal (17.9): the install horizon is per kind,
  `{day: 208, week: 208, month: 299}`, so 300 monthly payments
  over 25 years fit one authorization without raising the storage
  envelope. One-id renewal carry-over stops early renewal paying
  the current period twice.

- Payee completeness and record fields (17.10): a payee could
  prove inclusion but not a negative. Both layers are now built —
  a sorted declared-recipient index (at most 32,768 entries, root
  and count bound in the book root, updated only on lifecycle
  changes) plus per-recipient subroots in each row leaf — served
  as `getpayouts <payee> completeness` in the expensive tier,
  bound 1,048,576 B fail-closed by name (typical declared-and-paid
  4,775 B, undeclared 957 B; a payee declared by all 4,096 rules
  is refused by name, no per-owner slicing in this build). Scope
  is the installed book at one root, stated in the bundle;
  removed generations and absence of firing remain unprovable.
  Records now commit origin (`src`, closing pull-versus-sweep
  blindness) and block timestamp (`ts`) under a v2 leaf domain,
  old records rooting byte-identically under v1, +26 B per record.

Open, stated in 17.11, not built: dirty-row writes (measured
254x–509x cheaper, landed separately with a differential
completeness test), start shape validation (measured prototype),
cursor format v2 and the per-row root cache (root recompute at
cap shape stays about 73 s arithmetic cold), the late-renewal
gap, the submitted pays-once reset across reinstall (scope is per
installation, stated), and the resident-text cap, on which every
worst-block fit remains conditional.

Regression on the built tree, full payout, B01, and K-05 test
files: 125 passed, 27 skipped, 0 failed, including 16 new closure
tests, 10 new payee-completeness tests, and both calendar-flow
tests that failed under the flat 208 horizon. No approval is claimed; no implementation pull request
is opened before a design decision.

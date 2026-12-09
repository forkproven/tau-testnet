# Bounty 02 evidence records — forkproven (#42)

This branch carries the scripts, tests, view code and run
records behind the Bounty 02 figures, at the content the
runs executed, so none of them rests on a private run any
more. It answers the standing objection that the figures
are unverifiable: the harness, the scale scripts, the
tests, the view code and the full recorded facts are all
here. One limit is stated under "Snapshot note": three
large shared files could not be written through the
connector, so this branch's head is not yet the complete
run tree; the remaining step is a plain git push of the
lab snapshot.

The runs executed on: main
`569b09de890dd22011caef4e8d2470eb5d7dce36` with the
shipped `getactiverules` view (the PR #151 line) applied
on top, three-way against the e4430fc base the view was
built on. The only port the new pin forced is a rename in
`consensus/engine.py`: main's `tx_receipt_key` replaces
`_receipt_lookup_key` (identical body), 2 call sites in
the view's harvest block. Records are dated 2026-12-09.
Raw node data directories are not included; the harness
regenerates them into a scratch directory on every run.

## Re-run the checks

These are the exact commands the records were produced
with, run in the full run tree (main 569b09d + the view;
see "Snapshot note" for which files this branch already
carries at that content):

```sh
python scripts/e2e_b02_maintainer.py --dir <scratch>
# -> "All 28 checks passed" (52 s in the recorded run)
python -m pytest -p no:asyncio -q \
  tests/test_active_rules_view.py \
  tests/test_active_rules_journal_xcheck.py \
  tests/test_active_rules_resend.py \
  tests/test_chain_state_snapshot_fallback.py
# -> 34 passed
python scripts/e2e_b02_scale.py --dir <scratch2> --target 1000
python scripts/e2e_b02_scale_measure.py --dir <scratch2>
```

(The e2e harness needs the tau-lang nanobind bindings on
TAU_NATIVE_PATH, as in the repo's other e2e scripts.)

## Claim → record map

Readiness addendum §D exposure 1 (pin drift) — the 28/28
run re-executed at main 569b09d: **28 of 28 checks passed
(52 s)**; anchors A h1 tx b8c5654b… rev 7, B h2
tx 360a8f42… rev 8, A re-sent h3 tx 6ca370e0… rev 9,
activation at 16 (13 journal entries incl. a `reset`),
bob's post-activation rule h18 tx ffb68380… rev 9:

- `B02-RERUN-569-2026-12-09.md` (the record; point-by-point
  answers and the porting notes)
- `run28/maintainer-facts.json` (every check, step, view
  anchor and outcome row of the run)
- `run28/run28.log` (the run's console log, incl. the
  "All 28 checks passed in 52s" line)
- harness: `scripts/e2e_b02_maintainer.py` (in tree, with
  `scripts/e2e_b02_stagea.py` and `scripts/e2e_authority.py`)

Readiness addendum §D exposure 2 (read cost at journal
scale) — N=1000 rule sends is refused by main's own
shared-spec budget at the 11th accepted rule
(`RULE_BUDGET`, verbatim in the facts); the journal was
grown with ordinary transfers to **606 entries / 23
heights**, and points 3 and 7 were re-timed there: head
view **0.2115 s min / 0.3206 s median**; full sweep
**4.703 s / 23 heights**; fresh replay of all 23 blocks
byte-identical (head hash equal, view sha256 equal at
every height, outcome rows 10/10 equal):

- `scale/scale-facts.json` (growth record incl. the
  verbatim refusal, the point-3 / mid-height / point-7
  timings, and the replay comparison)
- `scale/scale-final3.log` (growth segment 1: batches of
  50 transfers; journal 36 → 536 in 2212 s)
- `scale/scale-final3-resume.log` (resumed segment after
  a host restart; the budget refusal re-recorded)
- `scale/scale-measure.log` (the measurement run's full
  facts output)
- `scale/scale1000.log` (the first growth attempt, which
  discovered the budget cap: 8 sends accepted, then
  refusals)
- scripts: `scripts/e2e_b02_scale.py` (growth),
  `scripts/e2e_b02_scale_measure.py` (timings + replay);
  `scripts/e2e_b02_scale_probe*.py` are the diagnostics
  that isolated the budget cap and the transfer journaling

## Not run, stated plainly

- Journals of 10^4–10^5 entries: unmeasured. Growth to
  even 10^3 entries was bounded by write-side latency
  (per-send ~2.4 s at journal ~150 rising to ~12–25 s at
  ~600), not by the view; the timings above are at 606.
- A fork between two governance activations is a Bounty
  01 surface; it was not run for Bounty 02. The replay
  recorded here covers 23 blocks (the maintainer run's
  replay covered 19 heights).
- Two tests in tests/test_active_rules_authority_native.py
  error at setup in this tree and in the original tree
  alike (the fixture needs a generated data/genesis.json);
  they are not part of the 34 repo-suite tests.

## Snapshot note

This branch was assembled through the GitHub connector on
top of the fork's main (c2b8c47e0734, upstream main at
2026-11-17). Carried at the runs' content: everything in
`b02-evidence/`, the 13 view files (commands/getactiverules.py,
commands/getpaymentconditions.py, consensus/active_rules.py,
consensus/spec_verify.py, the seven B02 test files, the two
harness scripts), the scale and probe scripts, and the
modified shared files app/container.py,
commands/createblock.py, commands/gettaustate.py,
commands/gettxstatus.py, server.py,
tau_speculation_worker.py, tests/conftest.py,
tests/test_worker_lost.py and scripts/e2e_authority.py.

Not carried, for three distinct connector limits:

- `consensus/engine.py` (190 KB), `chain_state.py`
  (154 KB) and `db.py` (162 KB) exceed the connector's
  ~128 KB single-argument cap, and the bulk snapshot API
  (push_files) is refused on this repository
  (git/trees: 403 Resource not accessible by integration).
  On this branch they still read as the 2026-11-17 base.
  What the runs changed in them is small and is itemised
  in the record: the `tx_receipt_key` rename (2 call
  sites) in engine.py; `_record_rule_view_data` in
  chain_state.py; `record_rule_outcomes` /
  `get_rule_outcome` / `record_spec_snapshots` in db.py.
- `.github/workflows/ci.yml`: the connector app has no
  workflows permission (403). Its B02 delta is 5 lines
  (three native test files added to a step, two
  --deselect lines).
- The remaining upstream files that moved between
  2026-11-17 and 569b09d, and two binary assets
  (`android/gradle/wrapper/gradle-wrapper.jar`,
  `docs/images/TauNet_banner.png`).

The complete run tree (517 files) is preserved in the
lab; publishing it here in full takes one git push of
that snapshot, which the connector cannot perform.

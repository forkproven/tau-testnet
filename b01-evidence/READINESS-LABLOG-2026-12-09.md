# Readiness lab log — 2026-12-09

Raw record for `READINESS-ADDENDUM-B01-2026-12-09.md` §C.
All runs local, this host. Scripts and fact files:
`~/workspace/audit-tau/readiness-lab/`. Python for native
runs: `~/workspace/audit-tau/venv314-twonode/bin/python`
(CPython 3.14). Native interpreter: tau-lang build-Release
nanobind bindings. No network was used (egress down); no
GitHub API calls were made.

## Code reading (grounding for §A and §B)

Commands (selection):
- `git -C gap-widen-2026-12-07/b01-k05/tree log --oneline`
  — branch lineage: Stage A commits (90354a1…5b5e7e4) on
  033e1be; merge 1ff1060 of main; rebase series onto main
  e4430fc.
- `git show e4430fc:consensus/payouts.py` → "exists on
  disk, but not in 'e4430fc'" — the payout book is absent
  at the branch base. First commit of payouts.py in this
  lineage: 7865f1d "Bounty 01 stage 3 (#63): payout rules
  + conditional grants".
- `git show e4430fc:consensus/fees.py` → present (fee
  model is main's). `git show e4430fc:consensus/rule_offers.py`
  → MAX_OFFER_RULE_BYTES = 8192 (line 41),
  MAX_CLAUSE_COMPARISONS = 32 (46), MAX_CLAUSE_DEPTH = 32
  (47). `git show e4430fc:consensus/clause_registry.py` →
  present. `git show e4430fc:consensus/engine.py` line 2739:
  "Registered in the clause registry, not accumulated."
- `git cat-file -t 569b09de` in tau-testnet,
  tau-verify-heads, tau-b02-refresh-151 → "Not a valid
  object name" in all three: the pinned head's objects are
  not in any local clone.
- Files read in full: consensus/payouts.py (779 lines,
  K-05 tree), consensus/fees.py (155 lines), engine.py
  segments 1500–1560 (fee model docstring), 1740–1870
  (_step_triggered_payout), 3130–3280 (submitted
  payout_execute refusal path: accepted_in_block = False,
  reason payout_not_executed), 3740–3860 (fee-era transfer
  loop), 4200–4330 (block-end clock sweep: "Fee-free, like
  the codebase's other sweep movements — no executor
  signed for a fee"; step counter + cursor).
- `grep -rn -i "meter|fuel" consensus/*.py tau_manager.py`
  → no hits in the consensus layer.
- Genesis fee term: `data/genesis.json` (K-05 and f2f3
  trees) and `networks/tau-testnet-v2/genesis.json` carry
  `o9[t]:bv[24] = { #x00000a }:bv[24]` in consensus_rules;
  `scripts/gen_genesis.py` line 58: `--base-fee` default
  10; line 280 emits the o9 term from it.

## C.1 cold_warm.py (3 fresh processes)

Command per rep:
`venv314-twonode/bin/python readiness-lab/cold_warm.py`
Facts: readiness-lab/cold_warm_rep{1,2,3}.json (stdout of
each rep; the JSON object is at the tail of each file).

Raw results:
- rep1: setup 0.487 s; clause seed 1.379 s; arrival first3
  [0.0345, 0.0279, 0.0763]; arrival warm median 0.0227,
  p95 0.0537; skip first3 [0.0211, 0.0230, 0.0205]; skip
  warm median 0.0211, p95 0.0288.
- rep2: setup 0.158 s; clause seed 1.392 s; arrival first3
  [0.0336, 0.0240, 0.0224]; arrival warm median 0.0225,
  p95 0.0357; skip first3 [0.0314, 0.0296, 0.0198]; skip
  warm median 0.0204, p95 0.0282.
- rep3: setup 0.142 s; clause seed 1.855 s; arrival first3
  [0.0690, 0.0319, 0.0580]; arrival warm median 0.0241,
  p95 0.0400; skip first3 [0.0234, 0.0237, 0.0213]; skip
  warm median 0.0201, p95 0.0289.

## C.2 shape_search.py (one fresh process per variant)

Command per variant:
`venv314-twonode/bin/python readiness-lab/shape_search.py
--variant <v> --out shape_<v>.json`
Facts: readiness-lab/shape_{real,0,1,2,3,4,6,8}.json.

Raw results:
- real (decomposed composition clause): comparisons 31,
  bytes 1809, screen pass; clause seed 1.773 s; refund
  verdict 2, skip verdict 0; refund eval median 0.0216 s,
  p95 0.0337; skip eval median 0.0194 s.
- m1: comparisons 29, bytes 1340, screen pass; seed
  1.284 s; verdicts 2 / 0; refund median 0.0223 s, p95
  0.0594; skip median 0.0233 s.
- m2: comparisons 31, bytes 1419, screen pass; seed
  0.989 s; verdicts 2 / 0; refund median 0.0208 s, p95
  0.0295; skip median 0.0197 s.
- m0: comparisons 28, bytes 1278, screen pass; seed
  0.204 s; verdicts None / None → variant invalid (the
  constructed text did not step as built); timings
  excluded from the addendum.
- m3: comparisons 33 → screen: "clause has 33 comparisons;
  the limit is 32" — rejected, never seeded.
- m4: comparisons 35 → screen-rejected. m6: 39 →
  screen-rejected. m8: 43 → screen-rejected.

Note: an early run of the script wrote fact files into
the tree directory (the script chdirs into the tree before
writing); the files were moved back to readiness-lab/
unchanged.

## C.3 book_growth.py

Command:
`venv314-twonode/bin/python readiness-lab/book_growth.py`
Facts: readiness-lab/book_growth.json. Median of 5 reps.

Raw results (seconds):
- N=131: root 0.0033; snapshot_rows 0.0014; restore
  0.0019; sweep walk (no evaluation) 0.0019; rows 132.
- N=300: root 0.0057; snapshot 0.0030; restore 0.0041;
  sweep 0.0041; rows 301.
- N=1000: root 0.0209; snapshot 0.0122; restore 0.0229;
  sweep 0.0142; rows 1001.
- N=2000: root 0.0411; snapshot 0.0220; restore 0.0293;
  sweep 0.0284; rows 2001.
- N=4096: root 0.0902; snapshot 0.0481; restore 0.0630;
  sweep 0.0586; rows 4097.

## C.4 refusal_cost.py (production apply path)

Command per mode:
`venv314-twonode/bin/python readiness-lab/refusal_cost.py
--mode refuse|skip --out refusal_<mode>.json`
Facts: readiness-lab/refusal_{refuse,skip}.json.
First attempt failed on both modes with
`AttributeError: 'Chain' object has no attribute
'balances'` (the harness attribute is `bal`); fixed and
re-run clean, exit 0 both modes.

Raw results, refuse mode (clause returns a 20,000 leg
against the 10,000 per-execution cap; owner balance
10,000):
- h21 ts JAN1: 1 native payout eval; settlements [];
  fires 0; held 0; owner 10000; sink 0; block 0.0217 s.
- h22 ts JAN1+3600: 1 eval; settlements []; balances
  unchanged; block 0.0212 s.
- h23 ts JAN1+7200: 1 eval; settlements []; balances
  unchanged; block 0.0230 s.
- h24 ts JAN1+WEEK: 1 eval; settlements []; balances
  unchanged; block 0.0203 s.

Raw results, skip mode (clause returns verdict 0):
- h21: 1 eval; settlements [clock:<rule>:0]; block
  0.0131 s.
- h22: 0 evals; settlements unchanged; block 0.0012 s.
- h23: 0 evals; settlements unchanged; block 0.0050 s.
- h24 (next period): 1 eval; settlements
  [clock:<rule>:0, clock:<rule>:1]; block 0.0124 s.

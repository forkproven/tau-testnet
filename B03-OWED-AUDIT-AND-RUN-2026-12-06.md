# Bounty 03 — owed-evidence audit and closers run (2026-12-06)

**Result in one line: both owed B03 cells are CLOSED with measured
numbers — the A,B,A-shaped run (strategy fix task F5) and the §4
comparison budget (F6) — plus the dedicated two-senders-one-condition
run the pre-answer names. One correction falls out of F6 and is
stated in full below: the revision §6 "six comparisons" figure is
the accept path's guard count, verified exact; the complete step
text as literally described costs 36 comparisons by the production
counter and would be refused at the screen; the same step in range
form costs 31 and registers.**

Runs executed 6 Dec 2026, ~19:35–19:50 WIB (Asia/Jakarta). Local
only: nothing posted, nothing pushed, no posted text edited. These
are evidence runs for the design decision our #47 texts request;
B03 implementation remains gated on Bounty 01's merge, and nothing
here frames it as started.

## Engine and tree

- Engine pinned: tau-lang `6ea436e8` (native module build under
  `tau-lang/build-Release/`), the same pin as every run since 3 Dec.
- Interpreter: `~/workspace/audit-tau/venv314/bin/python`, Python 3.14.9.
- Worktree: `~/workspace/audit-tau/tau-b03-stage-a`, branch
  `b03-stage-a-receive-record`, head 7712713 ("Bounty 03 Stage A:
  the receive record …"). No production code was changed by this
  work; one test file was added:
  `tests/test_receive_owed_closers_native.py` (untracked, local).
- Level of the runs, as in the 3 Dec record: clauses registered
  through the production offer lifecycle, stepped by the real
  engine through `tau_session.InProcessSession.evaluate`
  (multi=True), money moved by real `apply_block` transfers, the
  receive driver is the Stage A code of `consensus/receive.py`.
  The transfer-closure wiring is not part of these runs and is
  not claimed (see "Still unproven").

## Audit table — cell → status before → run → status after

| Cell (source) | Status before | Run (6 Dec) | Status after |
|---|---|---|---|
| A,B,A-shaped run for the receive design (strategy §5 row 4; fix task F5) | OWED — design answer (§7 pure-function) + run-6 parity only; no A,B,A-shaped run | `test_receive_aba_three_payments_native` | **CLOSED** — three payments, verdicts accept → refuse → accept, all as pre-stated (below) |
| §4 comparison budget (strategy §5 row 15; fix task F6) | UNMEASURED — revision §6's "six comparisons" is arithmetic; the 3 Dec record states it was "not separately measured" and notes the registered test clause's guards at 11 | `test_section4_comparison_budget_measured` | **CLOSED, with a correction** — accept path = 6 guard comparisons (as designed); full literal text = 36 (screen-refused); range form = 31 (registers, behaviour run); evidence clause = 18 total / 11 guards (3 Dec note verified); step cost measured |
| Two senders, one condition (B03 pre-answer item; §5 row 5 rested on run 1's record, one sender) | No dedicated run | `test_receive_two_senders_one_condition_native` | **CLOSED** — verdicts differ only through the record's sender fact; the two condition-step records differ in stream 3 alone |
| Addendum 7373883971's claim: the §8 record runs went 6/6 (spot-verify, per instructions) | CLAIMED (3 Dec record: 6 passed, twice) | Re-ran `tests/test_receive_record_native.py` today in the combined suite | **Claim stands** — combined run: **9 passed** (6 prior + 3 new), 6.34 s |

Strategy §4's other B03 hole — "the receive-record branch is
unpushed" — was already closed before this audit (branch pushed
4 Dec, head b357b33b per the coordinator's publish record); today's
new test file is local-only by instruction and is the one artefact
of this work not yet on that branch.

## Run 1 (F5) — A,B,A over three payments, same condition

Expected answers, stated in the test file's docstring before the
run: receiver R under the 3 Dec evidence clause (minimum 500/week
on condition 7); three payments of 2,000 from S, each carrying
condition 7 (period 604800 s) — P1 allowance 800 → ACCEPT and
settle (R 10,000 → 12,000); P2 allowance 300 → REFUSE code 2, no
transfer, R stays 12,000; P3 allowance 800 → ACCEPT again and
settle (R 12,000 → 14,000); then P2's exact record re-fed →
REFUSE/2 again, P1's exact record re-fed → ACCEPT again.

Measured (all assertions held):

- P1: steps `[(0,0,0),(7,0,0)]`, verdict ACCEPT. Real transfer
  applied (block 21): R = 12,000.
- P2: steps `[(0,0,0),(7,2,2)]`, verdict REFUSE, reason 2
  (`allowance_below_recipient_minimum`). No transfer applied;
  R = 12,000 and S's balance unchanged from its post-P1 value.
- P3: steps `[(0,0,0),(7,0,0)]`, verdict ACCEPT — over committed
  state that already contains P1's settlement. Real transfer
  applied (block 22): R = 14,000.
- Pure-function tail: P2's record re-fed after both settlements
  returns (REFUSE, 2, same steps); P1's record re-fed returns
  (ACCEPT, same steps). The middle refusal leaves no sticky
  state; the verdict follows the record each time.

## Run 2 — two senders, one condition

Expected: receiver R under a clause taking condition 7 from
sender S only (any other sender → code 4 `sender_not_accepted`;
from S, the §4 minimum check applies). Three payments of 1,000,
same condition 7, allowance 800: from S → ACCEPT and settle;
from S2 → REFUSE code 4, nothing lands; from S → ACCEPT and
settle. The two condition-step records differ only in stream 3.

Measured (all assertions held):

- From S: steps `[(0,0,0),(7,0,0)]`, ACCEPT; transfer applied,
  R 10,000 → 11,000.
- From S2: steps `[(0,0,0),(7,2,4)]`, REFUSE, reason 4
  (`sender_not_accepted`). S2's balance untouched at 50,000;
  R stays 11,000.
- From S again: ACCEPT; transfer applied, R 11,000 → 12,000.
- Record comparison: the S and S2 condition-step input maps have
  identical key sets and differ in exactly one stream — stream 3
  (the sender fact). The verdict difference is carried by that
  fact alone.

## Run 3 (F6) — the §4 comparison budget, measured

Method: the production screen's own counter,
`consensus.rule_offers.clause_comparison_count` (counts `!=`,
`<=`, `>=`, `>`, `<`, `=` in the comment-stripped clause body;
screen limit MAX_CLAUSE_COMPARISONS = 32), applied to clause
bodies extracted by `clause_body_v1`. "Guard comparisons" below
= the counter's total minus the clause's output writes (each
`o40`/`o41` assignment carries one `=`).

Measured:

- **The accept case of the §6 step: 6 guard comparisons** —
  three identifier matches (i33 = 7, 8, 9), one allowance
  comparison (i35 ≥ 500), one hold comparison (i36 ≤ 3600), one
  deadline comparison (i37 ≤ the receiver's own deadline). The
  revision §6 figure is exact for the accept path it describes.
- **The complete §6 step text, written literally** (three
  identifier matches repeated in each of the four gated cases,
  plus the bare and unknown cases): **36 comparisons total**
  (26 guard + 10 output writes). `screen_clause_structure`
  refuses it: "clause has 36 comparisons; the limit is 32". As
  literally described, the step cannot be registered inside one
  clause — the six-comparison figure prices the checks, not the
  text that carries them and their refusal cases.
- **The same step in range form** (identifier set matched as
  7 ≤ i33 ≤ 9, two comparisons per gated case): **31
  comparisons total**, screen-clean, registered through the
  production lifecycle and run on the engine. Behaviour, all as
  pre-stated: condition 7 allowance 800 → ACCEPT; allowance 300
  → REFUSE code 2; condition 8 hold 7,200 s → REFUSE code 3
  (`hold_exceeds_recipient_maximum`); condition 9 deadline past
  the receiver's own deadline → REFUSE code 5
  (`condition_parameters_out_of_range`); condition 42 → REFUSE
  code 1 (`unknown_condition`).
- **The registered evidence clause of the 3 Dec runs**
  (MAIN_RECEIVE_CLAUSE): **18 comparisons total, 11 of them
  guard comparisons** — the 3 Dec record's "guards use 11
  comparisons as written" is verified by the counter. The
  two-senders clause of Run 2: 19 total.
- **Step cost:** 50 full receive evaluations (bare step +
  condition step each; 100 engine steps) under the §6 range-form
  clause completed in 1.711 s and 2.003 s across two runs —
  **34.2 ms and 40.1 ms per evaluation** on this machine.

Net for the design text: §6's sentence survives as a statement
about the accept path's checks (6, measured). What a whole
clause costs is now also measured (31 in the form that fits;
36 in the literal form, which does not fit). Whether the
revision text is amended to say so is the coordinator's call;
no posted text was touched by this work.

## Regression

Combined suite, run today: `tests/test_receive_record_native.py`
+ `tests/test_receive_owed_closers_native.py` → **9 passed** in
6.34 s. No production code changed, so the 3 Dec regression over
the touched areas (95 passed) stands as recorded there.

## Issue #47 movement (fetched 6 Dec, ~19:35 WIB)

82 comments total (pages of 30/30/22). The maintainer's last word
on #47 remains the 2 Dec wave (andrei-idni's per-design reviews,
including 7347438112 to forkproven); no maintainer comment since.
After the previously known last comment (TheDarkLightX,
7428436669, 2026-12-05T00:36:36Z) there is exactly **one** new
comment:

- **jr11ikhsan, 7450427440, 2026-12-06T03:05:44Z** — "Live-node
  install trace, Bounty 03 (two production servers, main
  eb29225258bf, engine 6ea436e8)." In his words, the trace shows:
  the README quick start does not boot on a fresh clone
  (`FileNotFoundError: Missing genesis artifact:
  data/genesis.json`; `--test` does not switch the server
  environment); with a local genesis and `TAU_ENV=test` the mock
  engine never advances the head (`MINING_NOT_ELIGIBLE`), while
  the real engine (`--miner --isolated`) mines; on two live
  servers a 1,000 arrival relays with exact parity and its
  journal step row "carries inputs i1/i12/i2/i3/i4/i5 only — no
  i200, no i202"; his Text C is refused live with RULE_BUDGET
  ("rule has 347 nodes; the limit is 32 per rule"), Text C-min
  likewise (105 nodes), neither leaving a REVISION row; a second
  arrival of 600 lands whole on both nodes; restarts reproduce
  the same head and balances. His stated non-claim: "no recipient
  control (allow-list, floor, hold, refuse) runs on a live
  node — there is no production code path that feeds i200+
  inputs or consumes o200+ outputs". He also reports issue #256
  OPEN (the committed genesis does not match the bootnode's).
  His test: `tests/test_l2_b03_live_node_install_native.py` on
  branch `l2-b03-live-eb292`, CI run 47597525057 green (native
  263/0, mock 6,284/0 — his figures, not re-run here).

Read for our lane: the comment is the jr11ikhsan lane's own
live-install evidence about its arrival texts on the live shared
spec; it neither answers nor engages the forkproven revision's
six points, and no maintainer has replied to it. Its budget
figures are the live shared-rule budget (nodes/depth/bytes), a
different meter from the clause comparison screen measured in
Run 3. Its one point that touches our record is the live-node
non-claim, which matches what our own texts already state: the
receive record has no production feed on a running server today
(see "Still unproven").

## Still unproven

- **Transfer-closure wiring.** The receive step and the sweep
  are Stage A driver code over B01's held book; they are not
  wired into `engine.py`'s transfer closure, so no run here
  shows a hold taken inside a live transfer itself. Unchanged
  from 3 Dec, stated in the addendum, and in any case an
  implementation step — gated on design approval and on B01's
  merge.
- **Live-server form.** No production code path feeds the
  i33–i39 record on a running node; the runs above are
  native-engine runs through the production registration path
  and the shared-spec interpreter, not a booted server. The
  jr11ikhsan trace of 6 Dec confirms the production gap from
  the live side.
- **The §6 wording.** The revision's "costs six comparisons"
  now has a measured correction beside it (Run 3). The posted
  text stands as posted; any amendment is a coordinator
  decision, not part of this work.
- **This file's test artefact** (`tests/test_receive_owed_closers_native.py`)
  is local and uncommitted; the branch's published head does
  not yet carry it.

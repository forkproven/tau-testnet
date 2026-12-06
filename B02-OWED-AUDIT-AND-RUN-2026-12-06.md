# Bounty 02 — OWED audit and verification run (2026-12-06)

Audit of the forkproven B02 evidence record against the maintainer
checklist (STRATEGY-2026-12-04.md §5, B02 column), plus an
independent re-run of the maintainer-cases harness on the pinned
engine. Local runs and local records only; nothing was posted,
nothing pushed.

**Result in one line: the three B02 cells the strategy table left
open (row 4 A,B,A — preliminary; row 7 `holds` — table owed;
row 9 governance activation — G-case running) are CLOSED by an
independent verification run: 28 of 28 checks passed, reproduced
from the published harness. Row 17 (reproducibility) is CLOSED by
publication, verified live today. No runnable B02 cell remains
owed.**

## Setup

- Harness: `scripts/e2e_b02_maintainer.py` in the tree
  `b02-stagea-run/` — tau-testnet at a32a3ad (the tree that carries
  the shipped `getactiverules`, PR #151 line), tau-lang pinned at
  6ea436e8, Python 3.14 (`venv314`). Live production servers started
  by the repo's own e2e harness; two funded wallets (alice, bob)
  signing through `sendtx`.
- Verification run (this audit): `b02-maintainer-e2e7/`, log
  `b02-maintainer-e2e7.log`, facts
  `b02-maintainer-e2e7/maintainer-facts.json` — **all 28 checks
  passed in 52 s**, exit 0.
- Prior run spot-verified, not just cited: the 4 Dec run record's
  values match `b02-maintainer-e2e6/maintainer-facts.json` and its
  log exactly (A sha256 9f018370…, sends 9e5f69b1… / 147bb3f5… /
  3b6f411e… / 47e9024f… at revisions 7/8/9/10). Transaction hashes
  differ between runs (fresh keys are provisioned per run); every
  structural value — text hashes, revisions, heights, outcome
  accounting — is identical.
- Repo suites re-run in the same tree: `test_active_rules_view.py`
  + `test_active_rules_journal_xcheck.py` +
  `test_active_rules_resend.py` +
  `test_chain_state_snapshot_fallback.py` — **34 passed** (24 + 10,
  as the 4 Dec record claimed).

## Audit table — B02 cells (§5 rows)

| Row | Cell | Before | After this audit |
|---|---|---|---|
| 1 | Design first: one text, approval before code | ✓ 7369218916 | ✓ unchanged (not a run cell) |
| 2 | Answers from the spec the engine runs | ✓ journal + engine-produced text (§4) | ✓ unchanged; run serves journal-cross-checked snapshots |
| 3 | Apply outcome + `spec_revision` attribution | ✓ Stage A (all 5 units) | ✓ unchanged |
| 4 | A, B, A re-send, exact expected answer | ◐ preliminary, unverified | **✓ CLOSED — verification run (S checks)** |
| 5 | One text, two accounts; ownership from sender | ✓ sender join + Stage A | ✓ re-verified in run (owner join = alice) |
| 6 | Histories distinguished by journal entries | ✓ journal ledger (§5) | ✓ re-verified (4 distinct outcome rows; replay rows equal) |
| 7 | `holds` / exits for every unit not in force, budget-priced | ◐ holds table owed | **✓ CLOSED — verification run (H check + full enumeration, priced below)** |
| 8 | Replay fails closed; entries held to recorded outcomes | ✓ Stage A | ✓ re-verified (R + F checks) |
| 9 | Governance activation: answers survive re-init | ◐ G-case running | **✓ CLOSED — verification run (G checks across the RESET)** |
| 15 | Costs stated; no cost grows with the chain | ✓ anchors + 13-height parity (Stage A) | ✓ re-measured (below) |
| 16 | Restart / replay / reorg evidence | ✓ Stage A (restart, replay 13/13, fork adoption) | ✓ restart + replay re-verified here; reorg/fork adoption stands on Stage A |
| 17 | Evidence reproducible by a reader on the pinned engine | ✗ run record "available on request" (fix task F1) | **✓ CLOSED — published and independently re-run (below)** |
| 18 | Admission layer, signed txs, no harness-supplied facts | ✓ Stage A 67/67 via sendtx | ✓ this harness also runs entirely through sendtx |

## The verification run — measured results

Scenario (identical to the 4 Dec run): alice sends A
(`o26={7} && o27={9}`), alice sends B (`o26={3}`), alice re-sends A
verbatim, bob sends A verbatim; a governance update (restating
genesis o6/o7 pointwise) is proposed, voted and activated; node A
restarts; bob sends a fresh rule (`o28={11} && o29={13}`); a fresh
node C replays from block 0; a stored snapshot on C is corrupted
and re-asked; a bv[32] re-naming of o26 is submitted.

### 1. A, B, A and one text by two accounts (row 4 + row 5)

- A at h1 rev 7, B at h2 rev 8, A re-sent at h3 rev 9: the head
  text returns to A's sha256 (9f018370…) — **A is in force again
  (o26=7, o27=9) with no transaction beyond the re-send itself**.
- Bob's verbatim send of A (h4, rev 10) is recorded as its own
  outcome row — **four distinct outcome rows for the four sends** —
  and does not move ownership: the owner join resolves the A unit
  to **alice, the first advancing sender**, at the head and after
  the activation.
- The head still answers after bob's no-composed-change revision
  (the case that crashed the cross-check in the preliminary runs).

### 2. `holds` table (row 7)

Every unit not reading `in_force` in the run's setup, enumerated
from the run's own facts (`b02-maintainer-e2e7/maintainer-facts.json`):

| Height asked | Unit | Reading | Displaced accounting the view serves |
|---|---|---|---|
| h2 (rev 8) | A unit (rev 7) | `partially_displaced` | conjunct `o26 = {7}`: displaced_at_revision 8, displaced_by_tx = B's transaction (b26640d6… in this run), displaced_by `o26 = {3}`; surviving conjunct `o27 = {9}` named |
| h3 (rev 9) | B unit (rev 8) | `displaced` | conjunct `o26 = {3}`: displaced_at_revision 9, displaced_by_tx = the A re-send (069c31ef…), displaced_by `o26 = {7}` |
| post-activation | A unit (rev 7) | `partially_displaced` (unchanged) | one further record at revision 11 with displaced_by empty — the re-initialization restating, not a displacing send; owner / effect / replaced_by answers unchanged (see §3) |

Pricing against the maintainer's accounting (shared budget 10
units; `holds` at 0.1 s per question): the setup never holds more
than 3 concurrent units (A, B, the post-activation rule), every
non-`in_force` unit is enumerated above, and a head question on
this chain answers in **0.0121–0.0136 s** (median 0.0136 s,
journal: 18 entries) — an order under his per-question price. A
full sweep of all 19 heights at tip 18 took **0.37 s**. The read
serves stored rows cross-checked against the journal; it does not
consult the live evaluator and its cost is per-height, not
per-chain-history.

### 3. Governance activation — answers across the RESET (row 9)

- The update was proposed, voted, and activated (the run's
  activation lands at h16–17; 13 journal entries, a `reset` among
  them).
- **Every height 1..tip answers available after the activation —
  no height is dark** (`unavailable: []`).
- **The view at every pre-activation height is unchanged**
  (5 heights compared, `diffs: []`); the head still answers
  A, B, A's state (o26=7, o27=9) — B did not come back; the owner
  join still resolves the A unit to alice.
- Bob's post-activation rule takes and is answered (o28=11) and
  is attributed to **bob's own transaction at its own position**
  (rev 9 at h18 — the repeated revision number across the reset
  is keyed by (height, spec_revision), the third defect the
  maintainer's cases exposed on 4 Dec).
- Node A restart: the same view at every height (`diffs: []`).

### 4. Replay fails closed; the second worker; commit order (rows 8, 15)

- Fresh node C replaying from block 0 answers the same view at
  every height, byte for byte (**19 heights, `diffs: []`**), and
  its outcome rows equal node A's on every chain-determined field
  (5 rows each; interpreter-local request_id/diagnostics excluded,
  as disclosed in the Stage A addendum).
- Fail-closed, measured again: a stored snapshot row on C was
  overwritten with a corrupted text (`o26 = {99}` at rev 8); the
  view never served it — it answered the journal reconstruction,
  sha256 8b4958ce…, the true hash.
- Width: after o26 was committed at bv[64], a rule naming o26 at
  bv[32] was refused at admission — `TX_REJECTED / REJECTED_RULE`,
  "Incompatible type information in o26, expected :bv[64], found
  :bv[32]" (a harness step, recorded verbatim in the facts; the
  view never reads a live worker, so no unit's answer depends on
  worker order).
- Commit order (as recorded 4 Dec, unchanged by this run): the
  block's commit record pins its journal head; rule outcomes and
  spec snapshots are recorded from the block's snapshot metadata
  at the same commit seam (`chain_state._record_rule_view_data`);
  the view cross-checks stored rows at serve time against the
  journal segment the commit record pins.

### 5. Reproducibility (row 17)

- Published 4 Dec: `B02-MAINTAINER-RUN-2026-12-04.md` and
  `scripts/e2e_b02_maintainer.py` on forkproven/tau-testnet,
  branch `bounty02-active-rules`, commit
  331855e7c1758a3c2a672a3bdc30fecc172f7fd5. **Verified live today
  via the GitHub connector** (both files read back from that
  branch; the run record's first lines and the harness header
  match the local copies).
- Independently re-run today from that published harness:
  28 of 28 checks passed (this record). Nothing in the counts
  rests on private code or a mock engine.

## The preliminary failures — provenance, untangled

The strategy warned that the preliminary harness runs
(`b02-maintainer-e2e` … `e2e5`) must not be quoted raw. The full
sequence, from the logs:

- Run 1 (e2e): 5 of 25 failed — A,B,A head answer, owner join,
  both post-activation answers, and a run-level exception. These
  were **real defects in the shipped view**, not harness noise:
  (i) the stored-units accumulation kept each exact text at its
  first-sent position, so a re-initialization composed A, B, A as
  A, B and the displaced unit silently returned; (ii) the journal
  cross-check crashed on a block that changes no composed text;
  (iii) snapshots keyed by the bare spec_revision number collided
  across the activation. All three are fixed in the tree this run
  used; the 4 Dec record's "Corrections" section is accurate.
- Runs e2e2–e2e5: 2, 2, 1, 1 failures respectively — the same
  defects closing one by one (cross-check crash, then the
  post-activation rule, then its attribution).
- Run e2e6 (4 Dec) and this audit's e2e7: **28 of 28 passed**.
- One harness-environment artefact appears in every run's node
  boot log and touches no check: `AttributeError: module
  'multihash' has no attribute 'encode'` printed by a node
  subprocess at startup (a library mismatch in the environment);
  the boot check passes and every answer is served over the
  journal path regardless. Recorded here so the line is never
  mistaken for a view failure.

## Issue #42 movement (fetched today via the GitHub connector)

146 comments total. Our addendum is 7409935754 (4 Dec 11:19 UTC).
Everything after it, attributed:

- The only maintainer word after our addendum is 7413739715
  (andrei-idni, 4 Dec 14:02 UTC): "No design is approved yet for
  bounty 01, 02 or 03. Approval is given by the maintainers as a
  comment on the bounty's issue…" — no B02 decision, no new list
  for anyone.
- jimb000o 7411237693 (4 Dec 12:17 UTC): answered the seven
  points by editing his text (edit 14) — text-level answers,
  claiming both cases "ran through blocks with a voted activation
  on the pinned engine"; no public run record accompanies the
  claim in the comment.
- Rival texts/notes after our addendum: nikifers85 ×3
  (7410559423, 7410943009, 7411191855), marox-cyber ×3
  (7410014019, 7411286752, 7416696133), etoneretoner-cmd ×2,
  TheDarkLightX 7412220885 and a consolidated rival design text
  7428686561 (5 Dec 00:50 UTC, "decision ledger for committed
  replay"), kioway-dev 7417254328, shahmeer-khaskheli 7412583976,
  padit8035-glitch 7414932451, notonelikeme-cmd ×2 (process
  questions), yasproducties-code 7446597949 (5 Dec 22:20 UTC,
  newcomer interest). jr11ikhsan posted 7412268632, an `owns`
  addendum 7419827293 (4 Dec 18:02 UTC) and live reorg evidence
  7450656298 (6 Dec 03:23 UTC) — the Neymar lane's own posts, not
  part of the forkproven record.
- **Last comment on the issue: 7451134055 (marox-cyber, 6 Dec
  03:58 UTC)** — a note that main has moved to eb29225 (5 Dec,
  ci/reorg work) with a committed-accessor change touching the
  v9 §5 comparison source. **Nothing newer exists** — the
  connector's final page ends at 7451134055, matching the known
  last comment exactly.

## Still unproven

- **No maintainer re-read.** The verification above is ours; the
  label on #42 has not moved since 2 Dec and no design is
  approved. Nothing in this record changes that.
- **Main has moved** (eb29225, 5 Dec). Our evidence stands on the
  tree that carries the shipped view (a32a3ad, PR #151 line) with
  tau-lang pinned at 6ea436e8 — the basis the design is judged
  on. A run against current main would be a different artefact:
  the view is not on main, and marox-cyber's 7451134055 notes the
  committed-accessor change that would alter the §5 comparison
  source. Not run, not claimed.
- **Reorg / fork adoption for B02** stands on the Stage A record
  (13/13 heights byte-identical, fork adoption), not on this
  harness, whose checks cover restart and replay. Node D (fork
  tree) is provisioned by the harness but no check in the 28
  exercises it.
- The (W) width refusal and (C) read-cost figures are harness
  steps recorded in the facts, not pass/fail checks; they are
  quoted as measurements, not as checks passed.

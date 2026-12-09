# Item 6 Part C — The February boundary on two live nodes (Tau B01, lab 2026-12-08)

Lab only, local. Nothing posted, pushed, or emailed.
The two-node form of Item 6 (`item6-february-boundary.md`
holds Parts A and B: the period arithmetic and the apply
path). Rig: `item6b_driver.py`, the item3 two-node rig
(server.py processes, composition tree, own genesis
`tau-livenode-k01b`, loopback, libfaketime boots); facts
`item6b-facts.jsonl`.

A monthly standing payment of 500 to CAROL is installed
under controlled wall time and stepped across the boundary.
CAROL's balance is the firing ledger (+500 per firing),
checked on **both** nodes after every phase, with post-stop
database parity (blocks / accounts / rules / events) after
every phase. **All 11 phases matched their predictions
exactly, with parity true at every layer in every phase.**

| Boot (wall time) | Action | CAROL after | ALICE fires | BOB fires | Head |
|---|---|---|---|---|---|
| 2027-01-30 12:00 | install ALICE's rule (anchor 2027-01-31) | 0 | 0 | — | 3 |
| 2027-01-31 00:01 | probe block | **500** | 1 (p0) | — | 4 |
| 2027-02-27 23:59 | probe block | 500 | 1 | — | 5 |
| 2027-02-28 00:01 | probe block | **1,000** | 2 (p1) | — | 6 |
| 2027-03-30 23:59 | probe block | 1,000 | 2 | — | 7 |
| 2027-03-31 00:01 | probe block | **1,500** | 3 (p2) | — | 8 |
| 2028-01-30 12:00 | install BOB's rule (anchor 2028-01-31) | **2,000** | 4 (p11) | 0 | 11 |
| 2028-01-31 00:01 | probe block | **3,000** | 5 (p12) | 1 (p0) | 12 |
| 2028-02-28 23:59 | probe block | 3,000 | 5 | 1 | 13 |
| 2028-02-29 00:01 | probe block | **4,000** | 6 (p13) | 2 (p1) | 14 |
| 2028-03-31 00:01 | probe block | **5,000** | 7 (p14) | 3 (p2) | 15 |

What the run measures, beyond Parts A/B:

- **The clamp returns to the 31st on live nodes**: ALICE's
  rule fires Feb 28 and then Mar 31 — the February clamp
  does not drift the schedule, in the node's own sweep, not
  only in the period functions.
- **Leap February on live nodes**: BOB's rule does **not**
  fire on the 2028-02-28 23:59 probe and fires on
  2028-02-29 00:01. The 28th is not the boundary in a leap
  year, and the node knows it.
- **Skip semantics, live**: between the 2027-03-31 block and
  the first 2028 block, ALICE's rule sees no blocks for
  periods 3–10. On the first 2028 block it fires **exactly
  once**, for its then-current period (p11) — the skipped
  periods are not caught up. This is the documented
  behaviour (design §8, decision 4 concerns the same rule
  for deferrals); here it is measured on the node, with the
  counter moving 3 → 4, not 3 → 12.
- **Probe mechanics**: `createblock` refuses an empty
  mempool ("Create block skipped: Mempool is empty"), so
  each probe block is carried by a 1-unit BOB → ALICE
  transfer (ALICE's rule has `on_arrival = 0`; CAROL's
  balance is untouched by the probes).

## One registry fact the run surfaced

The shipped standing-payment template
(`TEMPLATE_STANDING_PAYMENT_CLAUSE`) **cannot be registered
through the live offer path**: the policy worker refuses a
clause that reads no input stream — measured verbatim in
`item6b_diag.py`: `TX_REJECTED — "clause cannot be
evaluated: it reads no input stream"`. The tree's own
native tests note the same refusal
(`test_apply_lifecycle_branch_native.py`: "Reads i1 because
the policy worker refuses a clause that reads no input").
A vacuous read does not survive the worker's probe either
(`i1 >= 0` is decided without asking for i1; measured, same
diagnostic). The clause this run registered therefore
guards the template's legs on the trigger kind `i30` being
one of the three values the engine itself feeds on every
payout evaluation (1 arrival / 2 submitted / 3 clock,
`consensus/payouts.py`) — true on every real step, and the
probe must ask for `i30` to decide it. The legs are the
template's unchanged (fire; 500 to recipient 0; no verdict
stream), and registration of the guarded text is verified
in the diagnostic before the run. This is a fact about the
registry's admission screen, not about the calendar: the
calendar behaviour above is the engine's, exercised
through a clause whose verdict is unconditional on every
path the engine can feed it.

## Verdict — Item 6 Part C

**TERBUKTI.** The February calendar executes correctly on
two live nodes: clamp-and-return without drift, leap-year
boundary on the 29th, no early or duplicate firings, skip
semantics measured live, parity at every layer after every
phase. With Parts A and B, Item 6 is closed.

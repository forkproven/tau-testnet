# Item 6 — The month-end / February calendar boundary, isolated and run (Tau B01, lab 2026-12-08)

Lab only, local. Nothing posted, pushed, or emailed.
Closes the February half of open item 2 of the B01 design
(§8): the design's lifecycle runs cross Nov → Dec, Jayanng's
announced design claims February semantics without published
text, and no run of ours had crossed February or isolated a
period ending exactly on a month boundary. The maintainer's
canonical calendar case (gmikeyg, 20 Nov) is a payment dated
the 31st in a short month.

The tree's month semantics (`consensus/periods.py`): the
anchor's day-of-month is kept, clamped to the target month's
last day, and recomputed from the anchor every period — so
clamping must not drift. Three parts: the period arithmetic
itself (A), the production apply path at exact-second
boundaries (B), and two live nodes under controlled wall
time (C, `item6b-february-twonode.md`).

## Part A — the boundary matrix of `periods.py`

Driver `item6_driver.py`, facts `item6-facts.json`.

Period starts for a **31st anchor**, monthly:

| Anchor | p0 | p1 | p2 | p3 | p4 | p5 | p6 |
|---|---|---|---|---|---|---|---|
| 2027-01-31 | 2027-01-31 | **2027-02-28** | **2027-03-31** | 2027-04-30 | 2027-05-31 | 2027-06-30 | 2027-07-31 |
| 2028-01-31 | 2028-01-31 | **2028-02-29** | **2028-03-31** | 2028-04-30 | | | |
| 2027-03-31 | 2027-03-31 | 2027-04-30 | **2027-05-31** | 2027-06-30 | | | |

- February clamps to its real last day — the 28th in 2027,
  the **29th in leap-year 2028** (and 2026-01-31 → p1
  2026-02-28) — and the very next period **returns to the
  31st**: the clamp does not drift, from either a January
  or a March anchor.
- An anchor that is itself in February keeps its own day:
  2027-02-28 → p1 2027-03-28.
- `period_index_at` at exact instants (anchor 2027-01-31):
  2027-01-30T23:59:59Z → −1 (not started);
  2027-02-27T23:59:59Z → 0; **2027-02-28T00:00:00Z → 1**;
  2027-03-30T23:59:59Z → 1; **2027-03-31T00:00:00Z → 2**;
  2027-04-30T00:00:00Z → 3; 2027-05-31T00:00:00Z → 4.
  The boundary instant belongs to the new period, the
  second before it to the old one — no gap, no overlap.
- February window validation: period 0 of the 2027 anchor
  is exactly 28 days ([Jan 31, Feb 28)). A settlement
  window of exactly that length is accepted
  (`window_bounds` returns [2027-01-31, 2027-02-28)); one
  second longer raises "window extends past the period
  end". The window check is measured against the month's
  real length, not a nominal 30/31 days.

## Part B — the production apply path at the boundary

Same driver, the K-05 Chain harness (scripted legs, as in
the K-05 tests and Item 5's harness runs — the calendar
logic under test, `period_index_at` + `clock_due_period` +
the block-end sweep + `settle_clock`, is 100% production
code; the evaluator decides only the legs, which is stated
plainly). Monthly due rules, blocks at exact-second
timestamps; **every one of the 20 steps matched its
expectation** (fires delta and payment delta both):

**Feb 2027, anchor 2027-01-31, max_fires 10** — fires at
2027-01-31T00:00:00Z (p0), 2027-02-28T00:00:00Z (p1),
2027-03-31T00:00:00Z (p2), 2027-04-30 (p3), 2027-05-31
(p4); no fire at 2027-01-30T23:59:59Z, none at
2027-02-27T23:59:59Z, **no second fire at
2027-02-28T00:00:01Z**, none at 2027-03-30T23:59:59Z.
Five firings, settlements `clock:<rule>:0` … `:4`, 50 paid.

**Leap Feb 2028, anchor 2028-01-31** — fires 2028-01-31
(p0); **no fire at 2028-02-28T23:59:59Z** (in a leap year
the 28th is not the boundary); fires 2028-02-29T00:00:00Z
(p1) and 2028-03-31 (p2). Three firings, 30 paid.

**A period ending exactly on the boundary instant** —
anchor 2027-01-31 with `end_period_index = 1`: period 1 is
[2027-02-28, 2027-03-31), ending exactly at the March
boundary instant. The rule fires p0 and p1 and is **inert
at 2027-03-31T00:00:00Z itself** and forever after
(checked again 2027-04-30): the end condition is read at
the same instant the next period would begin, and the rule
does not fire a period past its end. Two firings, 20 paid.

## Part C — two live nodes

`item6b-february-twonode.md`: the same calendar stepped on
the two-node rig under libfaketime, including the live
skip-semantics measurement (periods with no blocks are
skipped, never caught up) and one registry fact the run
surfaced about the shipped standing-payment template.

## Verdict — Item 6

**TERBUKTI.** The month-end / February case is isolated
and run at all three levels: the period arithmetic clamps
to February's real last day (28th, or 29th in a leap year)
and returns to the anchor day without drift; the apply
path fires exactly at the boundary instants — never a
second early, never twice, never past an end period that
lands on the boundary; and the two-node run in Part C
executes the same calendar under controlled wall time.
Design §8 open item 2 is closed.

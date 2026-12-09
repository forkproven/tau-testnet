# B01 — K-05 enforcement: the cap as behaviour, not as a bound on paper (2026-12-07)

**Verdict: ENFORCED, measured.** clHODL's hit (7458218821) was
correct on the pre-amendment head: the end-of-block sweep stepped
all 130 due rules at once — the §3 figure of 128 was a design
bound, not behaviour. With the K-05 amendment applied to a copy
of the pinned tree, the saturation run now shows the cap
enforced, the remainder **deferred (not skipped)**, the cursor
**surviving a real cold restart through the node's own database
writer/loader**, and every rule settling exactly once.

Run: `tests/test_k05_enforcement.py` (E1, E2) in the amended tree
(`gap-widen-2026-12-07/b01-k05/tree` — the composition tree plus
the K-05 diff to `consensus/payouts.py`, `consensus/engine.py`,
`db.py`; nothing else touched). Both tests passed; the full
T1–T10 record is in B01-K05-TESTS.md.

## E1 — Saturation at 300 due rules (2.3× the cap)

300 owners, each with a weekly due rule paying 10 to a common
sink, all due in period 0:

| Block | Stepped this block | Cumulative settled | Cursor after |
|---|---|---|---|
| 1 | 128 | 128 | owner #128 (sorted order) |
| 2 | 128 | 256 | owner #256 |
| 3 | 44 | **300** | cleared (None) |

Every one of the 300 rules settled **exactly once**, under its
own period-0 settlement id (`clock:<rule_id>:0`); the sink
received exactly 300 × 10 = 3,000. No rule was skipped, none
fired twice, and the deferred rules' due points stayed open
between blocks (checked at the book level in T1).

## E2 — The cursor survives a real cold restart mid-backlog

130 due rules; block 1 steps 128 and sets the cursor. The book is
then written to a **fresh SQLite database through db.py's own
`_write_payout_rows`** (the writer the atomic canonical save
uses; the cursor rides a one-row meta table beside
`payout_rules_v1`), the connection is closed, and the book is
rebuilt cold through **`load_payout_state` + `PayoutBook.restore`**:

- Restored cursor == the cursor at write time (owner #128).
- Restored book root == the root at write time.
- All 130 rules present.
- The restarted book drains the backlog in one more block: the
  remaining 2 rules settle, total 130 settled exactly once,
  cursor cleared, sink 1,300.

(The writer is a building block of the atomic save and does not
commit on its own; the test commits as the production caller
does — recorded here because the first version of this test
found exactly that contract by failing on it.)

## What this closes

The sharpest open wound in the B01 record — a rival's verified
reproduction that our bound was unenforced — is now answered at
the same level PR #178 answers for its 16-run cap, at our 128
bound, with the two properties a cap alone does not give:
deferral with a consensus-state cursor (so every node resumes
the same backlog after any restart) and an exactly-once drain.
The amendment's root is byte-identical to the pre-amendment root
whenever no cursor is outstanding, so non-saturated chains are
untouched (T10: 136 baseline tests pass unchanged; see
B01-K05-TESTS.md).

Nothing was posted or pushed; lab only.

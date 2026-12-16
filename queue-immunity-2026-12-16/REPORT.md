# Bounty 01 queue-capacity check — 2026-12-16

Model artifact for the clock design in
`B01-CONSOLIDATED-DESIGN-2026-12-10.md` (§4–§5), forkproven.
Deterministic model: `model.py`; raw output: `results.json`.
Reproduce with `python3 model.py` (rewrites `results.json`).

## Parameters modelled

- Sweep: at most 128 due rules stepped per block, persisted cursor,
  deferral never skipping, owner-lexicographic resume.
- A refused/insufficient/malformed rule that is actually stepped
  consumes 1 attempt and the cursor advances (rotation, not
  head-blocking). A rule deferred above the 128 bound consumes
  nothing; the cursor resumes next block.
- No distinct-text penalty in sweep service: S(D) = 128 for all D.
- Resident distinct-text cap is a proposal: 2 aggregate (p90 rule);
  4 under the median rule. Beyond the cap a text is refused at
  install, fail-closed.
- Book cap 4,096 rules, one per owner.

## Admission readings

- Cap = 2 (proposed): a six-text schedule is inadmissible — texts
  3–6 are refused at install, so the schedule cannot form.
- Cap = 4 (median rule): texts 5–6 are refused; the schedule
  cannot form.
- Cap rejected or raised to 6 or more: the schedule forms and the
  sweep results below apply.

## Measured (deterministic model; ordinary funded wakes, 1 step each)

| Case | pending @6 | @2,880 | @86,400 | served @86,400 | missed/lost/duplicated |
|---|---|---|---|---|---|
| Six texts, 15 due/block (ABCDEFABCDEFABC) | 0 | 0 | 0 | 1,296,000 | 0/0/0 |
| Paired, at most 5 texts/block, same 2-block totals, 15/block | 0 | 0 | 0 | 1,296,000 | 0/0/0 |
| Control, 5 texts, 16 due/block | 0 | 0 | 0 | 1,382,400 | 0/0/0 |
| Boundary probe, 129 due/block, 6 texts | 6 | 2,880 | 86,400 | 11,059,200 | 11,050,944/0/0 |

Per-text pending and oldest age are 0/empty at every checkpoint in
the first three cases; maximum age at service is 0 blocks. The
boundary case grows exactly +1 pending per block (129 arrivals
against 128 attempts), oldest pending age 669 blocks at block
86,400: the queue grows only past the stated 128 floor, never from
distinct-text count.

S(D) = 128 for D = 1..12, flat. S(6) = 128, which is 8.5x the
15-due-per-block load above.

## Assumptions and honest limits

1. Ordinary wakes succeed in 1 step when stepped. Refusal
   consumption exists in this design too, but only for rules
   actually stepped and refused; a deferred rule consumes no
   attempt. If all 15 wakes were refusing rules re-due every block,
   128 attempts still exceed 15 and rotation serves all of them.
2. This is a count bound, not a wall-time bound. Evaluation
   measures 0.09 s/step at 2 resident texts (a full sweep is about
   11.5 s of evaluation). Build/evaluation cost at 6 resident texts
   is unmeasured — that is why the resident cap is proposed at 2.
   The claim here is about queue mechanics, not 6-text build cost.
3. Stated scale is at most 4,096 accounts sharing at most 2
   resident texts. This is a small stated bound, not a claim of
   large-population monthly throughput.
4. Arrivals join before the sweep; owner order is instance order.
   Any order gives identical totals here because 15 is far below
   128.

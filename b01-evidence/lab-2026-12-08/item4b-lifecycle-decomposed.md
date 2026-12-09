# Item 4b — Combined two-node lifecycle with the DECOMPOSED clause installed (2026-12-08)

Lab only. Two live nodes (proposer + follower, separate
`server.py` processes, own databases), loopback TCP, own
genesis (`tau-livenode-k01b`), composition tree
`b01-f2f3-run/tree` @ 73d37e88, `venv314-twonode`. Drivers
`item4b_driver.py` + supplements `item4b2_driver.py` /
`item4b3_driver.py`; raw facts `item4b-facts.jsonl`; logs
`item4b-proposer.log` / `item4b-follower.log`. Nothing
posted, pushed, or emailed.

This is Item 4 re-run with the Item 1b fix installed: the
served composition clause is the **decomposed form**
(clause sha256 `85ad0d5a4a92ee…`, 31 comparisons — the
item1b-texts.json text), and one lifecycle stage splits an
amount the old form got wrong (300,000). Three deliberate
differences from Item 4, all recorded in the facts:
(1) the decomposed clause replaces the canonical one
everywhere (offer/accept/install and CAROL's/BOB's rules
below all carry it); (2) genesis funds BOB with 1,000,000
(Item 4: 10,000) so the 300,000 stage can run — genesis
file sha256 `f8f649ef660e…`, so absolute BOB balances
differ from Item 4 while every stage mechanic is the same;
(3) the reorg phases are **not** re-run (see "Not run").

Disclosure, in Item 4's own pattern: the run executed as
three driver processes on **one pair of databases and one
genesis**, one continuous chain, head 0→25. The main
driver was killed by a service restart after the IB phase
(facts through IB are complete); `item4b2_driver.py`
resumed on the same trees/DBs (recorded as
`resume/resume_setup`), and `item4b3_driver.py` resumed
again for the final big-split route (recorded as
`resume2/resume_setup`). The two resumes were forced by
two measured failures of the big-split stage itself —
both are stages of this report, not incidents hidden from
it (§ "The big split" below).

Accounts: ALICE 10,000 · BOB 1,000,000 · CAROL 0 at
genesis, fee 10. "Parity" = the two databases compared
directly after the step (blocks / accounts / payout rules
/ payout events). **Parity was all-true after every one of
the 30 step records.**

## Stage-by-stage verdicts

| # | Stage | Verdict | Measured |
|---|---|---|---|
| 1 | Send funds (S4: BOB→ALICE credit 2,000) | PASS | Head 4; BOB −2,010 (2,000 + fee); parity all true |
| 2 | Automatic split on arrival (S4) | PASS | ALICE +1,400 free (9,980→11,380), **held 400**, CAROL +200; settlement `arrival:sale-credit-2000` on both nodes — the decomposed clause's legs at 2,000, identical to the old form's, as the Item 1b regression requires |
| 3 | Portion to allowance (the held pot) | PASS (as the design's held/allowance pot) | Held = 400 after S4, identical on both nodes; no separate allowance object in this tree (as Item 4) |
| 4 | Partial spend (S6 draw-1, 100 of 400) | PASS | Head 6; ALICE 11,380→11,480, held 400→300, CAROL 200→190 (executor fee); settlement `draw-1` exactly once, both nodes |
| 5 | Time lock (S5: draw 100 before the 3 Dec gate) | PASS | Draw **refused**; balances and held unchanged; period-1 skip consumed (`clock:…:1`); parity all true |
| 6 | Pacing cap (S7: second draw in same period) | PASS | **Refused** (150/period cap); held stays 300; parity all true |
| 7 | Expiry + refund (S8: new period, draw 150 + sweep) | PASS | Head 8; ALICE 11,480→11,780 (+150 draw, +150 refund), held 300→**0**, CAROL 190→180 (fee); settlements add `draw-3` + `clock:…:2` |
| 8 | Refund draw against empty pot (S9) | PASS | **Refused**; held 0, balances unchanged; period-3 skip consumed |
| 9 | Refund to sender with recipient OFFLINE | **NOT RUN — harness/design does not support it** | Same as Item 4: the refund is a block-end sweep to the rule owner executed by the chain; no "recipient offline" path exists in the design |
| 10 | Locked rule (L1–L5: CAROL installs a LOCKED arrival rule; BOB→CAROL 1,000) | PASS | Head 16; ALICE +200 (11,780→11,980, the 20% route), CAROL +800 (300,150→300,950), BOB −1,010; settlement `arrival:locked-credit-1000`; rule restored identically after restart (L5); parity all true |
| 11 | Both nodes same state (parity) | PASS for every stage | Parity all-true (blocks/accounts/rules/events) after **every** step, S1 through B3G4; final head 25 `67104298d64e…` on both nodes |
| 12 | Restart one/both nodes mid-lifecycle | PASS | Restart probes after install (S3b), after the arrival settlement (S4b), at the final composition state (S9b), of the locked rule (L5), and a cold restart of **both** nodes followed by a fresh 555 transfer (CR): CAROL +444 (80%), ALICE +111 (20%), BOB −565 incl. fee; parity intact throughout |
| 13 | Insufficient balance (IB: BOB→CAROL 999,999) | PASS | Rejected at admission, verbatim: `INSUFFICIENT_FUNDS — "Sender balance 696375 cannot cover transfers 999999 plus estimated fee 10"`; accounts byte-unchanged; parity held |
| 14 | Rule update (UR1/UR2: re-offer + accept of the percentage clause for ALICE) | PASS | Both txs confirmed on both nodes (head 18→19); balances moved by fees only; parity all true. (Run by the first supplement after the main driver was killed — recorded, see Disclosure.) |
| 15 | Cancellation | **NOT RUN — not supported by this tree** | Same as Item 4: no payout-rule cancel/revoke transaction exists in the composition tree |
| 16 | Month-end calendar boundary | PARTIAL — crossed, not isolated | Same as Item 4: the trace crosses Nov→Dec (install 30 Nov, settlements/draws through 16 Dec, weekly anchor 2026-11-25) with all settlements normal; a period ending exactly on a month boundary was not isolated |
| 17 | **Big split: 300,000 arrival under the decomposed clause** | **PASS** (on the third route; two failed attempts measured and recorded, below) | Settlement `arrival:big-credit-300000-v3` **executed on both nodes** (block 25): BOB +210,000 free (396,325→606,325), **held 60,000**, ALICE +30,000 (12,081→42,081), CAROL −300,010 (credit + fee). Exactly floor(300,000 × 70/20/10 / 100). The old single-product form settles the 70% leg as **42,227** at this amount (Item 1, measured) |
| 18 | Reorg in the middle of settlement | **NOT RUN — by the brief for this item** | Not re-tested; **no recovery claim is made**. The follower-persistence defect stands exactly as documented in Items 3 and 4 |

## The big split, in full — two failures, then the proof

The stage was designed as BIG1–BIG4: CAROL registers the
decomposed clause and installs it as her composition rule
(caps 1,000,000), then BOB→CAROL 300,000 splits under it.
It took three routes; all three are in the facts.

**Attempt 1 (BIG1–BIG4, main driver).** Offer and accept
confirmed (head 10→11). The install was **rejected at
admission**, verbatim: `Malformed payout_rule_install: an
end condition requires the clock trigger` — the install
carried `end_period_index: 5` without `due`. The 300,000
credit then landed as a plain transfer (head 12; CAROL
170→300,170, no split, parity all true). A harness error
in our install shape, measured and recorded — not an
engine defect: ALICE's working install carries the end
condition *with* `due`.

**Attempt 2 (BIG3F/BIG4F, first supplement).** The install
was corrected to `due + on_arrival + end_period_index 5`
— and **rejected at apply**, verbatim from the proposer
log: `TX REJECTED during apply: ["Payout install ignored:
the installed rule is locked; changing it needs the
destination's signature"]` (miner: `rejected
tx-…-payout_rule_install (payout_not_installed)`). On this
path an owner holds **one** installed rule: CAROL's slot
is taken by her LOCKED percentage rule (stage 10), and
replacing a locked rule is refused without the
destination's signature. No rule was installed; the
second 300,000 credit also landed plain (head 21; CAROL
→601,394, parity all true). This is a measured property
of the tree's install path, found by this run; it is
reported here as a fact about install semantics, not as a
defect claim — the lock is doing what a lock is for.

**Attempt 3 (B3G1–B3G4, second supplement) — the proof.**
The route moved to BOB, who holds no installed rule:
CAROL offered him the decomposed clause, BOB accepted and
installed it (due + on_arrival, end_period_index 5, caps
1,000,000/1,000,000, recipients BOB/ALICE; install tx
**confirmed**, head 24), and CAROL→BOB 300,000 settled at
block 25 as in the table above: legs **210,000 / 60,000
held / 30,000**, executed identically on both nodes, the
settlement present in BOB's rule book on both databases.
End-to-end, on two live nodes, the decomposed clause
settles the amount the old form settled wrong — the
clause-level proof of Item 1b now has its lifecycle
counterpart.

Closing check: after B3G4 both nodes were stopped and
their state hashes recomputed offline (`item4b-statehash.py`,
the Item 4 script): **rc 0 on both nodes, head 25
`67104298d64e…` on both, recomputed state hash equals the
head header's state hash on both** (`ca3f7605d669…`).

## What was not run, stated plainly

- Reorg leg (stage 18): not re-run, by the brief for this
  item. Nothing in this run touches, mitigates, or claims
  anything about the follower-persistence defect of Items
  3/4.
- Offline-recipient refund (stage 9) and cancellation of
  an installed payout rule (stage 15): no such path /
  transaction in this design/tree — not run, as in Item 4.
- A dedicated month-end period-boundary case (stage 16):
  crossed, not isolated — partial, as in Item 4.
- Everything else in Item 4's chain ran, on two live
  nodes, with the decomposed clause installed, and the
  numbers above taken from the databases after each step.

## Files

- `item4b_driver.py`, `item4b2_driver.py`,
  `item4b3_driver.py` (the two recorded resumes),
  `item4b-facts.jsonl`, `item4b-driver.out`,
  `item4b2-driver.out`, `item4b3-driver.out`,
  `item4b-proposer.log`, `item4b-follower.log`,
  `item4b-statehash.py`, final DBs `item4b-*-data-final/`.

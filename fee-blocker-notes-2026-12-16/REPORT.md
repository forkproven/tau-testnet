# Fee and grant-blocker notes — traceability

Source: `B01-CONSOLIDATED-DESIGN-2026-12-10.md` on this branch
(commit `88e0fa70377cc98a87fb339a210bef5b1ae6ba02`, blob
`2186f185c161343bc9c8f105a78180176c8943ff`, SHA-256
`fa0827ffcbdd4375aa7d768d9bbb2a7d9334b47a6cb6f6e7ebb5db9cda33e175`).
Line references below are to that pinned file.

## Remove fee: the debit matrix corrects the summary

The section 1 summary (lines 57–59) groups signed interactions
(install, remove, submitted execution) as paying main's fee.
The measured debit matrix later in the same file corrects that
summary explicitly:

- Lines 1553–1554: a successful install or execution pays one
  fee-query step (`o9 + o8`) under the signed `fee_limit` and
  increments the sequence; a successful remove increments the
  sequence fee-free.
- Lines 1586–1587: accepted install pays one fee-query step
  (o9+o8) under `fee_limit` and consumes its sequence; accepted
  remove pays no fee — it is not a fee-bearing type — and
  consumes its sequence.
- Lines 1594–1595, verbatim in substance: "Correction to
  section 1: remove does not pay main's fee."

So the measured position is: remove is fee-free and consumes
its sequence; install/execution pay the fee-query step
`o9 + o8` (o9 = 10 per evaluation step). Where the summary and
the debit matrix differ, the debit matrix is the measured
reading and the summary is superseded on this point.

## Grant draw blocker

Create escrow 5,000 plus fee 10 and full refund are proven on
the node; draw 500+500 and refund of the remaining 4,000 are
clause-level only. The blockers on the canonical tree are the
`bv[64]` versus `bv[384]` width boundary (wide arithmetic
`bv[384]` seeds and evaluates when typed consistently;
retyping a shared input stream fails at seed — pinned file
lines 522–523) and the seed stream-29 typing: the unpatched
tree cannot seed a stream-29 clause at all, so grant-clause
co-residence and draw are not node-proven on that tree. Draw
on the node is therefore stated as not proven, not as a
measured result.

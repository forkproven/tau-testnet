# Idle-chain wake — single-node live run

Run 10 December 2026 on the integrated lab tree. Real miner,
block builder, SQLite database, and block-apply sweep; empty
mempool in every scenario. Clause evaluation was scripted legs
and eligibility/BLS stubbed exactly as the retractable-wake
tests do; miner gate, builder re-check, seal, persistence, and
sweep are the tree's own code. This is a single-node live run,
not a two-node run, and not native clause evaluation in the
wake block — stated limits. Raw output: `probe-idle-live.out`;
probe: `probe_idle_live.py`.

Measured:

- Funded due rule, ordinary interval 3,600 s (only the clock
  wake can seal): one wake sealed block 1 in 0.161 s wall, the
  sweep settled in that block (recipient +5,000, mempool 0
  throughout); a second attempt sealed nothing.
- Not-due rule: sealed nothing, head unchanged.
- Builder re-check both ways: refused an empty block with
  nothing due; sealed with a due rule. The miner hint is not
  trusted.
- Unfunded due rule at an accelerated 5 s wake interval,
  polling every 0.25 s for 11 s: 3 blocks sealed at 0.18 s,
  5.44 s, 10.64 s; one insufficient signal total; no flood.
- Default 30 s interval: first wake sealed, three immediate
  retries sealed nothing; gate closed at 29 s, open at 31 s;
  2 s scan throttle verified.

Not claimed: a two-node run, native clause evaluation in the
wake block, or proposer-eligibility behaviour beyond the
existing gate.

# Royalty 5% of 101 — rerun 2026-12-16 night

Harness: `scen2_driver.py` + `rig.py` copied unchanged from
`b01-scenarios-2026-12-09/` (two-node rig, proposer + follower,
K-05 design tree via `tree-src` symlink, frozen clock
2026-12-16 12:00 UTC, weekly period index 3). Run wall time
28m56s, exit 0, all 11 steps + genesis completed.

## Measured deltas (identical on both nodes; parity true every step:
blocks/accounts/rules/events/grants/genesis equal, head hash equal)

| step | payer DAVE | owner BOB | royalty CAROL | proposer |
|---|---|---|---|---|
| credit 101 `scen2-credit-a1` (block 6) | −111 | +96 | +5 | +10 |
| replay same tx id, fresh sequence (block 7) | −111 | +101 | +0 | +10 |
| second distinct credit 101, same period (block 8) | −111 | +96 | +5 | +10 |

So the named case is measured on node tonight: a 101 credit
splits 96 to the owner and 5 royalty to the recipient, exactly
one fee of 10 charged; replaying the same crediting tx id pays
the royalty zero additional times (settlement-id idempotency);
a second genuine credit in the same period pays a second royalty
— "once" is per settlement, not per period, unless the period
cap is set to the royalty amount.

Mallory capped form in this driver: install was refused (period
cap below one execution shape rule), so her two credits landed
whole (+101/+101, royalty 0). The installable capped form
(max_per_execution 5, max_per_period 5) was proven in scen2b on
2026-12-09, not rerun tonight.

## Evidence

- `scen2/facts.jsonl` SHA-256
  `81ed4b9d65778e537e6835892752b8db6d4bcaf0136a074f7a386d5cd7d40d2d`
- `scen2-rerun.out` SHA-256
  `ef32af152ad68d44aedb30f6f5149ec869104fd5907b2a26b62f5b4fdbebd926`
- Credit block 6 hash
  `24f098ef2f69d825041b837242d7c8ede69dd0c2e1a43621384e5817cba2de09`,
  state hash
  `f44d6f78c45b11784ac9d1a50984331cb845df59783e00d4ecd0e68aed109bcf`

Caveat for draft use: this rerun is on the K-05 design tree
(same tree as the 2026-12-09 named-scenario battery), not a
newer tree. State that scope if cited.

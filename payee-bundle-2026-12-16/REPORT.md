# Payee-completeness bundle sizes — measured probe

Measured 10–11 December 2026 at book level. Raw output:
`probe.out`; probe: `probe.py`. Scope is the installed book at
one root; removed generations, absence of firing, and per-owner
slicing are not built.

- Typical declared-and-paid bundle: 4,775 B, verification true.
- Typical undeclared-absent bundle: 957 B, verification true.
- Declared entry 292 B; recipient-subroot entry 204 B.
- One rule at the 512-record cap, worst submitted-id shape,
  every record paying the payee: 172,556 B, build 0.094 s,
  verification true.
- Cap book with one declaring rule: 8,761 B, verification true.
- Cap book, absent payee: 2,346 B, verification true.
- A payee declared by all 4,096 rules would be 6,797,708 B,
  over the 1,048,576 B answer bound, and is refused by name
  rather than truncated.

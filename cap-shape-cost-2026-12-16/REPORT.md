# Cap-shape persistence cost — arithmetic summary

Source: `B01-CONSOLIDATED-DESIGN-2026-12-10.md` on this branch
(commit `88e0fa70377cc98a87fb339a210bef5b1ae6ba02`, blob
`2186f185c161343bc9c8f105a78180176c8943ff`). Line references
below are to that file. These figures are arithmetic from the
stated bounds unless marked measured; they are not a performance
guarantee at maximum shape.

- Worst-cap canonical snapshot: 2,077,458,453 B, about 2.08 GB
  (4,096 rules at 512 records, maximum-length submitted ids,
  4 legs; of which records 1,572,868,096 B and settlement keys
  499,126,272 B) — measured canonical bytes at the stated scale,
  lines 1147–1154. Typical shape (1 record/rule) measured
  3,915,321 B total; example cap shape 762,986,039 B, same lines.
- Cold root recompute at cap shape: about 73 s, arithmetic,
  lines 2297–2300. The block does not fit at that shape on
  persistence alone.
- Snapshot plus full-table replace: 0.2255 s per block at
  4,096×1 and 1.2472 s at 4,096×16 (measured shapes), and about
  17.25 s by arithmetic at 4,096×512, paid on every accepted
  block whether or not the book changed, lines 1721–1726.
- Dirty-row writes, measured 254×–509× cheaper, are the named
  closure and are not built.

The caps bound shape; they are not a performance guarantee at
maximum shape.

# Build-cost measurements — admissible texts, measured build work

Measured 13–14 December 2026 on one shared VM (Linux x86_64,
Python 3.14.9). Seconds are relative to that machine. Method for
every timing below: a fresh subprocess per candidate, timing only
the single `get_interpreter(spec)` call (parse plus interpreter
build/normalisation); process start, native-module load, stdin
reading, and per-block stepping are excluded. `dt` is that call;
`wall` in the raw records is the whole subprocess from the parent.
Harness: `run_one.py` in this directory. Native module revision
recorded at measurement time: tau-lang
`6ea436e8d3113a7d90635b9d06113e5bc506176c`.

## Reproduce

From a tau-testnet checkout whose native module is at the revision
above, with the candidate text on stdin:

```
python3 run_one.py /path/to/tau-testnet-checkout < candidate-fc6f3546.txt
```

or equivalently:

```
TAU_TESTNET_CHECKOUT=/path/to/tau-testnet-checkout \
    python3 run_one.py < candidate-fc6f3546.txt
```

Expected native-module revision: tau-lang
`6ea436e8d3113a7d90635b9d06113e5bc506176c`. A different revision
may build at a different speed; the numbers below are tied to that
revision and to the measurement machine.

## Formal-fragment candidates (13 December)

Validator output empty (`errs=[]`) for both candidates; counters
arith 24/24, mul 4/4, divmod 4/4, condition comparisons 18
(6 per guard), bv384 comparisons 1, leaves 4, outputs 4,
leaves×outputs 16, zero nonlinear guard operations, zero `||`,
conservative node approximation 164 against a cap of 200.

| Candidate SHA-256 | Bytes | Run 1 dt (s) | Run 2 dt (s) | tref_delta |
|---|---:|---:|---:|---:|
| `fc6f354647e74912bf690882ad503be391e65b8ec4bd7b4892c1448650684331` | 1,722 | 28.1677 | 27.4187 | 16,320 both runs |
| `239d234a9677f73ab5e38f631b82771e786dc2da83640e415d6b61d00a2fad95` | 1,720 | 12.4266 | 12.5922 | 16,261 both runs |

Candidate texts: `candidate-fc6f3546.txt`,
`candidate-239d234a.txt`. Raw verification record:
`verify-best.json`; transcript `raw-logs.txt`; generator and
validator `formal_gen.py`.

Search that produced them: 151 measured candidates
(57 random, maximum 3.039 s; 80 mutations screened at 15 s;
14 further mutations screened at 20 s). Four other formal
candidates exceeded the 20 s screening timeout, so the expensive
class is not a single outlier. Full search record:
`search-log-formal.jsonl` (151 lines). 28 s is a measured floor
from a small search, not a ceiling.

## Further candidate under the same caps (14 December)

Candidate SHA-256
`5c099dd865b5714cca20a3eac6d605d86140e0db4810d292de7c90b0faff25a1`
(1,664 bytes, `candidate-5c099dd8.txt`; validator `errs=[]`,
arith 22/24, mul 4/4, divmod 4/4, nonlinear depth 2/2,
or_ops 4/4, leaves 4, outputs 7, product 28/36, node
approximation 168/200, zero bitwise operations) exceeded a 45 s
timeout in two runs on the same VM — censored, not finished; the
completed build time is not measured. Controlled ablation at a
20 s timeout: replacing the DNF guard with a pure conjunction
(same comparisons) finished in 0.323 s; keeping the DNF guard
with trivial leaves finished in 0.402 s. Search record:
`search-log-v31.jsonl` (42 candidates); verification record
`verify-v31.json`.

## Limits, stated plainly

- The fragment's own node parser was not run; admissibility
  rests on the validator in `formal_gen.py` and the conservative
  node approximation (164 and 168 against a cap of 200).
- A larger set of such texts in one cold restart is unmeasured;
  any total for several texts would be extrapolation.
- No claim is made that any fragment is safe; the narrow result
  is that static shape caps alone did not bind measured build
  work for these admissible texts.

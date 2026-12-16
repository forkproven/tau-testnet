#!/usr/bin/env python3
"""Time one get_interpreter(spec) call for a candidate text on stdin.

Usage:
    python3 run_one.py /path/to/tau-testnet-checkout < candidate.txt
or:
    TAU_TESTNET_CHECKOUT=/path/to/tau-testnet-checkout \
        python3 run_one.py < candidate.txt

The checkout path is the tau-testnet tree whose native module
(tau_native) is imported. Expected native-module revision at
measurement time: tau-lang
6ea436e8d3113a7d90635b9d06113e5bc506176c (see REPORT.md).
Only the single get_interpreter(spec) call is timed; process start,
native-module load, and stdin reading are excluded.
"""
import os
import sys
import time

checkout = sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
    "TAU_TESTNET_CHECKOUT")
if not checkout:
    sys.exit("usage: run_one.py <tau-testnet-checkout> "
             "(or set TAU_TESTNET_CHECKOUT)")
sys.path.insert(0, checkout)
import tau_native  # noqa: E402

m = tau_native.load_tau_module()
spec = sys.stdin.read()
before = m.tref_count()
t = time.time()
r = m.get_interpreter(spec)
dt = time.time() - t
after = m.tref_count()
s = str(r).splitlines()[0] if str(r) else ''
print(f"{dt:.4f} tref_before={before} tref_after={after} "
      f"tref_delta={after-before} RESULT {s}")

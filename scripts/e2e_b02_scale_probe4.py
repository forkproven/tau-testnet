#!/usr/bin/env python3
"""Probe 4: batch transfers via Rig.send_on (fresh sequence per send)."""
from __future__ import annotations

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)
os.environ.setdefault(
    "TAU_NATIVE_PATH",
    "/home/hatch/workspace/audit-tau/tau-lang/build-Release/bindings/python/nanobind",
)

import e2e_authority as base  # noqa: E402
import e2e_b02_stagea as sa  # noqa: E402


def main():
    root = os.path.abspath(sys.argv[1])
    sa.ROOT = root
    rig = sa.Rig(root)
    a = rig.a
    a.start()
    try:
        if not a.wait_ready(timeout=420):
            print("node A did not become ready")
            return 1
        j0, h0 = len(a.journal()), a.height()
        t0 = time.time()
        oks = 0
        for i in range(10):
            res = rig.send_on(a, "alice", {
                "tx_type": "user_tx",
                "operations": {"1": [[rig.pk["alice"], rig.pk["bob"], "1"]]},
            })
            if base.ok(res):
                oks += 1
            else:
                print("send", i, "failed:", res.get("error"))
        print(f"batch sends ok: {oks}/10 in {time.time() - t0:.1f}s")
        rig.mine()
        time.sleep(1)
        print(f"after one mine: journal {j0} -> {len(a.journal())}, "
              f"height {h0} -> {a.height()}")
    finally:
        try:
            a.stop()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

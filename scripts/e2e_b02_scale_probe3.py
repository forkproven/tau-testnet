#!/usr/bin/env python3
"""Probe 3: journal growth for a batch of transfers in one block."""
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
        chain = base.Chain(rig.keys)
        j0, h0 = len(a.journal()), a.height()
        t0 = time.time()
        for _ in range(10):
            res = chain.transfer(a, "alice", rig.pk["bob"], 1)
            assert base.ok(res), res
        rig.mine()
        chain.mined()
        print(f"batch of 10, one mine: journal {j0} -> {len(a.journal())}, "
              f"height {h0} -> {a.height()}, {time.time() - t0:.1f}s")
        j0, h0 = len(a.journal()), a.height()
        t0 = time.time()
        for _ in range(10):
            res = chain.transfer(a, "alice", rig.pk["bob"], 1)
            assert base.ok(res), res
            rig.mine()
            chain.mined()
        print(f"10 transfers, mine each: journal {j0} -> {len(a.journal())}, "
              f"height {h0} -> {a.height()}, {time.time() - t0:.1f}s")
    finally:
        try:
            a.stop()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Probe 2: do plain transfers or empty blocks grow tau_journal_v1?"""
from __future__ import annotations

import os
import sys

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
        print("start: height", a.height(), "journal", len(a.journal()))
        for i in range(3):
            res = chain.transfer(a, "alice", rig.pk["bob"], 1)
            print("transfer", i, "ok:", base.ok(res))
            rig.mine()
            chain.mined()
        print("after 3 transfers: height", a.height(),
              "journal", len(a.journal()))
        for _ in range(2):
            rig.mine()
        print("after 2 more mines: height", a.height(),
              "journal", len(a.journal()))
    finally:
        try:
            a.stop()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

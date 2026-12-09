#!/usr/bin/env python3
"""Diagnostic probe for the journal-scale run: on an existing scale
root, report per-height view availability and the raw sendtx answer
for one more distinct rule send."""
from __future__ import annotations

import json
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
        print("height:", a.height(), "journal:", len(a.journal()))
        tip = a.height()
        for h in range(0, tip + 1):
            v = rig.view(a, h)
            print(f"  height {h}: available={v.get('available')} "
                  f"units={len(v.get('units') or [])} "
                  f"err={v.get('rpc_error')}")
        head = rig.view(a)
        print("head units:", len(head.get("units") or []),
              "available:", head.get("available"))
        text = "always ( o26[t]:bv[64] = { 5000 }:bv[64] )."
        res = rig.send_on(a, "alice",
                          {"tx_type": "user_tx", "operations": {"0": text}})
        print("sendtx response:", json.dumps(res)[:600])
        txh = base.tx_hash(res)
        if txh:
            rig.settle(lambda: (rig.txstatus(a, txh) or {}).get("status")
                       in ("confirmed", "rejected"), "probe send to settle")
            print("txstatus:", json.dumps(rig.txstatus(a, txh))[:600])
        print("height:", a.height(), "journal:", len(a.journal()))
        # A resend of a text already in the ledger (o26 = { 1000 } was
        # the first scale send).
        text2 = "always ( o26[t]:bv[64] = { 1000 }:bv[64] )."
        res2 = rig.send_on(a, "alice",
                           {"tx_type": "user_tx", "operations": {"0": text2}})
        print("resend response:", json.dumps(res2)[:600])
        txh2 = base.tx_hash(res2)
        if txh2:
            rig.settle(lambda: (rig.txstatus(a, txh2) or {}).get("status")
                       in ("confirmed", "rejected"), "resend to settle")
            print("resend txstatus:", json.dumps(rig.txstatus(a, txh2))[:600])
        print("height:", a.height(), "journal:", len(a.journal()))
    finally:
        try:
            a.stop()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Setup one drain run dir: genesis (N owners) + fresh trees.
Usage: drain_setup.py <run_dir> <N>"""
import os, shutil, subprocess, sys
RUN = os.path.abspath(sys.argv[1]); N = int(sys.argv[2])
SCEN = "/home/hatch/workspace/audit-tau/b01-scenarios-2026-12-09"
sys.path.insert(0, SCEN)
from rig import KEYS, _pk, SRC_TREE, VENV_PY, NETWORK_ID, MINER_PRIV_HEX, NATIVE  # noqa
for i in range(N):
    KEYS[f"r{i:03d}"] = (30000 + i, _pk(30000 + i))
ACCOUNTS = {"dave": 1_000_000, "carol": 10_000, "miner": 0}
for i in range(N):
    ACCOUNTS[f"r{i:03d}"] = 10_000
os.makedirs(RUN, exist_ok=True)
for name in ("prop-tree", "foll-tree"):
    tree = os.path.join(RUN, name)
    if os.path.exists(tree): shutil.rmtree(tree)
    shutil.copytree(SRC_TREE, tree, ignore=shutil.ignore_patterns("__pycache__", "data", ".git", "*.pyc"))
    os.makedirs(os.path.join(tree, "data"), exist_ok=True)
genesis_out = os.path.join(RUN, "genesis.json")
args = [VENV_PY, os.path.join("scripts", "gen_genesis.py"), "--out", genesis_out,
        "--base-fee", "10", "--network-id", NETWORK_ID, "--validator-privkey", MINER_PRIV_HEX]
for label, bal in ACCOUNTS.items():
    args += ["--account", f"{KEYS[label][1]}:{bal}"]
g = subprocess.run(args, cwd=os.path.join(RUN, "prop-tree"), capture_output=True, text=True,
                   env={**os.environ, "PYTHONPATH": NATIVE})
print("gen_genesis rc:", g.returncode, g.stderr[-300:])
assert g.returncode == 0
for name in ("prop-tree", "foll-tree"):
    shutil.copy(genesis_out, os.path.join(RUN, name, "data", "genesis.json"))
print("genesis accounts:", len(ACCOUNTS))

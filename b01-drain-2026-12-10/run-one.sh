#!/bin/bash
# usage: run-one.sh <run-name> <N>
cd /home/hatch/workspace/audit-tau/b01-drain-2026-12-10
PY=/home/hatch/workspace/audit-tau/venv314-twonode/bin/python
date +%s > "$1-start.txt"
$PY drain_setup.py "$1" "$2" > "$1-setup.log" 2>&1 && $PY drain_driver.py "$1" "$2" > "$1-driver.log" 2>&1
echo "DRAIN-DONE $1 exit=$?" >> "$1-driver.log"

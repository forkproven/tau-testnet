#!/usr/bin/env python3
"""Tau B01 DB round-trip fix probe. Lab only, nothing posted.

Live path: payout_rule_install through TauConsensusEngine.apply_block
(the tests/test_payouts_apply.py Chain harness) for a due rule with
clock_retries=2 and no clause, so the block-end sweep refusal spends
one retry in the install period; plus a plain live-installed rule.
Then the canonical state builder (chain_state._payouts_state) ->
db._write_payout_rows -> db.load_payout_state -> PayoutBook.restore,
root/field comparison, facade one-row read, restart stepping through
the engine sweep on the restored book, stored-root tamper refusal,
and additive migration of a pre-fix (22-column) database.
"""
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import time

AUDIT = "/home/hatch/workspace/audit-tau"
TREE = os.path.join(AUDIT, "b01-index-update2-2026-12-10/tree-combined")
sys.path.insert(0, TREE)
os.chdir(TREE)
os.environ.setdefault("TAU_ENV", "test")
_TMP = tempfile.mkdtemp(prefix="b01-db-roundtrip-")
os.environ["TAU_DB_PATH"] = os.path.join(_TMP, "node.db")

import chain_state
import config
import db
from consensus.governance import ConsensusLifecycleManager
from consensus.payouts import PayoutBook, PayoutTerms, clock_due_period

spec = importlib.util.spec_from_file_location(
    "payouts_apply_harness",
    os.path.join(TREE, "tests", "test_payouts_apply.py"))
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
Chain, install_tx = harness.Chain, harness.install_tx
ALICE, BOB, CAROL, PROPOSER = harness.ALICE, harness.BOB, harness.CAROL, harness.PROPOSER
SK_ALICE, SK_CAROL = harness.SK_ALICE, harness.SK_CAROL
JAN1, NOW = harness.JAN1, harness.NOW

checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok)))
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail))


def switch_db(path):
    config.STRING_DB_PATH = path
    if db._db_conn is not None:
        db._db_conn.close()
    db._db_conn = None
    db.init_db()


# --- 1. live install through apply_block -------------------------------
ch = Chain({ALICE: 10_000, BOB: 0, CAROL: 10_000, PROPOSER: 0})
tx2 = install_tx(owner=CAROL, sk=SK_CAROL, recipients=[BOB])
ch.block([tx2], height=20, ts=NOW)
check("engine install accepted (plain rule)", ch.accepted(tx2),
      str(ch.receipt(tx2)))
plain = ch.book.get(CAROL)
print("plain installed_period=%r clock_retries=%r"
      % (plain.installed_period, plain.terms.clock_retries))
check("plain live rule carries installed_period",
      plain.installed_period is not None)
# No clause registered for ALICE: the sweep step is refused, which
# spends one declared retry (engine _refuse_clock_step).
tx = install_tx(extra={"due": True, "max_fires": 4, "clock_retries": 2},
                period_kind=1, anchor_ts=JAN1, recipients=[BOB])
ch.block([tx], height=21, ts=NOW)
check("engine install accepted (due, clock_retries=2)", ch.accepted(tx),
      str(ch.receipt(tx)))
st = ch.book.get(ALICE)
print("installed_period=%r clock_attempts=%r clock_attempts_period=%r "
      "clock_retries=%r period_index=%r settlements=%r"
      % (st.installed_period, st.clock_attempts,
         st.clock_attempts_period, st.terms.clock_retries,
         st.period_index, st.settlements))
check("live installed_period recorded (weekly, Jan1->Jan15 = 2)",
      st.installed_period == 2)
check("sweep refusal spent one retry in period 2",
      st.clock_attempts == 1 and st.clock_attempts_period == 2)

book = ch.book
root_before = book.root()
snap = {r["owner"]: r for r in book.snapshot_rows() if "owner" in r}
print("snapshot ALICE fields: clock_retries=%r installed_period=%r "
      "clock_attempts=%r clock_attempts_period=%r"
      % (snap[ALICE].get("clock_retries"), snap[ALICE].get("installed_period"),
         snap[ALICE].get("clock_attempts"),
         snap[ALICE].get("clock_attempts_period")))
print("root_before=%s" % root_before)

# --- 2. canonical write -> load -> restore -----------------------------
switch_db(os.path.join(_TMP, "node.db"))
state = chain_state._payouts_state(ch.lm)
print("_payouts_state keys=%s" % sorted(state.keys()))
with db._db_lock:
    db._write_payout_rows(state)
    db._db_conn.commit()
cols = [r[1] for r in db._db_conn.execute("PRAGMA table_info(payout_rules_v1)")]
print("payout_rules_v1 columns=%s" % cols)
for col in ("clock_retries", "installed_period", "clock_attempts",
            "clock_attempts_period"):
    check("column exists: %s" % col, col in cols)

loaded = db.load_payout_state()
loaded_by_owner = {r["owner"]: r for r in loaded if "owner" in r}
print("loaded ALICE fields: clock_retries=%r installed_period=%r "
      "clock_attempts=%r clock_attempts_period=%r"
      % (loaded_by_owner[ALICE].get("clock_retries"),
         loaded_by_owner[ALICE].get("installed_period"),
         loaded_by_owner[ALICE].get("clock_attempts"),
         loaded_by_owner[ALICE].get("clock_attempts_period")))
check("loaded row carries all 4 fields with live values",
      loaded_by_owner[ALICE].get("clock_retries") == 2
      and loaded_by_owner[ALICE].get("installed_period") == 2
      and loaded_by_owner[ALICE].get("clock_attempts") == 1
      and loaded_by_owner[ALICE].get("clock_attempts_period") == 2)
check("loaded plain row carries installed_period",
      loaded_by_owner[CAROL].get("installed_period") == plain.installed_period)

try:
    restored = PayoutBook.restore(loaded)
    restore_error = None
except Exception as exc:  # pre-fix: clock_retries=2 bricks restart
    restored, restore_error = None, "%s: %s" % (type(exc).__name__, exc)
check("restore from own DB succeeds", restored is not None,
      restore_error or "")
if restored is not None:
    print("root_after=%s" % restored.root())
    check("root identical after DB round trip",
          restored.root() == root_before)
    rst = restored.get(ALICE)
    check("restored fields identical",
          rst.terms.clock_retries == 2 and rst.installed_period == 2
          and rst.clock_attempts == 1 and rst.clock_attempts_period == 2)
    check("snapshot rows identical after round trip",
          {r["owner"]: r for r in restored.snapshot_rows() if "owner" in r}
          == snap)

# --- 3. facade one-row read carries the fields --------------------------
try:
    from consensus.facade import TipAdmissionView
    view = TipAdmissionView()
    row = view.get_payout_rule(ALICE)
except Exception as exc:
    row = None
    print("facade read error: %r" % (exc,))
print("facade row fields: clock_retries=%r installed_period=%r "
      "clock_attempts=%r clock_attempts_period=%r"
      % ((row or {}).get("clock_retries"), (row or {}).get("installed_period"),
         (row or {}).get("clock_attempts"),
         (row or {}).get("clock_attempts_period")))
check("facade get_payout_rule carries all 4 fields",
      row is not None and row.get("clock_retries") == 2
      and row.get("installed_period") == 2
      and row.get("clock_attempts") == 1
      and row.get("clock_attempts_period") == 2)

# --- 4. stored root + counts, tamper refusal at boot path ---------------
meta_fn = getattr(db, "load_payout_book_meta", None)
meta = meta_fn() if meta_fn else None
print("stored payout book meta=%r" % (meta,))
check("stored root+counts present and match",
      meta is not None and meta.get("root") == root_before
      and meta.get("rule_count") == 2 and meta.get("record_count") == 0)

lm = ConsensusLifecycleManager(active_validators=[ALICE])
try:
    chain_state._restore_payouts(lm)
    boot_ok, boot_err = True, ""
except Exception as exc:
    boot_ok, boot_err = False, "%s: %s" % (type(exc).__name__, exc)
check("boot path _restore_payouts succeeds", boot_ok, boot_err)
if boot_ok:
    check("boot-restored root identical",
          lm.payout_rules.root() == root_before)

with db._db_lock:
    db._db_conn.execute(
        "UPDATE payout_rules_v1 SET held = 999999 WHERE owner_pubkey = ?",
        (ALICE,))
    db._db_conn.commit()
lm2 = ConsensusLifecycleManager(active_validators=[ALICE])
try:
    chain_state._restore_payouts(lm2)
    tamper_refused, tamper_err = False, "restored silently, root=%s" % (
        lm2.payout_rules.root(),)
except Exception as exc:
    tamper_refused = True
    tamper_err = "%s: %s" % (type(exc).__name__, exc)
check("tampered held refused at boot (stored root)", tamper_refused,
      tamper_err)
# rewrite clean rows for the restart-step section
with db._db_lock:
    db._write_payout_rows(chain_state._payouts_state(ch.lm))
    db._db_conn.commit()

# --- 5. rule steps after restart, retry budget not reset ----------------
if restored is not None:
    check("restored rule still due in period 2",
          clock_due_period(restored.get(ALICE), NOW) == 2)
    ch2 = Chain({ALICE: 10_000, BOB: 0, CAROL: 10_000, PROPOSER: 0})
    ch2.lm.payout_rules = restored
    ch2.block([], height=22, ts=NOW)
    rst = ch2.book.get(ALICE)
    print("after restart block 1: clock_attempts=%r settlements=%r"
          % (rst.clock_attempts, rst.settlements))
    check("restart sweep spends the second (last) retry",
          rst.clock_attempts == 2)
    ch2.block([], height=23, ts=NOW)
    rst = ch2.book.get(ALICE)
    print("after restart block 2: clock_attempts=%r settlements=%r"
          % (rst.clock_attempts, rst.settlements))
    check("budget exhausted after restart: due point consumed as missed",
          any(s.startswith("missed:") for s in rst.settlements)
          and clock_due_period(rst, NOW) is None)

# --- 6. pre-fix database migrates additively, defaults exact ------------
old_path = os.path.join(_TMP, "old.db")
conn = sqlite3.connect(old_path)
conn.execute("""CREATE TABLE payout_rules_v1 (
    rule_id TEXT PRIMARY KEY, owner_pubkey TEXT NOT NULL UNIQUE,
    max_per_execution INTEGER NOT NULL, max_per_period INTEGER NOT NULL,
    recipients_json TEXT NOT NULL, period_kind INTEGER NOT NULL,
    anchor_ts INTEGER NOT NULL, sequence_number INTEGER NOT NULL,
    period_index INTEGER NOT NULL, spent_in_period INTEGER NOT NULL,
    settlements_json TEXT NOT NULL,
    records_json TEXT NOT NULL DEFAULT '[]',
    due INTEGER NOT NULL DEFAULT 0, on_arrival INTEGER NOT NULL DEFAULT 0,
    locked INTEGER NOT NULL DEFAULT 0, end_period_index INTEGER,
    max_fires INTEGER, max_total INTEGER,
    held INTEGER NOT NULL DEFAULT 0,
    held_drawn_total INTEGER NOT NULL DEFAULT 0,
    fires INTEGER NOT NULL DEFAULT 0,
    total_spent INTEGER NOT NULL DEFAULT 0)""")
plain_terms = PayoutTerms(owner="aa" * 48, max_per_execution=1000,
                          max_per_period=1500, recipients=("bb" * 48,),
                          anchor_ts=JAN1, sequence_number=1)
conn.execute(
    "INSERT INTO payout_rules_v1 (rule_id, owner_pubkey, "
    "max_per_execution, max_per_period, recipients_json, period_kind, "
    "anchor_ts, sequence_number, period_index, spent_in_period, "
    "settlements_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
    (plain_terms.rule_id, plain_terms.owner, 1000, 1500,
     json.dumps(["bb" * 48]), plain_terms.period_kind, JAN1, 1, -1, 0, "[]"))
conn.commit()
conn.close()
switch_db(old_path)
old_cols = {r[1] for r in db._db_conn.execute(
    "PRAGMA table_info(payout_rules_v1)")}
check("old DB gains the 4 columns additively",
      {"clock_retries", "installed_period", "clock_attempts",
       "clock_attempts_period"} <= old_cols)
old_rows = db.load_payout_state()
old_restored = PayoutBook.restore(old_rows)
ost = old_restored.get(plain_terms.owner)
print("old row defaults: clock_retries=%r installed_period=%r "
      "clock_attempts=%r clock_attempts_period=%r"
      % (ost.terms.clock_retries, ost.installed_period,
         ost.clock_attempts, ost.clock_attempts_period))
check("old row defaults exact (0 / None / 0 / -1)",
      ost.terms.clock_retries == 0 and ost.installed_period is None
      and ost.clock_attempts == 0 and ost.clock_attempts_period == -1)
ref_book = PayoutBook()
ref_book.install(plain_terms)
check("old row root equals never-installed-period book",
      old_restored.root() == ref_book.root())
lm3 = ConsensusLifecycleManager(active_validators=[ALICE])
try:
    chain_state._restore_payouts(lm3)
    old_boot = True
except Exception as exc:
    old_boot = False
    print("old DB boot error: %r" % (exc,))
check("old DB (no stored root) still boots", old_boot)

# --- 7. root() cost shape (stored-root adoption price) ------------------
big = PayoutBook()
for i in range(512):
    big.install(PayoutTerms(
        owner="%096x" % (i + 1), max_per_execution=1000,
        max_per_period=1000, recipients=("%096x" % (900001 + i),),
        period_kind=1, anchor_ts=JAN1, due=True, max_fires=4,
        clock_retries=2), installed_ts=NOW)
t0 = time.perf_counter(); big.root(); cold = time.perf_counter() - t0
t0 = time.perf_counter(); big.root(); cached = time.perf_counter() - t0
print("root() 512 rules: cold=%.4fs cached=%.6fs" % (cold, cached))

failed = [n for n, ok in checks if not ok]
print("SUMMARY %d/%d checks passed; failed=%s"
      % (len(checks) - len(failed), len(checks), failed))
sys.exit(1 if failed else 0)

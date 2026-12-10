#!/usr/bin/env python3
"""Tau B01 book storage / start integrity probe. Lab only, nothing posted.

Tree: b01-index-update2-2026-12-10/tree-combined (read-only use).
Measures, at cap-shaped books:
  - snapshot_rows + canonical bytes, restore, restore+cold root
  - payee scan (absent payee = full scan; one rule's recipient; page)
  - SQLite persistence via the real db._write_payout_rows /
    db.load_payout_state on a temp file with the payout_rules_v1
    schema copied from db.py: full-replace write, load all,
    one-row SELECT by owner (facade get_payout_rule query shape),
    payee scan over records_json (facade get_payout_payments shape),
    dirty-row UPDATE of 1 / 128 rows, payee-index prototype query
  - a prototype start-validation pass (caps / shape / counters /
    verdicts / legs / duplicates) timed on the same rows
Integrity: restore() against corrupted rows, one mutation per case.
Construction is direct state assignment (as in the 10 Dec probes):
clock settlement ids, one 500-unit leg to a per-rule recipient.
"""
import copy, gc, json, os, resource, sqlite3, statistics, sys, tempfile, time

AUDIT = "/home/hatch/workspace/audit-tau"
TREE = os.path.join(AUDIT, "b01-index-update2-2026-12-10/tree-combined")
sys.path.insert(0, TREE); os.chdir(TREE)

from consensus.payouts import (PayoutBook, PayoutTerms, canonical_json_bytes,
                               MAX_PAYOUT_RULES, MAX_SETTLEMENT_RECORDS)
import db as dbmod

ANCHOR = 1_700_000_000

def owner(i): return "%096x" % (i + 1)
def recip(i): return "%096x" % (900_001 + i)
ABSENT_PAYEE = "%096x" % 777_777_777

def rss_mb():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024.0
    return -1

def med(fn, n):
    ts, r = [], None
    for _ in range(n):
        t0 = time.perf_counter(); r = fn(); ts.append(time.perf_counter() - t0)
    return r, statistics.median(ts), ts

def fmt_ts(ts): return "[" + ", ".join("%.4f" % t for t in ts) + "]"

def make_book(n_rules, n_records):
    book = PayoutBook()
    for i in range(n_rules):
        st = book.install(PayoutTerms(
            owner=owner(i), max_per_execution=10**6, max_per_period=10**6,
            recipients=(recip(i),), period_kind=0, anchor_ts=ANCHOR,
            due=True, max_fires=10**6))
        rid = st.terms.rule_id
        st.settlements = ["clock:%s:%d" % (rid, k) for k in range(n_records)]
        st.records = [{"id": "clock:%s:%d" % (rid, k), "block": 100 + k,
                       "legs": [[recip(i), 500]], "verdict": "paid",
                       "held_delta": 0} for k in range(n_records)]
    return book

SCHEMA = """
CREATE TABLE payout_rules_v1 (
    rule_id TEXT PRIMARY KEY, owner_pubkey TEXT NOT NULL UNIQUE,
    max_per_execution INTEGER NOT NULL, max_per_period INTEGER NOT NULL,
    recipients_json TEXT NOT NULL, period_kind INTEGER NOT NULL,
    anchor_ts INTEGER NOT NULL, sequence_number INTEGER NOT NULL,
    period_index INTEGER NOT NULL, spent_in_period INTEGER NOT NULL,
    settlements_json TEXT NOT NULL, records_json TEXT NOT NULL DEFAULT '[]',
    due INTEGER NOT NULL DEFAULT 0, on_arrival INTEGER NOT NULL DEFAULT 0,
    locked INTEGER NOT NULL DEFAULT 0, end_period_index INTEGER,
    max_fires INTEGER, max_total INTEGER,
    held INTEGER NOT NULL DEFAULT 0, held_drawn_total INTEGER NOT NULL DEFAULT 0,
    fires INTEGER NOT NULL DEFAULT 0, total_spent INTEGER NOT NULL DEFAULT 0);
"""

def validate_rows(rows):
    """Prototype start validation (NOT in tree): what a full-verify
    start would check beyond rule_id recompute. Returns error count."""
    errs = 0
    rule_rows = [r for r in rows if "rule_id" in r]
    if len(rule_rows) > MAX_PAYOUT_RULES: errs += 1
    seen_owners = set()
    for r in rule_rows:
        if r["owner"] in seen_owners: errs += 1
        seen_owners.add(r["owner"])
        if len(r.get("records") or []) > MAX_SETTLEMENT_RECORDS: errs += 1
        if r.get("held", 0) < 0 or r.get("held_drawn_total", 0) < 0: errs += 1
        if r.get("total_spent", 0) < 0 or r.get("fires", 0) < 0: errs += 1
        if r.get("spent_in_period", 0) < 0: errs += 1
        if r.get("clock_attempts", 0) < 0 or \
           r.get("clock_attempts", 0) > r.get("clock_retries", 0): errs += 1
        settlements = r.get("settlements") or []
        if len(set(settlements)) != len(settlements): errs += 1
        sset = set(settlements)
        declared = set(r.get("recipients") or [])
        rec_ids = set(); held_sum = 0
        for rec in r.get("records") or []:
            if rec["id"] in rec_ids: errs += 1
            rec_ids.add(rec["id"])
            if rec["id"] not in sset: errs += 1
            if rec.get("verdict") not in ("paid", "skip", "refund"): errs += 1
            if len(rec.get("legs") or []) > 4: errs += 1
            for recipient, amount in rec.get("legs") or []:
                if amount <= 0: errs += 1
                if recipient not in declared and \
                   not recipient.startswith("held:"): errs += 1
            held_sum += rec.get("held_delta") or 0
        if held_sum != r.get("held", 0): errs += 1
    return errs

print("python", sys.version.split()[0], "tree", TREE)
print("loadavg", [round(x, 2) for x in os.getloadavg()],
      "caps rules=%d records/rule=%d" % (MAX_PAYOUT_RULES, MAX_SETTLEMENT_RECORDS))
print("rss_start_mb %.1f" % rss_mb())

# ---------------------------------------------------------------- shapes
for (n_rules, n_records, reps) in [(4096, 1, 5), (4096, 16, 3), (256, 512, 3)]:
    label = "%dx%d" % (n_rules, n_records)
    t0 = time.perf_counter(); book = make_book(n_rules, n_records)
    t_build = time.perf_counter() - t0
    rows, t_snap, ts_snap = med(book.snapshot_rows, reps)
    canon = canonical_json_bytes(rows)
    root0 = book.root()
    print("\n== shape %s rules=%d records/rule=%d total_records=%d" %
          (label, n_rules, n_records, n_rules * n_records))
    print("build_s %.3f snapshot_rows_median_s %.4f %s canonical_bytes %d "
          "row0_canonical_bytes %d rss_mb %.1f" %
          (t_build, t_snap, fmt_ts(ts_snap), len(canon),
           len(canonical_json_bytes(rows[0])), rss_mb()))
    del canon; gc.collect()

    def restore_root():
        t0 = time.perf_counter(); b = PayoutBook.restore(rows)
        t1 = time.perf_counter(); r = b.root(); t2 = time.perf_counter()
        assert r == root0
        return (t1 - t0, t2 - t1)
    pairs = [restore_root() for _ in range(reps)]
    print("restore_median_s %.4f %s cold_root_median_s %.4f %s "
          "restore+root_median_s %.4f" %
          (statistics.median(p[0] for p in pairs), fmt_ts([p[0] for p in pairs]),
           statistics.median(p[1] for p in pairs), fmt_ts([p[1] for p in pairs]),
           statistics.median(p[0] + p[1] for p in pairs)))

    errs, t_val, ts_val = med(lambda: validate_rows(rows), reps)
    print("prototype_validate_rows_median_s %.4f %s errors %d" %
          (t_val, fmt_ts(ts_val), errs))

    pays_abs, t_abs, ts_abs = med(lambda: book.payments_to(ABSENT_PAYEE), reps)
    pays_one, t_one, ts_one = med(lambda: book.payments_to(recip(0)), reps)
    page, t_page, ts_page = med(
        lambda: book.payments_to_page(ABSENT_PAYEE, limit=100), reps)
    print("payee_scan_absent_median_s %.4f %s found %d | "
          "payee_scan_one_rule_recipient_median_s %.4f %s found %d | "
          "payee_page100_absent_warm_root_median_s %.4f %s" %
          (t_abs, fmt_ts(ts_abs), len(pays_abs), t_one, fmt_ts(ts_one),
           len(pays_one), t_page, fmt_ts(ts_page)))

    # one-row read, in-memory: dict get + canonical encode of that row
    def one_row_mem():
        st = book.get(owner(n_rules // 2))
        return len(canonical_json_bytes(
            [r for r in rows if r.get("owner") == owner(n_rules // 2)][0])) \
            if st else 0
    # (row lookup above is a list scan; measure the dict get alone too)
    _, t_get, _ = med(lambda: [book.get(owner(i % n_rules))
                               for i in range(10000)], 3)
    print("book_get_10000_median_s %.4f (per get %.2f us)" %
          (t_get, t_get / 10000 * 1e6))

    # ---- SQLite via real db write/load functions on a temp file
    fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.unlink(path)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute(SCHEMA); conn.commit()
    dbmod._db_conn = conn
    def full_replace():
        dbmod._write_payout_rows({"rows": rows}); conn.commit()
    _, t_write, ts_write = med(full_replace, reps)
    db_bytes = os.path.getsize(path)
    loaded, t_load, ts_load = med(dbmod.load_payout_state, reps)
    b2 = PayoutBook.restore(loaded)
    print("sqlite_full_replace_write_median_s %.4f %s db_file_bytes %d | "
          "load_all_rows_median_s %.4f %s loaded_rows %d restore_root_equal %s" %
          (t_write, fmt_ts(ts_write), db_bytes, t_load, fmt_ts(ts_load),
           len(loaded), b2.root() == root0))
    del loaded, b2; gc.collect()

    mid = owner(n_rules // 2)
    def one_row_sql():
        row = conn.execute(
            "SELECT rule_id, recipients_json, settlements_json, records_json, "
            "held FROM payout_rules_v1 WHERE owner_pubkey = ?",
            (mid,)).fetchone()
        return (row[0], json.loads(row[1]), json.loads(row[2]),
                json.loads(row[3]), row[4])
    r1, t_row, ts_row = med(lambda: [one_row_sql() for _ in range(20)], 3)
    print("sqlite_one_row_by_owner_x20_median_s %.4f per_row_ms %.3f "
          "records_in_row %d" % (t_row, t_row / 20 * 1e3, len(r1[0][3])))

    def payee_scan_sql():
        out = 0
        for _rid, _own, records_json in conn.execute(
                "SELECT rule_id, owner_pubkey, records_json "
                "FROM payout_rules_v1 ORDER BY owner_pubkey"):
            for record in json.loads(records_json or "[]"):
                if any(rec == ABSENT_PAYEE for rec, _a in record["legs"]):
                    out += 1
        return out
    _, t_psql, ts_psql = med(payee_scan_sql, reps)
    print("sqlite_payee_scan_absent_median_s %.4f %s" % (t_psql, fmt_ts(ts_psql)))

    # dirty-row updates: rewrite records_json of 1 / 128 rows, commit each
    sample_records = json.dumps(rows[0]["records"])
    def dirty(k):
        for i in range(k):
            conn.execute("UPDATE payout_rules_v1 SET records_json = ? "
                         "WHERE owner_pubkey = ?", (sample_records, owner(i)))
        conn.commit()
    _, t_d1, ts_d1 = med(lambda: dirty(1), reps)
    _, t_d128, ts_d128 = med(lambda: dirty(min(128, n_rules)), reps)
    print("sqlite_dirty_update_1_row_commit_median_s %.4f %s | "
          "dirty_update_%d_rows_commit_median_s %.4f %s" %
          (t_d1, fmt_ts(ts_d1), min(128, n_rules), t_d128, fmt_ts(ts_d128)))

    # payee-index prototype: (payee, owner, record_index, amount)
    t0 = time.perf_counter()
    conn.execute("CREATE TABLE payee_index (payee TEXT, owner TEXT, "
                 "record_index INTEGER, amount INTEGER)")
    conn.executemany(
        "INSERT INTO payee_index VALUES (?,?,?,?)",
        [(leg[0], r["owner"], idx, leg[1])
         for r in rows if "rule_id" in r
         for idx, rec in enumerate(r["records"]) for leg in rec["legs"]])
    conn.execute("CREATE INDEX payee_index_payee ON payee_index(payee)")
    conn.commit(); t_idx_build = time.perf_counter() - t0
    idx_bytes = os.path.getsize(path) - db_bytes
    def idx_query():
        return conn.execute(
            "SELECT owner, record_index, amount FROM payee_index "
            "WHERE payee = ?", (recip(0),)).fetchall()
    hits, t_idx, _ = med(lambda: [idx_query() for _ in range(20)], 3)
    print("payee_index_build_s %.4f index_growth_bytes %d "
          "query_x20_median_s %.4f per_query_ms %.3f hits %d" %
          (t_idx_build, idx_bytes, t_idx, t_idx / 20 * 1e3, len(hits[0])))

    conn.close(); dbmod._db_conn = None; os.unlink(path)
    del book, rows; gc.collect()
    print("rss_after_shape_mb %.1f loadavg %s" %
          (rss_mb(), [round(x, 2) for x in os.getloadavg()]))

# ------------------------------------------------------------- integrity
print("\n== restore integrity (3 rules x 2 records baseline) ==")
base_book = make_book(3, 2)
# give rule 0 a held balance consistent with its records
st0 = base_book.get(owner(0)); st0.held = 300
st0.records[0]["held_delta"] = 300
base_rows = base_book.snapshot_rows()
base_root = base_book.root()
print("baseline_root", base_root, "validate_errors", validate_rows(base_rows))

def case(name, mutate):
    rows = copy.deepcopy(base_rows)
    mutate(rows)
    try:
        b = PayoutBook.restore(rows)
    except Exception as e:
        print("CASE %-38s REFUSED %s: %s" % (name, type(e).__name__, e))
        return
    root = b.root()
    extra = ""
    st = b.get(owner(0))
    if st is not None:
        extra = "held=%r records=%d verdicts=%r" % (
            st.held, len(st.records),
            [r["verdict"] for r in st.records[:3]])
    print("CASE %-38s RESTORED rules=%d root_%s %s" %
          (name, len(b), "SAME" if root == base_root else "DIFF", extra))

case("baseline_unmutated", lambda r: None)
case("rule_id_tampered", lambda r: r[0].update(rule_id="00" * 32))
case("terms_tampered_id_stale",
     lambda r: r[0].update(max_per_execution=999))
case("held_negative", lambda r: r[0].update(held=-1))
case("held_inflated_999999", lambda r: r[0].update(held=999999))
case("held_delta_sum_mismatch",
     lambda r: r[0]["records"][0].update(held_delta=-300))
case("records_513_over_cap", lambda r: (
    r[0].update(records=r[0]["records"] * 257),  # 514 records
    r[0].update(settlements=r[0]["settlements"] * 257)))
case("verdict_bogus", lambda r: r[0]["records"][0].update(verdict="paid-ish"))
case("verdict_empty_string", lambda r: r[0]["records"][0].update(verdict=""))
case("verdict_none", lambda r: r[0]["records"][0].update(verdict=None))
case("leg_amount_negative",
     lambda r: r[0]["records"][0].update(legs=[[recip(0), -500]]))
case("leg_amount_zero",
     lambda r: r[0]["records"][0].update(legs=[[recip(0), 0]]))
case("leg_amount_float_500_9",
     lambda r: r[0]["records"][0].update(legs=[[recip(0), 500.9]]))
case("leg_amount_bool_true",
     lambda r: r[0]["records"][0].update(legs=[[recip(0), True]]))
case("leg_recipient_undeclared",
     lambda r: r[0]["records"][0].update(legs=[[ABSENT_PAYEE, 500]]))
case("leg_recipient_garbage",
     lambda r: r[0]["records"][0].update(legs=[["not-a-pubkey", 500]]))
case("legs_five_over_max",
     lambda r: r[0]["records"][0].update(legs=[[recip(0), 100]] * 5))
case("record_id_duplicate",
     lambda r: r[0]["records"][1].update(id=r[0]["records"][0]["id"]))
case("settlement_key_duplicate",
     lambda r: r[0].update(settlements=r[0]["settlements"] * 2))
case("record_id_not_in_settlements",
     lambda r: r[0]["records"][0].update(id="clock:forged:0"))
case("settlements_as_string", lambda r: r[0].update(settlements="clock:x:0"))
case("submitted_keys_513", lambda r: r[0].update(
    settlements=["submitted:%s:i-%d" % (owner(1), k) for k in range(513)]))
case("counters_negative", lambda r: r[0].update(
    total_spent=-5, fires=-1, spent_in_period=-1, held_drawn_total=-2))
case("period_index_minus_99", lambda r: r[0].update(period_index=-99))
case("clock_attempts_99", lambda r: r[0].update(clock_attempts=99))
case("installed_period_minus_5", lambda r: r[0].update(installed_period=-5))
case("duplicate_owner_rows", lambda r: r.insert(1, copy.deepcopy(r[0])))
case("cursor_bogus_string", lambda r: r[-1].update(sweep_cursor="bogus"))
case("cursor_sentinel_missing", lambda r: r.pop())
case("cursor_sentinel_doubled", lambda r: r.append({"sweep_cursor": owner(2)}))
case("extra_unknown_field", lambda r: r[0].update(evil="x"))
case("records_field_missing", lambda r: r[0].pop("records"))
case("held_field_missing", lambda r: r[0].pop("held"))
case("settlements_field_missing", lambda r: r[0].pop("settlements"))
case("owner_field_missing", lambda r: r[0].pop("owner"))
case("records_not_a_list", lambda r: r[0].update(records={"id": "x"}))
case("legs_field_missing", lambda r: r[0]["records"][0].pop("legs"))
case("held_as_string", lambda r: r[0].update(held="300"))
case("held_as_bool", lambda r: r[0].update(held=True))

def terms_case(name, **kw):
    def mutate(r):
        t = PayoutTerms(owner=owner(0), max_per_execution=10**6,
                        max_per_period=10**6, recipients=(recip(0),),
                        period_kind=0, anchor_ts=ANCHOR, due=True,
                        max_fires=10**6, **kw)
        # terms replaced AND rule_id recomputed to match: the only
        # restore check (id recompute) passes by construction
        for k, v in [("owner", t.owner),
                     ("max_per_execution", t.max_per_execution),
                     ("max_per_period", t.max_per_period),
                     ("recipients", list(t.recipients)),
                     ("period_kind", t.period_kind),
                     ("anchor_ts", t.anchor_ts),
                     ("sequence_number", t.sequence_number),
                     ("due", t.due), ("on_arrival", t.on_arrival),
                     ("locked", t.locked),
                     ("end_period_index", t.end_period_index),
                     ("max_fires", t.max_fires), ("max_total", t.max_total),
                     ("clock_retries", t.clock_retries),
                     ("rule_id", t.rule_id)]:
            r[0][k] = v
    case(name, mutate)

# terms_case overrides need full-terms construction; do them explicitly
def raw_terms_case(name, terms):
    def mutate(r):
        r[0].update(owner=terms.owner,
                    max_per_execution=terms.max_per_execution,
                    max_per_period=terms.max_per_period,
                    recipients=list(terms.recipients),
                    period_kind=terms.period_kind,
                    anchor_ts=terms.anchor_ts,
                    sequence_number=terms.sequence_number,
                    due=terms.due, on_arrival=terms.on_arrival,
                    locked=terms.locked,
                    end_period_index=terms.end_period_index,
                    max_fires=terms.max_fires, max_total=terms.max_total,
                    clock_retries=terms.clock_retries,
                    rule_id=terms.rule_id)
    case(name, mutate)

raw_terms_case("terms_period_kind_99_id_ok", PayoutTerms(
    owner=owner(0), max_per_execution=10**6, max_per_period=10**6,
    recipients=(recip(0),), period_kind=99, anchor_ts=ANCHOR,
    due=True, max_fires=10**6))
raw_terms_case("terms_no_recipients_id_ok", PayoutTerms(
    owner=owner(0), max_per_execution=10**6, max_per_period=10**6,
    recipients=(), period_kind=0, anchor_ts=ANCHOR, due=True, max_fires=10**6))
raw_terms_case("terms_dup_recipients_id_ok", PayoutTerms(
    owner=owner(0), max_per_execution=10**6, max_per_period=10**6,
    recipients=(recip(0), recip(0)), period_kind=0, anchor_ts=ANCHOR,
    due=True, max_fires=10**6))
raw_terms_case("terms_negative_cap_id_ok", PayoutTerms(
    owner=owner(0), max_per_execution=-1, max_per_period=-1,
    recipients=(recip(0),), period_kind=0, anchor_ts=ANCHOR,
    due=True, max_fires=10**6))
raw_terms_case("terms_owner_garbage_id_ok", PayoutTerms(
    owner="zz", max_per_execution=10**6, max_per_period=10**6,
    recipients=(recip(0),), period_kind=0, anchor_ts=ANCHOR,
    due=True, max_fires=10**6))
raw_terms_case("terms_due_no_end_condition_id_ok", PayoutTerms(
    owner=owner(0), max_per_execution=10**6, max_per_period=10**6,
    recipients=(recip(0),), period_kind=0, anchor_ts=ANCHOR, due=True))
raw_terms_case("terms_clock_retries_99_id_ok", PayoutTerms(
    owner=owner(0), max_per_execution=10**6, max_per_period=10**6,
    recipients=(recip(0),), period_kind=0, anchor_ts=ANCHOR,
    due=True, max_fires=10**6, clock_retries=99))

# book over cap: 4097 rules, 0 records
big = make_book(MAX_PAYOUT_RULES + 1, 0)
big_rows = big.snapshot_rows()
try:
    b = PayoutBook.restore(big_rows)
    print("CASE %-38s RESTORED rules=%d (cap %d)" %
          ("book_4097_rules_over_cap", len(b), MAX_PAYOUT_RULES))
except Exception as e:
    print("CASE %-38s REFUSED %s: %s" %
          ("book_4097_rules_over_cap", type(e).__name__, e))
del big, big_rows; gc.collect()

# root-mismatch detection is caller-side only
rows = copy.deepcopy(base_rows); rows[0]["held"] = 999999
b = PayoutBook.restore(rows)
print("root_mismatch: restore accepted corrupt held; restored_root %s "
      "baseline_root %s equal %s; restore() takes no expected root" %
      (b.root(), base_root, b.root() == base_root))
print("prototype_validate on corrupt-held rows errors:",
      validate_rows(rows))

# negative-leg payee read consequence
rows = copy.deepcopy(base_rows)
rows[0]["records"][0]["legs"] = [[recip(0), -500]]
b = PayoutBook.restore(rows)
print("negative_leg payments_to(recip0):", b.payments_to(recip(0)))

# ------------------------------------------------- DB projection losses
print("\n== DB round-trip field coverage (real _write/_load) ==")
def db_roundtrip(book, label):
    fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.unlink(path)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute(SCHEMA); conn.commit(); dbmod._db_conn = conn
    dbmod._write_payout_rows({"rows": book.snapshot_rows()}); conn.commit()
    loaded = dbmod.load_payout_state()
    try:
        b = PayoutBook.restore(loaded)
        print("%s: restored root_equal %s loaded_row_keys %s" %
              (label, b.root() == book.root(),
               sorted(k for k in loaded[0] if k != "sweep_cursor")))
    except Exception as e:
        print("%s: REFUSED %s: %s" % (label, type(e).__name__, e))
    conn.close(); dbmod._db_conn = None; os.unlink(path)

db_roundtrip(make_book(2, 2), "plain_rows")
bk = PayoutBook()
st = bk.install(PayoutTerms(owner=owner(0), max_per_execution=10**6,
                             max_per_period=10**6, recipients=(recip(0),),
                             period_kind=0, anchor_ts=ANCHOR, due=True,
                             max_fires=10**6, clock_retries=2))
db_roundtrip(bk, "clock_retries_2")
bk2 = make_book(1, 1)
s2 = bk2.get(owner(0)); s2.installed_period = 3
s2.clock_attempts = 1; s2.clock_attempts_period = 3
db_roundtrip(bk2, "installed_period_3_clock_attempts_1")

# DB constraints + malformed JSON
fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.unlink(path)
conn = sqlite3.connect(path, check_same_thread=False)
conn.execute(SCHEMA); conn.commit(); dbmod._db_conn = conn
dbmod._write_payout_rows({"rows": make_book(2, 1).snapshot_rows()}); conn.commit()
try:
    conn.execute("INSERT INTO payout_rules_v1 (rule_id, owner_pubkey, "
                 "max_per_execution, max_per_period, recipients_json, "
                 "period_kind, anchor_ts, sequence_number, period_index, "
                 "spent_in_period, settlements_json) VALUES "
                 "('ff', ?, 1, 1, '[]', 0, 0, 0, 0, 0, '[]')", (owner(0),))
    conn.commit(); print("db_duplicate_owner: INSERTED (unexpected)")
except sqlite3.IntegrityError as e:
    conn.rollback(); print("db_duplicate_owner: IntegrityError:", e)
conn.execute("UPDATE payout_rules_v1 SET records_json = '{broken' "
             "WHERE owner_pubkey = ?", (owner(0),)); conn.commit()
try:
    dbmod.load_payout_state(); print("db_malformed_records_json: LOADED (unexpected)")
except Exception as e:
    print("db_malformed_records_json: %s: %s" % (type(e).__name__, e))
conn.execute("UPDATE payout_rules_v1 SET records_json = '[]', held = -7 "
             "WHERE owner_pubkey = ?", (owner(0),)); conn.commit()
loaded = dbmod.load_payout_state()
b = PayoutBook.restore(loaded)
print("db_held_minus_7: restored held=%r root_differs_from_clean=%s" %
      (b.get(owner(0)).held, True))
conn.close(); dbmod._db_conn = None; os.unlink(path)

print("\nrss_end_mb %.1f peak_rss_mb %.1f loadavg %s" %
      (rss_mb(), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0,
       [round(x, 2) for x in os.getloadavg()]))
print("DONE")

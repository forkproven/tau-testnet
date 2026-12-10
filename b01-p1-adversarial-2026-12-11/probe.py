"""B01 P1 adversarial probe, 2026-12-11. Book/DB level, lab only.

Tree: b01-index-update2-2026-12-10/tree-combined (read-only).
Interpreter: venv314-twonode. Prints one JSON object.
Shapes are direct state assignment where noted; 4096x512 is never
built -- its figures are labelled arithmetic from the 256x512 sample.
"""
import copy, gc, json, os, sqlite3, statistics, sys, tempfile, time

TREE = os.path.expanduser(
    "~/workspace/audit-tau/b01-index-update2-2026-12-10/tree-combined")
sys.path.insert(0, TREE); os.chdir(TREE)

from consensus.payouts import (  # noqa: E402
    PayoutBook, PayoutTerms, PayoutShapeError, canonical_json_bytes,
    verify_payment_proof, submitted_settlement_id, clock_settlement_id,
    arrival_settlement_id, clock_due_period, encode_payments_cursor,
    decode_payments_cursor, MAX_SETTLEMENT_RECORDS)
import db as dbmod  # noqa: E402
from consensus.facade import TipAdmissionView  # noqa: E402

def pk(n): return f"{n:096x}"
BOB, EXEC = pk(0xB0B), pk(0xE5EC)
RECIPS = tuple(pk(0x1000 + i) for i in range(8))
AMT8 = 16777215

def terms(owner, seq=0, recips=(BOB,), **kw):
    return PayoutTerms(owner=owner, max_per_execution=10**12,
                       max_per_period=10**14, recipients=recips,
                       anchor_ts=0, sequence_number=seq,
                       due=True, max_fires=10**6, **kw)

def cb(x): return len(canonical_json_bytes(x))
def med(fn, n=3):
    ts, r = [], None
    for _ in range(n):
        t0 = time.perf_counter(); r = fn(); ts.append(time.perf_counter() - t0)
    return r, round(statistics.median(ts), 4), [round(t, 4) for t in ts]

out = {"loadavg": [round(x, 2) for x in os.getloadavg()],
       "python": sys.version.split()[0]}

def make_book(n_rules, n_records, payee=BOB, worst=False):
    """Direct assignment: clock ids, 1 leg to payee (or worst shape)."""
    book = PayoutBook()
    for i in range(n_rules):
        st = book.install(terms(pk(i + 1), seq=i,
                                recips=RECIPS if worst else (payee,)))
        rid = st.terms.rule_id
        if worst:
            st.settlements = [submitted_settlement_id(EXEC, "x" * 128)
                              for _ in range(n_records)]
            st.records = [{
                "id": submitted_settlement_id(EXEC, "x" * 128),
                "block": 123456,
                "legs": [[r, AMT8] for r in RECIPS[:4]],
                "verdict": "paid", "held_delta": -4 * AMT8}
                for _ in range(n_records)]
        else:
            st.settlements = [clock_settlement_id(rid, k)
                              for k in range(n_records)]
            st.records = [{"id": clock_settlement_id(rid, k),
                           "block": 100 + k, "legs": [[payee, 500]],
                           "verdict": "paid", "held_delta": 0}
                          for k in range(n_records)]
    return book

# ------------------------------------------------------------ A proof
A = {}
full = make_book(4096, 1)
sid_full = clock_settlement_id(full.get(pk(4096)).terms.rule_id, 0)
bundle, t_gen, _ = med(lambda: full.payment_proof(pk(4096), sid_full))
_, t_ver, _ = med(lambda: [verify_payment_proof(bundle, full.root())
                           for _ in range(1000)], 3)
A["full_4096x1"] = {"bundle_bytes": cb(bundle),
                    "hashes": len(bundle["record_proof"]) + len(bundle["row_proof"]),
                    "gen_median_s": t_gen,
                    "verify_per_call_us": round(t_ver / 1000 * 1e6, 1),
                    "verify": verify_payment_proof(bundle, full.root())}

deep = make_book(1, 512, worst=True)
# distinct ids so payment_proof finds a real index; keep worst lengths
st = deep.get(pk(1))
for i in range(512):
    raw = (f"{i:04d}" + "x" * 124)[:128]
    st.settlements[i] = submitted_settlement_id(EXEC, raw)
    st.records[i]["id"] = st.settlements[i]
bundle_d, t_gen_d, _ = med(lambda: deep.payment_proof(pk(1), st.settlements[511]))
A["deep_1x512_worst"] = {"bundle_bytes": cb(bundle_d),
                         "hashes": len(bundle_d["record_proof"]) + len(bundle_d["row_proof"]),
                         "gen_median_s": t_gen_d,
                         "verify": verify_payment_proof(bundle_d, deep.root()),
                         "record_bytes": cb(bundle_d["record"])}

# Full book + one deep worst rule: the true bundle-size worst shape.
fulldeep = make_book(4096, 1)
tgt = fulldeep.get(pk(4096))
tgt.terms = terms(pk(4096), seq=4095, recips=RECIPS)
tgt.settlements = [submitted_settlement_id(EXEC, (f"{i:04d}" + "x" * 124)[:128])
                   for i in range(512)]
tgt.records = [{"id": tgt.settlements[i], "block": 123456,
                "legs": [[r, AMT8] for r in RECIPS[:4]],
                "verdict": "paid", "held_delta": -4 * AMT8}
               for i in range(512)]
bundle_fd, t_gen_fd, _ = med(
    lambda: fulldeep.payment_proof(pk(4096), tgt.settlements[511]))
A["full4096_plus_deep512_worst"] = {
    "bundle_bytes": cb(bundle_fd),
    "hashes": len(bundle_fd["record_proof"]) + len(bundle_fd["row_proof"]),
    "gen_median_s": t_gen_fd,
    "verify": verify_payment_proof(bundle_fd, fulldeep.root())}
del fulldeep; gc.collect()

sample = make_book(256, 512)
sid_s = clock_settlement_id(sample.get(pk(256)).terms.rule_id, 511)
bundle_s, t_gen_s, _ = med(lambda: sample.payment_proof(pk(256), sid_s))
A["sample_256x512"] = {"bundle_bytes": cb(bundle_s),
                       "hashes": len(bundle_s["record_proof"]) + len(bundle_s["row_proof"]),
                       "gen_median_s": t_gen_s,
                       "gen_4096x512_arith_s": round(t_gen_s * 16, 2),
                       "verify": verify_payment_proof(bundle_s, sample.root())}

# Adversarial verify: what inclusion does and does not prove.
adv = {}
fake = PayoutBook(); fake.install(terms(pk(0xBAD)))
fake.settle(pk(0xBAD), submitted_settlement_id(EXEC, "invoice-1"), 10**6,
            ts=100, block=1, legs=[(BOB, 10**6)])
fb = fake.payment_proof(pk(0xBAD), submitted_settlement_id(EXEC, "invoice-1"))
adv["self_consistent_fake_book_vs_own_root"] = verify_payment_proof(fb, fb["book_root"])
adv["fake_book_vs_real_full_root"] = verify_payment_proof(fb, full.root())
b2 = copy.deepcopy(bundle); b2["row_index"] = 999999
adv["row_index_tampered_still_verifies"] = verify_payment_proof(b2, full.root())
b3 = copy.deepcopy(bundle); b3["extra_top_level"] = "x" * 1000
adv["extra_top_level_field_still_verifies"] = verify_payment_proof(b3, full.root())
b4 = copy.deepcopy(bundle); b4["record"]["fee"] = 12345
adv["record_extra_field_stripped_still_verifies"] = verify_payment_proof(b4, full.root())
# Skip verdict carrying legs, and negative leg: restore-level shapes
# (book-start section 4) -- proof attests inclusion, not validity.
for name, mutate in (
        ("skip_verdict_with_legs",
         lambda r: r.update(verdict="skip")),
        ("negative_leg",
         lambda r: r.update(legs=[[BOB, -500]]))):
    bk = PayoutBook(); bk.install(terms(pk(7)))
    bk.settle(pk(7), submitted_settlement_id(EXEC, "inv"), 500,
              ts=100, block=1, legs=[(BOB, 500)])
    rows = bk.snapshot_rows()
    mutate(rows[0]["records"][0])
    restored = PayoutBook.restore(rows)
    bb = restored.payment_proof(pk(7), submitted_settlement_id(EXEC, "inv"))
    adv[name + "_proof_verifies"] = verify_payment_proof(bb, restored.root())
    adv[name + "_payee_read"] = [
        e["amount"] for e in restored.payments_to(BOB)]
# Unbounded verifier inputs (no length caps in verify_payment_proof).
huge = copy.deepcopy(bundle)
huge["record_proof"] = [{"side": "right", "hash": "ab" * 32}] * 20000
_, t_huge, _ = med(lambda: verify_payment_proof(huge, full.root()), 1)
adv["verify_20000_proof_steps_s"] = t_huge
huge2 = copy.deepcopy(bundle)
huge2["record_proof"] = [{"side": "right", "hash": "ab" * 100000}]
_, t_huge2, _ = med(lambda: verify_payment_proof(huge2, full.root()), 1)
adv["verify_200k_hex_sibling_s"] = t_huge2
huge3 = copy.deepcopy(bundle)
huge3["record"]["legs"] = [[BOB, 1]] * 20000
_, t_huge3, _ = med(lambda: verify_payment_proof(huge3, full.root()), 1)
adv["verify_20000_legs_s"] = t_huge3
A["adversarial_verify"] = adv
out["A_proof"] = A

# ------------------------------------------------------------ B payee
B = {}
entries, t_scan, _ = med(lambda: sample.payments_to(BOB))
page, t_page, _ = med(lambda: sample.payments_to_page(BOB, limit=100))
absent_page, t_absent, _ = med(
    lambda: sample.payments_to_page(pk(777777), limit=100))
B["sample_256x512_all_hit"] = {
    "entries": len(entries), "payments_to_median_s": t_scan,
    "entries_canonical_bytes": cb(entries),
    "page100_median_s_warm_root": t_page,
    "page100_absent_median_s_warm_root": t_absent,
    "pages_for_all": -(-len(entries) // 100),
    "full_pagination_arith_s": round(t_page * (-(-len(entries) // 100)), 1)}
B["worst_4096x512_arith"] = {
    "entries": 4096 * 512, "pages": -(-(4096 * 512) // 100),
    "page100_s_x16_of_sample": round(t_page * 16, 3),
    "full_pagination_s": round(t_page * 16 * (-(-(4096 * 512) // 100)), 0),
    "full_pagination_hours": round(
        t_page * 16 * (-(-(4096 * 512) // 100)) / 3600, 2)}
del entries; gc.collect()

# Facade (persisted rows) page at the sample: digest + scan + coverage.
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
    fires INTEGER NOT NULL DEFAULT 0, total_spent INTEGER NOT NULL DEFAULT 0,
    clock_retries INTEGER NOT NULL DEFAULT 0, installed_period INTEGER,
    clock_attempts INTEGER NOT NULL DEFAULT 0,
    clock_attempts_period INTEGER NOT NULL DEFAULT -1);
"""
def fresh_db():
    fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.unlink(path)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute(SCHEMA); conn.commit()
    dbmod._db_conn = conn
    return conn, path

conn, path = fresh_db()
rows_sample = sample.snapshot_rows()
dbmod._write_payout_rows({"rows": rows_sample, "root": sample.root()})
conn.commit()
view = TipAdmissionView()
fpage, t_fpage, _ = med(lambda: view.get_payout_payments_page(BOB, limit=100))
B["facade_page100_sample_256x512"] = {
    "median_s": t_fpage, "entries": len(fpage["entries"]),
    "records_scanned": fpage["coverage"]["records_scanned"],
    "db_file_bytes": os.path.getsize(path),
    "worst_page_s_x16_arith": round(t_fpage * 16, 3)}

# Cursor abuse (book path).
cur = {}
root = sample.root()
forged = encode_payments_cursor(BOB, root, 131072)  # unkeyed: anyone mints
try:
    p = sample.payments_to_page(BOB, limit=100, cursor=forged)
    cur["forged_cursor_offset_eq_entries"] = (
        f"accepted, {len(p['entries'])} entries, next={p['next_cursor']}")
except Exception as e:  # noqa: BLE001
    cur["forged_cursor_offset_eq_entries"] = f"refused: {e}"
for name, c in (
        ("offset_beyond_entries", encode_payments_cursor(BOB, root, 131073)),
        ("offset_huge", encode_payments_cursor(BOB, root, 10**30)),
        ("foreign_payee", encode_payments_cursor(pk(9), root, 0)),
        ("stale_state", encode_payments_cursor(BOB, "00" * 32, 0)),
        ("uppercase_hex", encode_payments_cursor(BOB, root, 0).upper()),
        ("odd_length", "abc"),
        ("empty", "")):
    try:
        sample.payments_to_page(BOB, limit=100, cursor=c)
        cur[name] = "accepted"
    except Exception as e:  # noqa: BLE001
        cur[name] = f"refused: {e}"
for name, lim in (("limit_0", 0), ("limit_101", 101), ("limit_bool", True),
                  ("limit_float", 1.5), ("limit_str", "100")):
    try:
        sample.payments_to_page(BOB, limit=lim)
        cur[name] = "accepted"
    except Exception as e:  # noqa: BLE001
        cur[name] = f"refused: {e}"
# Replay: same cursor, same page, unbounded (no nonce/expiry).
p1 = sample.payments_to_page(BOB, limit=100)
replays = [sample.payments_to_page(BOB, limit=100,
                                   cursor=p1["next_cursor"])["entries"][0]["block"]
           for _ in range(3)]
cur["cursor_replay_same_page_blocks"] = replays
cur["cursor_hex_chars"] = len(p1["next_cursor"])
# Malformed-cursor decode cost at RPC-command scale (4 MiB cap).
big_cursor = "ab" * (2 * 1024 * 1024)
def decode_big():
    try:
        decode_payments_cursor(big_cursor, payee=BOB, state=root)
    except PayoutShapeError:
        return "refused"
_, t_bigcur, _ = med(decode_big, 3)
cur["decode_4MiB_hex_cursor_median_s"] = t_bigcur
B["cursor_abuse"] = cur
out["B_payee"] = B

# ------------------------------------------------- C cheap block parts
C = {}
def due_scan(book, ts=10**9):
    return sum(1 for o in book.owners()
               if clock_due_period(book.get(o), ts) is not None)
_, t_due, _ = med(lambda: due_scan(full))
C["due_scan_4096_owners_median_s"] = t_due

def settle_256():
    bk = make_book(256, 0)
    for i in range(256):
        o = pk(i + 1)
        bk.settle_clock(o, clock_settlement_id(bk.get(o).terms.rule_id, 0),
                        500, ts=100, block=1, legs=[(BOB, 500)])
    return len(bk.snapshot_rows())
_, t_settle256, _ = med(settle_256)
C["book_settle_256_clock_records_median_s"] = t_settle256

for label, book in (("4096x1", full), ("4096x16", None), ("256x512", sample)):
    if book is None:
        book = make_book(4096, 16)
    rows, t_snap, _ = med(book.snapshot_rows)
    def root_after_settle(book=book):
        book._root_cache = None
        return book.root()
    _, t_root, _ = med(root_after_settle)
    conn2, path2 = fresh_db()
    def full_replace(rows=rows, book=book, conn2=conn2):
        dbmod._write_payout_rows({"rows": rows, "root": book.root()})
        conn2.commit()
    _, t_replace, _ = med(full_replace)
    C[label] = {"snapshot_rows_median_s": t_snap,
                "cold_root_median_s": t_root,
                "db_full_replace_median_s": t_replace,
                "canonical_rows_bytes": cb(rows),
                "db_file_bytes": os.path.getsize(path2)}
    conn2.close(); os.unlink(path2)
    if label == "4096x16":
        del book; gc.collect()
C["4096x512_arith_from_sample_x16"] = {
    k: round(C["256x512"][k] * 16, 3)
    for k in ("snapshot_rows_median_s", "cold_root_median_s",
              "db_full_replace_median_s")}
# already_settled is a linear list scan: 128 checks x 512+ keys.
st_s = sample.get(pk(1))
_, t_already, _ = med(lambda: [st_s.already_settled("submitted:absent")
                               for _ in range(128)], 5)
C["already_settled_128_absent_checks_512keys_s"] = t_already
out["C_cheap_components"] = C

# ------------------------------------------------------- D pays-once
D = {}
bk = PayoutBook(); bk.install(terms(pk(7)))
sid = submitted_settlement_id(EXEC, "invoice-1")
bk.settle(pk(7), sid, 500, ts=100, block=1, legs=[(BOB, 500)])
def try_check(book, owner, s):
    try:
        book.check_execution(owner, s, [(BOB, 500)], ts=100)
        return "accepted"
    except Exception as e:  # noqa: BLE001
        return f"refused: {e}"
D["duplicate_submitted_same_executor"] = try_check(bk, pk(7), sid)
D["same_raw_id_other_executor"] = try_check(
    bk, pk(7), submitted_settlement_id(pk(0xE5ED), "invoice-1"))
rid = bk.get(pk(7)).terms.rule_id
bk.settle_clock(pk(7), clock_settlement_id(rid, 0), 500, ts=100, block=2,
                legs=[(BOB, 500)])
D["duplicate_clock_period"] = try_check(bk, pk(7), clock_settlement_id(rid, 0))
arr = arrival_settlement_id("cd" * 32)
bk.settle(pk(7), arr, 500, ts=100, block=3, legs=[(BOB, 500)])
D["duplicate_arrival"] = try_check(bk, pk(7), arr)
# Remove + reinstall identical terms: generation reset.
fires_before = bk.get(pk(7)).fires
bk.remove(pk(7)); bk.install(terms(pk(7)))
D["reinstall_identical_rule_id_same"] = bk.get(pk(7)).terms.rule_id == rid
D["replay_submitted_after_reinstall"] = try_check(bk, pk(7), sid)
D["replay_clock_after_reinstall"] = try_check(
    bk, pk(7), clock_settlement_id(rid, 0))
D["replay_arrival_after_reinstall"] = try_check(bk, pk(7), arr)
D["counters_reset"] = {"fires_before": fires_before,
                       "fires_after": bk.get(pk(7)).fires,
                       "records_after": len(bk.get(pk(7)).records)}
# Arrival prune: reachable only past the record cap, which refuses first.
bk2 = PayoutBook(); bk2.install(terms(pk(8)))
for i in range(MAX_SETTLEMENT_RECORDS):
    bk2.settle(pk(8), arrival_settlement_id(f"{i:064x}"), 1, ts=100,
               block=i, legs=[(BOB, 1)])
D["arrival_513th"] = try_check(
    bk2, pk(8), arrival_settlement_id(f"{9999:064x}"))
D["arrival_first_key_retained_at_cap"] = (
    arrival_settlement_id(f"{0:064x}") in bk2.get(pk(8)).settlements)
# Legacy settlements-only row (no records): prune can reopen a key.
rows = bk2.snapshot_rows()
rows[0]["records"] = []
rows[0]["settlements"] = [arrival_settlement_id(f"{i:064x}")
                          for i in range(600)]
legacy = PayoutBook.restore(rows)
legacy.settle(pk(8), arrival_settlement_id(f"{9999:064x}"), 1, ts=100,
              block=1, legs=[(BOB, 1)])
D["legacy_arrival_keys_after_one_settle"] = len(legacy.get(pk(8)).settlements)
D["legacy_oldest_arrival_key_pruned"] = (
    arrival_settlement_id(f"{0:064x}") not in legacy.get(pk(8)).settlements)
D["legacy_replay_pruned_arrival"] = try_check(
    legacy, pk(8), arrival_settlement_id(f"{0:064x}"))

# DB level: round trip with retries/install period, tamper, meta, rollback.
conn3, path3 = fresh_db()
bk3 = PayoutBook()
bk3.install(terms(pk(11), clock_retries=2), installed_ts=100)
bk3.settle(pk(11), submitted_settlement_id(EXEC, "invoice-1"), 500,
           ts=100, block=1, legs=[(BOB, 500)])
root3 = bk3.root()
dbmod._write_payout_rows({"rows": bk3.snapshot_rows(), "root": root3})
conn3.commit()
restored = PayoutBook.restore(dbmod.load_payout_state())
meta = dbmod.load_payout_book_meta()
D["db_roundtrip_retries2_installed_ts_root_equal"] = restored.root() == root3
D["db_stored_meta"] = meta
D["db_replay_after_restart"] = try_check(
    restored, pk(11), submitted_settlement_id(EXEC, "invoice-1"))
# Tamper held in DB: root compare catches it; deleting meta trusts it.
conn3.execute("UPDATE payout_rules_v1 SET held = 999999"); conn3.commit()
tampered = PayoutBook.restore(dbmod.load_payout_state())
D["db_tamper_held_root_mismatch_vs_stored"] = tampered.root() != meta["root"]
conn3.execute("DELETE FROM payout_book_meta WHERE key IN "
              "('book_root','rule_count','record_count')"); conn3.commit()
D["db_meta_deleted_load_meta"] = dbmod.load_payout_book_meta()
D["db_tamper_trusted_without_meta_held"] = tampered.get(pk(11)).held
# Rollback: branch B write inside a transaction, rolled back = branch A.
conn3.execute("UPDATE payout_rules_v1 SET held = 0"); conn3.commit()
conn3.execute("BEGIN")
dbmod._write_payout_rows({"rows": [], "root": PayoutBook().root()})
conn3.rollback()
after = PayoutBook.restore(dbmod.load_payout_state())
D["db_rollback_restores_branch_a"] = (
    len(after) == 1 and after.root() == root3)
conn3.close(); os.unlink(path3)
out["D_pays_once"] = D

# --------------------------------------------------------- E storage
total, records_b, keys_b = 2077458453, 1572868096, 499126272
per_rule = total / 4096
E = {"worst_total_bytes": total, "records_bytes": records_b,
     "settlement_keys_bytes": keys_b,
     "row_overhead_terms_cursor_bytes": total - records_b - keys_b,
     "per_rule_bytes": round(per_rule, 1),
     "per_record_bytes": round(records_b / (4096 * 512), 2),
     "per_key_bytes": round(keys_b / (4096 * 512), 2),
     "records_share_pct": round(records_b / total * 100, 2),
     "keys_share_pct": round(keys_b / total * 100, 2)}
# Mitigation arithmetic (linear in records+keys; overhead fixed).
overhead = total - records_b - keys_b
for cap in (256, 128, 64):
    E[f"record_cap_{cap}_total_bytes"] = int(
        overhead + (records_b + keys_b) * cap / 512)
# Prune-by-age keep-K records, keys kept (pays-once) vs keys pruned too.
for keep in (64, 32):
    E[f"prune_keep{keep}_records_keys_kept_bytes"] = int(
        overhead + keys_b + records_b * keep / 512)
    E[f"prune_keep{keep}_records_and_keys_bytes"] = int(
        overhead + (records_b + keys_b) * keep / 512)
# Root-only archive entry per removed rule (archive report: 310 B).
E["root_only_archive_1m_removals_bytes"] = 310 * 10**6
# Clock-family fee-free state growth per block (archive report shapes).
E["clock_256_records_typical_bytes_per_block"] = 62464
E["clock_256_records_worst_bytes_per_block"] = 150272
E["clock_256_plus_keys_worst_bytes_per_block"] = 169984
out["E_storage"] = E

print(json.dumps(out, indent=1, sort_keys=True))

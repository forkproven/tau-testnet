#!/usr/bin/env python3
"""Read-only DB snapshot: canonical head vs stored tip, blocks+state_hash,
accounts, journal/commit counts, payout book summary."""
import json, sqlite3, sys

def snap(path):
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    out = {"db": path}
    try:
        kv = {}
        for r in conn.execute("SELECT key, value FROM chain_state"):
            kv[r[0]] = r[1]
        out["canonical_head_hash"] = kv.get("canonical_head_hash")
        out["canonical_head_number"] = kv.get("canonical_head_number")
        blocks = []
        for r in conn.execute(
                "SELECT block_number, block_hash, timestamp, block_data"
                " FROM blocks ORDER BY block_number, block_hash"):
            sh = None
            try:
                sh = (json.loads(r[3]).get("header") or {}).get("state_hash")
            except Exception:
                pass
            blocks.append({"number": r[0], "hash": r[1],
                           "timestamp": r[2], "state_hash": sh})
        out["blocks"] = blocks
        out["stored_tip"] = blocks[-1] if blocks else None
        out["accounts"] = {r[0]: [r[1], r[2]] for r in conn.execute(
            "SELECT address, balance, sequence_number FROM accounts"
            " ORDER BY address")}
        for tbl in ("tau_journal_v1", "block_commits_v1", "payout_events"):
            try:
                out[tbl + "_count"] = conn.execute(
                    f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            except Exception as exc:
                out[tbl + "_count"] = f"ERR {exc}"
        try:
            out["payout_events_max_block"] = conn.execute(
                "SELECT MAX(block_number) FROM payout_events").fetchone()[0]
        except Exception:
            out["payout_events_max_block"] = None
        rules = []
        try:
            for r in conn.execute("SELECT * FROM payout_rules_v1"):
                d = dict(r)
                rules.append({k: d.get(k) for k in (
                    "rule_id", "owner_pubkey", "period_index",
                    "spent_in_period", "held", "held_drawn_total",
                    "fires", "total_spent") if k in d})
        except Exception as exc:
            rules = [{"error": str(exc)}]
        out["payout_rules"] = rules
    finally:
        conn.close()
    return out

if __name__ == "__main__":
    print(json.dumps(snap(sys.argv[1]), indent=1, default=str))

import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tree"))
from consensus.admission import validate_payout_execute_payload
from consensus.payouts import PAYOUT_STREAM_INDEX
OWNER = "ab" * 48
class View:
    def get_payout_rule(self, owner):
        return {"settlements": [], "rule_id": "r"} if owner == OWNER else None
    def clause_for(self, owner, stream):
        return "always (o20[t] = 1)." if stream == PAYOUT_STREAM_INDEX else None
base = {"owner": OWNER, "settlement_id": "", "gross": 0, "pull_clock": True}
cases = {
    "pull_well_formed": dict(base),
    "pull_with_id": dict(base, settlement_id="x"),
    "pull_with_gross": dict(base, gross=5),
    "pull_held_source": dict(base, source="held"),
    "pull_non_bool": dict(base, pull_clock="yes"),
    "submitted_no_id": {"owner": OWNER, "settlement_id": "", "gross": 0},
    "submitted_ok": {"owner": OWNER, "settlement_id": "inv-1", "gross": 0},
}
out = {}
for name, tx in cases.items():
    r = validate_payout_execute_payload(tx, View())
    out[name] = {"ok": getattr(r, "ok", None),
                 "error": getattr(r, "error", None) or getattr(r, "message", None),
                 "repr": repr(r)[:200]}
print(json.dumps(out, indent=1, default=str))

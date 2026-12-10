import ast, re, sys, time, types
sys.path.insert(0, "work")
import tau_defs
_ro = ast.parse(open("work/consensus/rule_offers.py").read())
_want = {"strip_clause_comments", "clause_comparison_count", "clause_paren_depth",
         "screen_clause_structure"}
_g = {"re": re, "Optional": object, "MAX_CLAUSE_COMPARISONS": 32,
      "MAX_CLAUSE_DEPTH": 32}
for _n in _ro.body:
    if isinstance(_n, ast.Assign) and getattr(_n.targets[0], "id", "") == "_COMPARISON_RE":
        exec(compile(ast.Module(body=[_n], type_ignores=[]), "ro", "exec"), _g)
    if isinstance(_n, ast.FunctionDef) and _n.name in _want:
        exec(compile(ast.Module(body=[_n], type_ignores=[]), "ro", "exec"), _g)
clause_comparison_count = _g["clause_comparison_count"]
screen_clause_structure = _g["screen_clause_structure"]

print("kind_target(12) =", tau_defs.kind_target(12))
print("kind_target(13) =", tau_defs.kind_target(13))
print("kind_target(3)  =", tau_defs.kind_target(3), "(real accept-offer)")
print("escape_eligible(12/13) =", tau_defs.escape_eligible(12), tau_defs.escape_eligible(13))
print("is_authority_kind(12/13) =", tau_defs.is_authority_kind(12), tau_defs.is_authority_kind(13))

# comparison definition examples
for body in ["o5 = 1.", "o5 = i1 > 0.", "o5 = i1 == i2.", "o5 = i1 << 2.",
             "o5 = i1 != i2 & i3 <= i4.", "# o5 = i1 > 0.\no5 = 1."]:
    print(f"comparisons {body!r} = {clause_comparison_count(body)}")
worst = "o5 = " + " & ".join(f"i1 > {n}" for n in range(31)) + "."
print("31-condition body comparisons =", clause_comparison_count(worst),
      "screen =", screen_clause_structure(worst))
t0 = time.perf_counter()
for _ in range(1000):
    screen_clause_structure(worst)
print(f"screen worst-case x1000 = {time.perf_counter()-t0:.3f}s")

# extract _write_rule_change and run with stubs
src = open("work/consensus/engine.py").read()
tree = ast.parse(src)
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
          and n.name == "_write_rule_change")
g = {"tau_defs": tau_defs, "Optional": object,
     "sender_policy": types.SimpleNamespace(
         rule_change_state_error=lambda *a: None,
         clause_builds=lambda *a, **k: (True, "")),
     "RuleOfferDecision": object, "clause_body_v1": lambda t: t,
     "normalize_offer_rule_text": lambda t: (t, 24),
     "RuleOfferShapeError": Exception, "PAYOUT_STREAM_INDEX": 24,
     "_clause_domain_rejection": lambda *a, **k: None,
     "_seed_payout_clause_unit": lambda *a: None,
     "canonicalize_clause_v1": lambda t: t,
     "STATUS_FAILED": "failed"}
exec(compile(ast.Module(body=[fn], type_ignores=[]), "engine.py", "exec"), g)

class Offers:
    offered = {}
    accepted_clauses = {}
    clause_for = staticmethod(lambda *a: None)
class Approvals:
    def resolve_all_for_sender(self, *a, **k): pass
    def resolve_open_rule_changes_for_sender(self, *a, **k): pass
lm = types.SimpleNamespace(rule_offers=Offers(), approval_requests=Approvals())
for kind in (12, 13, 3):
    entry = types.SimpleNamespace(sender_pubkey=b"\x01" * 32, kind=kind,
                                  offer_id="00" * 32, body="o5 = 1.")
    print(f"parked kind {kind}: _write_rule_change ->",
          repr(g["_write_rule_change"](lm, b"\x02" * 32, entry, 100, None)))

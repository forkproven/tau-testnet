#!/usr/bin/env python3
"""Item 1b, screen figures for the decomposed clause: measure the
old canonical clause and the item1b decomposed clause with the
SAME counter as the 2026-12-07 lab (chk-main
consensus/rule_fragment.parse_rule_unit on the tau-native
preprocessed text), plus the rule-offer byte screen
(MAX_OFFER_RULE_BYTES). Lab only; reads item1b-texts.json
produced by item1b_driver.py. Writes item1b-measure-facts.json.
"""
import json
import os
import sys

MAIN = "/home/hatch/workspace/audit-tau/chk-main"
LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, MAIN)
os.environ.setdefault(
    "TAU_NATIVE_PATH",
    "/home/hatch/workspace/audit-tau/tau-lang/build-Release/bindings/"
    "python/nanobind")
sys.path.insert(0, os.environ["TAU_NATIVE_PATH"])

import tau_native  # noqa: E402
from consensus.rule_fragment import parse_rule_unit  # noqa: E402
from consensus.admission import shared_rule_budget_error  # noqa: E402
from consensus.governance import SharedRuleLimits  # noqa: E402
from consensus.rule_offers import MAX_OFFER_RULE_BYTES  # noqa: E402

texts = json.load(open(os.path.join(LAB, "item1b-texts.json")))
limits = SharedRuleLimits()


def measure(label, text):
    pre = tau_native.TauInterface.preprocess_spec_text(text)
    shape = parse_rule_unit(pre)
    err = shared_rule_budget_error(shape, limits, 0, 0)
    return {
        "label": label,
        "nodes": shape.nodes,
        "depth": shape.depth,
        "comparisons": shape.comparisons,
        "unit_bytes_counter": shape.unit_bytes,
        "text_bytes": len(text.encode("utf-8")),
        "op0_screen_error": err,
        "passes_offer_byte_screen": len(text.encode("utf-8"))
        <= MAX_OFFER_RULE_BYTES,
    }


rows = [
    measure("composition clause (canonical unit, as seeded)",
            texts["old_canonical_clause"]),
    measure("composition clause (decomposed arrival legs, item1b)",
            texts["new_decomposed_clause"]),
]
facts = {
    "main_tree": MAIN,
    "counter": "chk-main consensus/rule_fragment.parse_rule_unit "
               "(same counter as 2026-12-07 item1_measure.py)",
    "MAX_OFFER_RULE_BYTES": MAX_OFFER_RULE_BYTES,
    "measures": rows,
}
with open(os.path.join(LAB, "item1b-measure-facts.json"), "w") as fh:
    json.dump(facts, fh, indent=1)
print(json.dumps(facts, indent=1))

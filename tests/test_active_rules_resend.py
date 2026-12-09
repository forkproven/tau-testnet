"""Bounty 02 (issue #42): the re-send case the maintainer's review of
2026-12-04 puts before a decision -- A, B, A.

A unit sent again is re-applied at its new position: pointwise revision
is last-writer-wins per output, so after A (o26=7, o27=9), B (o26=3),
A again, the state is A's again. Two places used to collapse that
history to A, B by skipping a unit they had already seen:

  * consensus/spec_verify.replay_texts applied the persisted
    accumulation's first-sent dedup to the journal replay, so a re-send
    block mapped to no journal text (the view answered not-available
    for its height) and every later composition kept the displaced
    value (o26=3 served as current);
  * chain_state.save_effective_tau_spec kept first-sent order, so the
    stored units a governance activation / restart / rebuild replays
    into a fresh interpreter would have restored B the same way.

Both now keep each exact text once, ordered by last application. These
tests pin the journal side on the fake-engine harness of
test_active_rules_journal_xcheck (the live two-node run of the same
sequence is scripts/e2e_b02_maintainer.py).
"""
import hashlib

import db
from consensus import spec_verify
from test_active_rules_journal_xcheck import _JournalNode
from test_active_rules_view import (
    RULE_DISPLACE,
    RULE_DISPLACE_O27,
    RULE_INSTALL,
    _rule_tx,
    _view,
)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _aba_node(tmp_path):
    node = _JournalNode(tmp_path / "node.sqlite")
    node.commit([_rule_tx("install-1", RULE_INSTALL, seq=0)], [RULE_INSTALL])
    node.commit([_rule_tx("displace-1", RULE_DISPLACE, seq=1)], [RULE_DISPLACE])
    node.commit([_rule_tx("resend-1", RULE_INSTALL, seq=2)], [RULE_INSTALL])
    return node


def test_resend_revision_is_journal_verified(temp_database, tmp_path):
    """The re-send's own revision maps to a journal text: its height
    answers, verified, instead of not-available."""
    node = _aba_node(tmp_path)

    stored_3 = db.get_spec_snapshot(3)
    assert stored_3 is not None
    assert stored_3["journal_verified"] is True
    assert stored_3["journal_sha256"] == _sha(stored_3["canonical_text"])

    reconstructed = spec_verify.reconstruct_snapshot(3, 3)
    assert reconstructed == stored_3["canonical_text"]
    assert "o26[t]:bv[64] = { 7 }:bv[64]" in reconstructed
    assert "o27[t]:bv[64] = { 9 }:bv[64]" in reconstructed

    view_3 = _view("3")
    assert view_3["available"] is True
    assert view_3["source"] == "captured+journal-verified"
    assert view_3["canonical_text"] == reconstructed
    assert view_3["sha256"] == _sha(reconstructed)


def test_later_steps_compose_over_the_resend(temp_database, tmp_path):
    """A step after the re-send composes over A's restored state, not
    over the displaced one: o26 stays 7 when o27 is displaced next."""
    node = _aba_node(tmp_path)
    node.commit(
        [_rule_tx("displace-o27", RULE_DISPLACE_O27, seq=3)],
        [RULE_DISPLACE_O27],
    )

    view_4 = _view("4")
    assert view_4["available"] is True
    assert "o26[t]:bv[64] = { 7 }:bv[64]" in view_4["canonical_text"]
    assert "o26[t]:bv[64] = { 3 }:bv[64]" not in view_4["canonical_text"]
    assert "o27[t]:bv[64] = { 5 }:bv[64]" in view_4["canonical_text"]
    assert view_4["canonical_text"] == spec_verify.reconstruct_snapshot(4, 4)


def test_histories_that_print_the_same_text_stay_distinct(
        temp_database, tmp_path):
    """A, B and A, B, A end at different journal states even where a
    composed text repeats: the journal entries, not the stored unit
    list, tell them apart -- the re-send's height answers its own
    revision with A's text, the earlier B height still answers B's."""
    node = _aba_node(tmp_path)

    view_2 = _view("2")
    assert "o26[t]:bv[64] = { 3 }:bv[64]" in view_2["canonical_text"]
    view_3 = _view("3")
    assert "o26[t]:bv[64] = { 7 }:bv[64]" in view_3["canonical_text"]
    assert view_2["spec_revision"] == 2
    assert view_3["spec_revision"] == 3
    assert view_2["sha256"] != view_3["sha256"]

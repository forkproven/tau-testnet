"""Receive clauses: the condition record (Bounty 03, issue #47).

Stage A of the revised bounty 03 design (3 Dec 2026). A receive
clause is registered in the same family as a payout clause, through
the same production registration path (consensus/rule_offers.py:
the receive family o40/o41, filed under the receive stream 40), with
the receive evaluation as its target. It is evaluated for every
incoming leg -- ordinary payments, generated (rule-originated)
payments, and each leg of a split separately -- and it is fed the
record of design section 1, and nothing else:

    i1   leg amount (bv[24], the transfer width)
    i3   sender (bv[384])
    i4   recipient, the clause's owner (bv[384])
    i5   block timestamp (bv[64])
    i33  attached condition identifier (0 = no condition on this step)
    i34  the condition's period length (bv[64], seconds)
    i35  the condition's period allowance (bv[24])
    i36  the condition's hold time (bv[64], seconds)
    i37  the condition's refund deadline (bv[64], absolute block time)
    i38  leg kind: 1 ordinary, 2 generated, 3 split leg (bv[16])
    i39  leg index within the payment (bv[64])

The band i33..i39 is fed only in receive evaluations, the same
discipline as the payout band i26..i32. i2 is NOT fed: on main i2
is the input that differs between admission and apply, and a
receive verdict must be one verdict at both. The exclusion is
enforced twice -- the registration screen refuses a receive clause
that reads i2 (consensus/rule_offers.py), and `receive_values`
never carries i2 into the map, even when the caller's base map
holds it.

A payment carrying several conditions is stepped once per attached
condition, plus once with i33 = 0 for the leg itself. The leg's
verdict is the conjunction of its steps: any step's refusal refuses
the leg, with that step's reason; otherwise any step's hold holds
the leg; otherwise the leg is accepted.

Outputs: o40 the verdict (0 accept, 1 hold, 2 refuse), o41 the
refusal reason code, read only when o40 = 2. The reason codes are
the closed set of design section 1:

    1 unknown_condition
    2 allowance_below_recipient_minimum
    3 hold_exceeds_recipient_maximum
    4 sender_not_accepted
    5 condition_parameters_out_of_range

A condition whose published parameters do not parse into the
record's widths fails closed under code 5, before any comparison
runs (no step is taken for such a leg).

Hold is a verdict, not a mechanism (design section 2): a held leg
settles into the held book of bounty 01 -- the receiver's rule in
consensus.payouts.PayoutBook, the same counters and the same
state-root commitment as a bounty 01 holding. This module keeps
only the per-hold entries (whose money, which sender, which
condition record, which deadline) in ReceiveHoldBook; the money
itself moves through the PayoutBook's held balance. Release and
refund are clock steps of the receiver's rule, stepped by
`sweep_receive_holds` at block end with bounty 01's clock map
(consensus.payouts.payout_values, trigger kind 3) and the held
leg's condition record re-fed on i33..i39; the verdict is the fire
verdict o37: 2 settles out of the held balance, to the receiver
(release) or back to the sender (refund), as the clause's legs
direct. The refund deadline is a hard end: at that block the sweep
refunds the leg out of held whether or not the clause asks.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from consensus import periods
from consensus.payouts import (
    PayoutBook,
    PayoutShapeError,
    PayoutTerms,
    ZERO_PUBKEY,
    fire_verdict,
    legs_from_outputs,
    payout_values,
)
from consensus.serialization import canonical_json
from tau_manager import parse_tau_output as _parse_tau_output

#: The stream a receive clause is filed under in the registry, and
#: the two streams it may write (design section 6).
RECEIVE_STREAM_INDEX = 40
VERDICT_STREAM = 40
REASON_STREAM = 41

#: The receive-only input band (design section 1).
RECEIVE_BAND = (33, 34, 35, 36, 37, 38, 39)

VERDICT_ACCEPT = 0
VERDICT_HOLD = 1
VERDICT_REFUSE = 2

REASON_UNKNOWN_CONDITION = 1
REASON_ALLOWANCE_BELOW_RECIPIENT_MINIMUM = 2
REASON_HOLD_EXCEEDS_RECIPIENT_MAXIMUM = 3
REASON_SENDER_NOT_ACCEPTED = 4
REASON_PARAMETERS_OUT_OF_RANGE = 5

REASON_NAMES = {
    REASON_UNKNOWN_CONDITION: "unknown_condition",
    REASON_ALLOWANCE_BELOW_RECIPIENT_MINIMUM:
        "allowance_below_recipient_minimum",
    REASON_HOLD_EXCEEDS_RECIPIENT_MAXIMUM:
        "hold_exceeds_recipient_maximum",
    REASON_SENDER_NOT_ACCEPTED: "sender_not_accepted",
    REASON_PARAMETERS_OUT_OF_RANGE: "condition_parameters_out_of_range",
}

LEG_KIND_ORDINARY = 1
LEG_KIND_GENERATED = 2
LEG_KIND_SPLIT = 3

# Record widths (design section 1): a condition parameter that does
# not fit its stream's width fails the leg closed under code 5.
_BV24_MAX = (1 << 24) - 1
_BV64_MAX = (1 << 64) - 1


class ReceiveShapeError(ValueError):
    """Raised when a receive evaluation's outputs are malformed."""


@dataclass(frozen=True)
class AttachedCondition:
    """One condition attached to a payment, as published parameters.

    The record feeds these as facts (i33..i37); a condition is
    identified by its identifier alone, and a receive clause accepts
    it by matching the identifier (design section 6).
    """
    identifier: int
    period_seconds: int = 0
    allowance: int = 0
    hold_seconds: int = 0
    refund_deadline: int = 0


def condition_parameters_in_range(condition: AttachedCondition) -> bool:
    """Whether the condition's parameters parse into the record's widths."""
    return (
        0 <= condition.identifier <= _BV64_MAX
        and 0 <= condition.period_seconds <= _BV64_MAX
        and 0 <= condition.allowance <= _BV24_MAX
        and 0 <= condition.hold_seconds <= _BV64_MAX
        and 0 <= condition.refund_deadline <= _BV64_MAX
    )


@dataclass(frozen=True)
class ReceiveLeg:
    """One incoming leg under evaluation."""
    amount: int
    sender: str
    recipient: str
    leg_kind: int = LEG_KIND_ORDINARY
    leg_index: int = 0


def receive_values(base_values: Dict, *, leg: ReceiveLeg, ts: int,
                   condition: Optional[AttachedCondition] = None) -> Dict:
    """The evaluation input map for one receive step.

    Mirrors consensus.payouts.payout_values: the transfer facts on
    i1/i3/i4/i5, the policy owner (the recipient) on i12, and the
    receive band on i33..i39. i2 is removed even when the base map
    carries it -- the band discipline is enforced here, not left to
    the caller.
    """
    values = dict(base_values)
    values.pop(2, None)
    values[1] = str(leg.amount)
    values[3] = "{ #x" + str(leg.sender) + " }:bv[384]"
    values[4] = "{ #x" + str(leg.recipient) + " }:bv[384]"
    values[5] = str(ts)
    values[12] = "{ #x" + str(leg.recipient) + " }:bv[384]"
    if condition is None:
        values[33] = "0"
        values[34] = "0"
        values[35] = "0"
        values[36] = "0"
        values[37] = "0"
    else:
        values[33] = str(condition.identifier)
        values[34] = str(condition.period_seconds)
        values[35] = str(condition.allowance)
        values[36] = str(condition.hold_seconds)
        values[37] = str(condition.refund_deadline)
    values[38] = str(leg.leg_kind)
    values[39] = str(leg.leg_index)
    return values


def receive_verdict(outputs: Dict) -> Tuple[int, int]:
    """(verdict, reason) from one step's outputs.

    No o40 output is the neutral default: accept, as a recipient
    with no clause produces no verdict. The reason stream is read
    only when the verdict is a refusal; a clause that writes no
    reason refuses with code 0 -- no reason stated -- and the
    refusal still stands (design section 6).
    """
    raw = outputs.get(VERDICT_STREAM)
    if raw is None:
        return VERDICT_ACCEPT, 0
    verdict = _parse_tau_output(raw)
    if verdict not in (VERDICT_ACCEPT, VERDICT_HOLD, VERDICT_REFUSE):
        raise ReceiveShapeError("receive verdict output is malformed")
    if verdict != VERDICT_REFUSE:
        return verdict, 0
    raw_reason = outputs.get(REASON_STREAM)
    if raw_reason is None:
        return verdict, 0
    reason = _parse_tau_output(raw_reason)
    if reason is None:
        raise ReceiveShapeError("receive reason output is malformed")
    return verdict, reason


@dataclass
class ReceiveOutcome:
    """The conjunction of one leg's steps (design section 1)."""
    verdict: int
    reason: int = 0
    # One (condition identifier, verdict, reason) per step taken, in
    # the order taken; the bare step carries identifier 0.
    steps: List[Tuple[int, int, int]] = field(default_factory=list)


#: A clause stepper: one evaluation input map -> the outputs dict.
#: Production passes the engine session's evaluate (multi=True), the
#: same call shape consensus.engine uses for payout evaluations.
StepFn = Callable[[Dict], Dict]


def evaluate_receive(step: StepFn, *, leg: ReceiveLeg,
                     conditions: Sequence[AttachedCondition],
                     base_values: Dict, ts: int) -> ReceiveOutcome:
    """Step a receive clause over one leg and fold the verdicts.

    The bare step (i33 = 0) runs first, then one step per attached
    condition, in the order the payment carries them. The first
    refusal ends the evaluation: it is the leg's verdict, with that
    step's reason. A condition whose parameters do not fit the
    record's widths refuses the leg under code 5 before any step is
    taken.
    """
    for condition in conditions:
        if not condition_parameters_in_range(condition):
            return ReceiveOutcome(
                verdict=VERDICT_REFUSE,
                reason=REASON_PARAMETERS_OUT_OF_RANGE,
                steps=[],
            )
    outcome = ReceiveOutcome(verdict=VERDICT_ACCEPT)
    for condition in [None, *conditions]:
        values = receive_values(
            base_values, leg=leg, ts=ts, condition=condition)
        outputs = step(values)
        verdict, reason = receive_verdict(outputs)
        outcome.steps.append((
            0 if condition is None else condition.identifier,
            verdict, reason))
        if verdict == VERDICT_REFUSE:
            outcome.verdict = VERDICT_REFUSE
            outcome.reason = reason
            return outcome
        if verdict == VERDICT_HOLD:
            outcome.verdict = VERDICT_HOLD
    return outcome


@dataclass
class ReceiveHold:
    """One open hold: a leg settled into the held book (section 2).

    The money sits in the owner's PayoutBook held balance; this
    entry carries what the sweep needs to step the hold later --
    the condition record to re-feed and the refund deadline.
    """
    hold_id: str
    owner: str
    sender: str
    amount: int
    delivered_ts: int
    refund_deadline: int
    condition: Optional[AttachedCondition] = None
    leg_kind: int = LEG_KIND_ORDINARY
    leg_index: int = 0


class ReceiveHoldBook:
    """Open receive holds, with a content root like the payout book's."""

    def __init__(self) -> None:
        self._holds: Dict[str, ReceiveHold] = {}
        self._root_cache: Optional[str] = None

    def __len__(self) -> int:
        return len(self._holds)

    def get(self, hold_id: str) -> Optional[ReceiveHold]:
        return self._holds.get(hold_id)

    def open_hold(self, hold: ReceiveHold) -> None:
        if hold.hold_id in self._holds:
            raise ReceiveShapeError("hold id already open")
        self._holds[hold.hold_id] = hold
        self._root_cache = None

    def close(self, hold_id: str) -> Optional[ReceiveHold]:
        hold = self._holds.pop(hold_id, None)
        if hold is not None:
            self._root_cache = None
        return hold

    def reduce(self, hold_id: str, amount: int) -> None:
        hold = self._holds[hold_id]
        if not (0 < amount < hold.amount):
            raise ReceiveShapeError("a hold reduction must be partial")
        self._holds[hold_id] = ReceiveHold(
            hold_id=hold.hold_id, owner=hold.owner, sender=hold.sender,
            amount=hold.amount - amount, delivered_ts=hold.delivered_ts,
            refund_deadline=hold.refund_deadline,
            condition=hold.condition, leg_kind=hold.leg_kind,
            leg_index=hold.leg_index)
        self._root_cache = None

    def open_holds(self, owner: str = None) -> List[ReceiveHold]:
        """Open holds in canonical order: delivery time, then hold id."""
        holds = [h for h in self._holds.values()
                 if owner is None or h.owner == owner]
        return sorted(holds, key=lambda h: (h.delivered_ts, h.hold_id))

    def root(self) -> str:
        if self._root_cache is None:
            rows = [_hold_payload(h) for h in self.open_holds()]
            self._root_cache = hashlib.sha256(
                canonical_json(rows)).hexdigest()
        return self._root_cache

    def snapshot_rows(self) -> List[dict]:
        return [_hold_payload(h) for h in self.open_holds()]

    @classmethod
    def restore(cls, rows: Sequence[dict]) -> "ReceiveHoldBook":
        book = cls()
        for row in rows:
            cond = row.get("condition")
            book.open_hold(ReceiveHold(
                hold_id=str(row["hold_id"]),
                owner=str(row["owner"]),
                sender=str(row["sender"]),
                amount=int(row["amount"]),
                delivered_ts=int(row["delivered_ts"]),
                refund_deadline=int(row["refund_deadline"]),
                condition=None if cond is None else AttachedCondition(
                    identifier=int(cond["identifier"]),
                    period_seconds=int(cond["period_seconds"]),
                    allowance=int(cond["allowance"]),
                    hold_seconds=int(cond["hold_seconds"]),
                    refund_deadline=int(cond["refund_deadline"])),
                leg_kind=int(row.get("leg_kind", LEG_KIND_ORDINARY)),
                leg_index=int(row.get("leg_index", 0)),
            ))
        return book


def _hold_payload(hold: ReceiveHold) -> dict:
    cond = hold.condition
    return {
        "hold_id": hold.hold_id,
        "owner": hold.owner,
        "sender": hold.sender,
        "amount": hold.amount,
        "delivered_ts": hold.delivered_ts,
        "refund_deadline": hold.refund_deadline,
        "condition": None if cond is None else {
            "identifier": cond.identifier,
            "period_seconds": cond.period_seconds,
            "allowance": cond.allowance,
            "hold_seconds": cond.hold_seconds,
            "refund_deadline": cond.refund_deadline,
        },
        "leg_kind": hold.leg_kind,
        "leg_index": hold.leg_index,
    }


def record_hold(payout_book: PayoutBook, hold_book: ReceiveHoldBook,
                hold: ReceiveHold, *, ts: int) -> None:
    """Settle a held leg into the owner's held balance (section 2).

    The money moves through the PayoutBook, under a settlement id
    of its own; the hold entry is recorded alongside it. The
    owner's free balance is debited by the caller (the crediting
    transfer already landed; the hold diverts it).
    """
    payout_book.settle(
        hold.owner, f"receive-hold:{hold.hold_id}", 0, ts=ts,
        held_delta=hold.amount)
    hold_book.open_hold(hold)


def sweep_receive_holds(step: StepFn, payout_book: PayoutBook,
                        hold_book: ReceiveHoldBook, *,
                        owner: str, terms: PayoutTerms,
                        balances: Dict[str, int], ts: int) -> List[dict]:
    """The block-end sweep over one owner's open receive holds.

    Each hold is stepped once, in canonical order, with bounty 01's
    clock map and the hold's condition record re-fed; the fire
    verdict decides (design section 2):

    - at or past the refund deadline the leg refunds out of held
      to the sender, whether or not the clause asks -- the stepped
      verdict is recorded on the event either way;
    - verdict 2 settles the clause's legs out of the held balance;
    - any other verdict leaves the leg held.

    `balances` is credited in place for settled legs and refunds.
    Returns one event dict per hold stepped.
    """
    events: List[dict] = []
    state = payout_book.get(owner)
    if state is None:
        return events
    for hold in hold_book.open_holds(owner):
        idx_now = periods.period_index_at(
            terms.anchor_ts, terms.period_kind, ts)
        spent_feed = (
            state.spent_in_period if state.period_index == idx_now else 0)
        values = payout_values(
            {5: str(ts)}, terms,
            executor=ZERO_PUBKEY, gross=hold.amount, trigger_kind=3,
            period_index=idx_now, settled_in_period=spent_feed,
            firings=state.fires, total_paid=state.total_spent,
            held_balance=state.held,
            held_drawn_total=state.held_drawn_total)
        # The record re-fed: the leg's own facts over the clock map.
        record = receive_values(
            {}, leg=ReceiveLeg(
                amount=hold.amount, sender=hold.sender,
                recipient=hold.owner, leg_kind=hold.leg_kind,
                leg_index=hold.leg_index),
            ts=ts, condition=hold.condition)
        for stream in (1, 3, 4, *RECEIVE_BAND):
            values[stream] = record[stream]
        outputs = step(values)
        try:
            verdict = fire_verdict(outputs)
        except PayoutShapeError:
            verdict = None
        if ts >= hold.refund_deadline:
            payout_book.settle(
                owner, f"receive-refund:{hold.hold_id}", 0, ts=ts,
                held_delta=-hold.amount)
            balances[hold.sender] = (
                balances.get(hold.sender, 0) + hold.amount)
            hold_book.close(hold.hold_id)
            events.append({
                "event": "refund-deadline", "hold_id": hold.hold_id,
                "amount": hold.amount, "to": hold.sender,
                "fire_verdict": verdict,
            })
            continue
        if verdict == 2:
            try:
                legs = legs_from_outputs(outputs, terms)
                total = payout_book.check_execution(
                    owner, f"receive-clock:{hold.hold_id}", legs, ts=ts)
            except PayoutShapeError:
                legs, total = [], 0
            if legs and 0 < total <= hold.amount and total <= state.held:
                payout_book.settle_clock(
                    owner, f"receive-clock:{hold.hold_id}", total,
                    ts=ts, held_delta=-total)
                for recipient, amount in legs:
                    balances[recipient] = (
                        balances.get(recipient, 0) + amount)
                if total == hold.amount:
                    hold_book.close(hold.hold_id)
                else:
                    hold_book.reduce(hold.hold_id, total)
                events.append({
                    "event": "fire", "hold_id": hold.hold_id,
                    "legs": list(legs), "total": total,
                    "fire_verdict": verdict,
                })
                continue
        events.append({
            "event": "held", "hold_id": hold.hold_id,
            "amount": hold.amount, "fire_verdict": verdict,
        })
    return events

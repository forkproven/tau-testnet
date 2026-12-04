# Amendment to the Bounty 01 revision (7369191220): §6A — locked routes

Draft, 2026-12-04. One section, to stand after §6 of the revision
text. It adds the one element the revision does not have — #35's
binding route — and states the removal fix that the F4 run
(2026-12-04) showed the code needs. Nothing else in the revision
changes.

---

## 6A. Locked routes — the covenant (#35)

A payout rule may be installed **locked**. The lock is a signed
term of the rule (`locked`), and it is inside the rule id, so the
rule a destination is promised is the rule whose id names the
lock.

A locked rule must declare exactly one end condition — its lock
expiry. A locked route (the arrival trigger) declares
`end_period_index`: the last period in which the lock binds. A
locked rule with no end condition is refused at install, and a
locked route whose expiry is not a period bound is refused: no
locked rule is permanent by accident. An unlocked rule is
unchanged by this section — in particular a route still may not
carry an end condition unless it is locked, and the end it then
carries is the lock's, not the route's.

While the lock binds — the rule is locked and its expiry has not
passed — the owner alone cannot change or remove the rule. An
install that would replace it, and a remove, are admitted only
with the **destination's signature**: the destination is the
installed rule's first declared recipient, and the consent it
signs names the owner, the installed rule's id, the action
(remove, or replace together with the replacement's rule id),
and the network. Without that signature both transactions are
refused and the rule stands exactly as installed; the route
keeps firing throughout. The destination's consent is a
signature, not an account state: it is verified at apply from
the transaction itself, and a consent written for one rule,
one action or one replacement verifies for no other.

At expiry the lock releases. From the first period past the
bound, the owner changes or removes the rule alone, under the
account's normal rules — the same owner-signed remove §6
already describes. Expiry releases the lock; it does not remove
the rule, and a route past its lock's expiry keeps firing until
the owner acts.

One removal rule now holds for every payout rule, locked or
not: a remove is refused while the rule holds a balance
(`held > 0`). Before this amendment such a remove was admitted
and the block carrying it failed the supply invariant, because
deleting the book row drops the held total out of the sum; the
refusal is now the remove's own, stated in its receipt, and the
block applies with the rule intact. A rule whose held balance
has been drawn to zero removes exactly as before.

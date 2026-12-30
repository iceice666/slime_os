"""Judge for the clock requests of the network path.

network-service and its clients bound each wait with a one-shot timer that the
root arms and cancels. This module holds one `sel4-io-tcp-buffers` boot to at
most `REQUESTS` clock requests for each `FRAMES` frames on the wire:

* the scripted peer's ledger holds at least `MINIMUM_FRAMES` frames each way;
* the root counts the requests it served and refused, read by
  `root_diagnostics.judge` from the printed lines and the repeat counters.

The frame counts come from the peer and the request counts from the root, so
network-service and its clients report nothing the judge reads. The root's
counts name no caller, so the judge holds the total of the boot. A request that
the root refuses before its clock service, for an undeclared service or a
malformed length, reaches no clock counter, and the judge does not count it. A timer fires
in wall-clock time, so a slower host makes more requests for the same frames.
The judge does not see completion signals, device notifications or the cost of
one request in the root.
Standard library only.
"""

from __future__ import annotations

import dataclasses
import re

import root_diagnostics
from link_mapping import MINIMUM_FRAMES, Evidence, require

# At most this many clock requests for each `FRAMES` frames, both directions together.
REQUESTS = 5
FRAMES = 4


def bound(evidence: Evidence) -> int:
    return (evidence.received + evidence.sent) * REQUESTS // FRAMES


def requests(verdict: root_diagnostics.Verdict) -> int:
    """The clock requests the root counted as served or refused: the printed ones and the repeats."""
    served, refused, _, _ = verdict.repeats
    return verdict.served_keys + verdict.refused_keys + served + refused


def judge(evidence: Evidence) -> str:
    """Raise ValueError unless the root answered few enough clock requests; return the pass line."""
    require(evidence.received >= MINIMUM_FRAMES, f"the peer received {evidence.received} frames, fewer than {MINIMUM_FRAMES}")
    require(evidence.sent >= MINIMUM_FRAMES, f"the peer sent {evidence.sent} frames, fewer than {MINIMUM_FRAMES}")
    verdict = root_diagnostics.judge(evidence.transcript, evidence.received, evidence.sent)
    total = requests(verdict)
    require(
        total <= bound(evidence),
        f"the root answered {total} clock requests for {evidence.received + evidence.sent} frames, more than {REQUESTS} for each {FRAMES} frames",
    )
    return f"[link-requests] frames received={evidence.received} sent={evidence.sent} clock_requests={total} bound={bound(evidence)}"


def controls(honest: Evidence) -> int:
    """Mutate `honest`, which `judge` accepted; return how many mutations it refused for the stated reason."""
    boot = root_diagnostics.ANSI.sub("", honest.transcript).replace("\r", "")
    # A boot may refuse no clock request. One added line keeps a printed refusal in every control.
    text = f"SLIME_CLOCK refused task={2**32 - 1} label=46 class=control detail=Control\n{boot}"
    verdict = root_diagnostics.judge(text, honest.received, honest.sent)
    printed = verdict.served_keys + verdict.refused_keys
    limit = bound(honest)
    seen: set[str] = set()

    def counted(served: int, refused: int) -> Evidence:
        changed, count = re.subn(
            r"(^SLIME_ROOT diagnostic repeats clock_served=)\d+( clock_refused=)\d+", rf"\g<1>{served}\g<2>{refused}", text, flags=re.M
        )
        require(count == 1, f"a link request control edits {count} places, expected one")
        return dataclasses.replace(honest, transcript=changed)

    # The bound itself is accepted, so each control over it is refused for one request.
    judge(counted(limit - printed, 0))
    over = f"answered {limit + 1} clock requests"
    cases = [
        (f"the peer received {MINIMUM_FRAMES - 1} frames", dataclasses.replace(honest, received=MINIMUM_FRAMES - 1)),
        (f"the peer sent {MINIMUM_FRAMES - 1} frames", dataclasses.replace(honest, sent=MINIMUM_FRAMES - 1)),
        # The repeats alone are within the bound. The printed lines pass it.
        (over, counted(limit + 1 - printed, 0)),
        (over, counted(1, limit - printed)),
        (f"answered {printed + 2 * (honest.received + honest.sent)} clock requests", counted(2 * (honest.received + honest.sent), 0)),
        ("counted no repeated clock service", counted(0, limit - printed)),
    ]
    for fragment, mutated in cases:
        if mutated.transcript != honest.transcript:
            require(mutated.transcript not in seen, f"a link request control equals another control: {fragment}")
            seen.add(mutated.transcript)
        try:
            judge(mutated)
        except ValueError as error:
            require(fragment in str(error), f"a link request control was refused for another reason: expected {fragment!r}, got {error}")
            print(f"[link-requests] refused: {error}")
            continue
        raise ValueError(f"the link request judge accepted corrupted evidence: {fragment}")
    return len(cases)

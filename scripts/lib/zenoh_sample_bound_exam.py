"""Judge that the Zenoh service's sample size has no ceiling of its own.

`maxSampleBytes` is 1048576 in `zenoh-service-limits/v1` and `zenoh-service-grants/v1`. Nothing about a sample needs it: the
limits record holds the size in a 32-bit field, and the memory a generation declares is what holds a sample. `zenoh-sample-
unbounded` states the bound as 4294967295, the widest value that field holds, in place, so the record layout and its version
do not change and a record written before it stays valid.

The limits and grants exams accept either value of the bound, so they hold before and after the change and cannot tell the two
apart. This module is the strict half. It fails on the files as they were and passes only once both schemas and both generated
Rust files state the wide bound, the decoder's test no longer adds one to a bound that is the widest `u32`, and the builder's
encoder takes the widest sample and refuses the next value.

A declaration shows that code exists and not what it does, so the encoder is also run. The Rust decoder is run by its own unit
test, which the implementation changes and which no recipe here binds. The judge is trusted only after it refuses a file set
without each declaration and refuses an encoder that is wrong in either direction.
"""

from __future__ import annotations

import re

import zenoh_facts as facts
import zenoh_limits as limits
from harness import ROOT

WIDE = 4294967295
LIMITS_SCHEMA = "contracts/zenoh-service-limits/v1/schema.zt"
GRANTS_SCHEMA = "contracts/zenoh-service-grants/v1/schema.zt"
LIMITS_RUST = "components/proto/src/zenoh_service_limits_wire.rs"
GRANTS_RUST = "components/proto/src/zenoh_service_grants.rs"
DECODER = "components/proto/src/zenoh_service_limits.rs"
ITEM = ROOT / ".tasks" / "items" / "zenoh-sample-unbounded.zt"

FACTS: tuple[facts.Fact, ...] = (
    ("limits-schema-bound", LIMITS_SCHEMA, rf"^maxSampleBytes :: Int = {WIDE};$", f"maxSampleBytes :: Int = {WIDE};"),
    ("grants-schema-bound", GRANTS_SCHEMA, rf"^maxSampleBytes :: Int = {WIDE};$", f"maxSampleBytes :: Int = {WIDE};"),
    ("limits-rust-bound", LIMITS_RUST, rf"^pub const MAX_SAMPLE_BYTES: u32 = {WIDE};$", f"pub const MAX_SAMPLE_BYTES: u32 = {WIDE};"),
    ("grants-rust-bound", GRANTS_RUST, rf"^pub const MAX_SAMPLE_BYTES: u32 = {WIDE};$", f"pub const MAX_SAMPLE_BYTES: u32 = {WIDE};"),
)
# The decoder's test adds one to each bound to build a record above it. At the widest `u32` that addition overflows, so the test
# must not do it for every bound. A line that adds one without a check is the defect this item removes.
ABSENT: tuple[facts.Fact, ...] = (
    ("decoder-test-overflows", DECODER, r"^\s*over\[index\] = high \+ 1;$", "            over[index] = high + 1;"),
)

# The values the encoder must take and refuse. The widest sample is taken. The next value does not fit the 32-bit field.
HONEST = {"holders": 4, "ring_slots": 5, "sample_bytes": WIDE, "key_bytes": 129, "local_subscriptions": 3, "stack_bytes": 65536}
REFUSED = {**HONEST, "sample_bytes": WIDE + 1}
ENCODER_CASES = 2
CASES = len(FACTS) + len(ABSENT) + ENCODER_CASES
CONTROLS = len(FACTS) + len(ABSENT) + 2


class SampleBoundError(Exception):
    pass


def read_file(path: str) -> str:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except OSError as error:
        raise SampleBoundError(f"{path} cannot be read: {error}") from error


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise SampleBoundError(message)


def check_facts(read=read_file) -> int:
    try:
        held = facts.check(FACTS, read)
    except facts.FactsError as error:
        raise SampleBoundError(str(error)) from error
    for name, path, pattern, _example in ABSENT:
        _need(re.search(pattern, read(path), re.MULTILINE) is None, f"{name}: {path} still matches {pattern}")
    return held + len(ABSENT)


def check_encoder(encode=None) -> int:
    """The encoder takes the widest sample and refuses the next value."""
    encode = encode or limits.encode
    try:
        encode(HONEST)
    except limits.LimitsError as error:
        raise SampleBoundError(f"the encoder refused a sample of {WIDE} bytes: {error}") from error
    try:
        encode(REFUSED)
    except limits.LimitsError:
        return ENCODER_CASES
    raise SampleBoundError(f"the encoder accepted a sample of {WIDE + 1} bytes")


def _wrong_encoders():
    def refuses_wide(values):
        if values["sample_bytes"] > 1048576:
            raise limits.LimitsError("a sample above 1 MiB")
        return b""

    def accepts_all(values):
        return b""

    return (("an encoder that keeps the old bound", refuses_wide), ("an encoder that accepts every sample", accepts_all))


def controls() -> int:
    """Each declaration removed in turn is refused by name, the decoder line put back is refused, and a wrong encoder is refused."""
    try:
        refused = facts.controls(FACTS)
    except facts.FactsError as error:
        raise SampleBoundError(str(error)) from error
    for name, path, pattern, example in ABSENT:
        _need(re.search(pattern, example, re.MULTILINE) is not None, f"{name}: its example does not match its own pattern")
        try:
            check_facts(lambda p, example=example, path=path: example + "\n" if p == path else read_file(p).replace(example, ""))
        except SampleBoundError:
            refused += 1
            continue
        raise SampleBoundError(f"control: the exam accepted {name} put back")
    for label, wrong in _wrong_encoders():
        try:
            check_encoder(wrong)
        except SampleBoundError:
            refused += 1
            continue
        raise SampleBoundError(f"control: the exam accepted {label}")
    return refused


def check_all() -> int:
    return check_facts() + check_encoder()


def item_pins() -> tuple[int, int]:
    """The case and control counts the item's acceptance fixes for this target, or (0, 0) when the item is not in `.tasks/items`."""
    if not ITEM.is_file():
        return 0, 0
    block = re.search(r'h\.observedWhere "zenoh_service_sample_bound_check" \{(.*?)\};', ITEM.read_text(encoding="utf-8"), re.S)
    if block is None:
        return 0, 0
    cases = re.search(r'h\.count "casesObserved" (\d+)', block.group(1))
    refused = re.search(r'h\.count "negativeControlsRefused" (\d+)', block.group(1))
    return (int(cases.group(1)) if cases else 0, int(refused.group(1)) if refused else 0)

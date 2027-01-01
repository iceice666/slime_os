"""Judge that the sample size of the Zenoh service comes from the generation's manifest.

`PAYLOAD` is a literal of 8176 in `main.rs`, and `SERVICE`, the link configuration, is a constant of 8176 in
`components/lib/src/zenoh_link_limits_v3.rs` with a heap written beside it. `zenoh-service-sized` makes the image builder read
the sample size from the `sampleBytes` of the `zenoh-service` instance and export it as `SLIME_ZENOH_PAYLOAD`. `main.rs` reads it
with the constant function that reads the two counts, and builds its link from a function of it, `service`, whose heap is the one
the arithmetic of the lane limits requires for that payload.

Two kinds of case, as in `zenoh_counts_exam`. The declarations are read as facts, and a fact shows that code exists and not what it
does. The builder function is therefore run on synthetic manifests: it exports the sample size, it exports nothing for a manifest
without the service, and it refuses a sample size that is not a positive integer. The facts fail on the files as they were.

What this exam does not judge: the page footprint of the built image, which the generation builder already refuses above its
bound, and the heap's value, which the Rust test of `zenoh-link-limits-v3` prints and its own exam judges. The judge is trusted only
after it refuses a file set without each declaration and a function that is wrong in either direction.
"""

from __future__ import annotations

import importlib.util
import re

import zenoh_facts as facts
from harness import ROOT

BUILDER = "scripts/build/build-system-image.py"
KNOBS = "components/build-support/src/lib.rs"
MAIN = "components/services/zenoh-service/src/main.rs"
LIB = "components/lib/src/zenoh_link_limits_v3.rs"
ITEM = ROOT / ".tasks" / "items" / "zenoh-service-sized.zt"
KNOB = "SLIME_ZENOH_PAYLOAD"

FACTS: tuple[facts.Fact, ...] = (
    ("builder-exports-payload", BUILDER, r'^\s*"SLIME_ZENOH_PAYLOAD": declared\.get\("sampleBytes"\),$',
     '        "SLIME_ZENOH_PAYLOAD": declared.get("sampleBytes"),'),
    ("knob-payload", KNOBS, r'^    "SLIME_ZENOH_PAYLOAD",$', '    "SLIME_ZENOH_PAYLOAD",'),
    ("main-payload", MAIN, r'^pub const PAYLOAD: usize = count\(option_env!\("SLIME_ZENOH_PAYLOAD"\), 8176\);$',
     'pub const PAYLOAD: usize = count(option_env!("SLIME_ZENOH_PAYLOAD"), 8176);'),
    ("main-service", MAIN, r"^const SERVICE: LinkLimits = (?:service\(PAYLOAD as u64\)|service_with\(PAYLOAD as u64, FIGURES\));$",
     "const SERVICE: LinkLimits = service(PAYLOAD as u64);"),
    ("lib-service-fn", LIB, r"^pub const fn service\(payload_bytes: u64\) -> LinkLimits \{$",
     "pub const fn service(payload_bytes: u64) -> LinkLimits {"),
    ("lib-heap-derived", LIB, r"^\s*let heap_bytes = limits\.heap_needed\(\);$", "    let heap_bytes = limits.heap_needed();"),
    ("lib-service-default", LIB, r"^pub const SERVICE: LinkLimits = service\(8176\);$", "pub const SERVICE: LinkLimits = service(8176);"),
)
# The literal heap of the old constant is gone: the heap follows the payload.
ABSENT: tuple[facts.Fact, ...] = (("heap-literal", LIB, r"^\s*heap_bytes: 75_123,$", "            heap_bytes: 75_123,"),)

REFUSAL = "positive integer"

# The configuration the service builds for each payload, run by a Rust test of the library. `service(payload)` must hold the payload it
# is given and a heap equal to the arithmetic of the lane limits: two notices for each of the 4 samples the owner may hold and one
# message in progress, each message being the payload, the key, the attachment, the five fixed bytes and the two length fields. The
# arithmetic is written again here, so the Rust is not trusted to judge itself.
TEST = "zenoh_link_limits_v3::the_service_follows_its_payload"
PAYLOADS = (12, 8176, 65536, 4194304)
OUTSTANDING, NOTICES_PER_SAMPLE, KEY_BYTES, ATTACHMENT_BYTES, FIXED_BYTES = 4, 2, 129, 33, 5


def leb_bytes(value: int) -> int:
    count = 1
    while value >= 128:
        value >>= 7
        count += 1
    return count


def heap_for(payload: int) -> int:
    message = payload + KEY_BYTES + ATTACHMENT_BYTES + FIXED_BYTES + leb_bytes(KEY_BYTES) + leb_bytes(payload)
    return (NOTICES_PER_SAMPLE * OUTSTANDING + 1) * message


def good_follow_lines() -> list[str]:
    return [f"follows {payload} {payload} {heap_for(payload)} {heap_for(payload)}" for payload in PAYLOADS]


def _manifest(sample: object = 8176, instance: str = "zenoh-service") -> dict:
    entry: dict = {"name": instance, "zenohLimits": {"holders": 4, "sampleBytes": sample}}
    return {"instances": [entry], "zenohGrants": [{} for _ in range(6)]}


ACCEPTED = (
    ("the sample size of the manifest", _manifest(12), "12"),
    ("a sample size above the old default", _manifest(4194304), "4194304"),
)
MALFORMED = (
    ("a sample size of zero", _manifest(0)),
    ("a sample size that is text", _manifest("8176")),
    ("a sample size that is a boolean", _manifest(True)),
    ("no sample size", _manifest(None)),
)
CASES = len(FACTS) + len(ABSENT) + len(ACCEPTED) + len(MALFORMED) + len(PAYLOADS)
CONTROLS = len(FACTS) + len(ABSENT) + 2 + 3


class PayloadError(Exception):
    pass


def read_file(path: str) -> str:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except OSError as error:
        raise PayloadError(f"{path} cannot be read: {error}") from error


def check_facts(read=read_file) -> int:
    try:
        held = facts.check(FACTS, read)
    except facts.FactsError as error:
        raise PayloadError(str(error)) from error
    for name, path, pattern, _example in ABSENT:
        if re.search(pattern, read(path), re.MULTILINE) is not None:
            raise PayloadError(f"{name}: {path} still matches {pattern}")
    return held + len(ABSENT)


def _function(builder=None):
    if builder is None:
        spec = importlib.util.spec_from_file_location("payload_image_builder", ROOT / BUILDER)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
    function = getattr(builder, "zenoh_environment", None)
    if function is None:
        raise PayloadError(f"{BUILDER} has no zenoh_environment")
    return function


def check_function(function=None) -> int:
    """The builder exports the sample size of the manifest and nothing for a manifest without the service."""
    function = function or _function()
    for name, manifest, expected in ACCEPTED:
        got = function(manifest).get(KNOB)
        if got != expected:
            raise PayloadError(f"{name}: the builder exported {got!r} for {KNOB}, expected {expected!r}")
    if function(_manifest(instance="other")):
        raise PayloadError("a manifest without the service exported a knob")
    return len(ACCEPTED)


def refusals(function=None) -> int:
    """Each malformed sample size is refused with the positive-integer text. A function that accepts one fails the exam."""
    function = function or _function()
    for name, manifest in MALFORMED:
        try:
            function(manifest)
        except SystemExit as error:
            if REFUSAL not in str(error):
                raise PayloadError(f"{name}: refused with {error}, expected the text {REFUSAL!r}") from error
            continue
        raise PayloadError(f"{name}: the builder accepted a manifest it must refuse")
    return len(MALFORMED)


def judge_follows(lines: list[str]) -> int:
    """The lines the test of the library printed for each payload. The service holds the payload it is given and the heap the
    arithmetic requires. The heap at 8176 is the 75123 bytes the old constant wrote."""
    _need_equal(heap_for(8176), 75123, "the arithmetic does not give the heap the old constant wrote for 8176 bytes")
    want = good_follow_lines()
    if len(lines) != len(want):
        raise PayloadError(f"payload: the test printed {len(lines)} lines, the exam requires {len(want)}")
    for index, (line, expected) in enumerate(zip(lines, want, strict=True)):
        if line != expected:
            raise PayloadError(f"payload: line {index} is {line!r}, the exam requires {expected!r}")
    return len(want)


def _need_equal(found: int, wanted: int, message: str) -> None:
    if found != wanted:
        raise PayloadError(f"{message}: {found} is not {wanted}")


def check_all() -> int:
    """The declarations and the builder function. The test of the library is run by the slice, which passes its lines to
    `judge_follows`."""
    return check_facts() + check_function() + refusals()


def controls() -> int:
    """Each declaration removed in turn is refused by name, the old heap literal put back is refused by name, and a function that is
    wrong in either direction is refused."""
    try:
        refused = facts.controls(FACTS)
    except facts.FactsError as error:
        raise PayloadError(str(error)) from error
    corpus = facts.honest_corpus(FACTS)
    for name, path, pattern, example in ABSENT:
        if re.search(pattern, example, re.MULTILINE) is None:
            raise PayloadError(f"{name}: its example does not match its own pattern")
        put_back = {**corpus, path: corpus.get(path, "") + example + "\n"}
        try:
            check_facts(lambda p, put_back=put_back: put_back.get(p, ""))
        except PayloadError as error:
            if not str(error).startswith(f"{name}:"):
                raise PayloadError(f"{name}: refused at the wrong fact: {error}") from error
            refused += 1
            continue
        raise PayloadError(f"control: the exam accepted {name} put back")
    good = good_follow_lines()
    for label, lines in (
        ("a link that ignores its payload", [f"follows {p} 8176 {heap_for(8176)} {heap_for(8176)}" for p in PAYLOADS]),
        ("a heap that is not the arithmetic's", [f"follows {p} {p} 75123 75123" for p in PAYLOADS]),
        ("a transcript with a payload missing", good[:-1]),
    ):
        try:
            judge_follows(lines)
        except PayloadError:
            refused += 1
            continue
        raise PayloadError(f"control: the exam accepted {label}")
    for label, wrong, check in (
        ("a function that exports no sample size", lambda manifest: {}, check_function),
        ("a function that accepts every manifest", lambda manifest: {KNOB: "8176"}, refusals),
    ):
        try:
            check(wrong)
        except PayloadError:
            refused += 1
            continue
        raise PayloadError(f"control: the exam accepted {label}")
    return refused


def item_pins() -> tuple[int, int]:
    """The case and control counts the item's acceptance fixes for this target, or (0, 0) when the item is not in `.tasks/items`."""
    if not ITEM.is_file():
        return 0, 0
    block = re.search(r'h\.observedWhere "zenoh_service_payload_check" \{(.*?)\};', ITEM.read_text(encoding="utf-8"), re.S)
    if block is None:
        return 0, 0
    cases = re.search(r'h\.count "casesObserved" (\d+)', block.group(1))
    refused = re.search(r'h\.count "negativeControlsRefused" (\d+)', block.group(1))
    return (int(cases.group(1)) if cases else 0, int(refused.group(1)) if refused else 0)

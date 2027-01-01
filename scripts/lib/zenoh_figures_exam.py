"""Judge that the link figures of the Zenoh service come from the generation's manifest.

The batch the service's link announces (2048), its key aliases (2), the subscribers of its peer (2) and its reassembly timeout
(5000 ms) are literals of `service()` in `components/lib/src/zenoh_link_limits_v3.rs`, and `main.rs` repeats the first three in the
type of its `Link`. `zenoh-service-link-figures` adds an optional `zenohLink` record to the service instance of the generation
manifest and the system spec. The image builder exports its four fields as `SLIME_ZENOH_BATCH`, `SLIME_ZENOH_KEYS`,
`SLIME_ZENOH_SUBSCRIBERS` and `SLIME_ZENOH_TIMEOUT`, `main.rs` reads them with the constant function that reads the counts, and the
link configuration is `service_with(PAYLOAD, FIGURES)`.

Two kinds of case, as in `zenoh_payload_exam`. The declarations are read as facts, and a fact shows that code exists and not what it
does. The builder function is therefore run on synthetic manifests: it exports the four figures of a declared record, exports none
for a service that declares no record, and refuses a figure that is not a positive integer. A Rust test of the library prints the
link the service builds for several sets of figures, and the exam writes the expectation again.

What this exam does not judge: that a set of figures is a valid link. `Limits::check` judges that, and the generation builder does
not repeat it. The judge is trusted only after it refuses a file set without each declaration and a function that is wrong in
either direction.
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
SPEC_PY = "scripts/lib/system_spec.py"
MANIFEST_SCHEMA = "contracts/generation-manifest/v1/schema.zt"
SPEC_SCHEMA = "contracts/system-spec/v1/schema.zt"
ITEM = ROOT / ".tasks" / "items" / "zenoh-service-link-figures.zt"

# The manifest field of each figure, the knob that carries it, and the value a service built without the record has.
FIGURES = (
    ("batchBytes", "SLIME_ZENOH_BATCH", 2048),
    ("maxKeys", "SLIME_ZENOH_KEYS", 2),
    ("maxSubscribers", "SLIME_ZENOH_SUBSCRIBERS", 2),
    ("reassemblyTimeoutMs", "SLIME_ZENOH_TIMEOUT", 5000),
)


def _builder_fact(field: str, knob: str) -> facts.Fact:
    return (f"builder-exports-{knob}", BUILDER, rf'^\s*"{knob}": link\.get\("{field}"\),$', f'            "{knob}": link.get("{field}"),')


def _knob_fact(knob: str) -> facts.Fact:
    return (f"knob-{knob}", KNOBS, rf'^    "{knob}",$', f'    "{knob}",')


def _main_fact(field: str, knob: str, cast: str) -> facts.Fact:
    """`FIGURES` reads the knob with the `count` function and the default of `DEFAULT_FIGURES`, on one line or as rustfmt wraps it."""
    field_name = {"SLIME_ZENOH_BATCH": "batch_bytes", "SLIME_ZENOH_KEYS": "max_keys", "SLIME_ZENOH_SUBSCRIBERS": "max_subscribers",
                  "SLIME_ZENOH_TIMEOUT": "reassembly_timeout_ms"}[knob]
    tail = r" as u64" if cast else ""
    cast_text = " as usize" if cast else ""
    pattern = (rf'^\s*{field_name}: count\(\s*option_env!\("{knob}"\),\s*DEFAULT_FIGURES\.{field_name}{cast_text},?\s*\){tail},$')
    example = f'    {field_name}: count(option_env!("{knob}"), DEFAULT_FIGURES.{field_name}{cast_text}){tail},'
    return (f"main-reads-{knob}", MAIN, pattern, example)


FACTS: tuple[facts.Fact, ...] = (
    *(_builder_fact(field, knob) for field, knob, _ in FIGURES),
    *(_knob_fact(knob) for _f, knob, _d in FIGURES),
    *(_main_fact(field, knob, knob == "SLIME_ZENOH_TIMEOUT") for field, knob, _d in FIGURES),
    ("main-batch-is-the-figure", MAIN, r"^const BATCH: usize = FIGURES\.batch_bytes;$", "const BATCH: usize = FIGURES.batch_bytes;"),
    ("main-aliases-are-the-figure", MAIN, r"^const ALIASES: usize = FIGURES\.max_keys;$", "const ALIASES: usize = FIGURES.max_keys;"),
    ("main-service", MAIN, r"^const SERVICE: LinkLimits = service_with\(PAYLOAD as u64, FIGURES\);$",
     "const SERVICE: LinkLimits = service_with(PAYLOAD as u64, FIGURES);"),
    ("main-link-alias", MAIN, r"^pub type Link<'a, 'b> = LinkOf<Stream<Wire<'a, 'b>>, BATCH, ALIASES, SUBSCRIBERS, 129, 0, 8, 4>;$",
     "pub type Link<'a, 'b> = LinkOf<Stream<Wire<'a, 'b>>, BATCH, ALIASES, SUBSCRIBERS, 129, 0, 8, 4>;"),
    ("main-subscribers-of-the-session", MAIN, r"^const SUBSCRIBERS: usize = FIGURES\.max_subscribers \+ 3;$",
     "const SUBSCRIBERS: usize = FIGURES.max_subscribers + 3;"),
    ("lib-service-with", LIB, r"^pub const fn service_with\(payload_bytes: u64, figures: LinkFigures\) -> LinkLimits \{$",
     "pub const fn service_with(payload_bytes: u64, figures: LinkFigures) -> LinkLimits {"),
    ("lib-service-default", LIB, r"^\s*service_with\(payload_bytes, DEFAULT_FIGURES\)$", "    service_with(payload_bytes, DEFAULT_FIGURES)"),
    ("lib-batch-follows", LIB, r"^\s*batch_bytes: figures\.batch_bytes,$", "        batch_bytes: figures.batch_bytes,"),
    ("lib-keys-follow", LIB, r"^\s*max_keys: figures\.max_keys,$", "        max_keys: figures.max_keys,"),
    ("lib-subscribers-follow", LIB, r"^\s*max_subscribers: figures\.max_subscribers,$", "        max_subscribers: figures.max_subscribers,"),
    ("lib-timeout-follows", LIB, r"^\s*reassembly_timeout_ms: figures\.reassembly_timeout_ms,$",
     "        reassembly_timeout_ms: figures.reassembly_timeout_ms,"),
    ("spec-carries-link", SPEC_PY, r'"zenohLimits", "zenohLink"(?:, "zenohIdentity")?\):', '        for field in ("priority", "extraThreads", "workerPriority", "zenohLimits", "zenohLink"):'),
    ("manifest-schema-link", MANIFEST_SCHEMA, r"^  zenohLink\? : ZenohLinkEntry;$", "  zenohLink? : ZenohLinkEntry;"),
    ("spec-schema-link", SPEC_SCHEMA, r"^  zenohLink\? : SystemZenohLink;$", "  zenohLink? : SystemZenohLink;"),
    ("manifest-link-record", MANIFEST_SCHEMA,
     r"^ZenohLinkEntry :: type \{\n  batchBytes : Int;\n  maxKeys : Int;\n  maxSubscribers : Int;\n  reassemblyTimeoutMs : Int;\n\};$",
     "ZenohLinkEntry :: type {\n  batchBytes : Int;\n  maxKeys : Int;\n  maxSubscribers : Int;\n  reassemblyTimeoutMs : Int;\n};"),
    ("spec-link-record", SPEC_SCHEMA,
     r"^SystemZenohLink :: type \{\n  batchBytes : Int;\n  maxKeys : Int;\n  maxSubscribers : Int;\n  reassemblyTimeoutMs : Int;\n\};$",
     "SystemZenohLink :: type {\n  batchBytes : Int;\n  maxKeys : Int;\n  maxSubscribers : Int;\n  reassemblyTimeoutMs : Int;\n};"),
    ("spec-refuses-stray-link", SPEC_PY, r'_fail\("zenohLink: only the zenoh-service instance builds its session from link figures"\)',
     '        _fail("zenohLink: only the zenoh-service instance builds its session from link figures")'),
)
# The literals of the old configuration are gone from `service_with`: each figure is the record's. `DEFAULT_FIGURES` holds the same
# numbers at the indent of a constant's field, four spaces, and `service_with` builds its `Limits` at eight, so the patterns name eight.
ABSENT: tuple[facts.Fact, ...] = (
    ("batch-literal", LIB, r"^ {8}batch_bytes: 2048,$", "        batch_bytes: 2048,"),
    ("keys-literal", LIB, r"^ {8}max_keys: 2,$", "        max_keys: 2,"),
    ("timeout-literal", LIB, r"^ {8}reassembly_timeout_ms: 5000,$", "        reassembly_timeout_ms: 5000,"),
)

REFUSAL = "positive integer"

# The configuration the service builds for each set of figures, run by a Rust test of the library. `service_with` must hold the
# figures it is given, the session it describes must announce the batch, hold the aliases and the subscribers of the peer and wait the
# timeout, and the heap must equal the arithmetic of the lane limits for the payload, which the figures do not change.
TEST = "zenoh_link_limits_v3::the_service_follows_its_figures"
PAYLOAD = 8176
FIGURE_SETS = ((2048, 2, 2, 5000), (1024, 1, 1, 100), (4096, 8, 4, 60000))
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
    heap = heap_for(PAYLOAD)
    return [f"follows {b} {k} {s} {t} {b} {k} {s} {t} {heap}" for b, k, s, t in FIGURE_SETS]


def _manifest(link: object = "default", instance: str = "zenoh-service") -> dict:
    entry: dict = {"name": instance, "zenohLimits": {"holders": 4, "sampleBytes": 12}}
    if link == "default":
        link = {"batchBytes": 1024, "maxKeys": 1, "maxSubscribers": 1, "reassemblyTimeoutMs": 100}
    if link is not None:
        entry["zenohLink"] = link
    return {"instances": [entry], "zenohGrants": [{} for _ in range(6)]}


def _record(**changes: object) -> dict:
    record: dict = {"batchBytes": 1024, "maxKeys": 1, "maxSubscribers": 1, "reassemblyTimeoutMs": 100}
    record.update(changes)
    return record


EXPORTED = {"SLIME_ZENOH_BATCH": "1024", "SLIME_ZENOH_KEYS": "1", "SLIME_ZENOH_SUBSCRIBERS": "1", "SLIME_ZENOH_TIMEOUT": "100"}
MALFORMED = (
    ("a batch of zero", _manifest(_record(batchBytes=0))),
    ("a key count that is text", _manifest(_record(maxKeys="2"))),
    ("a subscriber count that is a boolean", _manifest(_record(maxSubscribers=True))),
    ("a timeout that is missing", _manifest({"batchBytes": 1024, "maxKeys": 1, "maxSubscribers": 1})),
)
CASES = len(FACTS) + len(ABSENT) + 2 + len(MALFORMED) + len(FIGURE_SETS)
CONTROLS = len(FACTS) + len(ABSENT) + 2 + 3


class FiguresError(Exception):
    pass


def read_file(path: str) -> str:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except OSError as error:
        raise FiguresError(f"{path} cannot be read: {error}") from error


def check_facts(read=read_file) -> int:
    try:
        held = facts.check(FACTS, read)
    except facts.FactsError as error:
        raise FiguresError(str(error)) from error
    for name, path, pattern, _example in ABSENT:
        if re.search(pattern, read(path), re.MULTILINE) is not None:
            raise FiguresError(f"{name}: {path} still matches {pattern}")
    return held + len(ABSENT)


def _function(builder=None):
    if builder is None:
        spec = importlib.util.spec_from_file_location("figures_image_builder", ROOT / BUILDER)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
    function = getattr(builder, "zenoh_environment", None)
    if function is None:
        raise FiguresError(f"{BUILDER} has no zenoh_environment")
    return function


def check_function(function=None) -> int:
    """A declared record is exported figure by figure. A service with no record exports none of the four knobs, and a manifest without
    the service exports nothing."""
    function = function or _function()
    got = {knob: value for knob, value in function(_manifest()).items() if knob in EXPORTED}
    if got != EXPORTED:
        raise FiguresError(f"the builder exported {got!r} for a declared record, expected {EXPORTED!r}")
    bare = function(_manifest(None))
    if any(knob in bare for knob in EXPORTED):
        raise FiguresError("a service that declares no link record exported a figure")
    if function(_manifest(instance="other")):
        raise FiguresError("a manifest without the service exported a knob")
    return 2


def refusals(function=None) -> int:
    """Each malformed figure is refused with the positive-integer text. A function that accepts one fails the exam."""
    function = function or _function()
    for name, manifest in MALFORMED:
        try:
            function(manifest)
        except SystemExit as error:
            if REFUSAL not in str(error):
                raise FiguresError(f"{name}: refused with {error}, expected the text {REFUSAL!r}") from error
            continue
        raise FiguresError(f"{name}: the builder accepted a manifest it must refuse")
    return len(MALFORMED)


def judge_follows(lines: list[str]) -> int:
    """The lines the test of the library printed for each set of figures: the figures held, the figures the session describes, and
    the heap. The heap at the payload of the test is the 75123 bytes of the default configuration."""
    if heap_for(PAYLOAD) != 75123:
        raise FiguresError(f"the arithmetic does not give the heap of the default configuration: {heap_for(PAYLOAD)} is not 75123")
    want = good_follow_lines()
    if len(lines) != len(want):
        raise FiguresError(f"figures: the test printed {len(lines)} lines, the exam requires {len(want)}")
    for index, (line, expected) in enumerate(zip(lines, want, strict=True)):
        if line != expected:
            raise FiguresError(f"figures: line {index} is {line!r}, the exam requires {expected!r}")
    return len(want)


def check_all() -> int:
    """The declarations and the builder function. The test of the library is run by the slice, which passes its lines to
    `judge_follows`."""
    return check_facts() + check_function() + refusals()


def controls() -> int:
    """Each declaration removed in turn is refused by name, each old literal put back is refused by name, a transcript that is wrong
    in three ways is refused, and a function that is wrong in either direction is refused."""
    try:
        refused = facts.controls(FACTS)
    except facts.FactsError as error:
        raise FiguresError(str(error)) from error
    corpus = facts.honest_corpus(FACTS)
    for name, path, pattern, example in ABSENT:
        if re.search(pattern, example, re.MULTILINE) is None:
            raise FiguresError(f"{name}: its example does not match its own pattern")
        put_back = {**corpus, path: corpus.get(path, "") + example + "\n"}
        try:
            check_facts(lambda p, put_back=put_back: put_back.get(p, ""))
        except FiguresError as error:
            if not str(error).startswith(f"{name}:"):
                raise FiguresError(f"{name}: refused at the wrong fact: {error}") from error
            refused += 1
            continue
        raise FiguresError(f"control: the exam accepted {name} put back")
    good = good_follow_lines()
    heap = heap_for(PAYLOAD)
    for label, lines in (
        ("a link that ignores its figures", [f"follows {b} {k} {s} {t} 2048 2 2 5000 {heap}" for b, k, s, t in FIGURE_SETS]),
        ("a heap that is not the arithmetic's", [line.rsplit(" ", 1)[0] + " 1" for line in good]),
        ("a transcript with a set missing", good[:-1]),
    ):
        try:
            judge_follows(lines)
        except FiguresError:
            refused += 1
            continue
        raise FiguresError(f"control: the exam accepted {label}")
    for label, wrong, check in (
        ("a function that exports no figure", lambda manifest: {}, check_function),
        ("a function that accepts every manifest", lambda manifest: dict(EXPORTED), refusals),
    ):
        try:
            check(wrong)
        except FiguresError:
            refused += 1
            continue
        raise FiguresError(f"control: the exam accepted {label}")
    return refused


def item_pins() -> tuple[int, int]:
    """The case and control counts the item's acceptance fixes for this target, or (0, 0) when the item is not in `.tasks/items`."""
    if not ITEM.is_file():
        return 0, 0
    block = re.search(r'h\.observedWhere "zenoh_service_figures_check" \{(.*?)\};', ITEM.read_text(encoding="utf-8"), re.S)
    if block is None:
        return 0, 0
    cases = re.search(r'h\.count "casesObserved" (\d+)', block.group(1))
    refused = re.search(r'h\.count "negativeControlsRefused" (\d+)', block.group(1))
    return (int(cases.group(1)) if cases else 0, int(refused.group(1)) if refused else 0)

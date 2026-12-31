"""Judge `contracts/zenoh-service-client/v3`: the client protocol that moves a sample in any number of chunks.

Version 3 keeps the data page at 4096 bytes and the four records of version 2. It states no count of chunks and
no largest sample. This module reads the schema as text and derives every fact. Each fact is checked against a
value from another contract or against version 2, so the schema cannot agree with itself and still be wrong:

* the record layouts equal those of version 2 field by field, so a holder of version 3 differs from one of version 2
  in the version field and in what the service accepts;
* chunk 0 and the sample header fill one data page, and a later chunk fills one data page;
* the schema states neither `maxChunks` nor `maxSamplePayloadBytes`. The most the format can carry is derived from
  the width of the chunk index and of the total, and it is not a constant;
* the chunk plan of a sample, derived from the two chunk sizes, cuts each length the same way a holder must, and it
  refuses a sample longer than the size the service declares and a sample the fields cannot carry.

The judge is trusted only after it refuses a corrupted copy of the schema for each fact.
"""

from __future__ import annotations

import re

import zenoh_client_exam as v1
import zenoh_client_v2_exam as v2
from harness import ROOT

SCHEMA = ROOT / "contracts" / "zenoh-service-client" / "v3" / "schema.zt"
V2_SCHEMA = v2.SCHEMA
GENERATED = ROOT / "components" / "proto" / "src" / "zenoh_service_client_v3.rs"


class ChunkError(Exception):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ChunkError(message)


def _guard(call, *args):
    try:
        return call(*args)
    except v1.ClientError as error:
        raise ChunkError(str(error).replace("client:", "client-v3:", 1)) from error


PINNED = {
    "formatVersion": 3,
    "serviceMagic": int.from_bytes(b"ZSVC", "little"),
    "queueSlots": 4,
    "ringPages": 1,
    "dataPages": 1,
    "ringBytes": 4096,
    "dataBytes": 4096,
    "statusSuccess": 0,
    "firstChunkBytes": 4080,
    "laterChunkBytes": 4096,
    "flagPeerSent": 1,
    "flagMore": 2,
}
# What version 3 must not state: each would be a cap that the service's declaration is meant to set.
FORBIDDEN_CONSTANTS = ("maxChunks", "maxSamplePayloadBytes", "maxSampleBytes")
# The top-level bindings that are not `Int` constants: the record types, the layouts and the schemas of the records.
KNOWN_BINDINGS = frozenset({
    "WireField", "ServiceRequest", "ServiceCompletion", "SampleHeader", "ServiceLoan",
    "requestLayout", "completionLayout", "sampleHeaderLayout", "loanLayout",
    "requestSchema", "completionSchema", "sampleHeaderSchema", "loanSchema",
})
FLAGS = v2.FLAGS
# Every `Int` constant the schema may state. A constant under another name is refused, so a cap cannot hide under one.
ALLOWED_CONSTANTS = frozenset({
    *PINNED, *v1.OPERATIONS, *v1.STATUSES, *v1.ITEMS, *v1.ROLES, *FLAGS,
    "knownCompletionFlags", "maxRows", "requestBytes", "completionBytes", "loanBytes", "sampleHeaderBytes",
})
LAYOUT_PINS = v2.LAYOUT_PINS
CARRIED_BY = v2.CARRIED_BY
KEPT = v2.KEPT
ADDED = v2.ADDED
offsets = v2.offsets


def format_limit(found: dict[str, int], chunk_width: int, total_width: int) -> int:
    """The longest payload the fields can carry: the last chunk index the chunk field holds, and the largest total."""
    by_chunks = found["firstChunkBytes"] + (256**chunk_width - 1) * found["laterChunkBytes"]
    return min(by_chunks, 256**total_width - 1)


def chunk_plan(total: int, found: dict[str, int], declared: int, limit: int) -> list[int]:
    """The payload length of each chunk of a sample of `total` bytes.

    `declared` is the sample size the service declares and `limit` is what the fields carry. ChunkError when
    either refuses the sample.
    """
    _need(0 < total, f"client-v3: a sample of {total} bytes is not positive")
    _need(total <= declared, f"client-v3: a sample of {total} bytes is over the {declared} the service declares")
    _need(total <= limit, f"client-v3: a sample of {total} bytes is over the {limit} the fields carry")
    plan = [min(total, found["firstChunkBytes"])]
    left = total - plan[0]
    while left > 0:
        size = min(left, found["laterChunkBytes"])
        plan.append(size)
        left -= size
    return plan


def facts(text: str | None = None) -> list[str]:
    """Every fact the schema states, one line each; raises `ChunkError` for the first that does not hold."""
    text = SCHEMA.read_text(encoding="utf-8") if text is None else text
    found = _guard(v1.constants, text)
    old_text = V2_SCHEMA.read_text(encoding="utf-8")
    old_found = _guard(v1.constants, old_text)
    out: list[str] = []
    # An absence needs a reader that fails closed. `v1.constants` sees only the exact `name :: Int = n;` form, so the
    # forbidden names are searched as words in the text without comments, and every top-level binding must be one the
    # judge lists, whatever its form.
    code = re.sub(r"--[^\n]*", "", text)
    for name in FORBIDDEN_CONSTANTS:
        _need(re.search(rf"\b{name}\b", code) is None, f"client-v3: the schema names {name}, which would cap what the service declares")
    bindings = re.findall(r"^(\w+)\s*::", code, re.M)
    for name in bindings:
        _need(name in KNOWN_BINDINGS or name in ALLOWED_CONSTANTS, f"client-v3: the schema binds {name}, which the judge does not list")
    out.append("no cap stated " + " ".join(FORBIDDEN_CONSTANTS))
    for name in (*PINNED, *v1.OPERATIONS, *v1.STATUSES, *v1.ITEMS, *v1.ROLES, *FLAGS, "knownCompletionFlags", "maxRows", "requestBytes", "completionBytes", "loanBytes", "sampleHeaderBytes"):
        _need(name in found, f"client-v3: the schema does not state {name}")
    request_limit, completion_limit = _guard(v1.io_limits)
    sizes: dict[str, int] = {}
    pinned_layouts: list = []
    for record, (layout_name, size_name) in v1.LAYOUTS.items():
        fields = _guard(v1.layout, text, layout_name)
        declared = _guard(v1._constant, found, size_name)
        _need(sum(width for _, width, _, _ in fields) == declared, f"client-v3: {layout_name} does not add up to {size_name}")
        names = [name for name, *_ in fields]
        _need(names == _guard(v1.record_fields, text, record), f"client-v3: {layout_name} does not list the fields of {record} in order")
        _need(len(set(names)) == len(names) and all(width > 0 for _, width, _, _ in fields), f"client-v3: {layout_name} repeats a field or has one of no width")
        for field, _width, signed, array in fields:
            _need(not any(word in field.lower() for word in v1.FORBIDDEN_FIELDS), f"client-v3: {layout_name} has a field named {field}, which names what the endpoint decides")
            _need((array and not signed) if field.startswith("reserved") else not array, f"client-v3: {field} in {layout_name} breaks the reserved rule")
        _need(declared == _guard(v1._constant, old_found, size_name), f"client-v3: {size_name} differs from version 2")
        _need(fields == _guard(v1.layout, old_text, layout_name), f"client-v3: {layout_name} differs from version 2")
        sizes[size_name] = declared
        pinned_layouts.append((record, layout_name, fields))
        out.append(f"layout {record} {declared}")
    _need(sizes["requestBytes"] <= request_limit and sizes["completionBytes"] <= completion_limit, "client-v3: a record exceeds the IO0 payload")
    out.append(f"fits-io0 {sizes['requestBytes']} {sizes['completionBytes']}")
    request = offsets(_guard(v1.layout, text, "requestLayout"))
    completion = offsets(_guard(v1.layout, text, "completionLayout"))
    _need(request["chunk"][1] == completion["chunk"][1], "client-v3: the request and the completion carry the chunk in different widths")
    _need(request["total"][1] == completion["length"][1], "client-v3: the request total and the completion length differ in width")
    limit = format_limit(found, request["chunk"][1], request["total"][1])
    _need(limit >= 8176, f"client-v3: the fields carry {limit} bytes, fewer than version 2 does")
    out.append(f"fields chunk {request['chunk'][1]} total {request['total'][1]} carry {limit}")
    for layout_name, kept in KEPT.items():
        new = offsets(_guard(v1.layout, text, layout_name))
        old = offsets(_guard(v1.layout, old_text, layout_name))
        for field in (*kept, *ADDED.get(layout_name, ())):
            _need(new.get(field) == old.get(field), f"client-v3: {field} in {layout_name} moved or changed from version 2")
    out.append("offsets kept from version 2")
    _need(found["firstChunkBytes"] == found["dataBytes"] - found["sampleHeaderBytes"], "client-v3: chunk 0 and the sample header do not fill the data page")
    _need(found["laterChunkBytes"] == found["dataBytes"], "client-v3: a later chunk does not fill the data page")
    out.append(f"chunks {found['firstChunkBytes']} {found['laterChunkBytes']}")
    for label, names in (("operations", v1.OPERATIONS), ("statuses", v1.STATUSES), ("items", v1.ITEMS), ("loan roles", v1.ROLES), ("flags", FLAGS)):
        _need(len({_guard(v1._constant, found, name) for name in names}) == len(names), f"client-v3: two {label} share a value")
        out.append(f"distinct {label} {len(names)}")
    _need(all(found[name] > 0 for name in v1.OPERATIONS) and all(found[name] < 0 for name in v1.STATUSES[1:]), "client-v3: an operation is not positive or a failure is not negative")
    _need(found["itemNone"] == 0 and found["itemSample"] > 0 and found["itemLoss"] > 0, "client-v3: the items are not none, then two positive values")
    out.append("signs operations statuses items")
    for _label, names, layout_name, field_name in CARRIED_BY:
        _, width, signed = offsets(_guard(v1.layout, text, layout_name))[field_name]
        low, high = (-(1 << (8 * width - 1)), (1 << (8 * width - 1)) - 1) if signed else (0, (1 << (8 * width)) - 1)
        for name in names:
            _need(low <= found[name] <= high, f"client-v3: {name} does not fit the {field_name} field of {layout_name}")
    out.append("fits-fields " + " ".join(label.replace(" ", "-") for label, *_ in CARRIED_BY))
    _need(all(found[name] > 0 and found[name] & (found[name] - 1) == 0 for name in FLAGS), "client-v3: a flag is not one bit")
    _need(found["knownCompletionFlags"] == sum(found[name] for name in FLAGS), "client-v3: knownCompletionFlags is not the sum of the flags")
    out.append("flags known")
    _need(0 < found["maxRows"] == 256 ** request["row"][1] - 1 and completion["row"][1] == request["row"][1], "client-v3: maxRows is not what the row index holds")
    out.append(f"rows {found['maxRows']}")
    for total, expected in ((1, [1]), (4080, [4080]), (4081, [4080, 1]), (8176, [4080, 4096]), (8177, [4080, 4096, 1]), (12272, [4080, 4096, 4096]), (1048576, [4080] + [4096] * 255 + [16])):
        _need(chunk_plan(total, found, total, limit) == expected, f"client-v3: a sample of {total} bytes is not cut as {len(expected)} chunks")
    out.append("plan 1 4080 4081 8176 8177 12272 1048576")
    _need(len(chunk_plan(limit, found, limit, limit)) == 256 ** request["chunk"][1], "client-v3: the largest sample the fields carry does not use every chunk index")
    out.append(f"plan {limit}")
    # The pins come last, so a control that breaks a derived rule is refused by that rule and not by its pin.
    for record, layout_name, fields in pinned_layouts:
        _need(fields == LAYOUT_PINS[record], f"client-v3: {layout_name} differs from the pinned layout of {record}")
    for name, wanted in PINNED.items():
        _need(found.get(name) == wanted, f"client-v3: {name} is {found.get(name)}, this version requires {wanted}")
        out.append(f"constant {name} {wanted}")
    return out


_edit = v2._edit
_both = v2._both


def mutations() -> list[tuple[str, object]]:
    pinned = [(f"{name} changed", _edit(f"{name} :: Int = {value};", f"{name} :: Int = {value + 1};")) for name, value in PINNED.items() if name != "statusSuccess"]
    pinned.append(("statusSuccess made nonzero", _edit("statusSuccess :: Int = 0;", "statusSuccess :: Int = 1;")))
    # The mutations of version 2 that edit text version 3 still holds. Those on the removed chunk constants do not apply.
    shared = [(label, apply) for label, apply in v2.mutations()[len(v2.PINNED):] if label not in V2_ONLY]
    return [
        *pinned,
        *shared,
        ("a count of chunks stated", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxChunks :: Int = 2;\n")),
        ("a count of chunks stated as the index range", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxChunks :: Int = 65536;\n")),
        ("the largest sample stated", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxSamplePayloadBytes :: Int = 8176;\n")),
        ("the largest sample stated at the grants limit", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxSamplePayloadBytes :: Int = 1048576;\n")),
        ("the grants contract's bound stated", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxSampleBytes :: Int = 1048576;\n")),
        ("a count of chunks as an inferred binding", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxChunks ::= 2;\n")),
        ("a count of chunks with a space before the semicolon", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxChunks :: Int = 2 ;\n")),
        ("a count of chunks with two spaces before the colons", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxChunks  :: Int = 2;\n")),
        ("a sample bound stated as an expression", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxSampleBytes :: Int = 1024 * 1024;\n")),
        ("a required constant commented out", _edit("queueSlots :: Int = 4;", "-- queueSlots :: Int = 4;")),
        ("a count of chunks stated after an indent", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\n  maxChunks :: Int = 2;\n")),
        ("a cap under a name the judge does not list", lambda t: t.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nlargestSample :: Int = 8176;\n")),
        ("chunk 0 that ignores the header", _edit("firstChunkBytes :: Int = 4080;", "firstChunkBytes :: Int = 4096;")),
        ("a later chunk that leaves the page unfilled", _edit("laterChunkBytes :: Int = 4096;", "laterChunkBytes :: Int = 4080;")),
        ("a first chunk commented out", _edit("firstChunkBytes :: Int = 4080;", "-- firstChunkBytes :: Int = 4080;")),
        ("a later chunk commented out", _edit("laterChunkBytes :: Int = 4096;", "-- laterChunkBytes :: Int = 4096;")),
    ]


# Mutations of version 2 that name a constant version 3 does not state.
V2_ONLY = frozenset({
    "the largest payload kept at the version 1 value",
    "chunk 0 that ignores the header",
    "a later chunk that leaves the page unfilled",
    "three chunks with the largest payload kept",
    "a largest payload past the grants limit",
    "a constant commented out",
})


def plan_controls() -> int:
    """A sample the protocol cannot move is refused, and the largest the fields carry is not."""
    found = _guard(v1.constants, SCHEMA.read_text(encoding="utf-8"))
    layout = offsets(_guard(v1.layout, SCHEMA.read_text(encoding="utf-8"), "requestLayout"))
    limit = format_limit(found, layout["chunk"][1], layout["total"][1])
    refused = 0
    for label, total, declared, cap in (
        ("a sample of no bytes", 0, 8176, limit),
        ("a sample of one byte over what the service declares", 8177, 8176, limit),
        ("a sample of one byte over what the fields carry", limit + 1, limit + 1, limit),
        ("a sample of the grants limit and one byte, with a service that declares 8176", 1048577, 8176, limit),
    ):
        try:
            chunk_plan(total, found, declared, cap)
        except ChunkError:
            refused += 1
            continue
        raise ChunkError(f"control: the chunk plan moved {label}")
    chunk_plan(limit, found, limit, limit)
    chunk_plan(8176, found, 8176, limit)
    narrow = format_limit(found, 1, layout["total"][1])
    try:
        chunk_plan(narrow + 1, found, narrow + 1, narrow)
    except ChunkError:
        refused += 1
    else:
        raise ChunkError("control: the chunk plan moved a sample past a one-byte chunk index")
    return refused


def schema_controls() -> int:
    honest = SCHEMA.read_text(encoding="utf-8")
    facts(honest)
    refused = 0
    for label, apply in mutations():
        changed = apply(honest)
        if changed == honest:
            raise ChunkError(f"control: {label} did not change the schema")
        try:
            facts(changed)
        except ChunkError as error:
            if str(error).startswith("control:"):
                raise
            refused += 1
            continue
        raise ChunkError(f"control: the chunk judge accepted {label}")
    return refused


def _rust_name(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


GENERATED_HEADER = (
    "// @generated by scripts/generate/generate-zenoh-service-client-v3-bindings.py; do not edit.\n"
    "// Source contract: contracts/zenoh-service-client/v3/schema.zt\n"
)


def render_bindings(text: str | None = None) -> str:
    """The generated Rust constants file: every integer constant of the schema, in the schema's order."""
    text = SCHEMA.read_text(encoding="utf-8") if text is None else text
    return GENERATED_HEADER + "\n" + "".join(f"pub const {_rust_name(name)}: i64 = {value};\n" for name, value in _guard(v1.constants, text).items())


def check_generated_text(text: str, name: str) -> int:
    expected = render_bindings()
    if text != expected:
        seen, wanted = text.splitlines(keepends=True), expected.splitlines(keepends=True)
        for number in range(max(len(seen), len(wanted))):
            have = seen[number] if number < len(seen) else ""
            want = wanted[number] if number < len(wanted) else ""
            if have != want:
                raise ChunkError(f"{name} differs from the generator's output at line {number + 1}: has {have.rstrip()[:60]!r}, wants {want.rstrip()[:60]!r}")
        raise ChunkError(f"{name} differs from the generator's output")
    return expected.count("pub const ")


def check_generated() -> int:
    """The Rust file the implementation commits is the generator's output."""
    if not GENERATED.is_file():
        raise ChunkError(f"{GENERATED.relative_to(ROOT)} does not exist; the v3 bindings have not landed")
    try:
        text = GENERATED.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise ChunkError(f"{GENERATED.name} is not UTF-8 text") from error
    return check_generated_text(text, GENERATED.name)


def generated_controls() -> int:
    honest = render_bindings()
    check_generated_text(honest, "honest")
    lines = honest.splitlines(keepends=True)
    edits = [
        ("a constant's value changed", honest.replace("FIRST_CHUNK_BYTES: i64 = 4080", "FIRST_CHUNK_BYTES: i64 = 4096")),
        ("a constant removed", "".join(line for line in lines if "FIRST_CHUNK_BYTES" not in line)),
        ("a constant added", honest + "pub const EXTRA: i64 = 1;\n"),
        ("a cap added", honest + "pub const MAX_CHUNKS: i64 = 2;\n"),
        ("two constants swapped", "".join(lines[:3] + [lines[4], lines[3]] + lines[5:])),
        ("a type changed", honest.replace(": i64 =", ": u32 =", 1)),
        ("the header removed", "".join(lines[2:])),
        ("a comment appended", honest + "// a comment\n"),
        ("a line ending changed to CRLF", honest.replace("\n", "\r\n")),
        ("the trailing newline removed", honest.rstrip("\n")),
        ("an empty file", ""),
    ]
    refused = 0
    for label, text in edits:
        if text == honest:
            raise ChunkError(f"control: {label} did not change the generated text")
        try:
            check_generated_text(text, "mutated")
        except ChunkError:
            refused += 1
            continue
        raise ChunkError(f"control: the chunk judge accepted a generated file with {label}")
    return refused


def all_controls() -> int:
    return schema_controls() + plan_controls() + generated_controls()


# What the admitted item fixes. Both counts are exact, and the checker pins them as well.
PINNED_CASES = 32
PINNED_CONTROLS = 80

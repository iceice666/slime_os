"""Judge the version 3 server half of the Zenoh service client protocol from what the Rust test prints.

`zenoh_service_server_v3.rs` answers the holder's chunked requests. It takes a take and a publication in as many requests as the
sample needs, stages each chunk of a publication and sends the sample after the last, allows a publication the pump rounds its
length needs, holds a holder of version 2 to its own largest sample, and answers a request of version 1 as version 1. The test
`zenoh_service_server_v3::tests::the_server_v3_exam` runs it over a real core and a link that reassembles fragments, with a
peer that sends real fragmented Puts, and prints one `[zenoh-exam] serverv3 ...` line for each answer. This module owns what
those lines must be, and nothing here reads the Rust:

* every request and every completion, written with `struct` from the version 3 layout, and from the version 1 layout for a
  holder of version 1;
* every payload, written from a seed, and the digest of every page the server wrote;
* the rule that no completion the exam lists is one the adapter of its version would refuse, restated here from the protocol;
* which chunks the server refuses, by status, and that a refused chunk drops what was staged;
* that a request of version 1 gets the bytes the version 1 server gives, except the one publication that needs fragments,
  which the version 1 server refuses on a link that reassembles and the version 3 server serves;
* that a publication leaves in the pump rounds its length needs, `ceil(length / 2038)` on the exam's link, and in no more than
  its bound, and what a dead stream and a slow stream do.

Like the other judges it is trusted only after it refuses a mutation of an honest transcript, and no two of its controls are
the same corruption.
"""

from __future__ import annotations

import hashlib
import math
import re

import zenoh_client_v3_exam as schema
import zenoh_client_v2_wire_exam as wire_exam
import zenoh_server_exam as v1
from harness import ROOT

TEST = "zenoh_service_server_v3::tests::the_server_v3_exam"
LINE = re.compile(r"\[zenoh-exam\] (serverv3 .*)$")
KIND = "serverv3"

OP = {"attach": 1, "publish": 2, "take": 3, "detach": 4, "abort": 5}
OK, DENIED, MALFORMED, UNSUPPORTED, TOO_LARGE, LINK_CLOSED = 0, -1, -2, -3, -4, -5
ITEM_NONE, ITEM_SAMPLE, ITEM_LOSS = 0, 1, 2
FLAG_PEER_SENT, FLAG_MORE = 1, 2
MAGIC = schema.PINNED["serviceMagic"]

# The sizes the protocol states, held here so a change to the schema shows. `check_sizes` compares them.
FIRST = 4080
LATER = 4096
V2_MAX_SAMPLE = 8176
# The sample the scenarios of two chunks use, and the largest sample the exam moves. The take buffer is the largest, so no take is
# refused for its buffer but the one that says so.
MID = 8176
SAMPLE = 131072
HEADER = 16
BUFFER = SAMPLE
FORMAT_LIMIT = FIRST + 65535 * LATER
SIZES = (4, 4080, 4081, 8176, 8177, 12272, 65536, SAMPLE)
# The test's link: batches of 2048 bytes, so a Put of more bytes than that cannot leave in one frame. The server pumps and
# advances at most this many times for one publication.
FRAME = 2048
PUMP_MARGIN = 4
# One fragment carries the batch body less the stream length and the fragment framing: 2048 - 2 - 8. The judge takes it from the
# measured rounds, which are ceil(length / FRAGMENT) for each length the exam moves.
FRAGMENT = 2038
# The test's core: three holders, a ring of four, a cell of 262144 bytes. Holders 0 and 1 hold two rows each and both
# subscribe the first key, so a publication on it reaches two holders and the peer.
CELL = 262144
HOLDERS = 3
RING = 4
REACHED = 2
ROWS_OF = {0: 2, 1: 2}


class ServerV3ExamError(Exception):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ServerV3ExamError(message)


def check_sizes(text: str | None = None) -> None:
    """The sizes this exam holds equal the schema's, so a schema that moves one leaves the exam refused. The schema states no
    largest sample, and the exam refuses a schema that states one."""
    found = schema._guard(schema.v1.constants, schema.SCHEMA.read_text(encoding="utf-8") if text is None else text)
    held = {"firstChunkBytes": FIRST, "laterChunkBytes": LATER, "sampleHeaderBytes": HEADER}
    for name, value in held.items():
        _need(found.get(name) == value, f"serverv3: {name} is {found.get(name)} in the schema and {value} in the exam")
    for name in schema.FORBIDDEN_CONSTANTS:
        _need(name not in found, f"serverv3: the schema states {name}")


def size_controls() -> int:
    """A schema that moves a chunk size or the header size, or that states a cap, leaves the exam refused."""
    text = schema.SCHEMA.read_text(encoding="utf-8")
    check_sizes(text)
    edits = [
        ("a first chunk of 4096 bytes", text.replace("firstChunkBytes :: Int = 4080;", "firstChunkBytes :: Int = 4096;")),
        ("a sample header of 17 bytes", text.replace("sampleHeaderBytes :: Int = 16;", "sampleHeaderBytes :: Int = 17;")),
        ("a stated count of chunks", text.replace("laterChunkBytes :: Int = 4096;\n", "laterChunkBytes :: Int = 4096;\nmaxChunks :: Int = 2;\n")),
    ]
    refused = 0
    for label, changed in edits:
        _need(changed != text, f"control: {label} did not change the schema")
        try:
            check_sizes(changed)
        except ServerV3ExamError:
            refused += 1
            continue
        raise ServerV3ExamError(f"control: the serverv3 size check accepted {label}")
    return refused


def pattern(seed: int, length: int) -> bytes:
    """The payload of a sample: no two seeds share a prefix, so a server that keeps the wrong bytes shows."""
    return bytes((seed * 37 + index * 11) % 251 for index in range(length))


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _layouts(text: str | None) -> str:
    """The layouts every record is written from: the schema of version 3, or the edited copy a control passes."""
    return schema.SCHEMA.read_text(encoding="utf-8") if text is None else text


def req(op: int, row: int = 0, chunk: int = 0, sequence: int = 0, total: int = 0, text: str | None = None, **change: object) -> bytes:
    values: dict[str, object] = {
        "magic": MAGIC, "version": 3, "op": op, "flags": 0, "row": row, "chunk": chunk, "sequence": sequence, "total": total,
        "reserved": bytes(8),
    }
    values.update(change)
    return wire_exam.pack("ServiceRequest", values, text=_layouts(text))


def comp(op: int, status: int = OK, item: int = ITEM_NONE, row: int = 0, chunk: int = 0, length: int = 0, flags: int = 0, text: str | None = None, version: int = 3) -> bytes:
    values = {
        "magic": MAGIC, "version": version, "op": op, "item": item, "status": status, "row": row, "chunk": chunk, "length": length,
        "flags": flags,
    }
    return wire_exam.pack("ServiceCompletion", values, text=_layouts(text))


def header(sequence: int, timestamp: int, text: str | None = None) -> bytes:
    return wire_exam.pack("SampleHeader", {"sequence": sequence, "timestamp": timestamp}, text=_layouts(text))


def _unpack(data: bytes, layout_name: str, text: str | None) -> dict[str, int]:
    text = schema.SCHEMA.read_text(encoding="utf-8") if text is None else text
    out: dict[str, int] = {}
    at = 0
    for name, width, signed, array in wire_exam.v1.layout(text, layout_name):
        part = data[at : at + width]
        at += width
        out[name] = int.from_bytes(part, "little", signed=signed and not array) if not array else int.from_bytes(part, "little")
    _need(at == len(data), f"serverv3: {layout_name} is {at} bytes and the record is {len(data)}")
    return out


def accepts(reply: bytes, sent: bytes, text: str | None = None) -> bool:
    """Whether the version 2 adapter takes this completion as the answer to this request. This restates the protocol's rules
    and does not read the adapter: the magic and the version of the request, the operation and the chunk echoed, only the known flags, a status
    in the set, a publication that echoes its row, a failure that carries nothing but its status, the more flag on every
    chunk but the last, and a second chunk of a sample that is the same sample."""
    c = _unpack(reply, "completionLayout", text)
    r = _unpack(sent, "requestLayout", text)
    op = r["op"]
    if c["magic"] != MAGIC or c["version"] != r["version"] or c["op"] != op or c["chunk"] != r["chunk"]:
        return False
    if c["flags"] & ~(FLAG_PEER_SENT | FLAG_MORE) or not LINK_CLOSED <= c["status"] <= OK:
        return False
    if op == OP["publish"] and c["row"] != r["row"]:
        return False
    if c["status"] != OK:
        return c["item"] == ITEM_NONE and c["length"] == 0 and c["flags"] == 0
    more = bool(c["flags"] & FLAG_MORE)
    if op == OP["publish"]:
        last = FIRST + r["chunk"] * LATER >= r["total"]
        if c["item"] != ITEM_NONE or more == last:
            return False
        return last or (c["length"] == 0 and not c["flags"] & FLAG_PEER_SENT)
    if op == OP["take"]:
        if c["flags"] & FLAG_PEER_SENT or c["item"] not in (ITEM_NONE, ITEM_SAMPLE, ITEM_LOSS):
            return False
        if c["item"] == ITEM_NONE:
            return c["flags"] == 0 and c["row"] == 0 and c["length"] == 0
        if c["item"] == ITEM_LOSS:
            return c["flags"] == 0 and c["row"] == 0 and c["length"] > 0
        if c["row"] >= max(ROWS_OF.values()):
            return False
        if r["chunk"] == 0:
            return c["length"] <= r["total"] and more == (c["length"] > FIRST)
        # A later chunk exists only if the sample reaches it, and the more flag stands on every chunk but the last.
        reach = FIRST + (r["chunk"] - 1) * LATER
        return c["length"] > reach and more == (c["length"] > reach + LATER)
    return c["item"] == ITEM_NONE and c["flags"] == 0 and c["row"] == 0 and (op == OP["attach"] or c["length"] == 0)


def say(words: str, sent: bytes, reply: bytes, page: bytes = b"", text: str | None = None) -> str:
    _need(accepts(reply, sent, text), f"the exam lists a completion the adapter would refuse: {words}")
    return f"{KIND} {words} request {sent.hex()} completion {reply.hex()} page {len(page)} {digest(page)}"


def say_old(words: str, sent: bytes, reply: bytes, page: bytes = b"") -> str:
    """A line for a holder of version 1: the request and the completion are written from the version 1 layout."""
    asked = v1.unpack_request(sent)["row"] if v1.unpack_request(sent)["op"] == OP["publish"] else None
    _need(v1.client_accepts(reply, v1.unpack_request(sent)["op"], None, asked), f"the exam lists a completion a version 1 adapter would refuse: {words}")
    return f"{KIND} {words} request {sent.hex()} completion {reply.hex()} page {len(page)} {digest(page)}"


def take_lines(label: str, length: int, seed: int, timestamp: int, text: str | None) -> list[str]:
    """The lines of a holder that takes a sample of `length` bytes: one request for each chunk it needs."""
    body = pattern(seed, length)
    first = min(length, FIRST)
    sent = req(OP["take"], chunk=0, total=BUFFER, text=text)
    reply = comp(OP["take"], item=ITEM_SAMPLE, row=0, chunk=0, length=length, flags=FLAG_MORE if length > FIRST else 0, text=text)
    out = [say(f"take {label} 0", sent, reply, header(seed, timestamp, text) + body[:first], text)]
    at, index = first, 1
    while at < length:
        size = min(length - at, LATER)
        sent = req(OP["take"], chunk=index, total=BUFFER, text=text)
        reply = comp(OP["take"], item=ITEM_SAMPLE, row=0, chunk=index, length=length, flags=0 if at + size == length else FLAG_MORE, text=text)
        out.append(say(f"take {label} {index}", sent, reply, body[at : at + size], text))
        at += size
        index += 1
    return out


def chunks_of(length: int) -> int:
    """How many requests move a sample of `length` bytes: one, or one more for each later chunk of 4096 bytes."""
    return 1 if length <= FIRST else 1 + math.ceil((length - FIRST) / LATER)


def pump_bound(length: int) -> int:
    """The rounds the server allows a publication of `length` bytes, restated from the rule: one round for each fragment and a margin."""
    return math.ceil(length / FRAGMENT) + PUMP_MARGIN


def fragmented(length: int) -> bool:
    """Whether a Put of `length` bytes cannot leave in one batch of the test's link, whatever its key and attachment."""
    return length > FRAME


def good_lines(text: str | None = None) -> list[str]:
    """The honest transcript, in the order the Rust test prints it, for the layouts in `text`."""
    out: list[str] = []
    take = OP["take"]
    publish = OP["publish"]

    def one(words: str, sent: bytes, reply: bytes, page: bytes = b"") -> None:
        out.append(say(words, sent, reply, page, text))

    def attach_lines() -> None:
        for holder, rows in ROWS_OF.items():
            sent = req(OP["attach"], text=text)
            one(f"attach {holder}", sent, comp(OP["attach"], length=rows, text=text))

    out.append(f"{KIND} config {CELL} {HOLDERS}")
    # The stage a caller lends for a holder holds the whole sample, for each sample size a service declares.
    for declared in (1, FIRST, V2_MAX_SAMPLE, SAMPLE):
        out.append(f"{KIND} stage-bytes {declared} {declared}")
    attach_lines()

    # A sample takes one request when it fits the first chunk and two when it does not. The peer sends it as a real Put.
    for index, length in enumerate(SIZES):
        seed = index + 1
        out.append(f"{KIND} put {length} fragmented {str(fragmented(length)).lower()}")
        out.extend(take_lines(str(length), length, seed, 1000 + seed, text))
        out.append(f"{KIND} took {length} requests {chunks_of(length)}")

    # Another holder's publications between the two chunks cannot evict the half-taken sample. A ring of four holds the five
    # small samples as four and a loss.
    body = pattern(5, MID)
    sent = req(take, total=BUFFER, text=text)
    one("midway 0", sent, comp(take, item=ITEM_SAMPLE, length=MID, flags=FLAG_MORE, text=text), header(5, 1005, text) + body[:FIRST])
    out.append(f"{KIND} midway held {RING} {5 - RING}")
    sent = req(take, chunk=1, total=BUFFER, text=text)
    one("midway 1", sent, comp(take, item=ITEM_SAMPLE, chunk=1, length=MID, text=text), body[FIRST:])
    sent = req(take, total=BUFFER, text=text)
    one("midway after-loss", sent, comp(take, item=ITEM_LOSS, length=5 - RING, text=text))

    # A buffer too small for the next sample leaves it in the ring, and a take with a big enough one gets it.
    sent = req(take, total=FIRST, text=text)
    one("small-buffer 0", sent, comp(take, TOO_LARGE, text=text))
    out.append(f"{KIND} small-buffer held 1")
    out.extend(take_lines("small-buffer-retry", MID, 11, 1011, text))

    # A chunk the server cannot take in order is malformed and ends the partial sample.
    one("refused second-without-first", req(take, chunk=1, total=BUFFER, text=text), comp(take, MALFORMED, chunk=1, text=text))

    def setup(seed: int) -> None:
        sent = req(take, total=BUFFER, text=text)
        one("setup first", sent, comp(take, item=ITEM_SAMPLE, length=MID, flags=FLAG_MORE, text=text), header(seed, 1000 + seed, text) + pattern(seed, MID)[:FIRST])

    setup(12)
    one("refused repeated-first", req(take, total=BUFFER, text=text), comp(take, MALFORMED, text=text))
    out.append(f"{KIND} midway after-repeat false")
    setup(13)
    one("refused second-with-another-total", req(take, chunk=1, total=4081 + 4000, text=text), comp(take, MALFORMED, chunk=1, text=text))
    out.append(f"{KIND} midway after-total false")
    setup(14)
    one("refused third-chunk", req(take, chunk=2, total=BUFFER, text=text), comp(take, MALFORMED, chunk=2, text=text))
    out.append(f"{KIND} midway after-third false")

    # A publication names a row the holder may publish on. Holder 1 has only a row it subscribes.
    one("refused publish-no-grant", req(publish, text=text), comp(publish, DENIED, text=text))
    # A request of version 1 is answered in version 1.
    old_take = v1.request(take)
    out.append(say_old("version-one-take", old_take, v1.completion(take)))

    # A holder that stops halfway is lost, and its half-taken sample goes with it.
    setup(15)
    out.append(f"{KIND} midway before-lose true")
    out.append(f"{KIND} midway after-lose false")
    one("refused after-lose", req(take, chunk=1, total=BUFFER, text=text), comp(take, DENIED, chunk=1, text=text))

    # A fresh service. The peer subscribes both keys, so a publication on the first reaches two holders and is sent.
    attach_lines()
    clock = 100
    for index, length in enumerate(SIZES):
        seed = 20 + index
        body = pattern(seed, length)
        count = chunks_of(length)
        at = 0
        for chunk_index in range(count):
            size = min(length, FIRST) if chunk_index == 0 else min(length - at, LATER)
            at += size
            sent = req(publish, chunk=chunk_index, sequence=seed, total=length, text=text)
            if chunk_index + 1 < count:
                one(f"publish {length} {chunk_index}", sent, comp(publish, chunk=chunk_index, flags=FLAG_MORE, text=text))
            else:
                one(f"publish {length} {chunk_index}", sent, comp(publish, chunk=chunk_index, length=REACHED, flags=FLAG_PEER_SENT, text=text))
        # The rounds a publication takes are judged against a rule, and the line carries the count the test saw.
        out.append(f"{KIND} publish {length} requests {count} rounds {{rounds:{length}}}")
        # Both holders subscribe the key, so the sample is in both rings. The peer's own link reports what it joined: the length
        # and digest of the payload and the sequence of the attachment. These are the independent witnesses of a delivery.
        out.append(f"{KIND} publish {length} held 1 1")
        out.append(f"{KIND} publish {length} peer {length} {digest(body)} sequence {seed}")
        for holder in (0, 1):
            out.extend(take_lines(f"publish-{length}-holder-{holder}", length, seed, clock, text))
        clock += 1

    # A first chunk alone reaches nobody, and the second completes the sample.
    seed = 30
    one("half 0", req(publish, sequence=seed, total=MID, text=text), comp(publish, flags=FLAG_MORE, text=text))
    out.append(f"{KIND} half held 0 0 staged true")
    one("half 1", req(publish, chunk=1, sequence=seed, total=MID, text=text), comp(publish, chunk=1, length=REACHED, flags=FLAG_PEER_SENT, text=text))
    out.append(f"{KIND} half after 1 1 staged false")
    out.append(f"{KIND} half peer {MID} {digest(pattern(seed, MID))} sequence {seed}")
    for holder in (0, 1):
        out.extend(take_lines(f"half-holder-{holder}", MID, seed, clock, text))

    # A chunk the server cannot take in order is malformed and drops what was staged.
    def chunk(words: str, row: int, index: int, sequence: int, total: int, status: int, answer_row: int | None = None) -> None:
        sent = req(publish, row=row, chunk=index, sequence=sequence, total=total, text=text)
        shown = row if answer_row is None else answer_row
        if status == OK:
            reply = comp(publish, row=shown, chunk=index, flags=FLAG_MORE, text=text)
        else:
            reply = comp(publish, status, row=shown, chunk=index, text=text)
        one(words, sent, reply)
        # A refused chunk leaves nothing staged, and a line says so for each refusal.
        if words.startswith("refused "):
            out.append(f"{KIND} staged after-{words[len('refused '):]} false")

    # Each refusal has its own sequence, so no two lines of the exam are the same bytes.
    chunk("refused second-without-first", 0, 1, 31, MID, MALFORMED)
    chunk("setup first", 0, 0, 40, MID, OK)
    chunk("refused repeated-first", 0, 0, 40, MID, MALFORMED)
    chunk("setup first", 0, 0, 41, MID, OK)
    chunk("refused another-sequence", 0, 1, 42, MID, MALFORMED)
    chunk("setup first", 0, 0, 43, MID, OK)
    chunk("refused another-total", 0, 1, 43, 8100, MALFORMED)
    chunk("setup first", 0, 0, 44, MID, OK)
    chunk("refused another-row", 1, 1, 44, MID, DENIED)
    chunk("setup first", 0, 0, 45, MID, OK)
    chunk("refused short-second", 0, 1, 45, MID, MALFORMED)
    chunk("refused third-chunk", 0, 2, 45, MID, MALFORMED)
    chunk("refused first-too-short", 0, 0, 46, MID, MALFORMED)
    chunk("refused total-over-the-format-limit", 0, 0, 47, FORMAT_LIMIT + 1, MALFORMED)
    chunk("refused row-the-holder-lacks", 9, 0, 48, 4, MALFORMED)
    chunk("refused row-it-may-not-publish", 0, 0, 49, 4, DENIED)
    out.append(f"{KIND} refused after-all held 0 staged false")
    chunk("setup first", 0, 0, 33, MID, OK)
    out.append(f"{KIND} lose before staged true")
    out.append(f"{KIND} lose after staged false")
    chunk("refused after-lose", 0, 1, 33, MID, DENIED)

    out.extend(compat_lines())
    out.extend(version_two_lines(text))
    out.extend(stalled_lines())
    return out


def version_two_lines(text: str | None) -> list[str]:
    """A holder of version 2 is answered in version 2 and held to the largest sample its protocol carries. The same total from a
    holder of version 3 is served."""
    out = []
    publish, take = OP["publish"], OP["take"]
    for holder, rows in ROWS_OF.items():
        sent = req(OP["attach"], text=text)
        out.append(say(f"attach {holder}", sent, comp(OP["attach"], length=rows, text=text), b"", text))
    two = dict(version=2)
    one_first = req(publish, chunk=0, sequence=60, total=V2_MAX_SAMPLE, text=text, **two)
    out.append(say("version-two publish-8176 first", one_first, comp(publish, flags=FLAG_MORE, text=text, version=2), b"", text))
    second = req(publish, chunk=1, sequence=60, total=V2_MAX_SAMPLE, text=text, **two)
    out.append(say("version-two publish-8176 second", second, comp(publish, chunk=1, length=REACHED, flags=FLAG_PEER_SENT, text=text, version=2), b"", text))
    sent = req(publish, chunk=0, sequence=61, total=V2_MAX_SAMPLE + 1, text=text, **two)
    out.append(say("version-two refused publish-8177", sent, comp(publish, MALFORMED, text=text, version=2), b"", text))
    sent = req(publish, chunk=0, sequence=62, total=V2_MAX_SAMPLE + 1, text=text)
    out.append(say("version-three publish-8177 first", sent, comp(publish, flags=FLAG_MORE, text=text), b"", text))
    sent = req(take, chunk=0, total=V2_MAX_SAMPLE + 1, text=text, **two)
    out.append(say("version-two refused take-buffer-8177", sent, comp(take, MALFORMED, text=text, version=2), b"", text))
    return out


def stalled_lines() -> list[str]:
    """A publication that leaves as fragments over a stream. A stream that takes no byte is closed by the link's own retry limit
    after two rounds, well inside the server's bound, and nothing reaches a ring. A stream that takes one send in two is alive,
    so the server waits for the rounds the length needs, which are within its bound, and the sample is delivered."""
    out = []
    for length, slow in ((8177, 0), (65536, 0), (8177, 2), (65536, 2)):
        dead = slow == 0
        status = LINK_CLOSED if dead else OK
        out.append(f"{KIND} stalled {length} takes-every {slow} status {status} rounds {{stall:{length}:{slow}}} bound {pump_bound(length)} held {0 if dead else 1}")
    return out


def compat_lines() -> list[str]:
    """What a holder of version 1 is answered. Both servers see the same request in the same state, and each answer is
    written from the version 1 layout. They are the same bytes in every case but one."""
    out: list[str] = []
    p, t = OP["publish"], OP["take"]

    def both(name: str, sent: bytes, one: bytes, two: bytes, page_one: bytes = b"", page_two: bytes | None = None) -> None:
        page_two = page_one if page_two is None else page_two
        _need(v1.client_accepts(one, v1.unpack_request(sent)["op"], None, v1.unpack_request(sent)["row"] if v1.unpack_request(sent)["op"] == p else None), f"a version 1 adapter would refuse {name}")
        _need(v1.client_accepts(two, v1.unpack_request(sent)["op"], None, v1.unpack_request(sent)["row"] if v1.unpack_request(sent)["op"] == p else None), f"a version 1 adapter would refuse {name}")
        out.append(
            f"{KIND} version-one {name} v1 completion {one.hex()} page {len(page_one)} {digest(page_one)} "
            f"v3 completion {two.hex()} page {len(page_two)} {digest(page_two)}"
        )

    for holder, rows in ROWS_OF.items():
        reply = v1.completion(OP["attach"], length=rows)
        out.append(f"{KIND} version-one attach {holder} v1 completion {reply.hex()} v3 completion {reply.hex()}")
    stored = v1.completion(p, row=0, length=REACHED, flags=FLAG_PEER_SENT)
    both("publish-3", v1.request(p, 0, 5), stored, stored)
    page = header(5, 100) + bytes([1, 2, 3])
    reply = v1.completion(t, item=ITEM_SAMPLE, row=0, length=3)
    both("take-sample", v1.request(t), reply, reply, page)
    reply = v1.completion(t)
    both("take-empty", v1.request(t), reply, reply)
    # A publication above one frame leaves as fragments. The version 1 server pumps the link with no heap, so on a link that
    # reassembles it is refused as a closed link. The version 3 server pumps with the heap it is lent and serves it.
    both("publish-4080", v1.request(p, 0, 6), v1.completion(p, LINK_CLOSED, row=0), stored)
    # The version 1 server delivered it to nobody. The version 3 server delivered it to both holders, and the peer joined the
    # same payload. Each reader is independent of the server's own completion.
    body = pattern(6, 4080)
    out.append(f"{KIND} version-one publish-4080 v1 held 0 0")
    out.append(f"{KIND} version-one publish-4080 v3 peer 4080 {digest(body)} sequence 6")
    for holder in (0, 1):
        out.append(f"{KIND} version-one publish-4080 delivered {holder} sequence 6 length 4080 digest {digest(body)}")
    both("publish-10", v1.request(p, 0, 7), stored, stored)
    reply = v1.completion(t, TOO_LARGE)
    both("take-too-small", v1.request(t), reply, reply)
    page = header(7, 102) + pattern(7, 10)
    reply = v1.completion(t, item=ITEM_SAMPLE, row=0, length=10)
    both("take-after-too-small", v1.request(t), reply, reply, page)
    reply = v1.completion(p, MALFORMED, row=9)
    both("publish-no-row", v1.request(p, 9, 8), reply, reply)
    reply = v1.completion(p, DENIED, row=0)
    both("publish-not-granted", v1.request(p, 0, 8), reply, reply)
    reply = v1.completion(t, MALFORMED)
    both("take-with-a-sequence", v1.request(t, 0, 4), reply, reply)
    reply = v1.completion(9, UNSUPPORTED)
    both("unsupported-op", v1.request(9), reply, reply)
    # A holder of version 1 writes at most 4080 bytes to its page. A request that names more is outside its protocol.
    reply = v1.completion(p, MALFORMED, row=0)
    out.append(f"{KIND} version-one publish-over-the-page v3 completion {reply.hex()}")
    return out


def _stall_rounds_ok(length: int, slow: int, rounds: str) -> bool:
    """A dead stream is closed by the link's own retry limit, in at least one round and fewer than the fragments need. That limit is
    the link's and not this item's, so the judge holds a range. A stream that takes one send in `slow` delivers in exactly the
    rounds the fragments need, which is what the exam measured, and the bound is the most the server allows."""
    if not rounds.isdecimal():
        return False
    value = int(rounds)
    if slow == 0:
        return 1 <= value < math.ceil(length / FRAGMENT)
    return value == math.ceil(length / FRAGMENT)


def _rounds_ok(length: int, rounds: str) -> bool:
    if not rounds.isdecimal():
        return False
    value = int(rounds)
    if not fragmented(length):
        return value == 1
    return math.ceil(length / FRAGMENT) <= value <= pump_bound(length)


def shapes() -> dict[str, set[int]]:
    """The field counts each kind of line has in the honest transcript. A line of another count is not a line of the exam."""
    found: dict[str, set[int]] = {}
    for line in good_lines():
        fields = line.split()
        found.setdefault(fields[1], set()).add(len(fields))
    return found


def _with_rounds(wanted: list[str], seen: list[str]) -> list[str]:
    """The expected lines with each `rounds` placeholder given the count the test saw, which must satisfy the rule."""
    out = []
    for index, want in enumerate(wanted):
        stalled = re.fullmatch(rf"({KIND} stalled (\d+) takes-every (\d+) status -?\d+ rounds )\{{stall:\d+:\d+\}}( bound \d+ held \d+)", want)
        if stalled is not None:
            length, slow = int(stalled.group(2)), int(stalled.group(3))
            got = seen[index].split()[8] if index < len(seen) and len(seen[index].split()) > 8 else ""
            _need(_stall_rounds_ok(length, slow, got), f"serverv3: a publication of {length} bytes over a stream that takes every {slow} took {got!r} rounds")
            out.append(f"{stalled.group(1)}{got}{stalled.group(4)}")
            continue
        match = re.fullmatch(rf"({KIND} publish (\d+) requests \d+ rounds )\{{rounds:\d+\}}", want)
        if match is None:
            out.append(want)
            continue
        length = int(match.group(2))
        got = seen[index].split()[-1] if index < len(seen) else ""
        _need(_rounds_ok(length, got), f"serverv3: a publication of {length} bytes took {got!r} pump rounds, the rule is 1 for one frame and ceil(length/{FRAGMENT}) to {pump_bound(length)} for more")
        out.append(f"{match.group(1)}{got}")
    return out


# The only lines that may appear more than once: the two holders attach once in each service the exam builds after the first.
REPEATED = {f"{KIND} attach 0", f"{KIND} attach 1"}


def check_distinct(lines: list[str]) -> None:
    """No line of the exam is the same bytes as another, apart from the attaches of the later services. A judge that reads in
    order would still catch a moved line, but two equal lines would let one be checked by position alone."""
    seen: dict[str, int] = {}
    for index, line in enumerate(lines):
        key = line
        if key in seen and not any(line.startswith(prefix + " request") for prefix in REPEATED):
            raise ServerV3ExamError(f"serverv3: line {index + 1} repeats line {seen[key] + 1}: {line[:80]!r}")
        seen.setdefault(key, index)


def judge(lines: list[str], text: str | None = None) -> tuple[int, int]:
    """Check a transcript against the exam for the layouts in `text`; returns (cases, refusals). A refusal is a line that
    names a refusal."""
    known = shapes()
    for line in lines:
        fields = line.split()
        _need(fields[:1] == [KIND], f"serverv3: a record that is not a {KIND} exam line: {line!r}")
        _need(len(fields) > 1 and fields[1] in known, f"serverv3: unrecognised line: {line}")
        _need(len(fields) in known[fields[1]], f"serverv3: a {fields[1]} line has {len(fields)} fields: {line}")
    check_distinct(good_lines(text))
    wanted = _with_rounds(good_lines(text), lines)
    for index, (seen, want) in enumerate(zip(lines, wanted, strict=False)):
        _need(seen == want, f"serverv3 line {index + 1} is {seen!r}, the exam requires {want!r}")
    if len(lines) < len(wanted):
        raise ServerV3ExamError(f"serverv3: the transcript stops after {len(lines)} of {len(wanted)} lines; the next is {wanted[len(lines)]!r}")
    if len(lines) > len(wanted):
        raise ServerV3ExamError(f"serverv3: {len(lines) - len(wanted)} lines beyond the exam, the first {lines[len(wanted)]!r}")
    refusals = sum(1 for line in lines if line.startswith(f"{KIND} refused "))
    declarations = sum(1 for line in lines if line.startswith(f"{KIND} config "))
    return len(lines) - declarations - refusals, refusals


def honest_run() -> list[str]:
    """The honest transcript as a run prints it: each rounds placeholder holds a count the rule allows."""
    out = []
    for line in good_lines():
        stalled = re.fullmatch(rf"({KIND} stalled (\d+) takes-every (\d+) status -?\d+ rounds )\{{stall:\d+:\d+\}}( bound \d+ held \d+)", line)
        if stalled is not None:
            length, slow = int(stalled.group(2)), int(stalled.group(3))
            out.append(f"{stalled.group(1)}{2 if slow == 0 else math.ceil(length / FRAGMENT)}{stalled.group(4)}")
            continue
        match = re.fullmatch(rf"({KIND} publish (\d+) requests \d+ rounds )\{{rounds:\d+\}}", line)
        if match is None:
            out.append(line)
            continue
        length = int(match.group(2))
        out.append(f"{match.group(1)}{1 if not fragmented(length) else math.ceil(length / FRAGMENT)}")
    return out


def _change_last(line: str) -> str:
    head, last = line.rsplit(" ", 1)
    if re.fullmatch(r"[0-9a-f]+", last) and len(last) > 4:
        return f"{head} {last[:-1]}{'0' if last[-1] != '0' else '1'}"
    return f"{head} {last}x"


def transcript_mutations() -> list[tuple[str, list[str]]]:
    good = honest_run()
    out: list[tuple[str, list[str]]] = [
        ("an empty transcript", []),
        ("a line that is not a serverv3 exam line", [*good, "server ok static-declaration-at-open"]),
        ("an unrecognised kind of line", [*good, f"{KIND} dropped request"]),
        ("a line with an extra field", [*good[:-1], good[-1] + " extra"]),
        ("a line repeated", [*good, good[-1]]),
        ("the first two lines swapped", [good[1], good[0], *good[2:]]),
    ]
    for index, line in enumerate(good):
        label = f"line {index + 1} ({line[9:56]})"
        out.append((f"{label} missing", good[:index] + good[index + 1 :]))
        out.append((f"{label} with its last field changed", [*good[:index], _change_last(line), *good[index + 1 :]]))
    return out


def _distinct(items: list[tuple[str, object]], what: str) -> None:
    """No two controls are the same corruption: a count of controls is a count of different inputs."""
    seen: dict[str, str] = {}
    for label, item in items:
        key = repr(item)
        _need(key not in seen, f"control: {label} and {seen.get(key)} are the same {what}")
        seen[key] = label


def transcript_controls() -> int:
    good = honest_run()
    judge(good)
    mutations = transcript_mutations()
    _distinct([(label, lines) for label, lines in mutations], "transcript")
    refused = 0
    for label, lines in mutations:
        _need(lines != good, f"control: {label} did not change the transcript")
        try:
            judge(lines)
        except ServerV3ExamError as error:
            _need(not str(error).startswith("control:"), str(error))
            refused += 1
            continue
        raise ServerV3ExamError(f"control: the serverv3 judge accepted {label}")
    return refused


def rule_controls() -> int:
    """Edits to one line of the honest transcript. The first three break a rule the judge states: how many pump rounds a
    publication may take. The other ten change a fact the transcript fixes, such as whether a Put fragmented or how many
    requests a sample took, and are refused because the line is not the expected line. The label of each says which."""
    good = honest_run()

    def at(prefix: str) -> int:
        return next(index for index, line in enumerate(good) if line.startswith(prefix))

    def edit(prefix: str, old: str, new: str) -> list[str]:
        index = at(prefix)
        _need(old in good[index], f"control: {old!r} is not in {good[index][:60]!r}")
        return [*good[:index], good[index].replace(old, new, 1), *good[index + 1 :]]

    def rounds(length: int) -> str:
        return good[at(f"{KIND} publish {length} requests")].split()[-1]

    cases = [
        ("a publication of 8176 bytes that took more rounds than the bound", edit(f"{KIND} publish 8176 requests", f"rounds {rounds(8176)}", f"rounds {pump_bound(8176) + 1}"), "pump rounds"),
        ("a publication of 131072 bytes that took the rounds of the version 2 bound", edit(f"{KIND} publish {SAMPLE} requests", f"rounds {rounds(SAMPLE)}", "rounds 8"), "pump rounds"),
        ("a publication of 131072 bytes that took more rounds than its bound", edit(f"{KIND} publish {SAMPLE} requests", f"rounds {rounds(SAMPLE)}", f"rounds {pump_bound(SAMPLE) + 1}"), "pump rounds"),
        ("a dead stream that took as many rounds as the fragments need", edit(f"{KIND} stalled 65536 takes-every 0", "rounds 2", f"rounds {math.ceil(65536 / FRAGMENT)}"), "rounds"),
        ("a slow stream of 8177 bytes that took one round more than its fragments", edit(f"{KIND} stalled 8177 takes-every 2", f"rounds {math.ceil(8177 / FRAGMENT)}", f"rounds {math.ceil(8177 / FRAGMENT) + 1}"), "rounds"),
        ("a slow stream of 65536 bytes that took one round more than its fragments", edit(f"{KIND} stalled 65536 takes-every 2", f"rounds {math.ceil(65536 / FRAGMENT)}", f"rounds {math.ceil(65536 / FRAGMENT) + 1}"), "rounds"),
        ("a slow stream of 65536 bytes that took one round fewer than its fragments", edit(f"{KIND} stalled 65536 takes-every 2", f"rounds {math.ceil(65536 / FRAGMENT)}", f"rounds {math.ceil(65536 / FRAGMENT) - 1}"), "rounds"),
        ("a dead stream of 8177 bytes that took as many rounds as the fragments need", edit(f"{KIND} stalled 8177 takes-every 0", "rounds 2", f"rounds {math.ceil(8177 / FRAGMENT)}"), "rounds"),
        ("a dead stream that took no round", edit(f"{KIND} stalled 8177 takes-every 0", "rounds 2", "rounds 0"), "rounds"),
        ("a slow stream that took more rounds than its bound", edit(f"{KIND} stalled 65536 takes-every 2", f"rounds {math.ceil(65536 / FRAGMENT)}", f"rounds {pump_bound(65536) + 1}"), "rounds"),
        ("a slow stream whose publication the line says was closed", edit(f"{KIND} stalled 65536 takes-every 2", "status 0", "status -5"), "the exam requires"),
        ("a dead stream whose publication the line says reached a ring", edit(f"{KIND} stalled 8177 takes-every 0", "held 0", "held 1"), "the exam requires"),
        ("a take of 131072 bytes that the line says took two requests", edit(f"{KIND} took {SAMPLE} requests", f"requests {chunks_of(SAMPLE)}", "requests 2"), "the exam requires"),
        ("a publication of 131072 bytes that the line says took two requests", edit(f"{KIND} publish {SAMPLE} requests", f"requests {chunks_of(SAMPLE)}", "requests 2"), "the exam requires"),
        ("a publication of 131072 bytes that the peer says it received as 8176", edit(f"{KIND} publish {SAMPLE} peer", f"peer {SAMPLE}", "peer 8176"), "the exam requires"),
        ("a publication of 8176 bytes that took fewer rounds than its fragments", edit(f"{KIND} publish 8176 requests", f"rounds {rounds(8176)}", "rounds 3"), "pump rounds"),
        ("a publication of 4 bytes that took two rounds", edit(f"{KIND} publish 4 requests", "rounds 1", "rounds 2"), "pump rounds"),
        ("a Put of 4080 bytes that the line says did not fragment", edit(f"{KIND} put 4080 fragmented", "fragmented true", "fragmented false"), "the exam requires"),
        ("a Put of 4 bytes that the line says did fragment", edit(f"{KIND} put 4 fragmented", "fragmented false", "fragmented true"), "the exam requires"),
        ("a publication of 8176 bytes that the line says took one request", edit(f"{KIND} publish 8176 requests", "requests 2", "requests 1"), "the exam requires"),
        ("a take of 8176 bytes that the line says took one request", edit(f"{KIND} took 8176 requests", "requests 2", "requests 1"), "the exam requires"),
        ("a ring that the line says holds five of five", edit(f"{KIND} midway held", f"held {RING} {5 - RING}", "held 5 0"), "the exam requires"),
        ("a refused chunk that the line says leaves the sample staged", edit(f"{KIND} staged after-repeated-first", "false", "true"), "the exam requires"),
        ("a stage that the line says holds less than the sample", edit(f"{KIND} stage-bytes {SAMPLE}", f"stage-bytes {SAMPLE} {SAMPLE}", f"stage-bytes {SAMPLE} {SAMPLE - FIRST}"), "the exam requires"),
        ("a lost holder that the line says keeps its staged chunk", edit(f"{KIND} lose after", "staged false", "staged true"), "the exam requires"),
        ("a publication of 8176 bytes that the peer says it received as one chunk", edit(f"{KIND} publish 8176 peer", "peer 8176", "peer 4080"), "the exam requires"),
        ("a publication of 8176 bytes that the second holder says it never received", edit(f"{KIND} publish 8176 held", "held 1 1", "held 1 0"), "the exam requires"),
        ("a short second chunk that the line says keeps the first staged", edit(f"{KIND} staged after-short-second", "false", "true"), "the exam requires"),
    ]
    _distinct([(label, lines) for label, lines, _ in cases], "transcript")
    refused = 0
    for label, lines, phrase in cases:
        _need(lines != good, f"control: {label} did not change the transcript")
        try:
            judge(lines)
        except ServerV3ExamError as error:
            _need(phrase in str(error), f"control: {label} was refused, but not as its label says: {error}")
            refused += 1
            continue
        raise ServerV3ExamError(f"control: the serverv3 judge accepted {label}")
    return refused


def acceptance_controls() -> int:
    """The adapter's rules refuse a completion that breaks one of them, and accept the honest one."""
    p, t = OP["publish"], OP["take"]
    first = req(p, sequence=1, total=MID)
    second = req(p, chunk=1, sequence=1, total=MID)
    three = req(p, chunk=1, sequence=1, total=12272)
    last_of_three = req(p, chunk=2, sequence=1, total=12272)
    single = req(p, sequence=1, total=4)
    take0 = req(t, total=BUFFER)
    take1 = req(t, chunk=1, total=BUFFER)
    _need(accepts(comp(p, flags=FLAG_MORE), first), "control: an honest first publish chunk was refused")
    _need(accepts(comp(p, chunk=1, length=2, flags=FLAG_PEER_SENT), second), "control: an honest last publish chunk was refused")
    _need(accepts(comp(p, length=2, flags=FLAG_PEER_SENT), single), "control: an honest single publish chunk was refused")
    _need(accepts(comp(t, item=ITEM_SAMPLE, length=8176, flags=FLAG_MORE), take0), "control: an honest first take chunk was refused")
    _need(accepts(comp(t, item=ITEM_SAMPLE, chunk=1, length=8176), take1), "control: an honest second take chunk was refused")
    take2 = req(t, chunk=2, total=BUFFER)
    _need(accepts(comp(p, chunk=1, flags=FLAG_MORE), three), "control: an honest middle publish chunk was refused")
    _need(accepts(comp(p, chunk=2, length=2, flags=FLAG_PEER_SENT), last_of_three), "control: an honest last of three publish chunks was refused")
    _need(accepts(comp(t, item=ITEM_SAMPLE, chunk=1, length=12272, flags=FLAG_MORE), take1), "control: an honest middle take chunk was refused")
    _need(accepts(comp(t, item=ITEM_SAMPLE, chunk=2, length=12272), take2), "control: an honest last of three take chunks was refused")
    cases = [
        ("a first publish chunk without the more flag", comp(p, flags=0), first),
        ("a last publish chunk with the more flag", comp(p, chunk=1, length=2, flags=FLAG_MORE), second),
        ("a single publish chunk with the more flag", comp(p, flags=FLAG_MORE), single),
        ("a first publish chunk that reached a holder", comp(p, length=2, flags=FLAG_MORE), first),
        ("a first publish chunk that was sent to the peer", comp(p, flags=FLAG_MORE | FLAG_PEER_SENT), first),
        ("a completion for another chunk", comp(p, chunk=1, length=2, flags=FLAG_PEER_SENT), single),
        ("a publish completion for another row", comp(p, row=1, flags=FLAG_MORE), first),
        ("a publish failure that carries a length", comp(p, DENIED, length=1), first),
        ("a failure that carries the more flag", comp(p, DENIED, flags=FLAG_MORE), first),
        ("an unknown flag", comp(p, length=2, flags=4), single),
        ("a status below the set", comp(p, -6), first),
        ("a wrong version", comp(p, flags=FLAG_MORE).replace((3).to_bytes(2, "little"), (2).to_bytes(2, "little"), 1), first),
        ("a middle publish chunk without the more flag", comp(p, chunk=1, length=0), three),
        ("a last publish chunk of three with the more flag", comp(p, chunk=2, length=2, flags=FLAG_MORE), last_of_three),
        ("a middle take chunk without the more flag", comp(t, item=ITEM_SAMPLE, chunk=1, length=12272), take1),
        ("a last take chunk of three with the more flag", comp(t, item=ITEM_SAMPLE, chunk=2, length=12272, flags=FLAG_MORE), take2),
        ("a take chunk past the end of its sample", comp(t, item=ITEM_SAMPLE, chunk=3, length=12272), req(t, chunk=3, total=BUFFER)),
        ("a first take chunk of a long sample without the more flag", comp(t, item=ITEM_SAMPLE, length=8176), take0),
        ("a first take chunk of a short sample with the more flag", comp(t, item=ITEM_SAMPLE, length=4, flags=FLAG_MORE), take0),
        ("a second take chunk with the more flag", comp(t, item=ITEM_SAMPLE, chunk=1, length=8176, flags=FLAG_MORE), take1),
        ("a second take chunk of a sample that fits the first", comp(t, item=ITEM_SAMPLE, chunk=1, length=4), take1),
        ("a take sample longer than the buffer", comp(t, item=ITEM_SAMPLE, length=8176, flags=FLAG_MORE), req(t, total=4080)),
        ("a take sample from a row the holder lacks", comp(t, item=ITEM_SAMPLE, row=2, length=4), take0),
        ("a loss of no samples", comp(t, item=ITEM_LOSS), take0),
        ("an empty take that carries a length", comp(t, length=1), take0),
        ("a take that carries the peer flag", comp(t, flags=FLAG_PEER_SENT), take0),
        ("a take sample that carries the peer flag", comp(t, item=ITEM_SAMPLE, length=4, flags=FLAG_PEER_SENT), take0),
        ("a take of an item outside none, sample and loss", comp(t, item=3), take0),
    ]
    _distinct([(label, (data, sent)) for label, data, sent in cases], "completion")
    refused = 0
    for label, data, sent in cases:
        _need(not accepts(data, sent), f"control: the adapter's rules accepted {label}")
        refused += 1
    return refused


def reference_controls() -> int:
    """The bytes come from the schema's layout. For each corrupted layout, the transcript of a server of the real layout is
    refused because the judge now requires the bytes of the corrupted one. Each edit changes bytes the exam compares, so none
    is refused by the packer's argument check."""
    text = schema.SCHEMA.read_text(encoding="utf-8")
    honest = honest_run()
    request_fields = '{ name = "row"; width = 2; signed = false; byteArray = false; };\n  { name = "chunk"; width = 2; signed = false; byteArray = false; };'
    edits = [
        ("the completion chunk and length swapped", "completionLayout", '{ name = "chunk"; width = 2; signed = false; byteArray = false; };\n  { name = "length"; width = 4; signed = false; byteArray = false; };', '{ name = "length"; width = 4; signed = false; byteArray = false; };\n  { name = "chunk"; width = 2; signed = false; byteArray = false; };'),
        ("the completion length and flags swapped", "completionLayout", '{ name = "length"; width = 4; signed = false; byteArray = false; };\n  { name = "flags"; width = 4; signed = false; byteArray = false; };', '{ name = "flags"; width = 4; signed = false; byteArray = false; };\n  { name = "length"; width = 4; signed = false; byteArray = false; };'),
        ("the completion row and chunk swapped", "completionLayout", '{ name = "row"; width = 2; signed = false; byteArray = false; };\n  { name = "chunk"; width = 2; signed = false; byteArray = false; };', '{ name = "chunk"; width = 2; signed = false; byteArray = false; };\n  { name = "row"; width = 2; signed = false; byteArray = false; };'),
        ("the request row and chunk swapped", "requestLayout", request_fields, '{ name = "chunk"; width = 2; signed = false; byteArray = false; };\n  { name = "row"; width = 2; signed = false; byteArray = false; };'),
        ("the request total and its padding swapped", "requestLayout", '{ name = "total"; width = 4; signed = false; byteArray = false; };\n  { name = "reserved"; width = 8; signed = false; byteArray = true; };', '{ name = "reserved"; width = 8; signed = false; byteArray = true; };\n  { name = "total"; width = 4; signed = false; byteArray = false; };'),
        ("the sample header sequence and timestamp swapped", "sampleHeaderLayout", '{ name = "sequence"; width = 8; signed = true; byteArray = false; };\n  { name = "timestamp"; width = 8; signed = true; byteArray = false; };', '{ name = "timestamp"; width = 8; signed = true; byteArray = false; };\n  { name = "sequence"; width = 8; signed = true; byteArray = false; };'),
    ]
    mutated_texts = []
    for label, layout_name, old, new in edits:
        block = re.search(rf"^{layout_name} :: List WireField = \{{\n(.*?)^\}};", text, re.M | re.S)
        _need(block is not None and block.group(0).count(old) == 1, f"control: {label} anchor is not in {layout_name} exactly once")
        mutated_texts.append((label, text.replace(block.group(0), block.group(0).replace(old, new, 1))))
    _distinct(mutated_texts, "schema")
    refused = 0
    for label, mutated in mutated_texts:
        _need(good_lines(mutated) != good_lines(), f"control: {label} did not change the bytes the exam compares")
        try:
            judge(honest, mutated)
        except wire_exam.WireError as error:
            raise ServerV3ExamError(f"control: {label} was refused by the packer, not by a compared byte: {error}") from error
        except ServerV3ExamError as error:
            _need(str(error).startswith("serverv3 line"), f"control: {label} was refused for another reason: {error}")
            refused += 1
            continue
        raise ServerV3ExamError(f"control: the serverv3 judge accepted the honest transcript under a schema with {label}")
    return refused


LIB = ROOT / "components" / "lib" / "src" / "lib.rs"
EXPORT_MOD = "pub mod zenoh_service_server_v3;"


def check_export_text(text: str) -> None:
    """The product crate exports the version 3 server once, as a line of its own with no attribute above it. A block comment
    could hide it and an inline module could wrap it, so neither may appear."""
    lines = text.splitlines()
    _need(not any("/*" in line.split("//", 1)[0] for line in lines), "serverv3: lib.rs holds a block comment, which could hide the export")
    at = [index for index, line in enumerate(lines) if line == EXPORT_MOD]
    _need(len(at) == 1, f"serverv3: lib.rs holds {len(at)} lines `{EXPORT_MOD}`, the export needs exactly one")
    _need(at[0] >= 1 and not lines[at[0] - 1].lstrip().startswith("#["), "serverv3: an attribute stands directly above the export")
    wrappers = [line for line in lines if re.match(r"^(pub(\([a-z]+\))? )?mod \w+ *\{", line)]
    _need(not wrappers, f"serverv3: lib.rs opens an inline module at the top level: {wrappers[:1]!r}")


def check_export() -> None:
    _need(LIB.is_file(), f"serverv3: {LIB.relative_to(ROOT)} does not exist")
    check_export_text(LIB.read_text(encoding="utf-8"))


_HONEST_LIB = "\n".join(["#![no_std]", "", "pub mod zenoh_service;", "pub mod zenoh_service_server;", EXPORT_MOD, "pub mod zenoh_service_server_roster;", ""])


def export_controls() -> int:
    check_export_text(_HONEST_LIB)
    edits = [
        ("the export removed", _HONEST_LIB.replace(EXPORT_MOD + "\n", "")),
        ("the export commented out", _HONEST_LIB.replace(EXPORT_MOD, "// " + EXPORT_MOD)),
        ("the export in a block comment", _HONEST_LIB.replace(EXPORT_MOD, "/* " + EXPORT_MOD + " */")),
        ("the export under a cfg attribute", _HONEST_LIB.replace(EXPORT_MOD, "#[cfg(test)]\n" + EXPORT_MOD)),
        ("the export under a never-true attribute", _HONEST_LIB.replace(EXPORT_MOD, "#[cfg(any())]\n" + EXPORT_MOD)),
        ("the export indented", _HONEST_LIB.replace(EXPORT_MOD, "    " + EXPORT_MOD)),
        ("the export in an inline module", _HONEST_LIB.replace(EXPORT_MOD, "mod hidden {\n" + EXPORT_MOD + "\n}")),
        ("a private module", _HONEST_LIB.replace(EXPORT_MOD, "mod zenoh_service_server_v3;")),
        ("another module name", _HONEST_LIB.replace(EXPORT_MOD, "pub mod zenoh_service_server_v3s;")),
        ("the export under a doc attribute", _HONEST_LIB.replace(EXPORT_MOD, '#[doc = "x"]\n' + EXPORT_MOD)),
        ("the export twice", _HONEST_LIB.replace(EXPORT_MOD, EXPORT_MOD + "\n" + EXPORT_MOD)),
        ("an empty file", ""),
    ]
    _distinct(edits, "file")
    refused = 0
    for label, text in edits:
        _need(text != _HONEST_LIB, f"control: {label} did not change the file")
        try:
            check_export_text(text)
        except ServerV3ExamError:
            refused += 1
            continue
        raise ServerV3ExamError(f"control: the export check accepted {label}")
    return refused


def all_controls() -> int:
    return transcript_controls() + rule_controls() + acceptance_controls() + reference_controls() + export_controls() + size_controls()


def exam_lines(stdout: str) -> list[str]:
    return [match.group(1).strip() for line in stdout.splitlines() if (match := LINE.search(line))]

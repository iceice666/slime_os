"""Judge the Zenoh Profile 0 exam for a peer that subscribes with `*` and `**`.

Profile 0 refuses every `*` and `$` in a key expression. `Params.wildcards` opts a session in to the
peer's subscriptions only: the peer may declare a canonical expression whose chunks are exact, `*` or
`**`, and the session sends a Put to a key that expression includes. Everything else stays refused:
`$*`, a wildcard inside a chunk, a non-canonical form, a verbatim `@` chunk beside a wildcard, a wildcard
behind an alias, a wildcard in a Put's key, and a wildcard subscription of this side's own. A session
built with the default parameters refuses every wildcard as before.

The Rust tests under `zenoh_wildcard::` print one `[zenoh-exam] wildcard ...` line for each thing they
did. This module owns what those lines must be, and nothing here reads the Rust:

* the scenarios, each printed once and in order;
* the frames the peer sent and the session answered, which `zenoh_wire` must reproduce byte for byte;
* for every expression and key, whether the session sent the Put, decided by `zenoh_keyexpr.includes`;
* the fragments of a Put sent under a wildcard subscription, from `zenoh_fragment`;
* every refusal, by name and class, decided by `zenoh_keyexpr.refusal_class`.

Like the other judges it is trusted only after it refuses a mutation of an honest transcript.
"""

from __future__ import annotations

import hashlib
import re

import zenoh_exchange
import zenoh_fragment
import zenoh_keyexpr
import zenoh_wire

PEER_SN = 7000
SESSION_SN = 9000
GID = zenoh_exchange.GID
TIMESTAMP = zenoh_exchange.TIMESTAMP
PAYLOAD = bytes((1, 2, 3, 4))
FRAGMENT_BATCH = 256
FRAGMENT_PAYLOAD = 600
FRAGMENT_KEY = "demo/a/value"
KEY_MAX = 129

OK_SCENARIOS = (
    "peer-declares-star-subscription",
    "peer-declares-double-star-subscription",
    "put-is-sent-when-the-expression-includes-the-key",
    "exact-and-wildcard-subscriptions-send-one-put",
    "undeclare-by-id-ends-the-wildcard-subscription",
    "undeclare-by-expression-ends-the-wildcard-subscription",
    "fragmented-put-is-sent-under-a-wildcard-subscription",
    "close-releases-the-wildcard-subscriptions",
    "default-params-refuse-every-wildcard",
)

# Each scenario runs on a fresh pair, so the peer's first frame is PEER_SN and the session's is SESSION_SN.


def _attachment() -> bytes:
    return zenoh_wire.attachment(0, TIMESTAMP, GID)


FRAMES = (
    ("declare-star", zenoh_wire.frame(PEER_SN, zenoh_wire.declare_subscriber(1, "demo/*/value", True)).hex()),
    ("put-star", zenoh_wire.frame(SESSION_SN, zenoh_wire.push_put("demo/a/value", _attachment(), PAYLOAD, True)).hex()),
    ("declare-double", zenoh_wire.frame(PEER_SN, zenoh_wire.declare_subscriber(1, "demo/**", True)).hex()),
    ("put-double", zenoh_wire.frame(SESSION_SN, zenoh_wire.push_put("demo/a/b/c", _attachment(), PAYLOAD, True)).hex()),
)

# (label, subscriptions the session holds after the step).
HELD = (
    ("declared-star", 1),
    ("declared-exact-and-star", 2),
    ("undeclared-star-by-id", 1),
    ("undeclared-star-by-expression", 1),
    ("closed", 0),
)

# (label, frames the session sent for one Put).
SENT = (("overlap-put", 1),)

# (expression, key): one Put to `key` while the peer holds one subscription on `expression`. The verdict
# is `zenoh_keyexpr.includes`, so a pair carries no verdict of its own.
PUTS = (
    ("demo/*/value", "demo/a/value"),
    ("demo/*/value", "demo/value"),
    ("demo/*/value", "demo/a/b/value"),
    ("demo/*/value", "demo/a/other"),
    ("demo/*/value", "@demo/a/value"),
    ("demo/**", "demo"),
    ("demo/**", "demo/a/b/c"),
    ("demo/**", "demo/a/b/c/d/e"),
    ("demo/**", "other/a"),
    ("demo/**", "demo/@admin/a"),
    ("**", "demo/a"),
    ("**", "a"),
    ("**", "@admin/a"),
    ("*", "a"),
    ("*", "a/b"),
    ("*/b", "a/b"),
    ("*/b", "a/c"),
    ("demo/**/value", "demo/value"),
    ("demo/**/value", "demo/a/b/value"),
    ("demo/**/value", "demo/a/value/b"),
    ("a/*/c/*/e", "a/b/c/d/e"),
    ("a/*/c/*/e", "a/c/e"),
    ("a/*/c/*/e", "a/b/c/d/x/e"),
    ("a/**/c/**/e", "a/b/b/b/c/d/d/d/e"),
    ("a/**/c/**/e", "a/c/e"),
    ("a/**/c/*/e/*", "a/b/b/b/c/d/d/c/d/e/f"),
    ("a/**/c/*/e/*", "a/b/b/b/c/d/d/c/d/d/e/f"),
    ("x/*", "x/abc"),
    ("x/*", "abc"),
    ("*", "x/abc"),
)

LONG_WILDCARD = "*/" + "a" * (KEY_MAX - 1)

# (name, where the expression arrives, expression): what the peer sent, with the wildcard opt-in on.
# `declaration` is a DeclareSubscriber, `alias` a DeclareKeyExpr, `put` the key of a Put, `fragmented-put`
# the key of a Put that is reassembled.
RULED_REFUSALS = (
    ("dollar-star-chunk", "declaration", "demo/$*"),
    ("dollar-star-suffix", "declaration", "demo/a$*"),
    ("star-inside-chunk", "declaration", "demo/a*"),
    ("star-before-text", "declaration", "demo/*a"),
    ("double-star-inside-chunk", "declaration", "demo/**a"),
    ("three-stars", "declaration", "demo/***"),
    ("double-then-double", "declaration", "demo/**/**"),
    ("double-then-star", "declaration", "demo/**/*"),
    ("verbatim-chunk-with-double", "declaration", "@v1/**"),
    ("verbatim-chunk-after-star", "declaration", "demo/*/@v1"),
    ("star-then-question-mark", "declaration", "demo/*?"),
    ("leading-slash-wildcard", "declaration", "/demo/*"),
    ("trailing-slash-wildcard", "declaration", "demo/*/"),
    ("empty-chunk-wildcard", "declaration", "demo//*"),
    ("question-mark-chunk-beside-star", "declaration", "demo/*/?x"),
    ("hash-chunk-beside-star", "declaration", "demo/*/#"),
    ("wildcard-over-the-key-bound", "declaration", LONG_WILDCARD),
    ("alias-for-a-star-key", "alias", "demo/*"),
    ("alias-for-a-double-star-key", "alias", "demo/**"),
    ("peer-put-to-a-star-key", "put", "demo/*"),
    ("peer-put-to-a-double-star-key", "put", "demo/**"),
    ("peer-fragmented-put-to-a-star-key", "fragmented-put", "demo/a/*"),
    ("peer-fragmented-put-to-a-dollar-key", "fragmented-put", "demo/a/$*"),
)

# (name, class): refusals whose class does not follow from an expression.
OTHER_REFUSALS = (
    ("own-wildcard-subscription-declared", "wildcard-key"),
    ("put-sent-to-a-wildcard-key", "wildcard-key"),
    ("wildcard-subscription-over-the-peer-limit", "subscriber-limit"),
    ("put-after-the-wildcard-subscription-is-undeclared", "undeclared-key"),
    ("undeclare-wildcard-with-another-expression", "unknown-subscriber"),
    ("undeclare-unknown-wildcard-id", "unknown-subscriber"),
)

# (name, expression): a session built with the default parameters. The class is always wildcard-keyexpr.
DEFAULT_REFUSALS = (
    ("star-chunk", "demo/*"),
    ("double-star-chunk", "demo/**"),
    ("dollar-star-chunk", "demo/$*"),
)

SHAPES = {
    ("wildcard", "ok"): 3,
    ("wildcard", "frame"): 4,
    ("wildcard", "held"): 4,
    ("wildcard", "put"): 5,
    ("wildcard", "sent"): 4,
    ("wildcard", "fragments"): 5,
    ("wildcard", "refused"): 4,
    ("wildcard", "default-refused"): 4,
}


class WildcardError(Exception):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise WildcardError(message)


def ruled_class(kind: str, expression: str) -> str:
    """The class the decoder gives an expression that arrives as `kind`, with the opt-in on."""
    if kind == "declaration":
        cls = zenoh_keyexpr.refusal_class(expression, wildcards=True, key_max=KEY_MAX)
    elif kind == "alias":
        cls = zenoh_keyexpr.refusal_class(expression, wildcards=False, key_max=KEY_MAX)
    elif kind in ("put", "fragmented-put"):
        cls = zenoh_keyexpr.refusal_class(expression, wildcards=False, key_max=KEY_MAX)
    else:
        raise WildcardError(f"unknown kind {kind}")
    _need(cls is not None, f"the expression {expression!r} is not refused as a {kind}")
    return cls


def refusals() -> tuple[tuple[str, str], ...]:
    return tuple((name, ruled_class(kind, expression)) for name, kind, expression in RULED_REFUSALS) + OTHER_REFUSALS


def verdict(expression: str, key: str) -> str:
    return "sent" if zenoh_keyexpr.includes(expression, key) else "undeclared-key"


def fragments() -> tuple[int, str]:
    """The count and the sha256 of the bodies of the Put the session fragments, from the host reference."""
    message = zenoh_fragment.full_key_for_exam(FRAGMENT_PAYLOAD, FRAGMENT_KEY)
    bodies = zenoh_fragment.reference_split(message, FRAGMENT_BATCH, SESSION_SN)
    digest = hashlib.sha256()
    for body in bodies:
        digest.update(body)
    return len(bodies), digest.hexdigest()


def good_lines() -> list[str]:
    count, digest = fragments()
    return (
        [f"wildcard ok {name}" for name in OK_SCENARIOS]
        + [f"wildcard frame {name} {hexed}" for name, hexed in FRAMES]
        + [f"wildcard held {label} {n}" for label, n in HELD]
        + [f"wildcard put {expression} {key} {verdict(expression, key)}" for expression, key in PUTS]
        + [f"wildcard sent {label} {n}" for label, n in SENT]
        + [f"wildcard fragments {FRAGMENT_KEY} {count} {digest}"]
        + [f"wildcard refused {name} {cls}" for name, cls in refusals()]
        + [f"wildcard default-refused {name} wildcard-keyexpr" for name, _ in DEFAULT_REFUSALS]
    )


def _exactly(label: str, wanted: tuple[str, ...], seen: list[str]) -> None:
    missing = [name for name in wanted if name not in seen]
    extra = [name for name in seen if name not in wanted]
    repeated = sorted({name for name in seen if seen.count(name) > 1})
    _need(not missing, f"wildcard {label} missing: {', '.join(missing[:4])}")
    _need(not extra, f"wildcard {label} not in the exam: {', '.join(extra[:4])}")
    _need(not repeated, f"wildcard {label} reported more than once: {', '.join(repeated[:4])}")


def judge(lines: list[str]) -> tuple[int, int]:
    """Check a transcript against the exam; returns (cases, refusals), a case being a scenario or a Put."""
    split = [line.split() for line in lines]
    for line, fields in zip(lines, split, strict=True):
        _need(fields[:1] == ["wildcard"], f"wildcard: a record that is not a wildcard exam line: {line!r}")
        kind = tuple(fields[:2])
        _need(kind in SHAPES, f"wildcard: unrecognised line: {line}")
        _need(len(fields) == SHAPES[kind], f"wildcard: a {kind[1]} line has {len(fields)} fields, expected {SHAPES[kind]}: {line}")

    done = [f[2] for f in split if f[:2] == ["wildcard", "ok"]]
    _exactly("scenarios", OK_SCENARIOS, done)
    _need(done == list(OK_SCENARIOS), f"wildcard scenarios are out of order: {done}")

    frames = [(f[2], f[3]) for f in split if f[:2] == ["wildcard", "frame"]]
    _exactly("frames", tuple(name for name, _ in FRAMES), [name for name, _ in frames])
    _need([name for name, _ in frames] == [name for name, _ in FRAMES], "wildcard frames are out of order")
    for (name, hexed), (_, wanted) in zip(frames, FRAMES, strict=True):
        _need(re.fullmatch(r"[0-9a-f]+", hexed) is not None, f"wildcard frame {name} is not lowercase hexadecimal")
        _need(hexed == wanted, f"wildcard frame {name} is {hexed}, the host reference writes {wanted}")

    held = [(f[2], f[3]) for f in split if f[:2] == ["wildcard", "held"]]
    _exactly("counts", tuple(label for label, _ in HELD), [label for label, _ in held])
    _need([label for label, _ in held] == [label for label, _ in HELD], "wildcard counts are out of order")
    for (label, n), (_, wanted) in zip(held, HELD, strict=True):
        _need(n == str(wanted), f"wildcard held {label}: {n}, the exam requires {wanted}")

    puts = [(f[2], f[3], f[4]) for f in split if f[:2] == ["wildcard", "put"]]
    _need([(e, k) for e, k, _ in puts] == list(PUTS), "wildcard puts are not the exam's pairs, in order, once each")
    for expression, key, seen in puts:
        wanted = verdict(expression, key)
        _need(seen == wanted, f"wildcard put under {expression} to {key} was {seen}, the reference says {wanted}")

    sent = [(f[2], f[3]) for f in split if f[:2] == ["wildcard", "sent"]]
    _need(sent == [(label, str(n)) for label, n in SENT], f"wildcard sent counts are {sent}")

    fragment = [f for f in split if f[:2] == ["wildcard", "fragments"]]
    count, digest = fragments()
    _need(len(fragment) == 1, "wildcard fragments must be reported once")
    _need(
        fragment[0][2:] == [FRAGMENT_KEY, str(count), digest],
        f"wildcard fragments are {' '.join(fragment[0][2:])}, the host reference splits the Put into {FRAGMENT_KEY} {count} {digest}",
    )

    refused = [(f[2], f[3]) for f in split if f[:2] == ["wildcard", "refused"]]
    wanted_refusals = refusals()
    _exactly("refusals", tuple(name for name, _ in wanted_refusals), [name for name, _ in refused])
    _need([name for name, _ in refused] == [name for name, _ in wanted_refusals], "wildcard refusals are out of order")
    wrong = [f"{name}={cls} (expected {dict(wanted_refusals)[name]})" for name, cls in refused if cls != dict(wanted_refusals)[name]]
    _need(not wrong, f"wildcard refusal classes differ: {', '.join(wrong)}")

    defaults = [(f[2], f[3]) for f in split if f[:2] == ["wildcard", "default-refused"]]
    _need(defaults == [(name, "wildcard-keyexpr") for name, _ in DEFAULT_REFUSALS], f"wildcard default refusals are {defaults}")
    return len(done) + len(puts), len(refused) + len(defaults)


def _replaced(good: list[str], old: str, new: str) -> list[str]:
    _need(old in good, f"control: {old!r} is not in the honest transcript")
    return [new if line == old else line for line in good]


def transcript_mutations() -> list[tuple[str, list[str]]]:
    good = good_lines()
    out: list[tuple[str, list[str]]] = [
        ("an empty transcript", []),
        ("a line that is not a wildcard exam line", [*good, "subscribers ok declare-several-own-subscribers"]),
        ("an unrecognised kind of line", [*good, "wildcard dropped 1 2"]),
        ("a scenario line with an extra field", [*good[:-1], good[-1] + " extra"]),
        ("the first two scenarios swapped", [good[1], good[0], *good[2:]]),
    ]
    for index, line in enumerate(good):
        fields = line.split()
        out.append((f"the line {fields[1]} {fields[2]} missing", good[:index] + good[index + 1 :]))
    for line in good:
        fields = line.split()
        if fields[1] in ("ok", "refused", "default-refused", "put"):
            out.append((f"the line {fields[1]} {fields[2]} reported twice", [*good, line]))
    for name, cls in refusals():
        other = next(candidate for _, candidate in refusals() if candidate != cls)
        out.append((f"{name} refused as {other}", _replaced(good, f"wildcard refused {name} {cls}", f"wildcard refused {name} {other}")))
    for name, _ in DEFAULT_REFUSALS:
        out.append((f"default {name} refused as invalid-keyexpr", _replaced(good, f"wildcard default-refused {name} wildcard-keyexpr", f"wildcard default-refused {name} invalid-keyexpr")))
    for expression, key in PUTS:
        seen = verdict(expression, key)
        other = "undeclared-key" if seen == "sent" else "sent"
        out.append((f"the Put to {key} under {expression} reported {other}", _replaced(good, f"wildcard put {expression} {key} {seen}", f"wildcard put {expression} {key} {other}")))
    for label, n in HELD:
        out.append((f"{label}: {n + 1} subscriptions held", _replaced(good, f"wildcard held {label} {n}", f"wildcard held {label} {n + 1}")))
    for label, n in SENT:
        out.append((f"{label}: {n + 1} frames sent", _replaced(good, f"wildcard sent {label} {n}", f"wildcard sent {label} {n + 1}")))
    for name, hexed in FRAMES:
        flipped = hexed[:-1] + ("0" if hexed[-1] != "0" else "1")
        out.append((f"the frame {name} with its last digit changed", _replaced(good, f"wildcard frame {name} {hexed}", f"wildcard frame {name} {flipped}")))
        out.append((f"the frame {name} in capitals", _replaced(good, f"wildcard frame {name} {hexed}", f"wildcard frame {name} {hexed.upper()}")))
    count, digest = fragments()
    line = f"wildcard fragments {FRAGMENT_KEY} {count} {digest}"
    out.append(("one fragment more", _replaced(good, line, f"wildcard fragments {FRAGMENT_KEY} {count + 1} {digest}")))
    out.append(("a fragment digest with one digit changed", _replaced(good, line, line[:-1] + ("0" if digest[-1] != "0" else "1"))))
    return out


def transcript_controls() -> int:
    good = good_lines()
    cases, refused = judge(good)
    expected = (len(OK_SCENARIOS) + len(PUTS), len(refusals()) + len(DEFAULT_REFUSALS))
    _need((cases, refused) == expected, f"wildcard: the honest transcript is {cases} cases and {refused} refusals, not {expected}")
    count = 0
    for label, lines in transcript_mutations():
        if lines == good:
            raise WildcardError(f"control: {label} did not change the transcript")
        try:
            judge(lines)
        except WildcardError:
            count += 1
            continue
        raise WildcardError(f"control: the wildcard judge accepted {label}")
    return count


MATCHER_RULES = (
    "star_may_be_empty",
    "star_takes_many",
    "star_matches_verbatim",
    "double_needs_one",
    "double_takes_one",
    "double_matches_verbatim",
)


def matcher_controls() -> int:
    """The matcher is trusted only because a regular expression agrees with it; flip each rule and it must not."""
    pairs = zenoh_keyexpr.cross_check()
    _need(pairs > 0, "wildcard: the matcher cross-check compared nothing")
    count = 0
    for rule in MATCHER_RULES:
        try:
            zenoh_keyexpr.cross_check(lambda e, k, rule=rule: zenoh_keyexpr.includes(e, k, zenoh_keyexpr.Rules(**{rule: True})))
        except zenoh_keyexpr.KeyexprError:
            count += 1
            continue
        raise WildcardError(f"control: the matcher with {rule} was not refused by the regular expression")
    for label, expression, key in UPSTREAM_ACCEPTED:
        _need(zenoh_keyexpr.includes(expression, key), f"wildcard: upstream says {expression!r} includes {key!r} ({label}), the matcher does not")
    for label, expression, key in UPSTREAM_REFUSED:
        _need(not zenoh_keyexpr.includes(expression, key), f"wildcard: upstream says {expression!r} does not include {key!r} ({label}), the matcher does")
    return count


# Inclusions from eclipse-zenoh 1.0.0 `commons/zenoh-keyexpr/src/key_expr/tests.rs`, those that hold no `$*`.
UPSTREAM_ACCEPTED = (
    ("one star", "*", "abc"),
    ("star chunks", "a/*/c/*/e", "a/b/c/d/e"),
    ("double includes one chunk", "**", "abc"),
    ("double includes many", "**", "a/b/c"),
    ("double includes none after text", "ab/**", "ab"),
    ("double before text", "**/xyz", "a/b/xyz/d/e/f/xyz"),
    ("double inside", "a/**/c/**/e", "a/b/b/b/c/d/d/d/e"),
    ("double inside, none", "a/**/c/**/e", "a/c/e"),
    ("double and star", "a/**/c/*/e/*", "a/b/b/b/c/d/d/c/d/e/f"),
    ("star after prefix", "x/*", "x/abc"),
    ("verbatim exact", "@a/**/c/**/e", "@a/b/b/b/c/d/d/d/e"),
    ("verbatim between doubles", "@a/**/@b", "@a/@b"),
    ("verbatim then double", "@a/@b/**", "@a/@b"),
    ("verbatim then double, none", "@a/**", "@a"),
)
UPSTREAM_REFUSED = (
    ("star needs a chunk", "ab/*", "ab"),
    ("star is one chunk", "a/*/c/*/e", "a/c/e"),
    ("star is one chunk, many", "a/*/c/*/e", "a/b/c/d/x/e"),
    ("double and star, too many", "a/**/c/*/e/*", "a/b/b/b/c/d/d/c/d/d/e/f"),
    ("prefix is not a suffix", "x/abc", "abc"),
    ("star is not a suffix", "x/*", "abc"),
    ("star is not many", "*", "x/abc"),
    ("star does not match verbatim", "@a/*", "@a/@b"),
    ("double does not match verbatim", "@a/**", "@a/@b"),
    ("verbatim is not a wildcard", "@a/**", "@a/b/@c"),
)


def reference_agrees() -> None:
    """Names are distinct, and every Put pair is one the exam's keys and expressions keep apart."""
    _need(len({name for name, _ in refusals()}) == len(refusals()), "a refusal name is used twice")
    _need(len({name for name, _ in DEFAULT_REFUSALS}) == len(DEFAULT_REFUSALS), "a default refusal name is used twice")
    _need(len(set(PUTS)) == len(PUTS), "a Put pair is used twice")
    _need(len({name for name, _ in FRAMES}) == len(FRAMES), "a frame name is used twice")
    _need(len({hexed for _, hexed in FRAMES}) == len(FRAMES), "two frames are the same bytes")
    verdicts = {verdict(expression, key) for expression, key in PUTS}
    _need(verdicts == {"sent", "undeclared-key"}, "the Put pairs do not hold both a sent and a refused Put")
    for expression, _ in PUTS:
        _need(zenoh_keyexpr.refusal_class(expression, wildcards=True, key_max=KEY_MAX) is None, f"the Put expression {expression!r} is one the decoder refuses")


def reference_controls() -> int:
    """Each guard of `reference_agrees`, tripped in turn."""
    saved = (PUTS, FRAMES, DEFAULT_REFUSALS)
    count = 0
    try:
        for label, change, reason in (
            ("a Put pair used twice", {"PUTS": (PUTS[0], PUTS[0], *PUTS[2:])}, "a Put pair is used twice"),
            ("a frame name used twice", {"FRAMES": (FRAMES[0], FRAMES[0], *FRAMES[2:])}, "a frame name is used twice"),
            ("two frames of the same bytes", {"FRAMES": (FRAMES[0], (FRAMES[1][0], FRAMES[0][1]), *FRAMES[2:])}, "two frames are the same bytes"),
            ("a default refusal name used twice", {"DEFAULT_REFUSALS": (DEFAULT_REFUSALS[0], DEFAULT_REFUSALS[0], *DEFAULT_REFUSALS[2:])}, "a default refusal name is used twice"),
            ("only Puts the session sends", {"PUTS": (PUTS[0],)}, "the Put pairs do not hold both"),
            ("a Put expression the decoder refuses", {"PUTS": (*PUTS, ("a/$*", "a/b"))}, "is one the decoder refuses"),
        ):
            globals().update(change)
            try:
                reference_agrees()
            except WildcardError as error:
                _need(reason in str(error), f"control: {label} was refused for another reason: {error}")
                count += 1
                continue
            finally:
                globals().update(PUTS=saved[0], FRAMES=saved[1], DEFAULT_REFUSALS=saved[2])
            raise WildcardError(f"control: the reference check accepted {label}")
    finally:
        globals().update(PUTS=saved[0], FRAMES=saved[1], DEFAULT_REFUSALS=saved[2])
    return count


def all_controls() -> int:
    reference_agrees()
    return transcript_controls() + matcher_controls() + reference_controls()


# What the item fixes, held here as well so the gate stays correct after the item closes. Both are exact.
# The cases are 9 scenarios and 30 Puts, and the refusals are 29 by class and 3 of the default parameters.
PINNED_CASES = 71
PINNED_CONTROLS = 248

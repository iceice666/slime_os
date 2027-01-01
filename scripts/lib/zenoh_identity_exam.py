"""Judge that the identity of the Zenoh service comes from the generation's manifest.

The zenoh id (eight bytes of `0xb2`), the lease (`node::LEASE_MS`) and the peer the service dials (`node::ENDPOINT` and `node::PORT`) are
constants of the service's `main.rs`. `zenoh-service-identity` adds an optional `zenohIdentity` record, `zid` and `leaseMs`, to the
service instance of the generation manifest and the system spec. The peer is not a new field: the manifest already declares the
address and the port as the `networkDestinations` row of the `zenoh-service` holder, and the builder reads that row, so the peer is
declared once. The image builder exports `SLIME_ZENOH_ZID`, `SLIME_ZENOH_LEASE`, `SLIME_ZENOH_PEER` and `SLIME_ZENOH_PORT`, and
`main.rs` reads them. The cookie of `Config` is a listener's and the service is a connector, so it stays a constant.

Two kinds of case, as in `zenoh_figures_exam`. The declarations are read as facts, and a fact shows that code exists and not what it
does. The builder function is therefore run on synthetic manifests, and a Rust test of the library prints what the parsers of the
zenoh id and the address make of several texts, which the exam writes again. The facts fail on the files as they were.

What this exam does not judge: a boot with another identity, and that a zenoh id is unique on a network. The judge is trusted only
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
LIB = "components/lib/src/lib.rs"
IDENTITY = "components/lib/src/zenoh_identity.rs"
SPEC_PY = "scripts/lib/system_spec.py"
MANIFEST_SCHEMA = "contracts/generation-manifest/v1/schema.zt"
SPEC_SCHEMA = "contracts/system-spec/v1/schema.zt"
ITEM = ROOT / ".tasks" / "items" / "zenoh-service-identity.zt"

RECORD = "{name} :: type {{\n  zid : Text;\n  leaseMs : Int;\n}};"

FACTS: tuple[facts.Fact, ...] = (
    ("builder-exports-zid", BUILDER, r'^\s*texts\["SLIME_ZENOH_ZID"\] = identity\.get\("zid"\)$', '        texts["SLIME_ZENOH_ZID"] = identity.get("zid")'),
    ("builder-exports-lease", BUILDER, r'^\s*counts\["SLIME_ZENOH_LEASE"\] = identity\.get\("leaseMs"\)$',
     '        counts["SLIME_ZENOH_LEASE"] = identity.get("leaseMs")'),
    ("builder-exports-peer", BUILDER, r'^\s*texts\["SLIME_ZENOH_PEER"\] = rows\[0\]\.get\("address"\)$',
     '        texts["SLIME_ZENOH_PEER"] = rows[0].get("address")'),
    ("builder-exports-port", BUILDER, r'^\s*counts\["SLIME_ZENOH_PORT"\] = rows\[0\]\.get\("port"\)$',
     '        counts["SLIME_ZENOH_PORT"] = rows[0].get("port")'),
    ("knob-zid", KNOBS, r'^    "SLIME_ZENOH_ZID",$', '    "SLIME_ZENOH_ZID",'),
    ("knob-lease", KNOBS, r'^    "SLIME_ZENOH_LEASE",$', '    "SLIME_ZENOH_LEASE",'),
    ("knob-peer", KNOBS, r'^    "SLIME_ZENOH_PEER",$', '    "SLIME_ZENOH_PEER",'),
    ("knob-port", KNOBS, r'^    "SLIME_ZENOH_PORT",$', '    "SLIME_ZENOH_PORT",'),
    ("main-zid", MAIN, r'^const ZID: Zid = match option_env!\("SLIME_ZENOH_ZID"\) \{\n    Some\(text\) => zid\(text\),\n    None => DEFAULT_ZID,\n\};$',
     'const ZID: Zid = match option_env!("SLIME_ZENOH_ZID") {\n    Some(text) => zid(text),\n    None => DEFAULT_ZID,\n};'),
    ("main-lease", MAIN, r'^const LEASE_MS: u64 = count\(option_env!\("SLIME_ZENOH_LEASE"\), node::LEASE_MS as usize\) as u64;$',
     'const LEASE_MS: u64 = count(option_env!("SLIME_ZENOH_LEASE"), node::LEASE_MS as usize) as u64;'),
    ("main-peer", MAIN, r'^const PEER: \[u8; 4\] = match option_env!\("SLIME_ZENOH_PEER"\) \{\n    Some\(text\) => ipv4\(text\),\n    None => node::ENDPOINT,\n\};$',
     'const PEER: [u8; 4] = match option_env!("SLIME_ZENOH_PEER") {\n    Some(text) => ipv4(text),\n    None => node::ENDPOINT,\n};'),
    ("main-port", MAIN, r'^const PEER_PORT: usize = count\(option_env!\("SLIME_ZENOH_PORT"\), node::PORT as usize\);$',
     'const PEER_PORT: usize = count(option_env!("SLIME_ZENOH_PORT"), node::PORT as usize);'),
    ("main-port-is-the-peer-port", MAIN,
     r'^const PORT: u16 = \{\n    assert!\(PEER_PORT <= 65535, "a port is at most 65535"\);\n    PEER_PORT as u16\n\};$',
     'const PORT: u16 = {\n    assert!(PEER_PORT <= 65535, "a port is at most 65535");\n    PEER_PORT as u16\n};'),
    ("main-zid-local-is-the-zid", MAIN, r"^    let zid = ZID;$", "    let zid = ZID;"),
    ("main-config-zid", MAIN, r"^\s*zid: zid\.as_slice\(\),$", "        zid: zid.as_slice(),"),
    ("main-config-lease", MAIN, r"^\s*lease_ms: LEASE_MS,$", "        lease_ms: LEASE_MS,"),
    ("main-dials-the-peer", MAIN, r"\.connect_ipv4\(PEER, PORT\)", "            .connect_ipv4(PEER, PORT)"),
    ("lib-exports-identity", LIB, r"^pub mod zenoh_identity;$", "pub mod zenoh_identity;"),
    ("identity-default-zid", IDENTITY, r"^pub const DEFAULT_ZID: Zid = Zid \{$", "pub const DEFAULT_ZID: Zid = Zid {"),
    ("identity-zid-fn", IDENTITY, r"^pub const fn zid\(text: &str\) -> Zid \{$", "pub const fn zid(text: &str) -> Zid {"),
    ("identity-ipv4-fn", IDENTITY, r"^pub const fn ipv4\(text: &str\) -> \[u8; 4\] \{$", "pub const fn ipv4(text: &str) -> [u8; 4] {"),
    ("manifest-identity-field", MANIFEST_SCHEMA, r"^  zenohIdentity\? : ZenohIdentityEntry;$", "  zenohIdentity? : ZenohIdentityEntry;"),
    ("spec-identity-field", SPEC_SCHEMA, r"^  zenohIdentity\? : SystemZenohIdentity;$", "  zenohIdentity? : SystemZenohIdentity;"),
    ("manifest-identity-record", MANIFEST_SCHEMA, rf"^{re.escape(RECORD.format(name='ZenohIdentityEntry'))}$",
     RECORD.format(name="ZenohIdentityEntry")),
    ("spec-identity-record", SPEC_SCHEMA, rf"^{re.escape(RECORD.format(name='SystemZenohIdentity'))}$", RECORD.format(name="SystemZenohIdentity")),
    ("spec-carries-identity", SPEC_PY, r'"zenohLimits", "zenohLink", "zenohIdentity"\):',
     '        for field in ("priority", "extraThreads", "workerPriority", "zenohLimits", "zenohLink", "zenohIdentity"):'),
    ("spec-refuses-stray-identity", SPEC_PY, r'_fail\("zenohIdentity: only the zenoh-service instance announces an identity"\)',
     '        _fail("zenohIdentity: only the zenoh-service instance announces an identity")'),
)
# The constants of the old service are gone: each value is the manifest's, with the same value as its default.
ABSENT: tuple[facts.Fact, ...] = (
    ("zid-literal", MAIN, r"^\s*zid: &\[0xb2; 8\],$", "        zid: &[0xb2; 8],"),
    ("lease-constant", MAIN, r"^\s*lease_ms: node::LEASE_MS,$", "        lease_ms: node::LEASE_MS,"),
    ("dials-the-constants", MAIN, r"\.connect_ipv4\(node::ENDPOINT, node::PORT\)", "            .connect_ipv4(node::ENDPOINT, node::PORT)"),
)

# The text each parser of the library makes of each input, run by a Rust test. The exam writes the expectation again: a zenoh id is the
# bytes of its hexadecimal, an address is its four decimal parts.
TEST = "zenoh_identity::the_identity_parsers_read_their_text"
ZID_TEXTS = ("b2", "00ff10", "0123456789abcdef", "0123456789abcdef0123456789abcdef")
IPV4_TEXTS = ("127.0.0.1", "10.0.2.15", "0.0.0.0", "255.255.255.255")
DEFAULT_ZID_HEX = "b2" * 8


def good_lines() -> list[str]:
    lines = [f"default {DEFAULT_ZID_HEX}"]
    lines += [f"zid {text} {len(text) // 2} {text}" for text in ZID_TEXTS]
    lines += [f"ipv4 {text} {text}" for text in IPV4_TEXTS]
    return lines


KNOBS_OUT = ("SLIME_ZENOH_ZID", "SLIME_ZENOH_LEASE", "SLIME_ZENOH_PEER", "SLIME_ZENOH_PORT")
ROW = {"holder": "zenoh-service", "transport": "tcp", "addressKind": "ipv4", "address": "10.0.2.15", "port": 7448}


def _manifest(identity: object = "default", rows: object = "default", instance: str = "zenoh-service") -> dict:
    entry: dict = {"name": instance, "zenohLimits": {"holders": 4, "sampleBytes": 12}}
    if identity == "default":
        identity = {"zid": "0a0b0c", "leaseMs": 5000}
    if identity is not None:
        entry["zenohIdentity"] = identity
    manifest: dict = {"instances": [entry], "zenohGrants": [{} for _ in range(6)]}
    if rows == "default":
        rows = [ROW]
    if rows is not None:
        manifest["networkDestinations"] = rows
    return manifest


FOREIGN = {**ROW, "holder": "zenoh-peer", "address": "10.9.9.9", "port": 7001}
# A destination row that is not the service's own tcp ipv4 row exports no peer.
NO_PEER = (
    ("only a row of another holder", [FOREIGN]),
    ("only a udp row", [{**ROW, "transport": "udp"}]),
    ("only a row that is not ipv4", [{**ROW, "addressKind": "ipv6"}]),
)
PEER_KNOBS = ("SLIME_ZENOH_PEER", "SLIME_ZENOH_PORT")
CHECK_FUNCTION_CASES = 3 + 1 + len(NO_PEER)

EXPORTED = {"SLIME_ZENOH_ZID": "0a0b0c", "SLIME_ZENOH_LEASE": "5000", "SLIME_ZENOH_PEER": "10.0.2.15", "SLIME_ZENOH_PORT": "7448"}
# Each malformed declaration and the text its refusal carries.
MALFORMED = (
    ("a lease of zero", _manifest({"zid": "0a", "leaseMs": 0}), "positive integer"),
    ("a lease that is text", _manifest({"zid": "0a", "leaseMs": "2000"}), "positive integer"),
    ("a zenoh id in capitals", _manifest({"zid": "0A0B", "leaseMs": 2000}), "lowercase hexadecimal"),
    ("a zenoh id of an odd count of digits", _manifest({"zid": "abc", "leaseMs": 2000}), "lowercase hexadecimal"),
    ("a zenoh id of 17 bytes", _manifest({"zid": "ab" * 17, "leaseMs": 2000}), "lowercase hexadecimal"),
    ("an empty zenoh id", _manifest({"zid": "", "leaseMs": 2000}), "lowercase hexadecimal"),
    ("an address of three parts", _manifest(rows=[{**ROW, "address": "10.0.2"}]), "dotted-decimal"),
    ("an address part above 255", _manifest(rows=[{**ROW, "address": "10.0.2.256"}]), "dotted-decimal"),
    ("a port of zero", _manifest(rows=[{**ROW, "port": 0}]), "positive integer"),
    ("a port that is text", _manifest(rows=[{**ROW, "port": "7448"}]), "positive integer"),
    ("a lease that is a boolean", _manifest({"zid": "0a", "leaseMs": True}), "positive integer"),
    ("a lease that is missing", _manifest({"zid": "0a"}), "positive integer"),
    ("two destinations for the service", _manifest(rows=[ROW, {**ROW, "port": 7449}]), "SLIME_ZENOH_PEER"),
)
CASES = len(FACTS) + len(ABSENT) + CHECK_FUNCTION_CASES + len(MALFORMED) + len(good_lines())
# The facts and the old constants put back, three transcripts, two functions that are wrong in either direction, a function whose refusal
# carries no text, and two functions that do not select the service's own row.
CONTROLS = len(FACTS) + len(ABSENT) + 3 + 2 + 1 + 2


class IdentityError(Exception):
    pass


def read_file(path: str) -> str:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except OSError as error:
        raise IdentityError(f"{path} cannot be read: {error}") from error


def check_facts(read=read_file) -> int:
    try:
        held = facts.check(FACTS, read)
    except facts.FactsError as error:
        raise IdentityError(str(error)) from error
    for name, path, pattern, _example in ABSENT:
        if re.search(pattern, read(path), re.MULTILINE) is not None:
            raise IdentityError(f"{name}: {path} still matches {pattern}")
    return held + len(ABSENT)


def _function(builder=None):
    if builder is None:
        spec = importlib.util.spec_from_file_location("identity_image_builder", ROOT / BUILDER)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
    function = getattr(builder, "zenoh_environment", None)
    if function is None:
        raise IdentityError(f"{BUILDER} has no zenoh_environment")
    return function


def _model(keep):
    """A builder written again from the requirement, with the row selection as an argument. The exam judges a function that selects
    the wrong rows by running it, and not by wrapping the real builder, which a planning branch does not have yet."""
    def function(manifest: dict) -> dict:
        instance = next((entry for entry in manifest.get("instances") or [] if entry.get("name") == "zenoh-service"), None)
        if instance is None or not isinstance(instance.get("zenohLimits"), dict):
            return {}
        out: dict = {}
        identity = instance.get("zenohIdentity")
        if isinstance(identity, dict):
            out["SLIME_ZENOH_ZID"] = identity["zid"]
            out["SLIME_ZENOH_LEASE"] = str(identity["leaseMs"])
        rows = [row for row in manifest.get("networkDestinations") or [] if keep(row)]
        if len(rows) > 1:
            raise SystemExit("SLIME_ZENOH_PEER: two rows")
        if rows:
            out["SLIME_ZENOH_PEER"] = rows[0]["address"]
            out["SLIME_ZENOH_PORT"] = str(rows[0]["port"])
        return out
    return function


def _accepted(function, manifest: dict) -> dict:
    """What the builder exports for a manifest it must accept. A refusal is a defect of the builder, judged here as the exam's."""
    try:
        return function(manifest)
    except SystemExit as error:
        raise IdentityError(f"the builder refused a manifest it must accept: {error}") from error


def check_function(function=None) -> int:
    """A declared identity and the service's destination row are exported. A row of another holder beside it changes nothing. A row of
    another holder, a udp row and a row that is not ipv4 export no peer. A service with no identity exports neither of its two knobs, a
    service with no destination row exports neither of the peer's, and a manifest without the service exports nothing."""
    function = function or _function()
    got = {knob: value for knob, value in _accepted(function, _manifest()).items() if knob in KNOBS_OUT}
    if got != EXPORTED:
        raise IdentityError(f"the builder exported {got!r} for a declared identity, expected {EXPORTED!r}")
    peer = {knob: value for knob, value in _accepted(function, _manifest(rows=[FOREIGN, ROW])).items() if knob in PEER_KNOBS}
    if peer != {knob: EXPORTED[knob] for knob in PEER_KNOBS}:
        raise IdentityError(f"a row of another holder beside the service's changed the peer to {peer!r}")
    for name, rows in NO_PEER:
        exported = [knob for knob in _accepted(function, _manifest(rows=rows)) if knob in PEER_KNOBS]
        if exported:
            raise IdentityError(f"{name} exported {exported!r}")
    bare = _accepted(function, _manifest(identity=None, rows=None))
    if any(knob in bare for knob in KNOBS_OUT):
        raise IdentityError("a service that declares no identity and no destination exported a knob")
    if _accepted(function, _manifest(instance="other")):
        raise IdentityError("a manifest without the service exported a knob")
    return CHECK_FUNCTION_CASES


def refusals(function=None) -> int:
    """Each malformed declaration is refused with the text that names what is wrong. A function that accepts one fails the exam."""
    function = function or _function()
    for name, manifest, text in MALFORMED:
        try:
            function(manifest)
        except SystemExit as error:
            if text not in str(error):
                raise IdentityError(f"{name}: refused with {error}, expected the text {text!r}") from error
            continue
        raise IdentityError(f"{name}: the builder accepted a manifest it must refuse")
    return len(MALFORMED)


def judge_parsers(lines: list[str]) -> int:
    """The lines the test of the library printed: the default id, and what each parser made of each text."""
    want = good_lines()
    if len(lines) != len(want):
        raise IdentityError(f"identity: the test printed {len(lines)} lines, the exam requires {len(want)}")
    for index, (line, expected) in enumerate(zip(lines, want, strict=True)):
        if line != expected:
            raise IdentityError(f"identity: line {index} is {line!r}, the exam requires {expected!r}")
    return len(want)


def check_all() -> int:
    """The declarations and the builder function. The test of the library is run by the slice, which passes its lines to
    `judge_parsers`."""
    return check_facts() + check_function() + refusals()


def controls() -> int:
    """Each declaration removed in turn is refused by name, each old constant put back is refused by name, a transcript that is wrong
    in three ways is refused, and a function that is wrong in either direction is refused."""
    try:
        refused = facts.controls(FACTS)
    except facts.FactsError as error:
        raise IdentityError(str(error)) from error
    corpus = facts.honest_corpus(FACTS)
    for name, path, pattern, example in ABSENT:
        if re.search(pattern, example, re.MULTILINE) is None:
            raise IdentityError(f"{name}: its example does not match its own pattern")
        put_back = {**corpus, path: corpus.get(path, "") + example + "\n"}
        try:
            check_facts(lambda p, put_back=put_back: put_back.get(p, ""))
        except IdentityError as error:
            if not str(error).startswith(f"{name}:"):
                raise IdentityError(f"{name}: refused at the wrong fact: {error}") from error
            refused += 1
            continue
        raise IdentityError(f"control: the exam accepted {name} put back")
    # The reference model, with the selection the requirement states, has to pass the function case, or the two controls below refuse for
    # a reason that is not the selection.
    check_function(_model(lambda row: row["holder"] == "zenoh-service" and row["transport"] == "tcp" and row["addressKind"] == "ipv4"))
    good = good_lines()
    for label, lines in (
        ("a zenoh id parser that drops its last byte", [line if not line.startswith("zid ") else line.rsplit(" ", 1)[0] + " " + line.rsplit(" ", 1)[1][:-2] for line in good]),
        ("an address parser that reverses its parts", [line if not line.startswith("ipv4 ") else f"{line.split()[0]} {line.split()[1]} {'.'.join(reversed(line.split()[1].split('.')))}" for line in good]),
        ("a transcript with a line missing", good[:-1]),
    ):
        try:
            judge_parsers(lines)
        except IdentityError:
            refused += 1
            continue
        raise IdentityError(f"control: the exam accepted {label}")
    def refuses_without_text(manifest: dict) -> dict:
        raise SystemExit("refused")

    for label, wrong, check in (
        ("a function that exports no identity", lambda manifest: {}, check_function),
        ("a function that accepts every manifest", lambda manifest: dict(EXPORTED), refusals),
        ("a function whose refusal names nothing", refuses_without_text, refusals),
        ("a function that does not select the service's own rows", _model(lambda row: row["transport"] == "tcp" and row["addressKind"] == "ipv4"), check_function),
        ("a function that does not read the transport or the address kind", _model(lambda row: row["holder"] == "zenoh-service"), check_function),
    ):
        try:
            check(wrong)
        except IdentityError:
            refused += 1
            continue
        raise IdentityError(f"control: the exam accepted {label}")
    return refused


def item_pins() -> tuple[int, int]:
    """The case and control counts the item's acceptance fixes for this target, or (0, 0) when the item is not in `.tasks/items`."""
    if not ITEM.is_file():
        return 0, 0
    block = re.search(r'h\.observedWhere "zenoh_service_identity_check" \{(.*?)\};', ITEM.read_text(encoding="utf-8"), re.S)
    if block is None:
        return 0, 0
    cases = re.search(r'h\.count "casesObserved" (\d+)', block.group(1))
    refused = re.search(r'h\.count "negativeControlsRefused" (\d+)', block.group(1))
    return (int(cases.group(1)) if cases else 0, int(refused.group(1)) if refused else 0)

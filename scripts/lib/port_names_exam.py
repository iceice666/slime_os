"""Judge the composition whose two instances of one image reach their own grants by port name.

The composition `sel4-port-names` runs `port-probe` as the instances `left` and `right`, and `port-witness` as `witness`. The
slots of `left` and `right` differ for each port they share, so a lookup that answers one instance with the slot of the other
reaches the wrong endpoint, and the witness does not report the message. The grant `left-standby` belongs to `right`, so a lookup
that leaves the caller's own bindings resolves `port:standby` for `left`.

The judge reads three records. The manifest states which grant each instance holds, and the root's staging lines must agree with
it. The source of the probe states which names it can ask for. The transcript holds the endpoint each message arrived on, as the
witness reports it, and one line of the root for each name it did not resolve.

The judge reads these records and nothing else, so a saved bundle replays it (`contracts/exam-replay/v1`).
"""

from __future__ import annotations

import copy
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass

TARGET = "sel4_port_names_check"
MANIFEST = "contracts/generation-manifest/v1/compositions/sel4-port-names.zti"
SOURCES = "components/testkit/port-probe/src"
PROBE = "port-probe"
WITNESS = "port-witness"
INSTANCES = {"init": "init", "left": PROBE, "right": PROBE, "witness": WITNESS}
# Each grant as (source, target). Each instance binds the grants it is an end of.
GRANTS = {
    "left-echo": ("left", "witness"),
    "left-standby": ("right", "witness"),
    "left-reply": ("witness", "left"),
    "right-aux": ("right", "witness"),
    "right-echo": ("right", "witness"),
    "right-reply": ("witness", "right"),
}
# The names the probe asks for beside `port:echo` and `port:reply`, by the word that reports each. No two of the nine have one
# length, so the length that the root prints tells which name it refused.
ASKED = {
    "aux": "port:aux",
    "standby": "port:standby",
    "full": "port:left-echo",
    "short": "port:ec",
    "long": "port:echo-two",
    "hyphen": "port:-reply",
    "empty": "port:",
}
# What resolves among them, by instance.
BOUND = {"left": (), "right": ("aux",)}
WITNESS_ASKED = "port:echo"
# Each line of the witness, in order.
WITNESSED = ["left-echo carried echo", "right-echo carried echo", "right-aux carried aux", "complete"]

TERMINAL = re.compile(r"SLIME_GRAPH HEALTHY generation=(\d+) required=(\d+) live=(\d+) completed=(\d+) failed=(\d+)")
FAILURES = (
    "SLIME_ROOT FATAL",
    "SLIME_GRAPH FAIL",
    "SLIME_GRAPH component fault",
    "[port-probe] fail:",
    "[port-witness] fail:",
    "Caught cap fault",
    "Caught vm fault",
    "Caught user exception",
    "panicked at ",
    "aborted at ",
    "Attempted to invoke",
)
FAILURE = re.compile("|".join([*map(re.escape, FAILURES), r"SLIME_GRAPH component exit .*status=-?[1-9]"]))
STAGED = re.compile(r"SLIME_GRAPH staged task=\d+ instance=(\S+) executable=(\S+) grants=\d+ bindings=(\d+) ")
UNRESOLVED = re.compile(r"SLIME_GRAPH binding unresolved task=\d+ instance=(\d+) len=(\d+)")
WITNESS_LINE = re.compile(r"\[port-witness\] (.*)")
PROBE_LINE = re.compile(r"\[port-probe\] (.*)")
# What can put a name in the probe and out of the reach of a text scan.
INDIRECT = re.compile(r"\bmod\b|\binclude|\bconcat|\\[^n]")
NAME_SPACE = re.compile(r'"([a-z0-9-]+:[^"]*)"')
INSTANCE = re.compile(f'"({"|".join(INSTANCES)})"')
GRANT = re.compile(f"(?:port:)?(?:{'|'.join(GRANTS)})")


class PortNamesError(Exception):
    """A record that does not show what the item requires."""


@dataclass
class Records:
    manifest: dict
    sources: dict[str, str]
    lines: list[str]


# A fact is the rule it belongs to, whether it holds, and what was seen.
Fact = tuple[str, bool, str]


def slots(holder: str) -> dict[str, int]:
    """Each grant's slot in `holder`: the builder gives unpinned bindings the free slots from 0 in grant-name order."""
    return {name: slot for slot, name in enumerate(sorted(name for name, ends in GRANTS.items() if holder in ends))}


def report(name: str) -> str:
    held = slots(name)
    answers = (f"{word}={'bound' if word in BOUND[name] else 'refused'}" for word in ASKED)
    return f"named {name} echo={held[f'{name}-echo']} reply={held[f'{name}-reply']} {' '.join(answers)}"


def composition_facts(manifest: dict) -> Iterator[Fact]:
    """The composition states the case: one image, two instances, and a grant named for one that the other holds."""
    instances = {entry["name"]: entry["executable"] for entry in manifest["instances"]}
    yield "instances", instances == INSTANCES, f"the instances are {instances}"
    grants = {entry["name"]: (entry["source"], entry["target"]) for entry in manifest["grants"]}
    yield "grants", grants == GRANTS, f"the grants are {grants}"
    for entry in manifest["instances"]:
        name, bindings = entry["name"], entry.get("bindings", [])
        held = sorted(binding["grant"] for binding in bindings)
        yield "bindings", held == sorted(slots(name)), f"{name} binds {held}"
        yield "pins", not any("slot" in binding for binding in bindings), f"{name} pins a slot"


def source_facts(sources: dict[str, str]) -> Iterator[Fact]:
    """The probe's one file holds the port names it asks for, and no other name. Comments count as text."""
    yield "one-file", list(sources) == ["main.rs"], f"the probe's source files are {sorted(sources)}"
    text = sources["main.rs"]
    indirect = INDIRECT.search(text)
    yield "indirect", indirect is None, f"the probe's source holds {indirect and indirect.group()!r}"
    named, wanted = set(NAME_SPACE.findall(text)), {"port:echo", "port:reply", *ASKED.values()}
    yield "ports", named == wanted, f"the probe's source names {sorted(named)}"
    grants = set(GRANT.findall(text)) - {ASKED["full"]}
    yield "grant-names", not grants, f"the probe's source holds the grant names {sorted(grants)}"
    yield "instance-names", not INSTANCE.search(text), "the probe's source holds the name of an instance"


def boot_facts(manifest: dict, lines: list[str]) -> Iterator[Fact]:
    """The boot shows each port reach its own grant, and no other name resolve."""
    failure = next((line for line in lines if FAILURE.search(line)), None)
    yield "failure", failure is None, f"{failure!r}"
    terminal = [tuple(map(int, match.groups())) for line in lines if (match := TERMINAL.search(line))]
    yield "terminal", terminal == [(manifest["generation"], 4, 0, 4, 0)], f"the terminal lines hold {terminal}"

    staged = sorted(match.groups() for line in lines if (match := STAGED.search(line)))
    wanted = sorted((entry["name"], entry["executable"], str(len(entry.get("bindings", [])))) for entry in manifest["instances"])
    yield "staged", staged == wanted, f"the root staged {staged}"

    witnessed = [match.group(1) for line in lines if (match := WITNESS_LINE.search(line))]
    yield "witness", witnessed == WITNESSED, f"the witness reported {witnessed}"

    order = [entry["name"] for entry in manifest["instances"]]
    refused = Counter(
        (order[int(match.group(1))] if int(match.group(1)) < len(order) else match.group(1), int(match.group(2)))
        for line in lines
        if (match := UNRESOLVED.search(line))
    )
    for name in INSTANCES:
        asked = [text for word, text in ASKED.items() if word not in BOUND[name]] if name in BOUND else []
        expected = Counter(map(len, [WITNESS_ASKED] if name == "witness" else asked))
        seen = Counter({length: count for (instance, length), count in refused.items() if instance == name})
        yield "refusals", seen == expected, f"the root refused {name} names of lengths {sorted(seen.elements())}"
    strangers = sorted(instance for instance, _ in refused if instance not in INSTANCES)
    yield "refusals", not strangers, f"the root refused a name to the instances {strangers}"

    reports = sorted(match.group(1) for line in lines if (match := PROBE_LINE.search(line)))
    expected_reports = sorted(map(report, BOUND))
    yield "reports", reports == expected_reports, f"the probes reported {reports}, expected {expected_reports}"


def _hold(facts: Iterator[Fact]) -> int:
    count = 0
    for rule, holds, seen in facts:
        if not holds:
            raise PortNamesError(f"{rule}: {seen}")
        count += 1
    return count


def judge_inputs(manifest: dict, sources: dict[str, str]) -> int:
    """Judge what a boot does not change, so a wrong composition fails before the build."""
    return _hold(composition_facts(manifest)) + _hold(source_facts(sources))


def judge(records: Records) -> int:
    """Return how many facts held. Each one that fails raises."""
    return judge_inputs(records.manifest, records.sources) + _hold(boot_facts(records.manifest, records.lines))


Mutation = Callable[[Records], None]
Control = tuple[str, str, Mutation]


def _find(lines: list[str], pattern: str) -> int:
    return next(index for index, line in enumerate(lines) if re.search(pattern, line))


def _replace(pattern: str, text: str) -> Mutation:
    def apply(records: Records) -> None:
        index = _find(records.lines, pattern)
        records.lines[index] = re.sub(pattern, text, records.lines[index])

    return apply


def _drop(pattern: str) -> Mutation:
    return lambda records: records.lines.pop(_find(records.lines, pattern)) and None


def _repeat(pattern: str) -> Mutation:
    return lambda records: records.lines.append(records.lines[_find(records.lines, pattern)])


def _add(line: str) -> Mutation:
    return lambda records: records.lines.append(line)


def _swap(first: str, second: str) -> Mutation:
    def apply(records: Records) -> None:
        a, b = _find(records.lines, first), _find(records.lines, second)
        records.lines[a], records.lines[b] = records.lines[b], records.lines[a]

    return apply


def _write(text: str, file: str = "main.rs") -> Mutation:
    return lambda records: records.sources.update({file: records.sources.get(file, "") + text + "\n"})


def _unname(port: str) -> Mutation:
    return lambda records: records.sources.update({"main.rs": records.sources["main.rs"].replace(f'"{port}"', '"none"')})


def _entry(manifest: dict, table: str, name: str) -> dict:
    return next(entry for entry in manifest[table] if entry["name"] == name)


def _set(table: str, entry: str, /, **fields: str) -> Mutation:
    return lambda records: _entry(records.manifest, table, entry).update(fields)


def _drop_instance(name: str) -> Mutation:
    return lambda records: records.manifest["instances"].remove(_entry(records.manifest, "instances", name))


def _bind(name: str, grant: str) -> Mutation:
    return lambda records: _entry(records.manifest, "instances", name)["bindings"].append({"grant": grant})


def _unbind(name: str) -> Mutation:
    return lambda records: _entry(records.manifest, "instances", name)["bindings"].pop() and None


def _pin(name: str) -> Mutation:
    return lambda records: _entry(records.manifest, "instances", name)["bindings"][0].update(slot=0)


def _generation(records: Records) -> None:
    records.manifest["generation"] += 1


def controls(manifest: dict) -> list[Control]:
    """Each corruption as (label, the rule that must refuse it, the change)."""
    index = {entry["name"]: position for position, entry in enumerate(manifest["instances"])}
    table: list[Control] = [
        ("one instance runs another image", "instances", _set("instances", "right", executable=WITNESS)),
        ("one instance is absent", "instances", _drop_instance("right")),
        ("the unshared grant is named for left", "grants", _set("grants", "right-aux", name="left-aux")),
        ("a reply grant is turned around", "grants", _set("grants", "left-reply", source="left", target="witness")),
        ("the standby grant belongs to left", "grants", _set("grants", "left-standby", source="left")),
        ("left binds the standby grant", "bindings", _bind("left", "left-standby")),
        ("right binds a grant of left", "bindings", _bind("right", "left-echo")),
        *((f"{name} pins a slot", "pins", _pin(name)) for name in ("left", "right", "witness")),
        *((f"{name} lacks a binding", "bindings", _unbind(name)) for name in ("left", "right", "witness")),
        ("the source has a second file", "one-file", _write('const N: &[u8] = b"left-echo";', "names.rs")),
        ("the source declares a module", "indirect", _write("mod names;")),
        ("the source includes a file", "indirect", _write('const N: &[u8] = include_bytes!("names");')),
        ("the source joins a name", "indirect", _write('const N: &str = concat!("left", "-echo");')),
        ("the source escapes a name", "indirect", _write('const N: &[u8] = b"\\x6ceft-echo";')),
        ("the source looks a capability up by kind", "ports", _write('const N: &[u8] = b"kind:endpoint+recv";')),
        *((f"the source does not ask for {text}", "ports", _unname(text)) for text in ("port:echo", "port:reply", *ASKED.values())),
        *((f"the source holds {grant}", "grant-names", _write(f'const N: &[u8] = b"{grant}";')) for grant in GRANTS),
        *((f"the source holds {name}", "instance-names", _write(f'const N: &[u8] = b"{name}";')) for name in INSTANCES),
        *((f"the boot prints {text!r}", "failure", _add(f"{text} here")) for text in FAILURES),
        ("a component exits with an error", "failure", _add("SLIME_GRAPH component exit task=2 status=1")),
        ("a component exits with a negative status", "failure", _add("SLIME_GRAPH component exit task=2 status=-4")),
        ("the graph does not end healthy", "terminal", _drop(TERMINAL.pattern)),
        ("the graph ends healthy twice", "terminal", _repeat(TERMINAL.pattern)),
        ("the manifest is of another generation", "terminal", _generation),
        ("an instance is not required", "terminal", _replace(r"(HEALTHY .*)required=4", r"\1required=3")),
        ("an instance stays live", "terminal", _replace(r"(HEALTHY .*)live=0", r"\1live=1")),
        ("an instance does not complete", "terminal", _replace(r"(HEALTHY .*)completed=4", r"\1completed=3")),
        ("an instance fails", "terminal", _replace(r"(HEALTHY .*)failed=0", r"\1failed=1")),
        ("the root stages right from another image", "staged", _replace(r"(instance=right executable=)\S+", rf"\1{WITNESS}")),
        ("the root stages one probe", "staged", _drop(r"staged task=\d+ instance=right ")),
        ("the root gives left one more binding", "staged", _replace(r"(staged .*instance=left .*bindings=)2", r"\g<1>3")),
        ("the message of right arrives on left", "witness", _replace(r"right-echo carried", "left-echo carried")),
        ("the witness hears right before left", "witness", _swap(r"left-echo carried", r"right-echo carried")),
        ("no message arrives on left", "witness", _drop(r"left-echo carried")),
        ("a message arrives on left twice", "witness", _repeat(r"left-echo carried")),
        ("no message arrives on the unshared port", "witness", _drop(r"right-aux carried")),
        ("the unshared port carries the echo", "witness", _replace(r"right-aux carried aux", "right-aux carried echo")),
        ("a message arrives on the standby grant", "witness", _add("[port-witness] left-standby carried echo")),
        ("the witness reports in other words", "witness", _add("[port-witness] left-echo received extra")),
        ("the witness does not complete", "witness", _drop(r"\[port-witness\] complete")),
        ("init is refused a name", "refusals", _add(f"SLIME_GRAPH binding unresolved task=0 instance={index['init']} len=9")),
        ("an unknown instance is refused a name", "refusals", _add("SLIME_GRAPH binding unresolved task=9 instance=9 len=9")),
        ("the witness is not refused a port", "refusals", _drop(rf"unresolved .*instance={index['witness']} len=9$")),
        ("right is refused its own port", "refusals", _add(f"SLIME_GRAPH binding unresolved task=2 instance={index['right']} len=8")),
        ("both probes are named left", "reports", _replace(r"named right", "named left")),
        ("one probe does not report", "reports", _drop(r"named right")),
        ("a probe reports twice", "reports", _repeat(r"named left")),
    ]
    for name, bound in BOUND.items():
        for word, text in ASKED.items():
            answer, other = ("bound", "refused") if word in bound else ("refused", "bound")
            table.append((f"{name} reports {text} as {other}", "reports", _replace(rf"(named {name} .*{word}=){answer}", rf"\1{other}")))
            if word not in bound:
                line = rf"unresolved .*instance={index[name]} len={len(text)}$"
                table.append((f"the root does not refuse {text} to {name}", "refusals", _drop(line)))
                table.append((f"the root refuses {text} to {name} twice", "refusals", _repeat(line)))
        other_name = next(entry for entry in BOUND if entry != name)
        for port in ("echo", "reply"):
            wrong = slots(other_name)[f"{other_name}-{port}"]
            change = _replace(rf"(named {name} .*?{port}=)\d+", rf"\g<1>{wrong}")
            table.append((f"{name} reports the {port} slot of {other_name}", "reports", change))
    return table


def run_controls(records: Records) -> int:
    """Refuse each corruption for the rule its label names. Returns how many were refused."""
    seen = [records]
    table = controls(records.manifest)
    for label, rule, mutate in table:
        changed = copy.deepcopy(records)
        mutate(changed)
        if changed in seen:
            raise PortNamesError(f"controls: {label!r} repeats the honest records or another control")
        seen.append(changed)
        try:
            judge(changed)
        except PortNamesError as error:
            refusal = str(error).split(":", 1)[0]
            if refusal != rule:
                raise PortNamesError(f"controls: {label!r} was refused by {refusal}, not {rule}") from error
        else:
            raise PortNamesError(f"controls: {label!r} was accepted")
    return len(table)

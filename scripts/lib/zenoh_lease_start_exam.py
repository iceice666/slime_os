"""Judge that the Zenoh service opens its link at the time its clock reads, not at zero.

A session's lease runs from the `now_ms` that `Link::open` receives. The service passed 0, a time before its own start, so a
connection that took longer than one lease to come up received CLOSE with reason 5 at the first reply. The component reads its
clock once when the link is built and opens the link with that time.

The files hold declarations that no transcript shows, so they are read as facts, as in `zenoh_link_v3_reader_exam`. A fact shows
that a declaration exists and not what the code does. The judge is trusted only after it refuses a file without each of them.
"""

from __future__ import annotations

import re

import zenoh_facts as facts
from harness import ROOT

MAIN = "components/services/zenoh-service/src/main.rs"

FACTS: tuple[facts.Fact, ...] = (
    ("open-at-the-clock", MAIN,
     r"^\s*let opened = clock\.millis\(monotonic_read\(\)\.unwrap_or_else\(\|_\| fail\(b\"clock read\"\)\)\);\n\s*link\.open\(handle, opened as u64\)",
     '    let opened = clock.millis(monotonic_read().unwrap_or_else(|_| fail(b"clock read")));\n    link.open(handle, opened as u64)'),
    ("open-is-checked", MAIN, r"^\s*\.unwrap_or_else\(\|_\| fail\(b\"link open\"\)\);$", '        .unwrap_or_else(|_| fail(b"link open"));'),
)
ABSENT = (("open-at-zero", MAIN, r"\blink\.open\(handle, 0\)", "    link.open(handle, 0).unwrap_or_else(|_| fail(b\"link open\"));"),)


class LeaseStartError(Exception):
    pass


def read_file(path: str) -> str:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except OSError as error:
        raise LeaseStartError(f"{path} cannot be read: {error}") from error


def check_facts() -> int:
    try:
        count = facts.check(FACTS, read_file)
    except facts.FactsError as error:
        raise LeaseStartError(str(error)) from error
    for name, path, pattern, _example in ABSENT:
        if re.search(pattern, read_file(path), re.MULTILINE) is not None:
            raise LeaseStartError(f"{name}: {path} still matches {pattern}")
    return count + len(ABSENT)


def controls() -> int:
    """Each fact removed in turn is refused by name, and each absent declaration is refused when it is present."""
    try:
        refused = facts.controls(FACTS)
    except facts.FactsError as error:
        raise LeaseStartError(str(error)) from error
    corpus = facts.honest_corpus(FACTS)
    for name, path, pattern, example in ABSENT:
        if re.search(pattern, example, re.MULTILINE) is None:
            raise LeaseStartError(f"{name}: its example does not match its own pattern")
        for fact_name, fact_path, fact_pattern, _fact_example in FACTS:
            if fact_path == path and re.search(fact_pattern, example, re.MULTILINE) is not None:
                raise LeaseStartError(f"{name}: its example also satisfies the fact {fact_name}")
        if re.search(pattern, corpus[path], re.MULTILINE) is not None:
            raise LeaseStartError(f"{name}: the honest file already matches it")
        refused += 1
    return refused

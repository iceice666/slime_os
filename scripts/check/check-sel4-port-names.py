#!/usr/bin/env python3
"""Boot `sel4-port-names` and judge that each port resolves for the instance that asks.

Two instances of one image ask the root for the same port names, and each must reach its own grants. The judge and its controls
are `scripts/lib/port_names_exam.py`. This file builds the image, boots it, and hands over the records.

With `--save` it keeps the records the judge reads. With `--replay` it judges saved records, and builds and boots nothing.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import devloop_observations  # noqa: E402
import exam_replay  # noqa: E402
import port_names_exam as exam  # noqa: E402
import zutai_cli  # noqa: E402
from closure_image import ClosureImageError, build as build_closure_image  # noqa: E402
from harness import sha256_file  # noqa: E402
from sel4_plane import run_plane  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CLOSURE = "sel4-port-names"
BOOT_TIMEOUT_SECONDS = 120
SERIAL_TAIL_LINES = 40


def fail(message: str) -> NoReturn:
    print(f"seL4 port names check: {message}", file=sys.stderr)
    raise SystemExit(1)


def read_manifest() -> dict:
    path = ROOT / exam.MANIFEST
    if not path.is_file():
        fail(f"{exam.MANIFEST} does not exist; the {CLOSURE} composition has not landed")
    decoded = subprocess.run([str(zutai_cli.binary()), "json", str(path)], cwd=ROOT, check=False, text=True, capture_output=True)
    if decoded.returncode != 0:
        fail(f"cannot decode {exam.MANIFEST}: {decoded.stderr.strip()}")
    return json.loads(decoded.stdout)


def boot() -> str:
    try:
        built = build_closure_image(CLOSURE)
    except ClosureImageError as error:
        fail(str(error))
    actual = sha256_file(built.image, fail)
    if actual != built.digest():
        fail(f"{built.image} SHA-256 is {actual}, but the build result records {built.digest()}")
    return run_plane(
        image=built.image,
        timeout=BOOT_TIMEOUT_SECONDS,
        terminal_condition=re.compile(f"{exam.TERMINAL.pattern}|{exam.FAILURE.pattern}"),
        fail=fail,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    bundle = parser.add_mutually_exclusive_group()
    bundle.add_argument("--save", type=Path, help="save the judge's records into this new directory")
    bundle.add_argument("--replay", type=Path, help="judge a saved bundle; builds and boots nothing")
    arguments = parser.parse_args()
    if Path.cwd().resolve() != ROOT:
        fail(f"run from repository root: {ROOT}")
    try:
        if arguments.replay is not None:
            files = exam_replay.load(arguments.replay, exam.TARGET)
            manifest = json.loads(files["manifest.json"])
            sources = json.loads(files["probe-sources.json"])
            transcript = files["serial.txt"].decode("utf-8")
        else:
            manifest = read_manifest()
            directory = ROOT / exam.SOURCES
            sources = {
                path.relative_to(directory).as_posix(): path.read_text(encoding="utf-8")
                for path in sorted(directory.rglob("*"))
                if path.is_file()
            }
            exam.judge_inputs(manifest, sources)
            transcript = boot()
        records = exam.Records(manifest, sources, [line.rstrip() for line in transcript.splitlines()])
        try:
            cases = exam.judge(records)
        except exam.PortNamesError:
            print("\n".join(transcript.splitlines()[-SERIAL_TAIL_LINES:]), file=sys.stderr)
            raise
        refused = exam.run_controls(records)
        if arguments.save is not None:
            saved = {
                "manifest.json": json.dumps(manifest, sort_keys=True).encode(),
                "probe-sources.json": json.dumps(sources, sort_keys=True).encode(),
                "serial.txt": transcript.encode(),
            }
            exam_replay.save(arguments.save, exam.TARGET, saved)
    except (exam.PortNamesError, exam_replay.ReplayError) as error:
        fail(str(error))
    if arguments.replay is None:
        devloop_observations.record(casesObserved=cases, negativeControlsRefused=refused)
    origin = "a boot" if arguments.replay is None else f"replayed {arguments.replay}"
    print(f"seL4 port names check ({origin}): cases={cases} controls-refused={refused}")


if __name__ == "__main__":
    main()

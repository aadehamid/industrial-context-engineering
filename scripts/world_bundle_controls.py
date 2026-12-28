"""Take one guard of the world-bundle reader away at a time and show that a named test notices.

Each control changes one text in a copy of the repository, never in the repository itself. The
named test must fail there by assertion and print the expected words. The change is then undone
in the copy, and the same test must pass.

    uv run python scripts/world_bundle_controls.py [--logs FOLDER]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
COPIED = ("src", "config", "pyproject.toml", "tests/__init__.py", "tests/test_world_bundle.py")
COPIED_FIXTURES = ("tests/fixtures/world_bundle",)
READER = "src/scada_harmonizer/world_bundle/consumer.py"
ADAPTER = "src/scada_harmonizer/world_bundle/ot_projection.py"
TESTS = "tests/test_world_bundle.py"


class Control(NamedTuple):
    name: str
    file: str
    old: str
    new: str
    test: str
    words: str


CONTROLS = (
    Control(
        "colliding-name-merged",
        READER,
        "return meanings.pop() if len(meanings) == 1 else UNRESOLVED",
        "return sorted(meanings)[0] if meanings else UNRESOLVED",
        "test_this_adapter_answers_every_shared_case",
        "TAG-06",
    ),
    Control(
        "retired-name-still-counts",
        READER,
        "if when < start or (end is not None and when >= end):",
        "if when < start:",
        "test_this_adapter_answers_every_shared_case",
        "TAG-04",
    ),
    Control(
        "near-name-accepted",
        ADAPTER,
        "rows = self._assertions.get((system, namespace, native_id), [])",
        "native_id = next((one for _, _, one in self._assertions if str(one).replace('.', '_') "
        "== str(native_id).replace('.', '_')), native_id)\n"
        "        rows = self._assertions.get((system, namespace, native_id), [])",
        "test_each_way_to_name_a_tag_gives_one_meaning_or_none",
        "PNT-7",
    ),
    Control(
        "wrong-factor-coerced",
        ADAPTER,
        "if type(scale_factor) not in (int, float) or scale_factor != factor:",
        "if type(scale_factor) not in (int, float):",
        "test_each_way_to_name_a_tag_gives_one_meaning_or_none",
        "PNT-4",
    ),
    Control(
        "changed-byte-accepted",
        READER,
        'if len(data) != entry["bytes"] or _sha256(data) != entry["sha256"]:',
        'if len(data) != entry["bytes"]:',
        "test_a_changed_bundle_is_refused[flip_a_byte]",
        "DID NOT RAISE",
    ),
    Control(
        "missing-file-accepted",
        READER,
        "    _complete(root, {*entries, MANIFEST})\n",
        "    entries = {path: one for path, one in entries.items() if (root / path).is_file()}\n",
        "test_a_changed_bundle_is_refused[drop_a_file]",
        "DID NOT RAISE",
    ),
    Control(
        "added-file-accepted",
        READER,
        "    if found != names:\n",
        "    if names - found:\n",
        "test_a_changed_bundle_is_refused[add_a_file]",
        "DID NOT RAISE",
    ),
    Control(
        "forbidden-word-accepted",
        READER,
        '        found = [*forbidden_tokens(path.encode("utf-8")), *forbidden_tokens(data)]\n',
        "        found = []\n",
        "test_a_forbidden_word_is_refused",
        "DID NOT RAISE",
    ),
    Control(
        "kept-back-months-opened",
        READER,
        "split in OPEN_SPLITS or (split == HOLDOUT and evaluation is True) for split",
        "split in (*OPEN_SPLITS, HOLDOUT) for split",
        "test_this_adapter_answers_every_shared_case",
        "SPL-02",
    ),
    Control(
        "file-of-the-kept-back-months-opened",
        READER,
        'raise BundleRefused(f"{path} holds {found}")\n'
        "        if _of_the_holdout(path) and evaluation is not True:",
        'raise BundleRefused(f"{path} holds {found}")\n        if False:',
        "test_a_file_of_the_kept_back_months_is_refused",
        "DID NOT RAISE",
    ),
    Control(
        "shared-cases-not-asked",
        ADAPTER,
        "    problems = consumer.vector_problems(held[consumer.VECTORS], answer)\n",
        "    problems: list[str] = []\n",
        "test_a_bundle_whose_cases_this_adapter_fails_is_refused",
        "DID NOT RAISE",
    ),
    Control(
        "delivered-row-visible-too-early",
        READER,
        "delivered <= ingested <= cutoff:",
        "delivered <= cutoff:",
        "test_this_adapter_answers_every_shared_case",
        "VIS-03",
    ),
    Control(
        "row-after-the-cutoff-accepted",
        ADAPTER,
        "            if self._cutoff is not None and ingested > self._cutoff:\n",
        "            if False:\n",
        "test_nothing_after_the_cutoff_of_the_bundle_is_shown",
        "DID NOT RAISE",
    ),
    Control(
        "later-cutoff-answered",
        ADAPTER,
        "        if self._cutoff is not None and cutoff > self._cutoff:\n",
        "        if False:\n",
        "test_nothing_after_the_cutoff_of_the_bundle_is_shown",
        "DID NOT RAISE",
    ),
    Control(
        "unusable-factor-accepted",
        ADAPTER,
        "        if not _finite(number) or number <= 0:\n",
        "        if not _finite(number):\n",
        "test_a_row_that_cannot_be_used_is_refused",
        "DID NOT RAISE",
    ),
    Control(
        "late-row-with-wrong-clocks",
        ADAPTER,
        "            if delivered is None or ingested is None or ingested < delivered:\n",
        "            if delivered is None or ingested is None:\n",
        "test_a_row_that_cannot_be_used_is_refused",
        "DID NOT RAISE",
    ),
)


def run_test(folder: Path, test: str) -> tuple[int, str]:
    environment = {**os.environ, "PYTHONPATH": str(folder / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{TESTS}::{test}"],
        cwd=folder,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return done.returncode, done.stdout + done.stderr


def run_control(control: Control, logs: Path | None = None) -> str:
    """Return what went wrong with one control, or an empty text."""
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        (folder / "tests/fixtures").mkdir(parents=True)
        for item in (*COPIED, *COPIED_FIXTURES):
            source = ROOT / item
            if source.is_dir():
                skipped = shutil.ignore_patterns("__pycache__")
                shutil.copytree(source, folder / item, ignore=skipped)
            else:
                shutil.copy2(source, folder / item)
        path = folder / control.file
        sound = path.read_text(encoding="utf-8")
        if sound.count(control.old) != 1:
            return "the text to change is not there exactly once"
        path.write_text(sound.replace(control.old, control.new), encoding="utf-8")
        changed = run_test(folder, control.test)
        path.write_text(sound, encoding="utf-8")
        restored = run_test(folder, control.test)
    if logs is not None:
        for stage, (code, text) in (("changed", changed), ("restored", restored)):
            shown = text.replace(name, "<copy>").replace(str(Path.home()), "<home>")
            head = f"control: {control.name}\nstage: {stage}\ntest: {control.test}\nexit: {code}\n"
            (logs / f"{control.name}.{stage}.log").write_text(head + shown, encoding="utf-8")
    if changed[0] != 1 or control.words not in changed[1]:
        return f"the test did not notice the change (exit {changed[0]})"
    if restored[0] != 0:
        return f"the test did not pass after the change was undone (exit {restored[0]})"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--logs", type=Path, help="write the output of each run to this folder")
    logs = parser.parse_args().logs
    if logs is not None:
        logs.mkdir(parents=True, exist_ok=True)
    problems = {control.name: run_control(control, logs) for control in CONTROLS}
    for name, problem in problems.items():
        print(f"{name}: {problem or 'noticed, and passes again'}")
    print(f"{sum(not problem for problem in problems.values())} of {len(problems)} noticed")
    return int(any(problems.values()))


if __name__ == "__main__":
    raise SystemExit(main())

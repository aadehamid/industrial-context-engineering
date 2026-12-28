"""Try a downloaded bundle.

Usage: ``python -m scada_harmonizer.world_bundle FOLDER [--sha256 DIGEST] [--check-only]``.

The command checks the bundle, asks the adapter every shared case and passes each exported name
through it. It prints how many names each naming system had and what became of them. With
``--check-only`` it prints nothing of what the bundle holds, for a log that others may read.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from scada_harmonizer.world_bundle.consumer import BundleRefused
from scada_harmonizer.world_bundle.ot_projection import open_ot_world


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scada_harmonizer.world_bundle")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--sha256", help="the manifest digest, for a bundle that is not pinned yet")
    parser.add_argument(
        "--check-only", action="store_true", help="print only that the bundle was accepted"
    )
    given = parser.parse_args(arguments)
    try:
        world = open_ot_world(given.folder, given.sha256)
    except BundleRefused as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 1
    found: dict[str, Counter[str]] = {}
    for row in world.worklist:
        found.setdefault(row["name_space"], Counter())[world.harmonize_name(row).status] += 1
    if given.check_only:
        print(
            "accepted: every file and shared case was checked, and each exported name got an answer"
        )
        return 0
    print(json.dumps({name: dict(sorted(found[name].items())) for name in sorted(found)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

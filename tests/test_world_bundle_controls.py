"""Each guard of the world-bundle reader is needed: without it a named test fails."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "world_bundle_controls.py"
_spec = importlib.util.spec_from_file_location("world_bundle_controls", _SCRIPT)
assert _spec is not None and _spec.loader is not None
controls = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(controls)


@pytest.mark.parametrize("control", controls.CONTROLS, ids=lambda control: control.name)
def test_the_change_is_noticed_and_the_sound_copy_passes(control) -> None:
    assert controls.run_control(control) == ""

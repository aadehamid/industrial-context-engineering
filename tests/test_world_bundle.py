"""The OT slice of a pinned world bundle: one meaning for each tag name, or none.

Property ``WM2-PROJ-05``: every native name either resolves to exactly one point in that point's
own unit, or gives no value. A bundle that is not byte for byte the pinned one is never read.

The bundle in these tests is made up in this file and has eight names. The shared cases in
``fixtures/world_bundle/parity_vectors.json`` are the publisher's own, copied without a change.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scada_harmonizer.world_bundle import __main__ as command
from scada_harmonizer.world_bundle import consumer
from scada_harmonizer.world_bundle.ot_projection import (
    HOLD,
    LOCKFILE,
    RESOLVED,
    UNRESOLVED,
    OtWorld,
    answer,
    open_ot_world,
    pinned_digest,
)

VECTORS = Path(__file__).parent / "fixtures" / "world_bundle" / "parity_vectors.json"
START, LATER, NOW = (f"2026-0{month}-01T06:00:00.000000Z" for month in (1, 3, 6))
CUTOFF = "2026-06-01T06:02:00.000000Z"  # The last instant that the example bundle covers.
PLANT = "example"
Content = dict[str, Any]


def mapping(native: str, point: str, space: str, **changes: Any) -> dict[str, Any]:
    return {
        "source_system": "historian",
        "source_namespace": space,
        "native_id": native,
        "canonical_ref": point,
        "mapping_relation": "ppcb:identifies",
        "status": "ACCEPTED",
        "valid_from_utc": START,
        "valid_to_utc": None,
        **changes,
    }


def name(number: int, native: str, space: str, unit: str, basis: str, factor: float) -> Any:
    return {
        "native_id": f"PNT-{number}",
        "named_by": "historian",
        "name_space": space,
        "point_name": native,
        "unit": unit,
        "quantity_basis": basis,
        "scale_factor": factor,
        "effective_from_utc": NOW,
        "delivered_at_utc": "2026-06-01T06:01:00.000000Z",
        "ingested_at_utc": CUTOFF,
    }


def content() -> Content:
    """Return the JSON files of a small world: one name for each of the six ways to name a tag."""
    flow, sulfur, heat = (f"{PLANT}:tag/{tag}" for tag in ("FI-1", "AI-2", "TI-3"))
    mass, share, state = "MASS", "MASS_FRACTION", "STATE"
    return {
        "crosswalks/release_assertions.json": [
            mapping("TI-101", heat, "short-name"),
            mapping("TI-101", f"{PLANT}:tag/TI-4", "short-name"),
        ],
        "crosswalks/world_assertions.json": [
            mapping("PLANT.A.FI_1", flow, "site-prefix"),
            mapping("U1FI0001", flow, "legacy-dcs"),
            mapping("SKID_AT2", sulfur, "vendor-skid"),
            mapping("AI_2.PV", sulfur, "suffix"),
            mapping("TT3_OLD", heat, "retired", valid_to_utc=LATER),
        ],
        "projections/ice_ot_l0/tag_register.json": [],
        "projections/ice_ot_l0/unit_contracts.json": [
            {"canonical_ref": flow, "unit": "t/day", "quantity_basis": mass},
            {"canonical_ref": sulfur, "unit": "ppmw", "quantity_basis": share},
            {"canonical_ref": heat, "unit": "degC", "quantity_basis": state},
        ],
        "projections/ice_ot_l0/unit_conversions.json": [
            {
                "declared_unit": declared,
                "declared_basis": basis,
                "unit": unit,
                "quantity_basis": basis,
                "scale_factor": factor,
            }
            for declared, unit, basis, factor in (
                ("t/day", "t/day", mass, 1.0),
                ("t/h", "t/day", mass, 24.0),
                ("ppmw", "ppmw", share, 1.0),
                ("P1", "ppmw", share, 10_000.0),
                ("ppmw", "P1", share, 0.0001),
                ("degC", "degC", state, 1.0),
            )
        ],
        "projections/ice_ot_l0/point_worklist.json": [
            name(1, "PLANT.A.FI_1", "site-prefix", "t/day", mass, 1.0),
            name(2, "U1FI0001", "legacy-dcs", "t/h", mass, 24.0),
            name(3, "SKID_AT2", "vendor-skid", "P1", share, 10_000.0),
            name(4, "AI_2.PV", "suffix", "P1", share, 1.0),
            name(5, "TI-101", "short-name", "degC", state, 1.0),
            name(6, "TT3_OLD", "retired", "degC", state, 1.0),
            name(7, "AI_2_PV", "suffix", "ppmw", share, 1.0),
            name(8, "XX-9", "site-prefix", "degC", state, 1.0),
        ],
        consumer.VECTORS: json.loads(VECTORS.read_bytes()),
    }


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_bundle(folder: Path, files: Content, **header: Any) -> str:
    """Write a complete bundle the way the publisher does, and return its manifest digest."""
    shutil.rmtree(folder, ignore_errors=True)
    entries = []
    for path, value in files.items():
        data = json.dumps(value).encode()
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)
        entries.append({"path": path, "bytes": len(data), "sha256": digest(data)})

    def part(slice_name: str) -> dict[str, Any]:
        held = [path for path in files if slice_name in path.split("/")]
        if held:
            return {"state": "INCLUDED", "files": held}
        return {"state": "NOT_ESTABLISHED", "reason": "The example has none."}

    manifest = {
        **dict.fromkeys(consumer.HEADER, "example"),
        "schema_version": consumer.MANIFEST_VERSION,
        "observable_cutoff": CUTOFF,
        "splits": ["development"],
        "slices": {slice_name: part(slice_name) for slice_name in consumer.SLICES},
        "files": entries,
        **header,
    }
    data = json.dumps(manifest).encode()
    (folder / consumer.MANIFEST).write_bytes(data)
    return digest(data)


@pytest.fixture
def world(tmp_path: Path) -> OtWorld:
    return open_ot_world(tmp_path / "bundle", write_bundle(tmp_path / "bundle", content()))


def test_each_way_to_name_a_tag_gives_one_meaning_or_none(world: OtWorld) -> None:
    found = {row["native_id"]: world.harmonize_name(row, 2.0) for row in world.worklist}
    assert {key: (one.status, one.value, one.unit) for key, one in found.items()} == {
        "PNT-1": (RESOLVED, 2.0, "t/day"),
        "PNT-2": (RESOLVED, 48.0, "t/day"),
        "PNT-3": (RESOLVED, 20_000.0, "ppmw"),
        "PNT-4": (HOLD, None, None),  # Percent with the factor of ppmw: ten thousand times off.
        "PNT-5": (UNRESOLVED, None, None),  # TI-101 stands for two points.
        "PNT-6": (UNRESOLVED, None, None),  # Retired in March.
        "PNT-7": (UNRESOLVED, None, None),  # Only close to AI_2.PV.
        "PNT-8": (UNRESOLVED, None, None),  # Nobody mapped it.
    }
    assert all(one.reason for one in found.values() if one.status != RESOLVED)


@pytest.mark.parametrize("at", ["2025-12-31T00:00:00.000000Z", LATER, NOW, "2026-02-01", None])
def test_a_name_has_no_meaning_outside_its_dates(world: OtWorld, at: Any) -> None:
    assert world.resolve("historian", "retired", "TT3_OLD", "2026-02-01T00:00:00.000000Z") != (
        UNRESOLVED
    )
    assert world.resolve("historian", "retired", "TT3_OLD", at) == UNRESOLVED


@pytest.mark.parametrize(
    ("unit", "basis", "factor"),
    [
        ("ppmw", "MASS_FRACTION", 0.0001),  # The factor that leads to percent, and not to ppmw.
        ("P1", "MASS_FRACTION", 1.0),
        ("P1", "MASS_FRACTION", 9_999.999),
        ("P1", "MASS_FRACTION", True),
        ("ppmw", "VOLUME_FRACTION", 1.0),
        ("vol_pct", "MASS_FRACTION", 1.0),
    ],
)
def test_a_number_in_the_wrong_unit_has_no_value(
    world: OtWorld, unit: str, basis: str, factor: float
) -> None:
    row = {**world.worklist[2], "unit": unit, "quantity_basis": basis, "scale_factor": factor}
    found = world.harmonize_name(row, 8.0)
    assert (found.status, found.value) == (HOLD, None)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 10**400, True, "8", [8]])
def test_a_value_that_is_no_number_is_held(world: OtWorld, value: Any) -> None:
    found = world.harmonize_name(world.worklist[0], value)
    assert (found.status, found.value) == (HOLD, None)


def test_a_value_that_overflows_in_the_kept_unit_is_held(world: OtWorld) -> None:
    assert world.harmonize_name(world.worklist[1], 1e307).status == HOLD
    assert world.harmonize_name(world.worklist[0], 1e307).status == RESOLVED


def test_a_row_counts_from_the_moment_it_was_ingested(world: OtWorld) -> None:
    assert world.visible_worklist("2026-06-01T06:01:59.999999Z") == []  # Delivered, not ingested.
    assert len(world.visible_worklist(CUTOFF)) == 8
    with pytest.raises(ValueError, match="no UTC instant"):
        world.visible_worklist("2026-06-01")


def test_nothing_after_the_cutoff_of_the_bundle_is_shown(tmp_path: Path, world: OtWorld) -> None:
    assert world.cutoff_utc == CUTOFF
    with pytest.raises(ValueError, match="covers nothing after"):
        world.visible_worklist("2026-06-01T06:02:00.000001Z")
    refuse(tmp_path, content(), "after the cutoff", observable_cutoff="2026-06-01T06:01:59.999999Z")


def test_a_question_of_the_wrong_kind_gets_no_value(world: OtWorld) -> None:
    for wrong in ([], {}, None, 7):
        assert world.resolve(wrong, "site-prefix", "PLANT.A.FI_1", NOW) == UNRESOLVED
        assert world.resolve("historian", wrong, "PLANT.A.FI_1", NOW) == UNRESOLVED
        assert world.resolve("historian", "site-prefix", wrong, NOW) == UNRESOLVED
        assert world.resolve("historian", "site-prefix", "PLANT.A.FI_1", wrong) == UNRESOLVED
        for key in ("unit", "quantity_basis", "scale_factor"):
            assert world.harmonize_name({**world.worklist[0], key: wrong}).status == HOLD
        assert world.harmonize_name(wrong).status == UNRESOLVED  # ty: ignore[invalid-argument-type]
        if not isinstance(wrong, list):
            with pytest.raises(consumer.BundleRefused, match="no list of rows"):
                OtWorld(wrong)  # ty: ignore[invalid-argument-type]
    for key in world.worklist[0]:
        row = {name: held for name, held in world.worklist[0].items() if name != key}
        used = key not in ("native_id", "delivered_at_utc", "ingested_at_utc")
        assert (world.harmonize_name(row).status != RESOLVED) == used


def test_a_shared_case_with_unusable_mappings_is_answered_like_the_publisher() -> None:
    row = mapping("TI-1", "example:tag/TI-1", "short-name")
    asked = {"source_system": "historian", "source_namespace": "short-name", "native_id": "TI-1"}
    for rows in (
        None,
        7,
        [7],
        [row],
        [row, {**row, "native_id": None}],
        [{**row, "native_id": " "}],
    ):
        case = {"kind": "tag", "given": {**asked, "assertions": rows, "at_utc": NOW}}
        assert answer(case) == consumer.answer(case)
    assert answer({"kind": "tag", "given": {**asked, "assertions": [row, {}], "at_utc": NOW}}) == (
        "example:tag/TI-1"
    )


def test_this_adapter_answers_every_shared_case() -> None:
    assert consumer.vector_problems(json.loads(VECTORS.read_bytes()), answer) == []


def flip_a_byte(folder: Path) -> None:
    path = folder / "crosswalks" / "world_assertions.json"
    path.write_bytes(path.read_bytes().replace(b"U1FI0001", b"U1FI0002"))


def drop_a_file(folder: Path) -> None:
    (folder / "projections/ice_ot_l0/tag_register.json").unlink()  # This adapter never reads it.


def add_a_file(folder: Path) -> None:
    (folder / "extra.json").write_text("{}")


def change_the_manifest(folder: Path) -> None:
    path = folder / consumer.MANIFEST
    path.write_bytes(path.read_bytes() + b" ")


@pytest.mark.parametrize("damage", [flip_a_byte, drop_a_file, add_a_file, change_the_manifest])
def test_a_changed_bundle_is_refused(tmp_path: Path, damage: Callable[[Path], None]) -> None:
    expected = write_bundle(tmp_path / "bundle", content())
    damage(tmp_path / "bundle")
    with pytest.raises(consumer.BundleRefused):
        open_ot_world(tmp_path / "bundle", expected)


def refuse(folder: Path, files: Content, words: str, **header: Any) -> None:
    """A bundle with a correct digest is still refused for what it holds."""
    with pytest.raises(consumer.BundleRefused, match=words):
        open_ot_world(folder / "bundle", write_bundle(folder / "bundle", files, **header))


def test_a_link_in_place_of_a_file_is_refused(tmp_path: Path) -> None:
    expected = write_bundle(tmp_path / "bundle", content())
    path = tmp_path / "bundle" / "crosswalks" / "world_assertions.json"
    path.rename(tmp_path / "elsewhere.json")
    path.symlink_to(tmp_path / "elsewhere.json")
    with pytest.raises(consumer.BundleRefused, match="is a link"):
        open_ot_world(tmp_path / "bundle", expected)


def test_a_file_of_the_kept_back_months_is_refused(tmp_path: Path) -> None:
    files = {**content(), f"documents/{consumer.HOLDOUT}/notes.json": []}
    refuse(tmp_path, files, f"notes.json belongs to {consumer.HOLDOUT}")


def test_a_forbidden_word_is_refused(tmp_path: Path) -> None:
    files = content()
    word = consumer.OBSERVABLE_ONLY_FORBIDDEN_TOKENS[0]
    files["crosswalks/world_assertions.json"][0]["evidence_ref"] = f"see {word.upper()}"
    refuse(tmp_path, files, "holds")


def test_the_months_that_are_kept_back_are_refused(tmp_path: Path) -> None:
    refuse(tmp_path, content(), "evaluation flag", splits=["development", consumer.HOLDOUT])


def test_a_bundle_without_the_units_is_refused(tmp_path: Path) -> None:
    files = content()
    del files["projections/ice_ot_l0/unit_contracts.json"]
    refuse(tmp_path, files, "unit_contracts")


def test_a_bundle_whose_cases_this_adapter_fails_is_refused(tmp_path: Path) -> None:
    files = content()
    case = next(one for one in files[consumer.VECTORS]["cases"] if one["kind"] == "tag")
    case["expected"] = "another point"
    refuse(tmp_path, files, "shared case")


@pytest.mark.parametrize("table", ["unit_contracts", "unit_conversions"])
def test_two_answers_for_one_unit_are_refused(tmp_path: Path, table: str) -> None:
    files = content()
    rows = files[f"projections/ice_ot_l0/{table}.json"]
    changed = {"unit": "P1"} if table == "unit_contracts" else {"scale_factor": 7.0}
    rows.append({**rows[1], **changed})
    refuse(tmp_path, files, "has two")


@pytest.mark.parametrize(
    ("table", "change", "words"),
    [
        ("unit_contracts", {"unit": None}, "lacks one of"),
        ("unit_contracts", {"quantity_basis": " "}, "lacks one of"),
        ("unit_conversions", {"declared_unit": 7}, "lacks one of"),
        ("unit_conversions", {"scale_factor": 0}, "positive number"),
        ("unit_conversions", {"scale_factor": -1.0}, "positive number"),
        ("unit_conversions", {"scale_factor": True}, "positive number"),
        ("point_worklist", {"scale_factor": "1"}, "positive number"),
        ("point_worklist", {"point_name": None}, "lacks one of"),
        ("point_worklist", {"ingested_at_utc": "2026-06-01"}, "clocks out of order"),
        ("point_worklist", {"ingested_at_utc": START}, "clocks out of order"),
    ],
)
def test_a_row_that_cannot_be_used_is_refused(
    tmp_path: Path, table: str, change: dict[str, Any], words: str
) -> None:
    files = content()
    files[f"projections/ice_ot_l0/{table}.json"][0].update(change)
    refuse(tmp_path, files, words)


@pytest.mark.parametrize("key", ["source_system", "source_namespace", "native_id"])
def test_a_mapping_without_a_usable_name_is_refused(tmp_path: Path, key: str) -> None:
    for wrong in (None, " ", ["TI-101"], {}):
        files = content()
        files["crosswalks/world_assertions.json"][0][key] = wrong
        refuse(tmp_path, files, "lacks one of")


@pytest.mark.parametrize("wrong", [{}, "rows", [7], None])
def test_a_table_that_is_no_list_of_rows_is_refused(tmp_path: Path, wrong: Any) -> None:
    for name_of_file in (
        "crosswalks/world_assertions.json",
        "projections/ice_ot_l0/point_worklist.json",
    ):
        refuse(tmp_path, {**content(), name_of_file: wrong}, "is no list of rows")


def test_nothing_opens_before_a_digest_is_pinned(tmp_path: Path) -> None:
    lock = json.loads(LOCKFILE.read_bytes())
    path = tmp_path / "lock.json"
    path.write_text(json.dumps({**lock, "expected_manifest_sha256": None}))
    with pytest.raises(consumer.BundleRefused, match="no bundle is pinned"):
        pinned_digest(path)
    path.write_text(json.dumps({**lock, "expected_manifest_sha256": "a" * 64}))
    assert pinned_digest(path) == "a" * 64
    for wrong in ([], sorted(lock), "lock", None):
        path.write_text(json.dumps(wrong))
        with pytest.raises(consumer.BundleRefused, match="other keys"):
            pinned_digest(path)
    for wrong in (123, [], "bad", "A" * 64):
        path.write_text(json.dumps({**lock, "expected_manifest_sha256": wrong}))
        with pytest.raises(consumer.BundleRefused, match="gives no SHA-256"):
            pinned_digest(path)


def test_the_committed_lockfile_does_not_open_another_bundle(tmp_path: Path) -> None:
    write_bundle(tmp_path / "bundle", content())
    with pytest.raises(consumer.BundleRefused):
        open_ot_world(tmp_path / "bundle")


def test_an_edited_copy_of_the_reader_is_refused(tmp_path: Path) -> None:
    lock = json.loads(LOCKFILE.read_bytes())
    path = tmp_path / "lock.json"
    changed = {**lock, "expected_manifest_sha256": "a" * 64, "consumer_sha256": "b" * 64}
    path.write_text(json.dumps(changed))
    with pytest.raises(consumer.BundleRefused, match="not the copy"):
        pinned_digest(path)
    assert digest(Path(consumer.__file__).read_bytes()) == lock["consumer_sha256"]


def test_the_command_counts_what_became_of_the_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expected = write_bundle(tmp_path / "bundle", content())
    assert command.main([str(tmp_path / "bundle"), "--sha256", expected]) == 0
    assert json.loads(capsys.readouterr().out)["suffix"] == {HOLD: 1, UNRESOLVED: 1}
    assert command.main([str(tmp_path / "bundle"), "--sha256", expected, "--check-only"]) == 0
    assert capsys.readouterr().out == (
        "accepted: every file and shared case was checked, and each exported name got an answer\n"
    )
    assert command.main([str(tmp_path / "bundle"), "--sha256", "a" * 64, "--check-only"]) == 1
    assert capsys.readouterr().out == ""
    assert command.main([str(tmp_path / "bundle"), "--sha256", "a" * 64]) == 1
    assert "refused" in capsys.readouterr().err

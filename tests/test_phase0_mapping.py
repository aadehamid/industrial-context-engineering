"""Phase 0 mapping-table spine tests (one analog x four sites, charter §6 & §14)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from scada_harmonizer.datagen.plc_mapping import (
    CONTRACT_RELEASE,
    LinearScale,
    QualityMap,
    SiteBinding,
    UneceUnitCode,
    load_mapping_yaml,
    load_units_yaml,
    mapping_json_schema,
    scale_linear,
)
from scada_harmonizer.datagen.records import Quality

REPO_ROOT = Path(__file__).resolve().parents[1]
MAPPING_YAML = REPO_ROOT / "config" / "mappings" / "unit100_pt101.yaml"
UNITS_YAML = REPO_ROOT / "config" / "mappings" / "units.yaml"
MAPPING_SCHEMA = REPO_ROOT / "config" / "mappings" / "mapping-table.schema.json"
TAG_SCHEDULE_CSV = REPO_ROOT / "tests" / "fixtures" / "datagen" / "pid" / "tag_schedule.csv"


def test_unit100_pt101_yaml_validates_all_four_sites_and_section14_columns() -> None:
    table = load_mapping_yaml(MAPPING_YAML)
    assert table.schema_version == "1.0.0"
    assert table.contract_release == CONTRACT_RELEASE
    assert len(table.metrics) == 1

    metric = table.metrics[0]
    assert metric.friendly_name == "xmeas_7"
    assert metric.drawing_tag == "PT-101"
    assert metric.parent_equipment == "R-101"
    assert metric.sparkplug_metric_path == "R-101/Pressure"
    assert metric.unit == UneceUnitCode.KPA
    assert metric.source_cadence == "180s"
    assert metric.source_cadence_seconds == 180
    assert metric.interpolation_type.value == "linear"
    assert metric.governance.owner
    assert "kPa gauge" in metric.governance.definition
    assert metric.governance.lineage

    by_site = {binding.site_id: binding for binding in metric.sites}
    assert set(by_site) == {"beaumont", "geismar", "rotterdam", "corpus_christi"}
    assert by_site["beaumont"].plc_tag == "N7:20"
    assert by_site["beaumont"].raw_representation == "raw_counts"
    assert by_site["beaumont"].scale is not None
    assert by_site["geismar"].plc_tag == "DB1.DBD24"
    assert by_site["rotterdam"].plc_tag == "PT101_PV"
    assert by_site["corpus_christi"].plc_tag == "UNIT100.PT101.PV"


def test_every_site_quality_map_covers_all_four_canonical_qualities_and_valid_opcua() -> None:
    table = load_mapping_yaml(MAPPING_YAML)
    expected_qualities = {Quality.GOOD, Quality.UNCERTAIN, Quality.BAD, Quality.STALE}
    for binding in table.metrics[0].sites:
        assert binding.quality_map.default_clean == Quality.GOOD
        assert set(binding.quality_map.status_map.values()) == expected_qualities
        if binding.site_id == "geismar":
            # Verify OPC UA Stale mappings use UncertainLastUsableValue / BadNoCommunication,
            # not BadNotWritable (0x803B0000).
            assert "0x803B0000" not in binding.quality_map.status_map
            assert binding.quality_map.status_map["0x40900000"] == Quality.STALE
            assert binding.quality_map.status_map["0x80310000"] == Quality.STALE


def test_unece_units_dimension_table_covers_mapped_metric_unit() -> None:
    units_table = load_units_yaml(UNITS_YAML)
    table = load_mapping_yaml(MAPPING_YAML)
    by_code = {unit.code: unit for unit in units_table.units}
    metric_unit = table.metrics[0].unit
    assert metric_unit in by_code
    assert by_code[metric_unit].display_symbol == "kPa"
    assert by_code[metric_unit].dimension == "pressure"
    assert by_code[metric_unit].conversion_to_canonical == pytest.approx(1.0)


def test_pt101_join_key_matches_committed_tag_schedule_csv() -> None:
    table = load_mapping_yaml(MAPPING_YAML)
    metric = table.metrics[0]

    with TAG_SCHEDULE_CSV.open(encoding="utf-8", newline="") as handle:
        rows = {row["drawing_name"]: row for row in csv.DictReader(handle)}

    csv_row = rows["PT-101"]
    assert metric.drawing_tag == csv_row["drawing_name"]
    assert metric.friendly_name == csv_row["plant_data_name"]
    assert metric.source_dataset.value == csv_row["dataset"]
    assert metric.parent_equipment == csv_row["parent_equipment"]
    assert metric.drawing_provenance == csv_row["provenance"]


def test_scale_linear_converts_beaumont_raw_counts_to_kpa() -> None:
    table = load_mapping_yaml(MAPPING_YAML)
    beaumont = next(b for b in table.metrics[0].sites if b.site_id == "beaumont")
    assert beaumont.scale is not None
    assert scale_linear(6208.0, beaumont.scale) == pytest.approx(0.0)
    assert scale_linear(31208.0, beaumont.scale) == pytest.approx(3000.0)
    assert scale_linear(18708.0, beaumont.scale) == pytest.approx(1500.0)


def test_raw_counts_without_scale_and_inverted_bounds_fail_validation() -> None:
    qmap = QualityMap(protocol="modbus", status_map={"0": Quality.GOOD})
    with pytest.raises(ValidationError):
        SiteBinding(
            site_id="beaumont",
            plc_vendor="allen-bradley",
            plc_tag="N7:20",
            raw_representation="raw_counts",
            scale=None,
            quality_map=qmap,
        )

    with pytest.raises(ValidationError):
        LinearScale(
            raw_min=31208.0,
            raw_max=6208.0,
            eu_min=0.0,
            eu_max=3000.0,
            span_source="invalid inverted raw span",
        )


def test_committed_mapping_json_schema_matches_pydantic_export() -> None:
    committed = json.loads(MAPPING_SCHEMA.read_text(encoding="utf-8"))
    assert committed == mapping_json_schema()

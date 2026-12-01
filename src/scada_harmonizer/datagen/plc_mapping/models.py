"""Pydantic v2 contract models for the three-stage declarative mapping table.

Implements charter §6 (friendly L0 variable -> site PLC tag -> Sparkplug metric and
ISA-95 asset path) together with the §14 columns locked before Phase 0 freezes:
source_cadence (N8), per-site quality_map (N10), interpolation_type (N11),
raw-to-EU linear scaling (N17), UNECE Rec 20 unit codes and units table (N18),
and ISA-95 continuous production-unit hierarchy (N19).
"""

from __future__ import annotations

import argparse
import json
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from scada_harmonizer.datagen.records import Quality

CONTRACT_RELEASE = "mapping-contracts-v1.2.0"
TOPIC_SEGMENT_PATTERN = r"^[^/+#\s]+$"
SLUG_PATTERN = r"^[a-z0-9][a-z0-9_-]*$"


class InterpolationType(StrEnum):
    """Historian gap-fill interpolation semantics (charter §14 N11)."""

    LINEAR = "linear"
    STEP = "step"


class UneceUnitCode(StrEnum):
    """Canonical UNECE Rec 20 unit codes (charter §14 N18)."""

    KPA = "KPA"
    BAR = "BAR"
    CEL = "CEL"
    P1 = "P1"
    C16 = "C16"
    KGS = "KGS"
    L71 = "L71"
    MQH = "MQH"
    J62 = "J62"
    BLL = "BLL"
    MTQ = "MTQ"
    TNE = "TNE"
    KGM = "KGM"


class UnitDefinition(BaseModel):
    """One row of the UNECE Rec 20 units dimension table (charter §14 N18)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: UneceUnitCode
    display_symbol: str = Field(min_length=1)
    dimension: str = Field(min_length=1)
    canonical_unit: UneceUnitCode
    conversion_to_canonical: float = Field(gt=0.0)
    notes: str = Field(default="")


class UnitsTable(BaseModel):
    """Phase 0 UNECE Rec 20 units dimension table YAML contract (charter §14 N18)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0.0"]
    standard: Literal["UNECE-Rec-20"]
    units: list[UnitDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_unique_codes(self) -> UnitsTable:
        codes = [unit.code for unit in self.units]
        if len(codes) != len(set(codes)):
            raise ValueError("unit code must be unique within a UnitsTable")
        return self


class LinearScale(BaseModel):
    """Raw ADC counts to engineering units linear scaling parameters (charter §14 N17)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    raw_min: float
    raw_max: float
    eu_min: float
    eu_max: float
    span_source: str = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_bounds(self) -> LinearScale:
        if self.raw_max <= self.raw_min:
            raise ValueError("raw_max must be strictly greater than raw_min")
        if self.eu_max <= self.eu_min:
            raise ValueError("eu_max must be strictly greater than eu_min")
        return self


class QualityMap(BaseModel):
    """Per-site protocol status to canonical quality mapping (charter §14 N10)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    protocol: str = Field(min_length=1)
    default_clean: Quality = Quality.GOOD
    status_map: dict[str, Quality] = Field(min_length=1)


class SiteBinding(BaseModel):
    """Stage 2 site-specific PLC tag representation and divergence metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    site_id: str = Field(pattern=SLUG_PATTERN)
    plc_vendor: str = Field(min_length=1)
    plc_tag: str = Field(min_length=1)
    raw_representation: Literal["raw_counts", "eu_float"]
    source_unit: UneceUnitCode | None = None
    scale: LinearScale | None = None
    quality_map: QualityMap

    @model_validator(mode="after")
    def _validate_scale_rule(self) -> SiteBinding:
        if self.raw_representation == "raw_counts" and self.scale is None:
            raise ValueError("raw_counts site binding requires a LinearScale definition (N17)")
        return self


class GovernanceMetadata(BaseModel):
    """Catalog governance fields carried on every mapped metric."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    owner: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    lineage: str = Field(min_length=1)


class MetricMapping(BaseModel):
    """One physical measurement mapped across Stage 1 (L0), Stage 2 (sites), and Stage 3 (UNS)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    friendly_name: str = Field(min_length=1)
    source_dataset: str = Field(pattern=SLUG_PATTERN)
    drawing_tag: str = Field(min_length=1)
    parent_equipment: str = Field(min_length=1)
    drawing_provenance: Literal["drawing", "reconstructed"]

    enterprise: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    area: str = Field(pattern=SLUG_PATTERN)
    production_unit: str = Field(pattern=SLUG_PATTERN)
    equipment_class: str = Field(pattern=SLUG_PATTERN)
    equipment_id: str = Field(pattern=TOPIC_SEGMENT_PATTERN)
    sparkplug_metric_path: str = Field(min_length=1)

    unit: UneceUnitCode
    source_cadence: str = Field(pattern=r"^[1-9][0-9]*s$")
    interpolation_type: InterpolationType
    governance: GovernanceMetadata
    sites: list[SiteBinding] = Field(min_length=1)

    @property
    def source_cadence_seconds(self) -> int:
        return int(self.source_cadence[:-1])

    @model_validator(mode="after")
    def _validate_unique_sites(self) -> MetricMapping:
        seen = [binding.site_id for binding in self.sites]
        if len(seen) != len(set(seen)):
            raise ValueError("each site_id may appear at most once per metric mapping")
        return self


class MappingTable(BaseModel):
    """Top-level declarative tag-to-ISA-95 YAML contract document."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0.0"]
    contract_release: str = Field(pattern=r"^mapping-contracts-v[0-9]+\.[0-9]+\.[0-9]+$")
    metrics: list[MetricMapping] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_unique_metrics(self) -> MappingTable:
        names = [metric.friendly_name for metric in self.metrics]
        if len(names) != len(set(names)):
            raise ValueError("friendly_name must be unique within a MappingTable")
        return self


def scale_linear(raw_value: float, scale: LinearScale) -> float:
    """Linearly convert raw ADC counts to engineering units (charter §14 N17)."""
    ratio = (raw_value - scale.raw_min) / (scale.raw_max - scale.raw_min)
    return scale.eu_min + ratio * (scale.eu_max - scale.eu_min)


def load_mapping_yaml(path: Path) -> MappingTable:
    """Load and validate a YAML mapping table file against MappingTable."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"mapping YAML at {path} must decode to a top-level mapping")
    return MappingTable.model_validate(raw)


def load_units_yaml(path: Path) -> UnitsTable:
    """Load and validate the Phase 0 UNECE Rec 20 units dimension YAML."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"units YAML at {path} must decode to a top-level mapping")
    return UnitsTable.model_validate(raw)


def mapping_json_schema() -> dict[str, Any]:
    """Return the canonical JSON Schema representation of MappingTable."""
    schema = MappingTable.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = (
        "https://github.com/aadehamid/industrial-context-engineering/blob/main/"
        "config/mappings/mapping-table.schema.json"
    )
    return schema


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export the canonical JSON Schema for ICE MappingTable."
    )
    parser.add_argument(
        "--write-schema",
        nargs="?",
        const=Path("config/mappings/mapping-table.schema.json"),
        default=Path("config/mappings/mapping-table.schema.json"),
        type=Path,
        help="Destination path for mapping-table.schema.json.",
    )
    args = parser.parse_args(argv)
    args.write_schema.write_text(
        json.dumps(mapping_json_schema(), indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {args.write_schema}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

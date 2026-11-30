"""Pydantic v2 contracts for Sparkplug B 3.0 edge sessions and retained ISA-95 UNS topics.

Defines the reusable declarative publication contracts from charter §14.1 (N1-N7)
and §14.2 (N9-N10) without coupling to a runtime MQTT broker or Sparkplug client
library. Downstream consumers pin these schemas via `config/mappings/ice-contract-manifest.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scada_harmonizer.datagen.plc_mapping.models import UneceUnitCode, mapping_json_schema
from scada_harmonizer.datagen.records import Quality

ICE_CONTRACT_RELEASE = "ice-contracts-v1.0.0"

PINNED_CONTRACT_ARTIFACTS: tuple[tuple[str, str, str], ...] = (
    (
        "Declarative Tag-to-ISA-95 Mapping Schema",
        "config/mappings/mapping-table.schema.json",
        "Draft 2020-12 JSON Schema for three-stage declarative tag-to-ISA-95 YAML mappings",
    ),
    (
        "Sparkplug B and Retained ISA-95 UNS Publication Schema",
        "config/mappings/sparkplug-uns-contract.schema.json",
        "Draft 2020-12 JSON Schema for Sparkplug B 3.0 edge sessions and retained ISA-95 UNS",
    ),
    (
        "UNECE Rec 20 Units Dimension Table",
        "config/mappings/units.yaml",
        "Canonical UNECE Rec 20 engineering-unit codes and conversion factors (charter §14 N18)",
    ),
)


class SparkplugMessageType(StrEnum):
    """Sparkplug B 3.0 (ISO/IEC 20237:2023) message types."""

    NBIRTH = "NBIRTH"
    NDEATH = "NDEATH"
    DBIRTH = "DBIRTH"
    DDEATH = "DDEATH"
    NDATA = "NDATA"
    DDATA = "DDATA"
    NCMD = "NCMD"
    DCMD = "DCMD"
    STATE = "STATE"


class SparkplugDataType(StrEnum):
    """Supported Sparkplug B payload scalar datatypes."""

    INT32 = "Int32"
    INT64 = "Int64"
    FLOAT = "Float"
    DOUBLE = "Double"
    BOOLEAN = "Boolean"
    STRING = "String"
    DATETIME = "DateTime"


class SparkplugMetricContract(BaseModel):
    """One conformed Sparkplug metric entry carrying alias, unit, quality, and history flag."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)
    alias: int = Field(ge=1)
    datatype: SparkplugDataType
    unit: UneceUnitCode
    quality: Quality
    is_historical: bool = False
    timestamp_utc_ms: int = Field(ge=0)


class SparkplugEdgeSessionContract(BaseModel):
    """Compliant Sparkplug Edge Node session contract (charter §14.1 N1-N5)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    namespace: Literal["spBv1.0"] = "spBv1.0"
    group_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9_-]*$")
    edge_node_id: str = Field(min_length=1)
    device_id: str | None = None
    msg_type: SparkplugMessageType
    bd_seq: int = Field(ge=0, le=255)
    seq: int = Field(ge=0, le=255)
    mqtt_retained: bool
    rebirth_command_supported: Literal[True] = True
    metrics: list[SparkplugMetricContract] = Field(min_length=1)

    @property
    def topic(self) -> str:
        base = f"{self.namespace}/{self.group_id}/{self.msg_type.value}/{self.edge_node_id}"
        return f"{base}/{self.device_id}" if self.device_id else base

    @model_validator(mode="after")
    def _validate_sparkplug_rules(self) -> SparkplugEdgeSessionContract:
        # Charter §14.1 N2: Sparkplug operational messages are never MQTT-retained;
        # only Primary Host STATE messages are retained.
        if self.msg_type == SparkplugMessageType.STATE:
            if not self.mqtt_retained:
                raise ValueError("Sparkplug STATE messages must set mqtt_retained=True (N2/N4)")
        elif self.mqtt_retained:
            raise ValueError(
                f"Sparkplug operational message {self.msg_type.value} must set "
                "mqtt_retained=False (charter §14.1 N2)"
            )
        aliases = [metric.alias for metric in self.metrics]
        if len(aliases) != len(set(aliases)):
            raise ValueError("metric alias values must be unique within an edge session")
        return self


class RetainedUnsTopicContract(BaseModel):
    """Enterprise-tier retained plain-MQTT ISA-95 UNS topic contract (charter §14.1 N1-N2, N19)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    enterprise: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    site: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    area: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    production_unit: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    equipment_class: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    equipment_id: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    mqtt_retained: Literal[True] = True
    skip_historical_for_current_state: Literal[True] = True

    @property
    def topic(self) -> str:
        return (
            f"{self.enterprise}/{self.site}/{self.area}/{self.production_unit}/"
            f"{self.equipment_class}/{self.equipment_id}/{self.metric}"
        )


class SparkplugUnsContract(BaseModel):
    """Combined site-tier Sparkplug B and enterprise-tier retained ISA-95 UNS contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0.0"] = "1.0.0"
    contract_release: str = Field(
        default=ICE_CONTRACT_RELEASE,
        pattern=r"^ice-contracts-v[0-9]+\.[0-9]+\.[0-9]+$",
    )
    edge_session: SparkplugEdgeSessionContract
    enterprise_uns: RetainedUnsTopicContract


class PinnedContractArtifact(BaseModel):
    """One SHA-256-pinned reusable contract artifact in the ICE contract release manifest."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)
    path: str = Field(min_length=1)
    role: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class IceContractManifest(BaseModel):
    """Machine-verifiable SHA-256 manifest pinning ICE reusable contract schemas."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["1.0.0"] = "1.0.0"
    contract_release: str = Field(
        default=ICE_CONTRACT_RELEASE,
        pattern=r"^ice-contracts-v[0-9]+\.[0-9]+\.[0-9]+$",
    )
    artifacts: list[PinnedContractArtifact] = Field(min_length=3)


def sparkplug_uns_json_schema() -> dict[str, Any]:
    """Return the canonical Draft 2020-12 JSON Schema for SparkplugUnsContract."""
    schema = SparkplugUnsContract.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = (
        "https://github.com/aadehamid/industrial-context-engineering/blob/main/"
        "config/mappings/sparkplug-uns-contract.schema.json"
    )
    return schema


def build_ice_contract_manifest(repo_root: Path) -> IceContractManifest:
    """Compute a fresh SHA-256 contract release manifest over the pinned ICE contract files."""
    artifacts = []
    for name, rel_path, role in PINNED_CONTRACT_ARTIFACTS:
        target = repo_root / rel_path
        if not target.is_file():
            raise FileNotFoundError(f"Missing ICE contract artifact: {rel_path}")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        artifacts.append(PinnedContractArtifact(name=name, path=rel_path, role=role, sha256=digest))
    return IceContractManifest(
        schema_version="1.0.0",
        contract_release=ICE_CONTRACT_RELEASE,
        artifacts=artifacts,
    )


def write_contract_artifacts(repo_root: Path) -> None:
    """Export both JSON Schemas and regenerate the SHA-256 contract release manifest."""
    mappings_dir = repo_root / "config" / "mappings"
    (mappings_dir / "mapping-table.schema.json").write_text(
        json.dumps(mapping_json_schema(), indent=2) + "\n",
        encoding="utf-8",
    )
    (mappings_dir / "sparkplug-uns-contract.schema.json").write_text(
        json.dumps(sparkplug_uns_json_schema(), indent=2) + "\n",
        encoding="utf-8",
    )
    manifest = build_ice_contract_manifest(repo_root)
    (mappings_dir / "ice-contract-manifest.json").write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2) + "\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write ICE mapping/Sparkplug JSON Schemas and SHA-256 contract manifest."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[4],
        help="Repository root directory.",
    )
    args = parser.parse_args(argv)
    write_contract_artifacts(args.repo_root)
    print(f"Wrote ICE contract schemas and manifest ({ICE_CONTRACT_RELEASE})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

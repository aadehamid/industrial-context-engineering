"""Declarative tag-to-ISA-95 mapping executor (Phase 2 runtime, charter §6 & §14).

Transforms raw site-level PLC observations into conformed canonical observations using a
validated `MappingTable` and UNECE Rec 20 `UnitsTable`. Enforces raw-counts linear scaling
(N17), canonical engineering-unit conversion (N18), fail-closed status-to-quality mapping
(N10), and seven-level ISA-95 UNS path construction (N19).
"""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict, Field

from scada_harmonizer.datagen.plc_mapping.models import (
    MappingTable,
    MetricMapping,
    SiteBinding,
    UneceUnitCode,
    UnitDefinition,
    UnitsTable,
    scale_linear,
)
from scada_harmonizer.datagen.records import Quality
from scada_harmonizer.datagen.sparkplug.contracts import RetainedUnsTopicContract


class RawSiteObservation(BaseModel):
    """One raw site-level OT telemetry observation prior to harmonization."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    site_id: str = Field(min_length=1)
    plc_tag: str = Field(min_length=1)
    raw_value: float
    raw_status: str | None = None
    timestamp_utc_ms: int = Field(ge=0)
    is_historical: bool = False


class ConformedObservation(BaseModel):
    """Conformed enterprise-canonical observation emitted by HarmonizationPipeline."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    enterprise: str = Field(min_length=1)
    site: str = Field(min_length=1)
    area: str = Field(min_length=1)
    production_unit: str = Field(min_length=1)
    equipment_class: str = Field(min_length=1)
    equipment_id: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    sparkplug_metric_path: str = Field(min_length=1)
    friendly_name: str = Field(min_length=1)
    value: float
    unit: UneceUnitCode
    quality: Quality
    quality_reason: str | None = None
    timestamp_utc_ms: int = Field(ge=0)
    is_historical: bool = False
    uns_topic: str = Field(min_length=1)


def _metric_leaf_name(sparkplug_metric_path: str) -> str:
    leaf = sparkplug_metric_path.rsplit("/", maxsplit=1)[-1].strip().lower().replace(" ", "-")
    return leaf.replace("_", "-")


class HarmonizationPipeline:
    """Stateless declarative executor mapping RawSiteObservation -> ConformedObservation."""

    def __init__(self, mapping_table: MappingTable, units_table: UnitsTable) -> None:
        self._mapping_table = mapping_table
        self._units_by_code: dict[UneceUnitCode, UnitDefinition] = {
            unit.code: unit for unit in units_table.units
        }
        self._route: dict[tuple[str, str], tuple[MetricMapping, SiteBinding]] = {}
        for metric in mapping_table.metrics:
            if metric.unit not in self._units_by_code:
                raise ValueError(f"metric {metric.friendly_name!r} unit {metric.unit} not in units")
            metric_dim = self._units_by_code[metric.unit].dimension
            for binding in metric.sites:
                key = (binding.site_id, binding.plc_tag)
                if key in self._route:
                    raise ValueError(f"duplicate site/tag binding for {key!r}")
                src_unit = binding.source_unit or metric.unit
                if src_unit not in self._units_by_code:
                    raise ValueError(
                        f"site {binding.site_id!r} source_unit {src_unit} not in units"
                    )
                if self._units_by_code[src_unit].dimension != metric_dim:
                    raise ValueError(f"dimension mismatch for {key!r}: {src_unit} vs {metric.unit}")
                self._route[key] = (metric, binding)

    @property
    def mapping_table(self) -> MappingTable:
        return self._mapping_table

    def conform(self, observation: RawSiteObservation) -> ConformedObservation:
        """Apply Stage 2 scaling, UNECE unit conversion, quality mapping, and UNS naming."""
        if not math.isfinite(observation.raw_value):
            raise ValueError(f"raw_value must be finite, got {observation.raw_value!r}")

        key = (observation.site_id, observation.plc_tag)
        if key not in self._route:
            raise KeyError(
                f"no mapping binding for site_id={observation.site_id!r}, "
                f"tag={observation.plc_tag!r}"
            )
        metric, binding = self._route[key]

        # Stage 2 raw-to-EU conversion (N17).
        if binding.raw_representation == "raw_counts":
            if binding.scale is None:
                raise ValueError(f"raw_counts binding {key!r} missing LinearScale")
            eu_value = scale_linear(observation.raw_value, binding.scale)
        else:
            eu_value = float(observation.raw_value)

        # UNECE Rec 20 canonical unit conversion (N18).
        src_code = binding.source_unit or metric.unit
        src_def = self._units_by_code[src_code]
        canonical_value = eu_value * src_def.conversion_to_canonical
        canonical_unit = src_def.canonical_unit

        # Fail-closed quality status mapping (N10).
        quality_reason: str | None = None
        if observation.raw_status is None:
            quality = binding.quality_map.default_clean
        elif observation.raw_status in binding.quality_map.status_map:
            quality = binding.quality_map.status_map[observation.raw_status]
        else:
            quality = Quality.BAD
            quality_reason = f"unmapped_status:{observation.raw_status}"

        metric_leaf = _metric_leaf_name(metric.sparkplug_metric_path)
        uns = RetainedUnsTopicContract(
            enterprise=metric.enterprise,
            site=binding.site_id,
            area=metric.area,
            production_unit=metric.production_unit,
            equipment_class=metric.equipment_class,
            equipment_id=metric.equipment_id,
            metric=metric_leaf,
        )

        return ConformedObservation(
            enterprise=metric.enterprise,
            site=binding.site_id,
            area=metric.area,
            production_unit=metric.production_unit,
            equipment_class=metric.equipment_class,
            equipment_id=metric.equipment_id,
            metric=metric_leaf,
            sparkplug_metric_path=metric.sparkplug_metric_path,
            friendly_name=metric.friendly_name,
            value=canonical_value,
            unit=canonical_unit,
            quality=quality,
            quality_reason=quality_reason,
            timestamp_utc_ms=observation.timestamp_utc_ms,
            is_historical=observation.is_historical,
            uns_topic=uns.topic,
        )

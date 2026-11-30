"""Tests for Sparkplug B 3.0 / retained ISA-95 UNS contracts and ICE release manifest."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from scada_harmonizer.datagen.plc_mapping import UneceUnitCode
from scada_harmonizer.datagen.records import Quality
from scada_harmonizer.datagen.sparkplug import (
    ICE_CONTRACT_RELEASE,
    IceContractManifest,
    RetainedUnsTopicContract,
    SparkplugDataType,
    SparkplugEdgeSessionContract,
    SparkplugMessageType,
    SparkplugMetricContract,
    SparkplugUnsContract,
    build_ice_contract_manifest,
    sparkplug_uns_json_schema,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SPARKPLUG_SCHEMA = REPO_ROOT / "config" / "mappings" / "sparkplug-uns-contract.schema.json"
ICE_MANIFEST = REPO_ROOT / "config" / "mappings" / "ice-contract-manifest.json"


def _sample_metric(alias: int = 1, name: str = "R-101/Pressure") -> SparkplugMetricContract:
    return SparkplugMetricContract(
        name=name,
        alias=alias,
        datatype=SparkplugDataType.DOUBLE,
        unit=UneceUnitCode.KPA,
        quality=Quality.GOOD,
        is_historical=False,
        timestamp_utc_ms=1764460800000,
    )


def test_sparkplug_uns_contract_formats_edge_and_enterprise_topics() -> None:
    contract = SparkplugUnsContract(
        edge_session=SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            device_id="R-101",
            msg_type=SparkplugMessageType.DDATA,
            bd_seq=0,
            seq=1,
            mqtt_retained=False,
            metrics=[_sample_metric()],
        ),
        enterprise_uns=RetainedUnsTopicContract(
            enterprise="enterprise-a",
            site="site-1",
            area="area-1",
            production_unit="unit-100",
            equipment_class="reactor",
            equipment_id="R-101",
            metric="pressure",
        ),
    )
    assert contract.contract_release == ICE_CONTRACT_RELEASE
    assert contract.edge_session.topic == "spBv1.0/enterprise-a:site-1/DDATA/unit-100-edge/R-101"
    expected_uns = "enterprise-a/site-1/area-1/unit-100/reactor/R-101/pressure"
    assert contract.enterprise_uns.topic == expected_uns


def test_sparkplug_operational_messages_forbid_mqtt_retained_flag() -> None:
    for msg_type in (
        SparkplugMessageType.NBIRTH,
        SparkplugMessageType.NDATA,
        SparkplugMessageType.DDATA,
        SparkplugMessageType.NDEATH,
    ):
        with pytest.raises(ValidationError):
            SparkplugEdgeSessionContract(
                group_id="enterprise-a:site-1",
                edge_node_id="unit-100-edge",
                msg_type=msg_type,
                bd_seq=0,
                seq=0,
                mqtt_retained=True,
                metrics=[_sample_metric()],
            )


def test_sparkplug_state_message_requires_mqtt_retained_true() -> None:
    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="primary-host",
            msg_type=SparkplugMessageType.STATE,
            bd_seq=0,
            seq=0,
            mqtt_retained=False,
            metrics=[_sample_metric()],
        )

    valid_state = SparkplugEdgeSessionContract(
        group_id="enterprise-a:site-1",
        edge_node_id="primary-host",
        msg_type=SparkplugMessageType.STATE,
        bd_seq=0,
        seq=0,
        mqtt_retained=True,
        metrics=[_sample_metric()],
    )
    assert valid_state.topic == "spBv1.0/enterprise-a:site-1/STATE/primary-host"


def test_sparkplug_edge_session_rejects_duplicate_metric_aliases_and_bad_seq() -> None:
    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NBIRTH,
            bd_seq=0,
            seq=0,
            mqtt_retained=False,
            metrics=[_sample_metric(alias=7, name="m1"), _sample_metric(alias=7, name="m2")],
        )

    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NDATA,
            bd_seq=0,
            seq=256,
            mqtt_retained=False,
            metrics=[_sample_metric()],
        )


def test_committed_sparkplug_schema_matches_pydantic_export() -> None:
    committed = json.loads(SPARKPLUG_SCHEMA.read_text(encoding="utf-8"))
    assert committed == sparkplug_uns_json_schema()


def test_committed_ice_contract_manifest_matches_fresh_sha256_build() -> None:
    committed = IceContractManifest.model_validate_json(ICE_MANIFEST.read_text(encoding="utf-8"))
    fresh = build_ice_contract_manifest(REPO_ROOT)
    assert committed == fresh
    assert committed.contract_release == ICE_CONTRACT_RELEASE

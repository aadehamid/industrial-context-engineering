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
    SparkplugControlMetricContract,
    SparkplugDataType,
    SparkplugEdgeSessionContract,
    SparkplugHostStateContract,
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
        kind="process",
        name=name,
        alias=alias,
        datatype=SparkplugDataType.DOUBLE,
        unit=UneceUnitCode.KPA,
        quality=Quality.GOOD,
        is_historical=False,
        timestamp_utc_ms=1764460800000,
    )


def _rebirth_metric() -> SparkplugControlMetricContract:
    return SparkplugControlMetricContract(kind="control", timestamp_utc_ms=1764460800000)


def test_sparkplug_uns_contract_formats_host_state_edge_and_enterprise_topics() -> None:
    contract = SparkplugUnsContract(
        primary_host_state=SparkplugHostStateContract(
            host_id="ice-primary-host",
            online=True,
            timestamp=1764460800000,
        ),
        edge_session=SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            device_id="R-101",
            msg_type=SparkplugMessageType.DDATA,
            bd_seq=0,
            seq=1,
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
    assert contract.primary_host_state.topic == "spBv1.0/STATE/ice-primary-host"
    assert contract.primary_host_state.json_payload == {
        "online": True,
        "timestamp": 1764460800000,
    }
    assert contract.edge_session.topic == "spBv1.0/enterprise-a:site-1/DDATA/unit-100-edge/R-101"
    expected_uns = "enterprise-a/site-1/area-1/unit-100/reactor/R-101/pressure"
    assert contract.enterprise_uns.topic == expected_uns

    # Charter §14.1 N1: edge_session.group_id must equal "{enterprise}:{site}".
    with pytest.raises(ValidationError):
        SparkplugUnsContract(
            primary_host_state=contract.primary_host_state,
            edge_session=contract.edge_session,
            enterprise_uns=RetainedUnsTopicContract(
                enterprise="other-co",
                site="site-9",
                area="area-1",
                production_unit="unit-100",
                equipment_class="reactor",
                equipment_id="R-101",
                metric="pressure",
            ),
        )


def test_sparkplug_operational_messages_forbid_mqtt_retained_flag() -> None:
    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract.model_validate(
            {
                "group_id": "enterprise-a:site-1",
                "edge_node_id": "unit-100-edge",
                "device_id": "R-101",
                "msg_type": SparkplugMessageType.DDATA,
                "bd_seq": 0,
                "seq": 1,
                "mqtt_retained": True,
                "metrics": [_sample_metric().model_dump()],
            }
        )

    with pytest.raises(ValidationError):
        SparkplugHostStateContract.model_validate(
            {
                "host_id": "ice-primary-host",
                "online": True,
                "timestamp": 1764460800000,
                "mqtt_retained": False,
            }
        )


def test_sparkplug_device_id_required_on_device_messages_and_forbidden_on_node_messages() -> None:
    for dev_msg in (
        SparkplugMessageType.DBIRTH,
        SparkplugMessageType.DDEATH,
        SparkplugMessageType.DDATA,
        SparkplugMessageType.DCMD,
    ):
        with pytest.raises(ValidationError):
            SparkplugEdgeSessionContract(
                group_id="enterprise-a:site-1",
                edge_node_id="unit-100-edge",
                device_id=None,
                msg_type=dev_msg,
                bd_seq=0,
                seq=1,
                metrics=[] if dev_msg == SparkplugMessageType.DDEATH else [_sample_metric()],
            )

    for node_msg in (
        SparkplugMessageType.NBIRTH,
        SparkplugMessageType.NDEATH,
        SparkplugMessageType.NDATA,
        SparkplugMessageType.NCMD,
    ):
        with pytest.raises(ValidationError):
            SparkplugEdgeSessionContract(
                group_id="enterprise-a:site-1",
                edge_node_id="unit-100-edge",
                device_id="R-101",
                msg_type=node_msg,
                bd_seq=0,
                seq=None if node_msg == SparkplugMessageType.NDEATH else 0,
                metrics=(
                    []
                    if node_msg == SparkplugMessageType.NDEATH
                    else [_rebirth_metric(), _sample_metric()]
                ),
            )


def test_sparkplug_nbirth_and_ndeath_tck_rules() -> None:
    valid_nbirth = SparkplugEdgeSessionContract(
        group_id="enterprise-a:site-1",
        edge_node_id="unit-100-edge",
        msg_type=SparkplugMessageType.NBIRTH,
        bd_seq=0,
        seq=0,
        metrics=[_rebirth_metric(), _sample_metric()],
    )
    assert valid_nbirth.topic == "spBv1.0/enterprise-a:site-1/NBIRTH/unit-100-edge"

    # NBIRTH must set seq=0 and include Node Control/Rebirth.
    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NBIRTH,
            bd_seq=0,
            seq=1,
            metrics=[_rebirth_metric(), _sample_metric()],
        )
    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NBIRTH,
            bd_seq=0,
            seq=0,
            metrics=[_sample_metric()],
        )

    # NDEATH must omit seq and carry only bdSeq (empty metrics list).
    valid_ndeath = SparkplugEdgeSessionContract(
        group_id="enterprise-a:site-1",
        edge_node_id="unit-100-edge",
        msg_type=SparkplugMessageType.NDEATH,
        bd_seq=0,
        seq=None,
        metrics=[],
    )
    assert valid_ndeath.topic == "spBv1.0/enterprise-a:site-1/NDEATH/unit-100-edge"

    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NDEATH,
            bd_seq=0,
            seq=0,
            metrics=[],
        )
    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NDEATH,
            bd_seq=0,
            seq=None,
            metrics=[_sample_metric()],
        )


def test_sparkplug_and_uns_topic_segments_reject_mqtt_wildcards_and_slashes() -> None:
    for bad in ("bad/id", "bad+id", "bad#id"):
        with pytest.raises(ValidationError):
            SparkplugHostStateContract(host_id=bad, online=True, timestamp=1764460800000)
        with pytest.raises(ValidationError):
            SparkplugEdgeSessionContract(
                group_id="enterprise-a:site-1",
                edge_node_id=bad,
                msg_type=SparkplugMessageType.NDEATH,
                bd_seq=0,
            )
        with pytest.raises(ValidationError):
            SparkplugEdgeSessionContract(
                group_id="enterprise-a:site-1",
                edge_node_id="unit-100-edge",
                device_id=bad,
                msg_type=SparkplugMessageType.DDATA,
                bd_seq=0,
                seq=1,
                metrics=[_sample_metric()],
            )
        with pytest.raises(ValidationError):
            RetainedUnsTopicContract(
                enterprise="enterprise-a",
                site="site-1",
                area="area-1",
                production_unit="unit-100",
                equipment_class="reactor",
                equipment_id=bad,
                metric="pressure",
            )
        with pytest.raises(ValidationError):
            RetainedUnsTopicContract(
                enterprise="enterprise-a",
                site="site-1",
                area="area-1",
                production_unit="unit-100",
                equipment_class="reactor",
                equipment_id="R-101",
                metric=bad,
            )


def test_sparkplug_edge_session_rejects_duplicate_metric_aliases_and_bad_seq() -> None:
    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NBIRTH,
            bd_seq=0,
            seq=0,
            metrics=[
                _rebirth_metric(),
                _sample_metric(alias=7, name="m1"),
                _sample_metric(alias=7, name="m2"),
            ],
        )

    with pytest.raises(ValidationError):
        SparkplugEdgeSessionContract(
            group_id="enterprise-a:site-1",
            edge_node_id="unit-100-edge",
            msg_type=SparkplugMessageType.NDATA,
            bd_seq=0,
            seq=256,
            metrics=[_sample_metric()],
        )


def test_committed_sparkplug_schema_matches_pydantic_export() -> None:
    committed = json.loads(SPARKPLUG_SCHEMA.read_text(encoding="utf-8"))
    assert committed == sparkplug_uns_json_schema()
    edge_def = committed["$defs"]["SparkplugEdgeSessionContract"]
    assert len(edge_def["allOf"]) == 5
    for metric_def in ("SparkplugMetricContract", "SparkplugControlMetricContract"):
        assert "kind" in committed["$defs"][metric_def]["required"]


def test_committed_ice_contract_manifest_matches_fresh_sha256_build() -> None:
    committed = IceContractManifest.model_validate_json(ICE_MANIFEST.read_text(encoding="utf-8"))
    fresh = build_ice_contract_manifest(REPO_ROOT)
    assert committed == fresh
    assert committed.contract_release == ICE_CONTRACT_RELEASE

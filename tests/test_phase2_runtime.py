"""Phase 2 runtime tests: declarative mapping executor, cross-source equivalence, and Sparkplug."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
import pytest
from paho.mqtt.enums import CallbackAPIVersion, MQTTErrorCode

from scada_harmonizer.datagen.plc_mapping import (
    CONTRACT_RELEASE,
    InterpolationType,
    LinearScale,
    MappingTable,
    MetricMapping,
    QualityMap,
    SiteBinding,
    UneceUnitCode,
    load_mapping_yaml,
    load_units_yaml,
)
from scada_harmonizer.datagen.plc_mapping.models import GovernanceMetadata
from scada_harmonizer.datagen.records import Quality
from scada_harmonizer.datagen.sparkplug import (
    SparkplugEdgeSessionContract,
    SparkplugHostStateContract,
)
from scada_harmonizer.runtime import (
    HarmonizationPipeline,
    MqttBrokerConfig,
    PahoMqttTransport,
    RawSiteObservation,
    RecordingMqttTransport,
    SparkplugUnsPublisher,
    stream_observations_to_broker,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
MAPPING_YAML = REPO_ROOT / "config" / "mappings" / "unit100_pt101.yaml"
UNITS_YAML = REPO_ROOT / "config" / "mappings" / "units.yaml"


def _generalized_refinery_mapping() -> MappingTable:
    """Generalized mapping table validating non-legacy enterprise/site IDs and BAR->KPA scaling."""
    return MappingTable(
        schema_version="1.0.0",
        contract_release=CONTRACT_RELEASE,
        metrics=[
            MetricMapping(
                friendly_name="hcu_h2_partial_pressure",
                source_dataset="ppc_refinery_a_ot",
                drawing_tag="PI-4103",
                parent_equipment="4B",
                drawing_provenance="drawing",
                enterprise="pearland-petroleum",
                area="area-hcu",
                production_unit="hcu-4b",
                equipment_class="reactor",
                equipment_id="4B",
                sparkplug_metric_path="4B/h2_partial_pressure",
                unit=UneceUnitCode.KPA,
                source_cadence="60s",
                interpolation_type=InterpolationType.LINEAR,
                governance=GovernanceMetadata(
                    owner="refinery-a-ot",
                    definition="Hydrocracker 4B H2 partial pressure conformed to canonical kPa.",
                    lineage="refinery_a_ot_tags#REFA.HCU.PI_4103.PV",
                ),
                sites=[
                    SiteBinding(
                        site_id="refinery_a",
                        plc_vendor="opc-ua",
                        plc_tag="REFA.HCU.PI_4103.PV",
                        raw_representation="eu_float",
                        source_unit=UneceUnitCode.BAR,
                        quality_map=QualityMap(
                            protocol="opcua",
                            status_map={
                                "0x00000000": Quality.GOOD,
                                "0x40000000": Quality.UNCERTAIN,
                                "0x80000000": Quality.BAD,
                                "0x40900000": Quality.STALE,
                            },
                        ),
                    ),
                    SiteBinding(
                        site_id="refinery_b_adc",
                        plc_vendor="allen-bradley",
                        plc_tag="N7:4103",
                        raw_representation="raw_counts",
                        source_unit=UneceUnitCode.KPA,
                        scale=LinearScale(
                            raw_min=6208.0,
                            raw_max=31208.0,
                            eu_min=6000.0,
                            eu_max=20000.0,
                            span_source="4-20mA span matching 60..200 bar (6000..20000 kPa)",
                        ),
                        quality_map=QualityMap(
                            protocol="modbus",
                            status_map={
                                "0": Quality.GOOD,
                                "1": Quality.UNCERTAIN,
                                "2": Quality.BAD,
                                "3": Quality.STALE,
                            },
                        ),
                    ),
                ],
            ),
            MetricMapping(
                friendly_name="hcu_reactor_wabt_temp",
                source_dataset="ppc_refinery_a_ot",
                drawing_tag="TI-4102",
                parent_equipment="4B",
                drawing_provenance="drawing",
                enterprise="pearland-petroleum",
                area="area-hcu",
                production_unit="hcu-4b",
                equipment_class="reactor",
                equipment_id="4B",
                sparkplug_metric_path="4B/reactor_wabt_temp",
                unit=UneceUnitCode.CEL,
                source_cadence="60s",
                interpolation_type=InterpolationType.LINEAR,
                governance=GovernanceMetadata(
                    owner="refinery-a-ot",
                    definition="Hydrocracker 4B reactor WABT temperature in degC.",
                    lineage="refinery_a_ot_tags#REFA.HCU.TI_4102.PV",
                ),
                sites=[
                    SiteBinding(
                        site_id="refinery_a",
                        plc_vendor="opc-ua",
                        plc_tag="REFA.HCU.TI_4102.PV",
                        raw_representation="eu_float",
                        source_unit=UneceUnitCode.CEL,
                        quality_map=QualityMap(
                            protocol="opcua",
                            status_map={
                                "0x00000000": Quality.GOOD,
                                "0x40000000": Quality.UNCERTAIN,
                                "0x80000000": Quality.BAD,
                                "0x40900000": Quality.STALE,
                            },
                        ),
                    ),
                ],
            ),
        ],
    )


def test_cross_source_equivalence_across_divergent_sites_and_units() -> None:
    """Same physical pressure (130 bar = 13000 kPa) across BAR float vs raw ADC counts matches."""
    units = load_units_yaml(UNITS_YAML)
    pipeline = HarmonizationPipeline(_generalized_refinery_mapping(), units)

    # 130 bar = 13000 kPa is exact midpoint of 6000..20000 kPa => midpoint of 6208..31208 = 18708.
    obs_bar = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=130.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764460800000,
        )
    )
    obs_adc = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_b_adc",
            plc_tag="N7:4103",
            raw_value=18708.0,
            raw_status="0",
            timestamp_utc_ms=1764460800000,
        )
    )

    assert obs_bar.value == pytest.approx(13000.0)
    assert obs_adc.value == pytest.approx(13000.0)
    assert obs_bar.unit == UneceUnitCode.KPA
    assert obs_adc.unit == UneceUnitCode.KPA
    assert obs_bar.quality == Quality.GOOD
    assert obs_adc.quality == Quality.GOOD
    assert obs_bar.uns_topic == (
        "pearland-petroleum/refinery_a/area-hcu/hcu-4b/reactor/4B/h2-partial-pressure"
    )
    assert obs_adc.uns_topic == (
        "pearland-petroleum/refinery_b_adc/area-hcu/hcu-4b/reactor/4B/h2-partial-pressure"
    )


def test_cross_source_equivalence_on_unit100_four_site_fixture() -> None:
    """All four Unit 100 sites yield identical canonical kPa values for 1500 kPa pressure."""
    pipeline = HarmonizationPipeline(load_mapping_yaml(MAPPING_YAML), load_units_yaml(UNITS_YAML))
    inputs = [
        RawSiteObservation(
            site_id="beaumont",
            plc_tag="N7:20",
            raw_value=18708.0,
            raw_status="0",
            timestamp_utc_ms=1764460800000,
        ),
        RawSiteObservation(
            site_id="geismar",
            plc_tag="DB1.DBD24",
            raw_value=1500.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764460800000,
        ),
        RawSiteObservation(
            site_id="rotterdam",
            plc_tag="PT101_PV",
            raw_value=1500.0,
            raw_status="192",
            timestamp_utc_ms=1764460800000,
        ),
        RawSiteObservation(
            site_id="corpus_christi",
            plc_tag="UNIT100.PT101.PV",
            raw_value=1500.0,
            raw_status="GOOD",
            timestamp_utc_ms=1764460800000,
        ),
    ]
    conformed = [pipeline.conform(obs) for obs in inputs]
    for item in conformed:
        assert item.value == pytest.approx(1500.0)
        assert item.unit == UneceUnitCode.KPA
        assert item.quality == Quality.GOOD
        assert item.uns_topic.endswith("/area-1/unit-100/reactor/R-101/pressure")


def test_mapper_fails_closed_on_unknown_tag_unmapped_status_and_dimension_mismatch() -> None:
    units = load_units_yaml(UNITS_YAML)
    pipeline = HarmonizationPipeline(_generalized_refinery_mapping(), units)

    with pytest.raises(KeyError):
        pipeline.conform(
            RawSiteObservation(
                site_id="refinery_a",
                plc_tag="UNKNOWN.TAG",
                raw_value=10.0,
                timestamp_utc_ms=1764460800000,
            )
        )

    # Unmapped protocol status fails closed to Quality.BAD (never silently Good).
    bad_status_obs = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=120.0,
            raw_status="0xDEADBEEF",
            timestamp_utc_ms=1764460800000,
        )
    )
    assert bad_status_obs.quality == Quality.BAD
    assert bad_status_obs.quality_reason == "unmapped_status:0xDEADBEEF"

    # Cross-dimension conversion (CEL vs KPA) fails closed at pipeline construction.
    bad_table = _generalized_refinery_mapping()
    bad_site = bad_table.metrics[0].sites[0].model_copy(update={"source_unit": UneceUnitCode.CEL})
    bad_metric = bad_table.metrics[0].model_copy(update={"sites": [bad_site]})
    mismatched_table = bad_table.model_copy(update={"metrics": [bad_metric]})
    with pytest.raises(ValueError, match="dimension mismatch"):
        HarmonizationPipeline(mismatched_table, units)


def test_sparkplug_publisher_full_lifecycle_host_state_store_and_forward_and_rebirth() -> None:
    units = load_units_yaml(UNITS_YAML)
    pipeline = HarmonizationPipeline(_generalized_refinery_mapping(), units)
    transport = RecordingMqttTransport()
    pub = SparkplugUnsPublisher(
        enterprise="pearland-petroleum",
        site="refinery_a",
        edge_node_id="hcu-edge-01",
        host_id="ppc-primary-host",
        transport=transport,
    )

    # 1. Host comes ONLINE (retained STATE on spBv1.0/STATE/{host_id}) and node births.
    state_on = pub.publish_host_state(online=True, timestamp_utc_ms=1764460800000)
    assert state_on.topic == "spBv1.0/STATE/ppc-primary-host"
    assert transport.messages[-1].retain is True

    obs_live = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=140.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764460860000,
        )
    )
    assert pub.publish_observation(obs_live) is True

    # Operational Sparkplug frames are non-retained; UNS frame is retained with 14000.0 kPa.
    sp_topics = [m.topic for m in transport.messages if m.topic.startswith("spBv1.0/pearland")]
    assert sp_topics == [
        "spBv1.0/pearland-petroleum:refinery_a/NBIRTH/hcu-edge-01",
        "spBv1.0/pearland-petroleum:refinery_a/DBIRTH/hcu-edge-01/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-01/4B",
    ]
    for msg in transport.messages:
        if msg.topic.startswith("spBv1.0/pearland"):
            assert msg.retain is False
            SparkplugEdgeSessionContract.model_validate_json(msg.payload)

    retained = transport.retained_state()
    uns_payload = json.loads(retained[obs_live.uns_topic])
    assert uns_payload["value"] == pytest.approx(14000.0)
    assert uns_payload["unit"] == "KPA"

    # Publish a second metric on already-born device 4B: Sparkplug 3.0.0 requires DDEATH before
    # re-birthing device 4B with BOTH live metrics, followed by DDATA and retained UNS.
    before_second_metric = len(transport.messages)
    obs_temp = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.TI_4102.PV",
            raw_value=385.5,
            raw_status="0x00000000",
            timestamp_utc_ms=1764460870000,
        )
    )
    assert pub.publish_observation(obs_temp) is True
    second_metric_frames = transport.messages[before_second_metric:]
    assert [m.topic for m in second_metric_frames] == [
        "spBv1.0/pearland-petroleum:refinery_a/DDEATH/hcu-edge-01/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DBIRTH/hcu-edge-01/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-01/4B",
        obs_temp.uns_topic,
    ]
    ddeath_frame = SparkplugEdgeSessionContract.model_validate_json(second_metric_frames[0].payload)
    assert ddeath_frame.device_id == "4B"
    assert ddeath_frame.metrics == []
    assert ddeath_frame.bd_seq == 0
    assert ddeath_frame.seq == 3
    assert second_metric_frames[0].retain is False
    rebirth_4b = SparkplugEdgeSessionContract.model_validate_json(second_metric_frames[1].payload)
    assert rebirth_4b.seq == 4
    assert {m.name for m in rebirth_4b.metrics} == {
        "4B/h2_partial_pressure",
        "4B/reactor_wabt_temp",
    }
    assert all(m.kind == "process" and m.is_historical is False for m in rebirth_4b.metrics)
    assert second_metric_frames[3].retain is True
    assert json.loads(second_metric_frames[3].payload)["value"] == pytest.approx(385.5)

    # 2. Host goes OFFLINE -> observations buffer; when host returns ONLINE, N3/N4 requires:
    #    fresh NBIRTH (same bdSeq=0, seq=0) -> DBIRTH (live metrics, is_historical=False) ->
    #    buffered historical DDATA (is_historical=True, original timestamp), never overwriting UNS.
    pub.publish_host_state(online=False, timestamp_utc_ms=1764460900000)
    obs_buffered = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=95.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764460920000,
        )
    )
    assert pub.publish_observation(obs_buffered) is False
    assert pub.buffered_count == 1

    before_reconnect = len(transport.messages)
    pub.publish_host_state(online=True, timestamp_utc_ms=1764460960000)
    assert pub.buffered_count == 0
    reconnect_frames = transport.messages[before_reconnect:]
    assert [m.topic for m in reconnect_frames] == [
        "spBv1.0/STATE/ppc-primary-host",
        "spBv1.0/pearland-petroleum:refinery_a/NBIRTH/hcu-edge-01",
        "spBv1.0/pearland-petroleum:refinery_a/DBIRTH/hcu-edge-01/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-01/4B",
    ]
    flush_nbirth = SparkplugEdgeSessionContract.model_validate_json(reconnect_frames[1].payload)
    assert flush_nbirth.bd_seq == 0
    assert flush_nbirth.seq == 0
    flush_dbirth = SparkplugEdgeSessionContract.model_validate_json(reconnect_frames[2].payload)
    assert {m.name for m in flush_dbirth.metrics} == {
        "4B/h2_partial_pressure",
        "4B/reactor_wabt_temp",
    }
    assert all(m.kind == "process" and m.is_historical is False for m in flush_dbirth.metrics)
    flush_ddata = SparkplugEdgeSessionContract.model_validate_json(reconnect_frames[3].payload)
    assert flush_ddata.metrics[0].kind == "process"
    assert flush_ddata.metrics[0].is_historical is True
    assert flush_ddata.metrics[0].timestamp_utc_ms == 1764460920000
    # Retained UNS still holds 14000.0 kPa (never overwritten by historical store-and-forward).
    assert json.loads(transport.retained_state()[obs_live.uns_topic])["value"] == pytest.approx(
        14000.0
    )

    # 3. In-session NCMD Rebirth keeps bd_seq=0, resets seq=0 on NBIRTH, and re-births device 4B
    #    with ALL live metrics (pressure and temperature) at is_historical=False (never 95 bar).
    rebirth_msgs = pub.handle_rebirth_command(timestamp_utc_ms=1764461000000)
    assert len(rebirth_msgs) == 2
    assert rebirth_msgs[0].bd_seq == 0
    assert rebirth_msgs[0].seq == 0
    assert rebirth_msgs[1].device_id == "4B"
    assert rebirth_msgs[1].seq == 1
    assert {m.name for m in rebirth_msgs[1].metrics} == {
        "4B/h2_partial_pressure",
        "4B/reactor_wabt_temp",
    }
    assert all(m.kind == "process" and m.is_historical is False for m in rebirth_msgs[1].metrics)
    pressure_birth = next(m for m in rebirth_msgs[1].metrics if m.name == "4B/h2_partial_pressure")
    assert pressure_birth.timestamp_utc_ms == 1764460860000

    # 4. NDEATH closes session 1 with matching bd_seq=0 (seq=None, empty metrics, retain=False).
    ndeath_s1 = pub.death()
    assert ndeath_s1.seq is None
    assert ndeath_s1.metrics == []
    assert ndeath_s1.bd_seq == 0
    assert transport.messages[-1].retain is False

    # 5. Reconnecting after death starts session 2 with bd_seq=1 on both NBIRTH and NDEATH.
    nbirth_s2 = pub.birth(timestamp_utc_ms=1764461100000)
    assert nbirth_s2.bd_seq == 1
    assert nbirth_s2.seq == 0
    ndeath_s2 = pub.death()
    assert ndeath_s2.bd_seq == 1
    assert ndeath_s2.seq is None

    # 6. Cold-start offline buffering before first ONLINE: DBIRTH and retained ISA-95 UNS seed
    #    once from the LATEST live-originated buffered sample (is_historical=False), persist into
    #    live metrics for NCMD rebirth, and flush all queued samples chronologically as historical.
    cold_transport = RecordingMqttTransport()
    cold_pub = SparkplugUnsPublisher(
        enterprise="pearland-petroleum",
        site="refinery_a",
        edge_node_id="hcu-edge-cold",
        host_id="ppc-primary-host",
        transport=cold_transport,
    )
    cold_obs_1 = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=100.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764462000000,
        )
    )
    cold_obs_2 = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=125.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764462060000,
        )
    )
    assert cold_pub.publish_observation(cold_obs_1) is False
    assert cold_pub.publish_observation(cold_obs_2) is False
    assert cold_pub.buffered_count == 2

    cold_pub.publish_host_state(online=True, timestamp_utc_ms=1764462100000)
    assert [m.topic for m in cold_transport.messages] == [
        "spBv1.0/STATE/ppc-primary-host",
        "spBv1.0/pearland-petroleum:refinery_a/NBIRTH/hcu-edge-cold",
        "spBv1.0/pearland-petroleum:refinery_a/DBIRTH/hcu-edge-cold/4B",
        cold_obs_2.uns_topic,
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-cold/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-cold/4B",
    ]
    cold_dbirth = SparkplugEdgeSessionContract.model_validate_json(
        cold_transport.messages[2].payload
    )
    assert cold_dbirth.metrics[0].kind == "process"
    assert cold_dbirth.metrics[0].is_historical is False
    assert cold_dbirth.metrics[0].timestamp_utc_ms == 1764462060000
    cold_uns_msgs = [m for m in cold_transport.messages if m.topic == cold_obs_2.uns_topic]
    assert len(cold_uns_msgs) == 1
    assert cold_uns_msgs[0].retain is True
    cold_retained = json.loads(cold_transport.retained_state()[cold_obs_2.uns_topic])
    assert cold_retained["value"] == pytest.approx(12500.0)
    assert cold_retained["unit"] == "KPA"
    assert cold_retained["timestamp_utc_ms"] == 1764462060000
    cold_rebirth = cold_pub.handle_rebirth_command(timestamp_utc_ms=1764462200000)
    assert len(cold_rebirth) == 2
    assert cold_rebirth[1].device_id == "4B"
    assert cold_rebirth[1].metrics[0].timestamp_utc_ms == 1764462060000

    # 7. Pre-flagged historical backfill buffered while offline is declared on DBIRTH with
    #    is_historical=True (never promoted to current state per N2/N9), flushed as historical
    #    DDATA, omitted from retained UNS, and excluded from live NCMD rebirths.
    backfill_transport = RecordingMqttTransport()
    backfill_pub = SparkplugUnsPublisher(
        enterprise="pearland-petroleum",
        site="refinery_a",
        edge_node_id="hcu-edge-backfill",
        host_id="ppc-primary-host",
        transport=backfill_transport,
    )
    backfill_obs_1 = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=88.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764400000000,
            is_historical=True,
        )
    )
    backfill_obs_2 = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.PI_4103.PV",
            raw_value=91.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764400060000,
            is_historical=True,
        )
    )
    assert backfill_pub.publish_observation(backfill_obs_1) is False
    assert backfill_pub.publish_observation(backfill_obs_2) is False
    backfill_pub.publish_host_state(online=True, timestamp_utc_ms=1764462300000)
    assert [m.topic for m in backfill_transport.messages] == [
        "spBv1.0/STATE/ppc-primary-host",
        "spBv1.0/pearland-petroleum:refinery_a/NBIRTH/hcu-edge-backfill",
        "spBv1.0/pearland-petroleum:refinery_a/DBIRTH/hcu-edge-backfill/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-backfill/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-backfill/4B",
    ]
    backfill_dbirth = SparkplugEdgeSessionContract.model_validate_json(
        backfill_transport.messages[2].payload
    )
    assert backfill_dbirth.metrics[0].kind == "process"
    assert backfill_dbirth.metrics[0].is_historical is True
    assert backfill_dbirth.metrics[0].timestamp_utc_ms == 1764400060000
    assert backfill_obs_1.uns_topic not in backfill_transport.retained_state()
    backfill_rebirth = backfill_pub.handle_rebirth_command(timestamp_utc_ms=1764462400000)
    assert len(backfill_rebirth) == 1
    assert backfill_rebirth[0].msg_type.value == "NBIRTH"

    # Online historical backfill for an undeclared metric on an already-born device emits DDEATH
    # then DBIRTH keeping is_historical=True on the backfill metric while live metrics stay False.
    before_online_backfill = len(cold_transport.messages)
    online_backfill_temp = pipeline.conform(
        RawSiteObservation(
            site_id="refinery_a",
            plc_tag="REFA.HCU.TI_4102.PV",
            raw_value=360.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764400120000,
            is_historical=True,
        )
    )
    assert cold_pub.publish_observation(online_backfill_temp) is True
    online_bf_frames = cold_transport.messages[before_online_backfill:]
    assert [m.topic for m in online_bf_frames] == [
        "spBv1.0/pearland-petroleum:refinery_a/DDEATH/hcu-edge-cold/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DBIRTH/hcu-edge-cold/4B",
        "spBv1.0/pearland-petroleum:refinery_a/DDATA/hcu-edge-cold/4B",
    ]
    online_bf_dbirth = SparkplugEdgeSessionContract.model_validate_json(online_bf_frames[1].payload)
    by_name = {m.name: m for m in online_bf_dbirth.metrics if m.kind == "process"}
    assert by_name["4B/h2_partial_pressure"].is_historical is False
    assert by_name["4B/reactor_wabt_temp"].is_historical is True
    assert online_backfill_temp.uns_topic not in cold_transport.retained_state()
    post_bf_rebirth = cold_pub.handle_rebirth_command(timestamp_utc_ms=1764462500000)
    assert len(post_bf_rebirth) == 2
    assert {m.name for m in post_bf_rebirth[1].metrics} == {"4B/h2_partial_pressure"}


def _flow_rate_mapping() -> MappingTable:
    """Domain-neutral mapping table exercising UNECE Rec 20 J62 (bbl/h->MQH) & L71 (t/day->KGS)."""
    opcua_qmap = QualityMap(
        protocol="opcua",
        status_map={
            "0x00000000": Quality.GOOD,
            "0x40000000": Quality.UNCERTAIN,
            "0x80000000": Quality.BAD,
        },
    )
    return MappingTable(
        schema_version="1.0.0",
        contract_release=CONTRACT_RELEASE,
        metrics=[
            MetricMapping(
                friendly_name="unit1_feed_vol_flow",
                source_dataset="unit_test_flow_ot",
                drawing_tag="FT-101",
                parent_equipment="U-101",
                drawing_provenance="reconstructed",
                enterprise="demo-refining",
                area="area-flow",
                production_unit="unit-flow",
                equipment_class="column",
                equipment_id="U-101",
                sparkplug_metric_path="U-101/feed_vol_flow",
                unit=UneceUnitCode.MQH,
                source_cadence="60s",
                interpolation_type=InterpolationType.LINEAR,
                governance=GovernanceMetadata(
                    owner="ot-steward",
                    definition="Feed volumetric flow conformed from bbl/h (J62) to m3/h (MQH).",
                    lineage="unit_test#FT_101",
                ),
                sites=[
                    SiteBinding(
                        site_id="site_alpha",
                        plc_vendor="opc-ua",
                        plc_tag="DEMO.FLOW.FT_101.PV",
                        raw_representation="eu_float",
                        source_unit=UneceUnitCode.J62,
                        quality_map=opcua_qmap,
                    ),
                ],
            ),
            MetricMapping(
                friendly_name="unit2_gas_mass_flow",
                source_dataset="unit_test_flow_ot",
                drawing_tag="FT-201",
                parent_equipment="U-201",
                drawing_provenance="reconstructed",
                enterprise="demo-refining",
                area="area-mass",
                production_unit="unit-mass",
                equipment_class="reformer",
                equipment_id="U-201",
                sparkplug_metric_path="U-201/gas_mass_flow",
                unit=UneceUnitCode.KGS,
                source_cadence="60s",
                interpolation_type=InterpolationType.LINEAR,
                governance=GovernanceMetadata(
                    owner="ot-steward",
                    definition="Gas mass flow conformed from t/day (L71) to kg/s (KGS).",
                    lineage="unit_test#FT_201",
                ),
                sites=[
                    SiteBinding(
                        site_id="site_alpha",
                        plc_vendor="opc-ua",
                        plc_tag="DEMO.MASS.FT_201.PV",
                        raw_representation="eu_float",
                        source_unit=UneceUnitCode.L71,
                        quality_map=opcua_qmap,
                    ),
                ],
            ),
        ],
    )


def test_flow_rate_unece_conversions_j62_and_l71() -> None:
    """UNECE Rec 20 J62 (bbl/h->MQH) and L71 (t/day->KGS) convert cleanly and reject mismatch."""
    units = load_units_yaml(UNITS_YAML)
    pipeline = HarmonizationPipeline(_flow_rate_mapping(), units)

    vol_obs = pipeline.conform(
        RawSiteObservation(
            site_id="site_alpha",
            plc_tag="DEMO.FLOW.FT_101.PV",
            raw_value=1000.0,
            raw_status="0x00000000",
            timestamp_utc_ms=1764460800000,
        )
    )
    assert vol_obs.unit == UneceUnitCode.MQH
    assert vol_obs.value == pytest.approx(158.987294928)

    mass_obs = pipeline.conform(
        RawSiteObservation(
            site_id="site_alpha",
            plc_tag="DEMO.MASS.FT_201.PV",
            raw_value=86.4,
            raw_status="0x00000000",
            timestamp_utc_ms=1764460800000,
        )
    )
    assert mass_obs.unit == UneceUnitCode.KGS
    assert mass_obs.value == pytest.approx(1.0)

    # Cross-dimension flow mismatch (J62 volumetric_flow on KGS mass_flow) fails closed.
    bad_table = _flow_rate_mapping()
    bad_metric = bad_table.metrics[0].model_copy(update={"unit": UneceUnitCode.KGS})
    with pytest.raises(ValueError, match="dimension mismatch"):
        HarmonizationPipeline(bad_table.model_copy(update={"metrics": [bad_metric]}), units)


def test_paho_mqtt_transport_stub_and_stream_observations() -> None:
    """PahoMqttTransport handles dynamic LWT bdSeq, auth, drops, and crash-safe flush."""

    class _StubInfo:
        def __init__(
            self, *, rc: MQTTErrorCode = MQTTErrorCode.MQTT_ERR_SUCCESS, done: bool = True
        ):
            self.rc = rc
            self._done = done

        def wait_for_publish(self, timeout: float | None = None) -> None:
            _ = timeout

        def is_published(self) -> bool:
            return self._done

    class _StubClient:
        def __init__(self, *, publish_done: bool = True) -> None:
            self.on_connect: Any = None
            self.on_disconnect: Any = None
            self.auth: tuple[str, str | None] | None = None
            self.will: tuple[str, bytes, int, bool] | None = None
            self.published: list[tuple[str, bytes, int, bool]] = []
            self.disconnected = False
            self._publish_done = publish_done

        def username_pw_set(self, username: str, password: str | None = None) -> None:
            self.auth = (username, password)

        def will_set(self, topic: str, payload: bytes, qos: int = 0, retain: bool = False) -> None:
            self.will = (topic, payload, qos, retain)

        def connect(self, host: str, port: int, keepalive: int = 60) -> None:
            _ = (host, port, keepalive)

        def loop_start(self) -> None:
            if self.on_connect is not None:
                self.on_connect(self, None, None, 0, None)

        def publish(self, topic: str, payload: bytes, qos: int = 0, retain: bool = False) -> Any:
            self.published.append((topic, payload, qos, retain))
            return _StubInfo(done=self._publish_done)

        def disconnect(self) -> None:
            self.disconnected = True

        def loop_stop(self) -> None:
            pass

    # Retained LWT is forbidden by Sparkplug 3.0.0.
    bad_lwt_transport = PahoMqttTransport(
        MqttBrokerConfig(),
        lwt_frame=("spBv1.0/demo-refining:site_alpha/NDEATH/edge-1", b"{}", True),
        client_factory=_StubClient,
    )
    with pytest.raises(ValueError, match="retain=True"):
        bad_lwt_transport.connect()

    # Dynamic lwt_frame_provider recomputes bdSeq on reconnect, and auth credentials pass through.
    clients: list[_StubClient] = []

    def _make_stub() -> _StubClient:
        c = _StubClient()
        clients.append(c)
        return c

    holder: dict[str, SparkplugUnsPublisher] = {}
    transport = PahoMqttTransport(
        MqttBrokerConfig(client_id="ice-stub-lwt", username="edge-user", password="secret"),
        lwt_frame_provider=lambda: holder["pub"].lwt_ndeath_frame(),
        on_unexpected_disconnect=lambda _rc: holder["pub"].mark_session_lost(),
        client_factory=_make_stub,
    )
    publisher = SparkplugUnsPublisher(
        enterprise="demo-refining",
        site="site_alpha",
        edge_node_id="edge-1",
        host_id="host-1",
        transport=transport,
    )
    holder["pub"] = publisher

    with pytest.raises(RuntimeError, match="not connected"):
        transport.publish("demo/topic", b"payload")

    pipeline = HarmonizationPipeline(_flow_rate_mapping(), load_units_yaml(UNITS_YAML))
    # Primary Host STATE comes from the host, never published by stream_observations_to_broker.
    publisher.on_host_state(
        SparkplugHostStateContract(host_id="host-1", online=True, timestamp=1764460790000)
    )
    with transport:
        assert clients[-1].auth == ("edge-user", "secret")
        assert clients[-1].will is not None
        lwt_s1 = SparkplugEdgeSessionContract.model_validate_json(clients[-1].will[1])
        assert lwt_s1.bd_seq == 0
        summary = stream_observations_to_broker(
            pipeline=pipeline,
            publisher=publisher,
            observations=[
                RawSiteObservation(
                    site_id="site_alpha",
                    plc_tag="DEMO.FLOW.FT_101.PV",
                    raw_value=500.0,
                    raw_status="0x00000000",
                    timestamp_utc_ms=1764460800000,
                ),
                RawSiteObservation(
                    site_id="site_alpha",
                    plc_tag="DEMO.MASS.FT_201.PV",
                    raw_value=86.4,
                    raw_status="0x00000000",
                    timestamp_utc_ms=1764460860000,
                ),
            ],
            emit_death_on_complete=True,
        )
    assert clients[-1].disconnected is True
    assert summary.total_observations == 2
    assert summary.published_count == 2
    assert summary.buffered_count == 0
    assert len(summary.unique_uns_topics) == 2
    # Edge helper must never publish spBv1.0/STATE/*.
    assert not any(topic.startswith("spBv1.0/STATE/") for topic, _, _, _ in clients[-1].published)

    # Reconnecting session 2 recomputes LWT with bd_seq=1.
    with transport:
        assert clients[-1].will is not None
        lwt_s2 = SparkplugEdgeSessionContract.model_validate_json(clients[-1].will[1])
        assert lwt_s2.bd_seq == 1
        # Simulate unexpected drop: connected becomes False and publisher marks session lost.
        clients[-1].on_disconnect(clients[-1], None, None, 7, None)
        assert transport.connected is False
        with pytest.raises(RuntimeError, match="not connected"):
            transport.publish("demo/topic", b"after-drop")

    # Crash-safe store-and-forward flush: if transport raises mid-flush, remaining buffered items
    # are NOT lost.
    class _FailingFlushTransport:
        def __init__(self, fail_on_ddata: int) -> None:
            self.ddata_seen = 0
            self.fail_on_ddata = fail_on_ddata
            self.failed_once = False

        def publish(
            self, topic: str, payload: bytes, *, qos: int = 0, retain: bool = False
        ) -> None:
            _ = (payload, qos, retain)
            if "/DDATA/" in topic:
                self.ddata_seen += 1
                if not self.failed_once and self.ddata_seen == self.fail_on_ddata:
                    self.failed_once = True
                    raise RuntimeError("simulated mid-flush broker disconnect")

    flaky_pub = SparkplugUnsPublisher(
        enterprise="demo-refining",
        site="site_alpha",
        edge_node_id="edge-flaky",
        host_id="host-1",
        transport=_FailingFlushTransport(fail_on_ddata=2),
    )
    for i in range(3):
        obs = pipeline.conform(
            RawSiteObservation(
                site_id="site_alpha",
                plc_tag="DEMO.FLOW.FT_101.PV",
                raw_value=100.0 + i,
                raw_status="0x00000000",
                timestamp_utc_ms=1764460800000 + i * 60000,
            )
        )
        assert flaky_pub.publish_observation(obs) is False
    assert flaky_pub.buffered_count == 3
    with pytest.raises(RuntimeError, match="mid-flush"):
        flaky_pub.on_host_state(
            SparkplugHostStateContract(host_id="host-1", online=True, timestamp=1764461000000)
        )
    # Item 1 succeeded and popped; items 2 and 3 remain safely buffered and host_online stays False.
    assert flaky_pub.buffered_count == 2
    assert flaky_pub.host_online is False
    # Retrying on_host_state(online=True) drains the remaining 2 items and marks host online.
    retried = flaky_pub.on_host_state(
        SparkplugHostStateContract(host_id="host-1", online=True, timestamp=1764461060000)
    )
    assert retried == 2
    assert flaky_pub.buffered_count == 0
    assert flaky_pub.host_online is True

    # Unacknowledged publish times out fail-closed.
    slow_transport = PahoMqttTransport(
        MqttBrokerConfig(publish_timeout_seconds=0.01),
        client_factory=lambda: _StubClient(publish_done=False),
    )
    with slow_transport:
        with pytest.raises(TimeoutError, match="did not complete"):
            slow_transport.publish("demo/topic", b"payload")


def test_live_mosquitto_broker_sparkplug_and_retained_uns_roundtrip(tmp_path: Path) -> None:
    """Verify real Mosquitto delivery, LWT NDEATH on abort, bdSeq reconnect, & UNS retain."""
    mosquitto_bin = shutil.which("mosquitto")
    for candidate in ("/usr/sbin/mosquitto", "/opt/homebrew/sbin/mosquitto"):
        if mosquitto_bin is None and Path(candidate).is_file():
            mosquitto_bin = candidate
    assert mosquitto_bin is not None, "mosquitto binary must be installed to run live broker test"

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])

    conf = tmp_path / "mosquitto.conf"
    conf.write_text(
        f"listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [mosquitto_bin, "-c", str(conf)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        else:
            raise TimeoutError(f"mosquitto failed to listen on 127.0.0.1:{port}")

        # 1. Start observer subscriber and wait for SUBACK before any publish.
        live_received: list[tuple[str, bytes, bool]] = []
        live_lock = threading.Lock()
        sub_subscribed = threading.Event()
        sub = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="ice-live-sub",
            protocol=mqtt.MQTTv311,
        )

        def _on_sub_connect(
            client: Any, _ud: Any, _flags: Any, _rc: Any, _props: Any = None
        ) -> None:
            client.subscribe("#", qos=1)

        def _on_sub_ack(_client: Any, _ud: Any, _mid: Any, _rcs: Any, _props: Any = None) -> None:
            sub_subscribed.set()

        def _on_sub_msg(_client: Any, _ud: Any, msg: Any) -> None:
            with live_lock:
                live_received.append((msg.topic, bytes(msg.payload), bool(msg.retain)))

        sub.on_connect = _on_sub_connect
        sub.on_subscribe = _on_sub_ack
        sub.on_message = _on_sub_msg
        sub.connect("127.0.0.1", port, keepalive=30)
        sub.loop_start()
        assert sub_subscribed.wait(timeout=5.0)

        # 2. Separate Primary Host client publishes retained STATE online (charter §14.1 N4).
        host_connected = threading.Event()
        host_client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="mosquitto-host-app",
            protocol=mqtt.MQTTv311,
        )
        host_client.on_connect = lambda *_args: host_connected.set()
        host_client.connect("127.0.0.1", port, keepalive=30)
        host_client.loop_start()
        assert host_connected.wait(timeout=5.0)

        host_state_on = SparkplugHostStateContract(
            host_id="mosquitto-host", online=True, timestamp=1764460790000
        )
        info_on = host_client.publish(
            host_state_on.topic,
            json.dumps(host_state_on.json_payload, sort_keys=True).encode("utf-8"),
            qos=1,
            retain=True,
        )
        info_on.wait_for_publish(timeout=5.0)

        # 3. Session 1: edge publisher connects with dynamic LWT provider, streams 2 observations,
        #    and aborts on a simulated exception so Mosquitto itself fires LWT NDEATH (bdSeq=0).
        pipeline = HarmonizationPipeline(_flow_rate_mapping(), load_units_yaml(UNITS_YAML))
        holder: dict[str, SparkplugUnsPublisher] = {}
        cfg = MqttBrokerConfig(host="127.0.0.1", port=port, client_id="ice-live-edge")
        transport = PahoMqttTransport(
            cfg,
            lwt_frame_provider=lambda: holder["pub"].lwt_ndeath_frame(),
            on_unexpected_disconnect=lambda _rc: holder["pub"].mark_session_lost(),
        )
        pub = SparkplugUnsPublisher(
            enterprise="demo-refining",
            site="site_alpha",
            edge_node_id="mosquitto-edge-01",
            host_id="mosquitto-host",
            transport=transport,
        )
        holder["pub"] = pub
        pub.on_host_state(host_state_on)

        with pytest.raises(RuntimeError, match="simulated crash"):
            with transport:
                summary = stream_observations_to_broker(
                    pipeline=pipeline,
                    publisher=pub,
                    observations=[
                        RawSiteObservation(
                            site_id="site_alpha",
                            plc_tag="DEMO.FLOW.FT_101.PV",
                            raw_value=1000.0,
                            raw_status="0x00000000",
                            timestamp_utc_ms=1764460800000,
                        ),
                        RawSiteObservation(
                            site_id="site_alpha",
                            plc_tag="DEMO.MASS.FT_201.PV",
                            raw_value=86.4,
                            raw_status="0x00000000",
                            timestamp_utc_ms=1764460860000,
                        ),
                    ],
                )
                assert summary.published_count == 2
                raise RuntimeError("simulated crash triggering broker LWT NDEATH")

        # Wait for broker-originated LWT NDEATH (bd_seq=0) to arrive at observer subscriber.
        ndeath_topic = "spBv1.0/demo-refining:site_alpha/NDEATH/mosquitto-edge-01"
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            with live_lock:
                if any(t == ndeath_topic for t, _, _ in live_received):
                    break
            time.sleep(0.05)

        with live_lock:
            s1_frames = list(live_received)
        s1_nbirths = [
            SparkplugEdgeSessionContract.model_validate_json(p)
            for t, p, _ in s1_frames
            if t == "spBv1.0/demo-refining:site_alpha/NBIRTH/mosquitto-edge-01"
        ]
        s1_ndeaths = [
            SparkplugEdgeSessionContract.model_validate_json(p)
            for t, p, _ in s1_frames
            if t == ndeath_topic
        ]
        assert len(s1_nbirths) == 1 and s1_nbirths[0].bd_seq == 0
        assert len(s1_ndeaths) == 1 and s1_ndeaths[0].bd_seq == 0 and s1_ndeaths[0].seq is None

        # 4. Session 2 reconnect: dynamic LWT + fresh NBIRTH both carry bd_seq=1.
        with transport:
            pub.birth(timestamp_utc_ms=1764460900000)
            pub.death()

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            with live_lock:
                if sum(1 for t, _, _ in live_received if t == ndeath_topic) >= 2:
                    break
            time.sleep(0.05)

        with live_lock:
            all_frames = list(live_received)
        sub.disconnect()
        sub.loop_stop()

        all_nbirths = [
            SparkplugEdgeSessionContract.model_validate_json(p)
            for t, p, _ in all_frames
            if t == "spBv1.0/demo-refining:site_alpha/NBIRTH/mosquitto-edge-01"
        ]
        all_ndeaths = [
            SparkplugEdgeSessionContract.model_validate_json(p)
            for t, p, _ in all_frames
            if t == ndeath_topic
        ]
        assert [m.bd_seq for m in all_nbirths] == [0, 1]
        assert [m.bd_seq for m in all_ndeaths] == [0, 1]

        # 5. Late-joining subscriber with sentinel barrier proves ONLY STATE and the two ISA-95
        #    UNS topics are retained on the broker (ZERO retained Sparkplug operational frames).
        late_retained: dict[str, bytes] = {}
        late_sub_ack = threading.Event()
        sentinel_seen = threading.Event()
        late = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="ice-late-sub",
            protocol=mqtt.MQTTv311,
        )
        late.on_connect = lambda c, *_args: c.subscribe("#", qos=1)
        late.on_subscribe = lambda *_args: late_sub_ack.set()

        def _on_late_msg(_client: Any, _ud: Any, msg: Any) -> None:
            if msg.topic == "test/retained-barrier":
                sentinel_seen.set()
                return
            if msg.retain:
                late_retained[msg.topic] = bytes(msg.payload)

        late.on_message = _on_late_msg
        late.connect("127.0.0.1", port, keepalive=30)
        late.loop_start()
        assert late_sub_ack.wait(timeout=5.0)
        # MQTT FIFO guarantees all retained frames arrive before this non-retained barrier.
        barrier_info = host_client.publish("test/retained-barrier", b"done", qos=1, retain=False)
        barrier_info.wait_for_publish(timeout=5.0)
        assert sentinel_seen.wait(timeout=5.0)
        late.disconnect()
        late.loop_stop()

        assert set(late_retained) == {
            "spBv1.0/STATE/mosquitto-host",
            "demo-refining/site_alpha/area-flow/unit-flow/column/U-101/feed-vol-flow",
            "demo-refining/site_alpha/area-mass/unit-mass/reformer/U-201/gas-mass-flow",
        }
        flow_uns = json.loads(
            late_retained["demo-refining/site_alpha/area-flow/unit-flow/column/U-101/feed-vol-flow"]
        )
        assert flow_uns["unit"] == "MQH"
        assert flow_uns["value"] == pytest.approx(158.987294928)
        mass_uns = json.loads(
            late_retained[
                "demo-refining/site_alpha/area-mass/unit-mass/reformer/U-201/gas-mass-flow"
            ]
        )
        assert mass_uns["unit"] == "KGS"
        assert mass_uns["value"] == pytest.approx(1.0)

        # Cleanly mark Primary Host offline before tearing down.
        host_state_off = SparkplugHostStateContract(
            host_id="mosquitto-host", online=False, timestamp=1764460950000
        )
        info_off = host_client.publish(
            host_state_off.topic,
            json.dumps(host_state_off.json_payload, sort_keys=True).encode("utf-8"),
            qos=1,
            retain=True,
        )
        info_off.wait_for_publish(timeout=5.0)
        host_client.disconnect()
        host_client.loop_stop()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)

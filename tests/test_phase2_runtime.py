"""Phase 2 runtime tests: declarative mapping executor, cross-source equivalence, and Sparkplug."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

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
from scada_harmonizer.datagen.sparkplug import SparkplugEdgeSessionContract
from scada_harmonizer.runtime import (
    HarmonizationPipeline,
    RawSiteObservation,
    RecordingMqttTransport,
    SparkplugUnsPublisher,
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

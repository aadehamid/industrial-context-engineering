"""Stateful Sparkplug B 3.0 Edge Node and retained ISA-95 UNS publisher (charter §14.1 N1-N5, N19).

Implements transport-agnostic Sparkplug 3.0.0 TCK session semantics:
- Primary Host Application `STATE` monitoring (`spBv1.0/STATE/{host_id}`, retained JSON) with
  store-and-forward buffering while offline and fresh `NBIRTH` -> `DBIRTH` -> ordered
  historical `DDATA` flush on OFFLINE->ONLINE transition (N3, N4).
- Non-retained `NBIRTH` (`seq=0`, `Node Control/Rebirth`), `DBIRTH` (declaring every live metric
  on each device with `is_historical=False`), `DDEATH` (before re-birthing an already-born device
  that introduces a new metric), `DDATA`, and `NDEATH` (`seq=None`, `bdSeq` only) validated
  against `SparkplugEdgeSessionContract` (N1-N3).
- `NCMD` `Node Control/Rebirth` rebirth handling keeping `bdSeq` constant within the active MQTT
  session and declaring every live device metric (N5).
- Retained seven-level ISA-95 UNS publication seeding offline-only live metrics once on birth
  and strictly skipping historical store-and-forward or backfill replays so current retained state
  is never overwritten by old readings (N1, N2, N19).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from scada_harmonizer.datagen.plc_mapping.models import UneceUnitCode
from scada_harmonizer.datagen.records import Quality
from scada_harmonizer.datagen.sparkplug.contracts import (
    RetainedUnsTopicContract,
    SparkplugControlMetricContract,
    SparkplugDataType,
    SparkplugEdgeSessionContract,
    SparkplugHostStateContract,
    SparkplugMessageType,
    SparkplugMetricContract,
)
from scada_harmonizer.runtime.mapper import ConformedObservation


@dataclass(frozen=True)
class MqttMessage:
    """One published MQTT frame recorded by RecordingMqttTransport."""

    topic: str
    payload: bytes
    qos: int
    retain: bool


class MqttTransport(Protocol):
    """Minimal MQTT client publish protocol (compatible with paho-mqtt and test doubles)."""

    def publish(
        self, topic: str, payload: bytes, *, qos: int = 0, retain: bool = False
    ) -> None: ...


class RecordingMqttTransport:
    """Deterministic in-memory MQTT transport for offline verification and unit tests."""

    def __init__(self) -> None:
        self.messages: list[MqttMessage] = []

    def publish(self, topic: str, payload: bytes, *, qos: int = 0, retain: bool = False) -> None:
        self.messages.append(MqttMessage(topic=topic, payload=payload, qos=qos, retain=retain))

    def retained_state(self) -> dict[str, bytes]:
        """Return the latest retained payload per topic, mirroring broker retained storage."""
        store: dict[str, bytes] = {}
        for msg in self.messages:
            if msg.retain:
                store[msg.topic] = msg.payload
        return store


class SparkplugUnsPublisher:
    """Sparkplug B 3.0 edge-node lifecycle publisher paired with a retained ISA-95 UNS bridge."""

    def __init__(
        self,
        *,
        enterprise: str,
        site: str,
        edge_node_id: str,
        host_id: str,
        transport: MqttTransport,
        initial_bd_seq: int = 0,
    ) -> None:
        self._enterprise = enterprise
        self._site = site
        self._group_id = f"{enterprise}:{site}"
        self._edge_node_id = edge_node_id
        self._host_id = host_id
        self._transport = transport
        self._bd_seq = initial_bd_seq % 256
        self._seq = 0
        self._born = False
        self._increment_bd_seq_on_next_birth = False
        self._host_online = False
        self._aliases: dict[str, int] = {}
        # Latest live (non-historical) observation per (equipment_id, sparkplug_metric_path).
        self._live_device_metrics: dict[str, dict[str, ConformedObservation]] = {}
        # Metric paths declared in the most recent DBIRTH per equipment_id.
        self._declared_device_metrics: dict[str, set[str]] = {}
        self._store_and_forward: list[ConformedObservation] = []

    @property
    def host_online(self) -> bool:
        return self._host_online

    @property
    def buffered_count(self) -> int:
        return len(self._store_and_forward)

    def _alias_for(self, metric_path: str) -> int:
        if metric_path not in self._aliases:
            self._aliases[metric_path] = len(self._aliases) + 1
        return self._aliases[metric_path]

    def _next_seq(self) -> int:
        current = self._seq
        self._seq = (self._seq + 1) % 256
        return current

    def publish_host_state(
        self, *, online: bool, timestamp_utc_ms: int
    ) -> SparkplugHostStateContract:
        """Publish retained Primary Host Application STATE and update edge-node awareness (N4)."""
        state = SparkplugHostStateContract(
            host_id=self._host_id,
            online=online,
            timestamp=timestamp_utc_ms,
        )
        self._transport.publish(
            state.topic,
            json.dumps(state.json_payload, sort_keys=True).encode("utf-8"),
            qos=1,
            retain=state.mqtt_retained,
        )
        self.on_host_state(state)
        return state

    def on_host_state(self, state: SparkplugHostStateContract) -> int:
        """Process Primary Host STATE; on OFFLINE->ONLINE emit NBIRTH/DBIRTH then flush (N3/N4)."""
        if state.host_id != self._host_id:
            return 0
        was_online = self._host_online
        if not state.online:
            self._host_online = False
            return 0
        flushed = 0
        if (not was_online or self._store_and_forward) and (self._born or self._store_and_forward):
            # Charter §14.1 N3/N4: host coming online gets a fresh NBIRTH (same bdSeq, seq=0),
            # then DBIRTHs declaring every metric, then buffered historical DDATA in order.
            # Keep _store_and_forward intact until each DDATA succeeds and commit _host_online=True
            # only after the drain finishes, so a failed flush can retry cleanly without dropping
            # or stranding buffered samples.
            self.birth(timestamp_utc_ms=state.timestamp)
            queued = list(self._store_and_forward)

            # Build per-device birth metric snapshots from existing live state first (never
            # overwriting live values). For any live-originated (`not obs.is_historical`) metric
            # seen only in the offline buffer, seed DBIRTH, _live_device_metrics, and retained
            # ISA-95 UNS once from the latest buffered sample so N1/N2/N3 current state and later
            # NCMD rebirths include it. Pre-flagged backfill samples (`obs.is_historical=True`)
            # are declared in DBIRTH for Sparkplug compliance without entering live state or UNS.
            offline_only_latest: dict[tuple[str, str], ConformedObservation] = {}
            for obs in queued:
                if obs.is_historical:
                    continue
                existing_live = self._live_device_metrics.get(obs.equipment_id, {})
                if obs.sparkplug_metric_path not in existing_live:
                    key = (obs.equipment_id, obs.sparkplug_metric_path)
                    prev = offline_only_latest.get(key)
                    if prev is None or obs.timestamp_utc_ms >= prev.timestamp_utc_ms:
                        offline_only_latest[key] = obs

            birth_plan: dict[str, dict[str, ConformedObservation]] = {
                dev_id: dict(metrics_map)
                for dev_id, metrics_map in self._live_device_metrics.items()
                if metrics_map
            }
            seeded_live: list[tuple[str, str, ConformedObservation]] = []
            for (dev_id, metric_path), latest_obs in offline_only_latest.items():
                seeded = latest_obs.model_copy(update={"is_historical": False})
                birth_plan.setdefault(dev_id, {})[metric_path] = seeded
                seeded_live.append((dev_id, metric_path, seeded))

            for obs in queued:
                dev_plan = birth_plan.setdefault(obs.equipment_id, {})
                existing = dev_plan.get(obs.sparkplug_metric_path)
                if existing is None or (
                    existing.is_historical and obs.timestamp_utc_ms >= existing.timestamp_utc_ms
                ):
                    # Preserve obs.is_historical=True for backfill-only metrics so DBIRTH declares
                    # the metric without promoting historical backfill to current state (N2/N9).
                    dev_plan[obs.sparkplug_metric_path] = obs

            for dev_id, metrics_map in birth_plan.items():
                if metrics_map:
                    self._emit_dbirth_for_device(dev_id, list(metrics_map.values()))

            for dev_id, metric_path, seeded in seeded_live:
                self._emit_retained_uns(seeded)
                self._live_device_metrics.setdefault(dev_id, {})[metric_path] = seeded

            for obs in queued:
                historical_obs = obs.model_copy(update={"is_historical": True})
                self._emit_ddata(historical_obs)
                self._store_and_forward.pop(0)
                flushed += 1
        self._host_online = True
        return flushed

    def birth(self, *, timestamp_utc_ms: int) -> SparkplugEdgeSessionContract:
        """Emit Sparkplug 3.0.0 NBIRTH (seq=0, Node Control/Rebirth, mqtt_retained=False).

        Per Sparkplug 3.0.0, `bd_seq` increments only on a new MQTT session (after `death()`),
        never on an in-session `Node Control/Rebirth` or Primary Host reconnect, so `NBIRTH`
        and `NDEATH` always share the same `bdSeq` within a single MQTT connection session.
        """
        if self._increment_bd_seq_on_next_birth:
            self._bd_seq = (self._bd_seq + 1) % 256
            self._increment_bd_seq_on_next_birth = False
        self._seq = 0
        seq_num = self._next_seq()  # 0
        rebirth = SparkplugControlMetricContract(
            kind="control",
            timestamp_utc_ms=timestamp_utc_ms,
        )
        nbirth = SparkplugEdgeSessionContract(
            group_id=self._group_id,
            edge_node_id=self._edge_node_id,
            msg_type=SparkplugMessageType.NBIRTH,
            bd_seq=self._bd_seq,
            seq=seq_num,
            metrics=[rebirth],
        )
        self._transport.publish(
            nbirth.topic,
            nbirth.model_dump_json().encode("utf-8"),
            qos=0,
            retain=nbirth.mqtt_retained,
        )
        self._born = True
        self._declared_device_metrics.clear()
        return nbirth

    def publish_observation(self, obs: ConformedObservation) -> bool:
        """Publish one conformed observation to Sparkplug B and (if live) retained ISA-95 UNS.

        Returns True if transmitted immediately, or False if buffered for store-and-forward
        while the Primary Host Application is offline (N4).
        """
        if obs.enterprise != self._enterprise or obs.site != self._site:
            raise ValueError(
                f"observation ({obs.enterprise}:{obs.site}) does not match edge node "
                f"({self._enterprise}:{self._site})"
            )
        if not self._host_online:
            self._store_and_forward.append(obs)
            return False

        if not self._born:
            self.birth(timestamp_utc_ms=obs.timestamp_utc_ms)

        if not obs.is_historical:
            dev_live = self._live_device_metrics.setdefault(obs.equipment_id, {})
            dev_live[obs.sparkplug_metric_path] = obs

        declared = self._declared_device_metrics.get(obs.equipment_id)
        if declared is None or obs.sparkplug_metric_path not in declared:
            if declared is not None:
                # Sparkplug 3.0.0 requires DDEATH before re-birthing an already-born device
                # to expand its metric inventory within the same edge-node session.
                self._emit_ddeath_for_device(obs.equipment_id)
            birth_metrics = dict(self._live_device_metrics.get(obs.equipment_id, {}))
            if obs.sparkplug_metric_path not in birth_metrics:
                # Preserve obs.is_historical (True for backfill) so DBIRTH declares the metric
                # without promoting historical backfill to current state (N2/N9).
                birth_metrics[obs.sparkplug_metric_path] = obs
            self._emit_dbirth_for_device(obs.equipment_id, list(birth_metrics.values()))

        self._emit_ddata(obs)
        if not obs.is_historical:
            self._emit_retained_uns(obs)
        return True

    def handle_rebirth_command(
        self, *, timestamp_utc_ms: int
    ) -> list[SparkplugEdgeSessionContract]:
        """Handle NCMD Node Control/Rebirth: emit NBIRTH and DBIRTHs for all live metrics (N5)."""
        emitted: list[SparkplugEdgeSessionContract] = [
            self.birth(timestamp_utc_ms=timestamp_utc_ms)
        ]
        for dev_id, metrics_map in self._live_device_metrics.items():
            if not metrics_map:
                continue
            live_metrics = [
                obs.model_copy(update={"is_historical": False}) for obs in metrics_map.values()
            ]
            emitted.append(self._emit_dbirth_for_device(dev_id, live_metrics))
        return emitted

    def mark_session_lost(self) -> None:
        """Reset edge-node session state after an unexpected transport disconnect (N3).

        Ensures the next MQTT session registers LWT NDEATH and emits NBIRTH with an incremented
        `bdSeq` and `seq=0` rather than continuing with orphaned `DDATA` frames.
        """
        self._born = False
        self._increment_bd_seq_on_next_birth = True
        self._declared_device_metrics.clear()

    def lwt_ndeath_frame(self) -> tuple[str, bytes, bool]:
        """Return Sparkplug 3.0.0 LWT NDEATH (topic, payload, retain=False) for the next birth."""
        next_bd_seq = (
            (self._bd_seq + 1) % 256 if self._increment_bd_seq_on_next_birth else self._bd_seq
        )
        ndeath = SparkplugEdgeSessionContract(
            group_id=self._group_id,
            edge_node_id=self._edge_node_id,
            msg_type=SparkplugMessageType.NDEATH,
            bd_seq=next_bd_seq,
            seq=None,
            metrics=[],
        )
        return (ndeath.topic, ndeath.model_dump_json().encode("utf-8"), ndeath.mqtt_retained)

    def death(self) -> SparkplugEdgeSessionContract:
        """Emit Sparkplug 3.0.0 NDEATH (seq=None, bdSeq only, empty metrics, retain=False)."""
        ndeath = SparkplugEdgeSessionContract(
            group_id=self._group_id,
            edge_node_id=self._edge_node_id,
            msg_type=SparkplugMessageType.NDEATH,
            bd_seq=self._bd_seq,
            seq=None,
            metrics=[],
        )
        self._transport.publish(
            ndeath.topic,
            ndeath.model_dump_json().encode("utf-8"),
            qos=0,
            retain=ndeath.mqtt_retained,
        )
        self._born = False
        self._increment_bd_seq_on_next_birth = True
        self._declared_device_metrics.clear()
        return ndeath

    def _to_process_metric(self, obs: ConformedObservation) -> SparkplugMetricContract:
        return SparkplugMetricContract(
            kind="process",
            name=obs.sparkplug_metric_path,
            alias=self._alias_for(obs.sparkplug_metric_path),
            datatype=SparkplugDataType.DOUBLE,
            unit=UneceUnitCode(obs.unit),
            quality=Quality(obs.quality),
            is_historical=obs.is_historical,
            timestamp_utc_ms=obs.timestamp_utc_ms,
        )

    def _emit_ddeath_for_device(self, device_id: str) -> SparkplugEdgeSessionContract:
        ddeath = SparkplugEdgeSessionContract(
            group_id=self._group_id,
            edge_node_id=self._edge_node_id,
            device_id=device_id,
            msg_type=SparkplugMessageType.DDEATH,
            bd_seq=self._bd_seq,
            seq=self._next_seq(),
            metrics=[],
        )
        self._transport.publish(
            ddeath.topic,
            ddeath.model_dump_json().encode("utf-8"),
            qos=0,
            retain=ddeath.mqtt_retained,
        )
        self._declared_device_metrics.pop(device_id, None)
        return ddeath

    def _emit_dbirth_for_device(
        self, device_id: str, observations: list[ConformedObservation]
    ) -> SparkplugEdgeSessionContract:
        dbirth = SparkplugEdgeSessionContract(
            group_id=self._group_id,
            edge_node_id=self._edge_node_id,
            device_id=device_id,
            msg_type=SparkplugMessageType.DBIRTH,
            bd_seq=self._bd_seq,
            seq=self._next_seq(),
            metrics=[self._to_process_metric(obs) for obs in observations],
        )
        self._transport.publish(
            dbirth.topic,
            dbirth.model_dump_json().encode("utf-8"),
            qos=0,
            retain=dbirth.mqtt_retained,
        )
        self._declared_device_metrics[device_id] = {
            obs.sparkplug_metric_path for obs in observations
        }
        return dbirth

    def _emit_ddata(self, obs: ConformedObservation) -> SparkplugEdgeSessionContract:
        ddata = SparkplugEdgeSessionContract(
            group_id=self._group_id,
            edge_node_id=self._edge_node_id,
            device_id=obs.equipment_id,
            msg_type=SparkplugMessageType.DDATA,
            bd_seq=self._bd_seq,
            seq=self._next_seq(),
            metrics=[self._to_process_metric(obs)],
        )
        self._transport.publish(
            ddata.topic,
            ddata.model_dump_json().encode("utf-8"),
            qos=0,
            retain=ddata.mqtt_retained,
        )
        return ddata

    def _emit_retained_uns(self, obs: ConformedObservation) -> RetainedUnsTopicContract:
        uns = RetainedUnsTopicContract(
            enterprise=obs.enterprise,
            site=obs.site,
            area=obs.area,
            production_unit=obs.production_unit,
            equipment_class=obs.equipment_class,
            equipment_id=obs.equipment_id,
            metric=obs.metric,
        )
        payload = {
            "value": obs.value,
            "unit": obs.unit.value,
            "quality": obs.quality.value,
            "timestamp_utc_ms": obs.timestamp_utc_ms,
            "friendly_name": obs.friendly_name,
            "is_historical": obs.is_historical,
            "edge_node_id": self._edge_node_id,
        }
        self._transport.publish(
            uns.topic,
            json.dumps(payload, sort_keys=True).encode("utf-8"),
            qos=1,
            retain=uns.mqtt_retained,
        )
        return uns

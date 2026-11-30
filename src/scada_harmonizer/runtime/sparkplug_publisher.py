"""Stateful Sparkplug B 3.0 Edge Node and retained ISA-95 UNS publisher (charter §14.1 N1-N5, N19).

Implements transport-agnostic Sparkplug 3.0.0 TCK session semantics:
- Primary Host Application `STATE` monitoring (`spBv1.0/STATE/{host_id}`, retained JSON) with
  store-and-forward buffering while offline (N4).
- Non-retained `NBIRTH` (`seq=0`, `Node Control/Rebirth`), `DBIRTH`, `DDATA`, and `NDEATH`
  (`seq=None`, `bdSeq` only) validated against `SparkplugEdgeSessionContract` (N1-N3).
- `NCMD` `Node Control/Rebirth` rebirth handling (N5).
- Retained seven-level ISA-95 UNS publication strictly skipping historical store-and-forward
  replays so current retained state is never overwritten by old readings (N19).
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
        self._birthed_devices: dict[str, list[ConformedObservation]] = {}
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
        """Process Primary Host STATE; flush store-and-forward queue on ONLINE transition."""
        if state.host_id != self._host_id:
            return 0
        was_online = self._host_online
        self._host_online = state.online
        flushed = 0
        if state.online and not was_online and self._born and self._store_and_forward:
            queued = list(self._store_and_forward)
            self._store_and_forward.clear()
            for obs in queued:
                historical_obs = obs.model_copy(update={"is_historical": True})
                if historical_obs.equipment_id not in self._birthed_devices:
                    self._emit_dbirth(historical_obs)
                    self._birthed_devices[historical_obs.equipment_id] = [historical_obs]
                else:
                    self._birthed_devices[historical_obs.equipment_id].append(historical_obs)
                self._emit_ddata(historical_obs)
                flushed += 1
        return flushed

    def birth(self, *, timestamp_utc_ms: int) -> SparkplugEdgeSessionContract:
        """Emit Sparkplug 3.0.0 NBIRTH (seq=0, Node Control/Rebirth, mqtt_retained=False).

        Per Sparkplug 3.0.0, `bd_seq` increments only on a new MQTT session (after `death()`),
        never on an in-session `Node Control/Rebirth`, so `NBIRTH` and `NDEATH` always match
        within a single MQTT connection session.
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
        self._birthed_devices.clear()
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
        if not self._born:
            self.birth(timestamp_utc_ms=obs.timestamp_utc_ms)

        if not self._host_online:
            self._store_and_forward.append(obs)
            return False

        if obs.equipment_id not in self._birthed_devices:
            self._emit_dbirth(obs)
            self._birthed_devices[obs.equipment_id] = [obs]
        else:
            self._birthed_devices[obs.equipment_id].append(obs)

        self._emit_ddata(obs)
        if not obs.is_historical:
            self._emit_retained_uns(obs)
        return True

    def handle_rebirth_command(
        self, *, timestamp_utc_ms: int
    ) -> list[SparkplugEdgeSessionContract]:
        """Handle NCMD Node Control/Rebirth by re-emitting fresh NBIRTH and DBIRTHs (N5)."""
        prior_devices = {dev: list(items) for dev, items in self._birthed_devices.items()}
        emitted: list[SparkplugEdgeSessionContract] = [
            self.birth(timestamp_utc_ms=timestamp_utc_ms)
        ]
        for dev_id, items in prior_devices.items():
            latest = items[-1]
            emitted.append(self._emit_dbirth(latest))
            self._birthed_devices[dev_id] = [latest]
        return emitted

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
        self._birthed_devices.clear()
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

    def _emit_dbirth(self, obs: ConformedObservation) -> SparkplugEdgeSessionContract:
        dbirth = SparkplugEdgeSessionContract(
            group_id=self._group_id,
            edge_node_id=self._edge_node_id,
            device_id=obs.equipment_id,
            msg_type=SparkplugMessageType.DBIRTH,
            bd_seq=self._bd_seq,
            seq=self._next_seq(),
            metrics=[self._to_process_metric(obs)],
        )
        self._transport.publish(
            dbirth.topic,
            dbirth.model_dump_json().encode("utf-8"),
            qos=0,
            retain=dbirth.mqtt_retained,
        )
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
        }
        self._transport.publish(
            uns.topic,
            json.dumps(payload, sort_keys=True).encode("utf-8"),
            qos=1,
            retain=uns.mqtt_retained,
        )
        return uns

# sparkplug (declarative UNS contract & Phase 2 Sparkplug B layer)

`contracts.py` defines the declarative Pydantic v2 contract models for Sparkplug B
3.0 edge sessions (`spBv1.0/{group_id}/{msg_type}/{edge_node_id}[/{device_id}]`,
`mqtt_retained=False` for operational messages, `STATE` retained, unique aliases,
`seq` 0..255) and enterprise-tier retained plain-MQTT ISA-95 UNS topics (charter
§14.1 N1–N7), exported to `config/mappings/sparkplug-uns-contract.schema.json` and
pinned in `config/mappings/ice-contract-manifest.json` (`ice-contracts-v1.0.0`).
Live MQTT broker publication and client library choice (`pysparkplug` candidate)
stay staged for Phase 2.

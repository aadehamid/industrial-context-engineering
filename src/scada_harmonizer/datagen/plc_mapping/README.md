# plc_mapping (declarative mapping contract & Phase 2 PLC layer)

Converts friendly source variables into **site-specific cryptic PLC representations**
(`N7:20`, `DB1.DBD24`, `PT101_PV`, `UNIT100.PT101.PV`) driven by the three-stage
mapping table in `config/mappings/`. `models.py` holds the Pydantic v2 contract
models (`MappingTable`, `MetricMapping`, `SiteBinding`, `LinearScale`, `QualityMap`,
`GovernanceMetadata`) and the N17 `scale_linear` transform primitive for the first
locked slice (`unit100_pt101.yaml`, `mapping-contracts-v1.0.0`). Runtime PLC
publication stays staged for Phase 2.

# mappings — the three-stage mapping table (THE SPINE)

> **Status: first locked slice implemented (`mapping-contracts-v1.0.0`).**
> `unit100_pt101.yaml` defines the locked first row (`xmeas_7` = drawing `PT-101`
> on `R-101`, Sparkplug `R-101/Pressure`) across all four sites, paired with the
> Phase 0 UNECE Rec 20 units table in `units.yaml`, validated by Pydantic models
> in `src/scada_harmonizer/datagen/plc_mapping/models.py` and exported to
> `mapping-table.schema.json`. Regenerate the JSON Schema after model edits with:
> `uv run python -m scada_harmonizer.datagen.plc_mapping.models --write-schema`.
> The remaining 58 rows and Sparkplug B publication stay staged for later slices.

What will live here (charter §6 + §8.1 Phase 0 exit criteria): the
`friendly source variable → site-specific PLC tag → Sparkplug metric + asset path` table,
carrying unit, range, cadence, asset class, site context, downstream ERP/graph IDs, and
governance metadata (owner/"gatekeeper", definition, lineage), plus the §14 columns —
raw→EU scaling (N17), per-site quality mapping (N10), `source_cadence` (N8),
`interpolation_type` (N11), UNECE Rec 20 unit codes (N18). Validated by Pydantic models;
one measurement defined across all 4 sites. Grown-up home: `ods_core.metric_registry`.

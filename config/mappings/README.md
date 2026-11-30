# mappings — the three-stage mapping table (THE SPINE)

> **Status: reusable contract package published (`ice-contracts-v1.0.0`).**
> `ice-contract-manifest.json` pins by exact SHA-256 the three reusable contract
> artifacts: `mapping-table.schema.json` (declarative tag-to-ISA-95 YAML contract),
> `sparkplug-uns-contract.schema.json` (Sparkplug B 3.0 & retained ISA-95 UNS
> publication contract), and `units.yaml` (charter N18 UNECE Rec 20 units table).
> `unit100_pt101.yaml` remains a minimal four-site unit-test fixture (per the
> 2026-11-30 owner ruling, pre-PPC synthetic data is superseded by the PPC world
> model). Regenerate schemas and the SHA-256 manifest with:
> `uv run python -m scada_harmonizer.datagen.sparkplug.contracts`.

What will live here (charter §6 + §8.1 Phase 0 exit criteria): the
`friendly source variable → site-specific PLC tag → Sparkplug metric + asset path` table,
carrying unit, range, cadence, asset class, site context, downstream ERP/graph IDs, and
governance metadata (owner/"gatekeeper", definition, lineage), plus the §14 columns —
raw→EU scaling (N17), per-site quality mapping (N10), `source_cadence` (N8),
`interpolation_type` (N11), UNECE Rec 20 unit codes (N18). Validated by Pydantic models;
one measurement defined across all 4 sites. Grown-up home: `ods_core.metric_registry`.

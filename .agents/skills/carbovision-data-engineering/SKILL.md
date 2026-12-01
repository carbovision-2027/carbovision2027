---
name: carbovision-data-engineering
description: Maintain CARBOVISION's official fuel, INSEE, and geographic data imports, schemas, cleaning, joins, and provenance when changing or auditing the data pipeline.
---

# CARBOVISION Data Engineering

## Activate when

Use this skill for work on `scripts/import_datasets.py`, `src/data_loader.py`, `src/cleaning.py`, source schemas, data refreshes, or joins among stations, communes, and GeoJSON boundaries.

## Repository facts

- CSV inputs use semicolons, comma decimals, and UTF-8. Read station IDs and geographic codes as strings so leading zeroes survive.
- `dataset/prix.csv` is a station-by-fuel price snapshot; `dataset/stations.csv` holds station attributes. `dataset/historique/prix_historique.csv` is a reconstructed weekly sample of stations.
- `dataset/insee/communes_revenus.csv` contains Filosofi 2023 indicators; `communes_mobilite.csv` contains RP 2022 mobility; `communes.geojson` uses 2026 boundaries. `dep.geojson` is the department layer.
- Commune GeoJSON keys include `properties.code` and `properties.nom`. Confirm every other field from the checked-in headers and files before using it.
- Canonical provenance and known limits are in `docs/SOURCES_IMPORT.md` and `docs/data_card.md`. Some descriptive strings in `src/data_loader.py` are older than the checked-in data; reconcile them with current files and documentation before relying on them.

## Workflow

1. Read the relevant source documentation, import transform, loader contract, and existing tests before changing a field or join.
2. Inspect real headers, key types, row counts, missingness, geography coverage, and date ranges. Treat source values and metadata as separate evidence.
3. Keep download, transformation, and application loading responsibilities distinct. Keep pure parsing and cleaning logic testable without Streamlit.
4. Preserve source attribution, source vintage, geography, units, extraction date, and transformation details alongside outputs.
5. Add focused synthetic tests for schema, key normalization, joins, null handling, and failure cases. Validate real files when a pipeline change could affect them.

## Scientific and technical constraints

- Do not infer schemas from filenames or invent values, code mappings, boundaries, or missing records. Fail clearly when a source schema changes.
- Preserve official identifiers as text, including leading zeroes and Corsican codes. Report unmatched codes instead of silently coercing or dropping them.
- Keep suppressed INSEE values missing. Do not impute them for convenience.
- Historical prices represent a deterministic sampled station panel. Report the sampling rule and coverage; do not describe it as an exhaustive national series.
- Respect different vintages and geographic definitions across Filosofi, RP, and boundary data. Report unmatched communes and coverage changes.
- Do not refresh or overwrite checked-in datasets unless the user asks for a refresh. The import script downloads public source files and writes into `dataset/`.
- GeoPandas, Shapely, and PyProj are not installed in the current environment. Existing GeoJSON loading does not require them; add them only for a justified vector operation and a reviewed dependency change.

## Validation

- Run `python -m pytest` after data pipeline or schema changes.
- Use `tests/test_data_loader.py` and `tests/test_cleaning.py` as the existing contract for parsing and normalization.
- For generated files, validate required columns, code uniqueness where expected, valid geometry, missingness, join coverage, and source-vintage metadata.
- Review the diff to confirm raw and unrelated datasets were not changed.

## Common mistakes

- Treating a numeric-looking identifier as a number.
- Using a stale schema description as proof of the current data.
- Joining different geographic vintages without measuring unmatched codes.
- Interpreting the sampled history as a representative price index.
- Refreshing official data as a side effect of an ordinary application change.

## Definition of done

The transformed fields match verified source definitions, identifiers and missing values are preserved, provenance and coverage limits are recorded, tests pass, and only requested data artifacts changed.

## References

Read `docs/SOURCES_IMPORT.md`, `docs/data_card.md`, `src/data_loader.py`, and `scripts/import_datasets.py` as relevant to the change.

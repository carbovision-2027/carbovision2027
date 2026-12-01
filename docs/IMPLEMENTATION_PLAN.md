# CARBOVISION 2027 — Implementation plan

This plan is the execution map for the autonomous product specification. Work stays on the current feature branch and is organized into reviewable packages. Each package preserves the existing Streamlit entry point and local public-data workflow.

## Shared acceptance rules

- Every displayed statistic traces to a checked-in or explicitly imported source, with geography, unit, vintage, coverage, and freshness visible where relevant.
- Missing and suppressed values remain missing. Commune-level summaries never claim to describe individual households or determine eligibility.
- Price, distance, aid, and income values used for 2027 remain scenario inputs unless supported by observed data.
- Calculations stay in independently testable Python modules; UI code orchestrates and explains them.
- Tests pass, changed routes render, and browser layout is inspected for visible work. No hosted workflow, paid API, secret, or dataset refresh is used as a routine test.
- A package is committed only after its local verification is recorded. Do not stage unrelated pre-existing agent configuration.

## Work packages

| Priority | Package | Dependencies | Acceptance criteria | Status |
|---|---|---|---|---|
| P0 | Repository and data foundation | Existing architecture and public sources | Audit is documented; source contracts, code identifiers, vintages, missingness, join loss, and reproducible import commands are explicit. | Safe staging, schema/coverage checks, SHA-256 provenance, manifest, dry-run review artifact, and rollback-safe local adoption are implemented. No refresh was run; the price snapshot remains known stale. |
| P0 | Product design and shared UI | Streamlit 1.67, installed Streamlit and UI/UX skills | Light/dark design tokens; responsive hierarchy; chart/dataframe alt descriptions; no private Streamlit selectors; no external font dependency. | Implemented and visually reviewed on dashboard and vulnerability page; final browser pass includes the new routes. |
| P0 | Executive dashboard | Shared score, price loader, regional contours | Filtered price median and inter-department spread; score coverage and descriptive threshold; data age; regional score map; sampled history; data-grounded synthesis; explicit limitations. | Implemented. Current price data is 29 days old as of 2026-12-01 and is disclosed. |
| P0 | Vulnerability intelligence | RP2023 motorization, Filosofi2023, RP2022 mobility, 2026 commune/region contours | Minimum three active indicators; fixed national normalization; complete-case policy; regional/department/commune drill-down; search; indicator maps; profile, missingness, quartile/rank, comparisons, sensitivity, export. | Implemented; profile capture now supplies the same selected commune to the local copilot and PDF report. |
| P0 | Crisis simulator | Pure simulation formulas, dashboard source metadata | Fuel, baseline/shock, distance, consumption, duration, income, geography, aid; reproducible saved scenarios; comparison, map context, export; edge-case tests. | Inputs, save/restore, comparisons, descriptive maps, JSON/CSV export, and deterministic calculation tests implemented. The transmitted scenario is reused by allocation, copilot, and report. |
| P0 | Budget allocation | Vulnerability score, simulator assumptions, allocation objective | Same inputs as simulator; named strategies; valid eligibility proxies; non-negative/capped allocations; feasibility and budget conservation; objective and fairness diagnostics; sensitivity and baseline comparison. | Reference concave allocation remains available. Optional exposure mode caps envelopes at a uniform-use gross motorized-residence proxy and maximizes weighted proxy coverage. An optional regional budget-share cap is applied identically to all five strategies. Both objectives have deterministic cent-level feasibility checks and focused tests. |
| P1 | Decision Lab | Simulator and optimizer stable schemas | Save/restore multiple scenarios; side-by-side strategy/objective comparison; deterministic recommendation with trade-offs and limitations; reproducible export. | Multi-scenario objectives, baselines, fairness, sensitivity, and JSON/CSV exports are implemented and covered by focused tests. |
| P1 | Predictive intelligence assessment | Historical panel audit | Duration, sampling, frequency, completeness and leakage assessed. If unsupported, publish clearly labelled scenario projections, not forecasts; no invented future observations. | Walk-forward persistence baselines and coverage diagnostics are implemented; evidence does not support a national 2027 forecast. The page shows conditional paths only. |
| P1 | Deterministic-first AI Copilot | Stable calculation APIs and source catalog | French no-key assistant; validated allowlisted tools for statistics/profiles/simulation/allocation; grounded output with provenance, scope, assumptions and limits; no arbitrary execution. | Implemented as a local deterministic tool router and question interface; prompt injection, schemas, source grounding, and unavailable-session behavior have focused tests. No LLM is claimed. |
| P1 | PDF decision reports | Stable reproducible report schema | Local verified PDF library; report contains source/vintage, assumptions, calculations, fairness, uncertainty and limitations; rendered PDF visually checked. | ReportLab 5.1.2 (open-source BSD license) generates a source-linked two-page report; automated output test and both-page Chrome visual review pass. |
| P1 | Quality and release | All implementation packages | Unit/data-contract tests; browser flow for the mandatory crisis scenario; accessibility and security review; performance measures; local and hosted CI status honestly reported. | Latest local suite: 102 passing tests, including staged-import validation, rollback coverage, and regional-cap feasibility. The scenario-to-allocation-to-Copilot/PDF browser flow passed at 1440 px and 390 px; the exported JSON and PDF were checked. Screenshots are saved under `output/playwright/`. Hosted CI and deployment are intentionally not run. |

## Mandatory demonstration acceptance

A complete test flow must start on the dashboard, identify a commune, explain its score, apply a 30% price shock, configure a €100 million hypothetical budget, compare allocation strategies, review fairness/sensitivity, obtain a deterministic assistant explanation without credentials, and download a professional PDF. All stages must use the same validated scenario object and public-data provenance. The flow was exercised in Chrome on 2026-11-30; it produced a two-page report and a €100 million allocation with no unallocated remainder among 100 candidates. This is a hypothetical territorial allocation, not an actual aid distribution.

## Technical decision log

- Keep Python, Streamlit, Pandas, NumPy, Plotly, and the current data architecture. Add no package until an implemented requirement demonstrates a need.
- Store RP2023 household equipment separately from RP2022 commuting; these are distinct measures and vintages.
- Normalize the default vulnerability indicators against the complete available national frame; show missing territories neutrally and do not impute.
- Use the commune boundaries' region codes with official 2026 regional contours. Keep regional medians unweighted by population and label them accordingly.
- Recompute price age at load time in Europe/Paris because stored age fields go stale. Dashboard can display the archived snapshot with its measured age; other views default to a 7-day window and explain when it is empty.
- The current optimizer is a territorial envelope prototype, not a model of households, number of recipients, or actual uncompensated burden.
- Treat the sampled weekly panel as potentially unsuitable for forecasting until a chronological validation shows otherwise.
- The copilot and PDF calculations are deterministic and local; ReportLab is the only new runtime package. No model provider or API key is configured. `.streamlit/config.toml` sets `gatherUsageStats = false`, but a live-browser trace still observed a metadata-only `viewReport` POST. External hosted CI and deployment were not used.

## Next implementation step

Audit a current authoritative contract for the live `prix.csv` / `stations.csv` snapshot and decide whether a stage-only refresh can be added safely. Do not refresh checked-in datasets or trigger a write-enabled workflow as part of routine validation. Follow with the documented accessibility and telemetry review. Do not commit, push, or run remote workflows unless requested.

# CARBOVISION 2027 — Implementation progress

Last updated: 2026-12-01
Branch: `codex/p0-budget-allocation`

## Current status

The local-first Streamlit product remains the baseline. The broader production-readiness mission is still in progress. Follow-ups add an exposure-proxy allocation objective, an optional regional budget-share constraint, and a staged, validated, rollback-safe dataset import path. Work remains on the existing feature branch. No official-source refresh, hosted workflow, deployment, or push was run.

## Follow-up implementation slice - burden-aware allocation

- Skills applied: `carbovision-economic-simulation`, `carbovision-budget-optimization`, `carbovision-vulnerability-modeling`, `carbovision-quality-assurance`, and the installed Streamlit/browser guidance.
- Added `simulation.calculer_exposition_brute_motorisee`: the checked-in INSEE RP 2023 count of principal residences with at least one car is multiplied by the selected scenario's representative distance, consumption, price shock, and period. This is a gross aggregate exposure proxy. Income and motorization remain separate communal margins; no low-income motorized household count is inferred.
- Kept the original concave water-filling allocation as the reference mode. Added an optional exposure-capped mode with objective `max sum(priority_i * min(allocation_i, exposure_i))`, under the budget, population-based territorial cap, maximum budget share, exposure cap, and per-commune floors. Equal priorities receive an even capped tie-break; remaining funds may stay unallocated. The solver is an exact deterministic greedy solution for this separable linear objective, so no additional solver dependency was required.
- The exposure view excludes communes with missing motorization counts rather than imputing them. INSEE RP 2023 currently supplies non-missing motorized-residence counts for all 34,858 communes in the joined motorization file; six motorization rates are missing where the denominator is zero.
- Updated the local Copilot and PDF report to name the selected objective and its limitations. The report can include aggregate modeled exposure when this mode is active.
- Visual review found and fixed clipped budget KPIs by switching to compact euro displays, exact amounts in metric help, shorter labels, and wider metric groups. Allocation labels now refer to the scenario period rather than incorrectly implying an annual envelope.

## Follow-up implementation slice - regional allocation constraint

- Applied `carbovision-budget-optimization`, `carbovision-quality-assurance`, Streamlit, Playwright, and PDF guidance.
- Added an optional maximum regional share of the total budget. All five allocation strategies use the same selected cap, and the calculation validates regional feasibility after rounding. The default 100% setting leaves existing results unconstrained.
- Added regional aggregation, cap diagnostics, exports, and matching controls in the allocation view and Decision Lab. Missing region codes prevent activation. The cap is an explicit territorial distribution rule; it does not establish fairness between households or residents.
- The live browser flow transmitted a severe 30% Gazole shock with a hypothetical 100 M EUR budget, selected a 25% regional cap, and verified the exported scenario, 100 candidate communes, 11 represented regions, per-region limits, and budget reconciliation. It allocated 95.4 M EUR and left 4.6 M EUR unallocated under the selected exposure and regional constraints.
- The deterministic Copilot reported the selected cap and observed regional share. Its downloaded two-page PDF contained both regional diagnostics and was visually reviewed after rendering both pages. The desktop scenario flow and a separate mobile check of regional-cap controls/results were reviewed; the mobile document had no horizontal overflow. Evidence: `output/playwright/budget-region-cap-desktop.png`, `output/playwright/budget-region-cap-mobile.png`, and `output/playwright/regional-report-page-1.png` / `regional-report-page-2.png`.
- Directly opening the nested allocation route produced two expected route-prefixed Streamlit 404 probes (`/_stcore/host-config` and `/_stcore/health`); no other requests failed and no external request was observed in the scenario flow.
- Export buttons now use Streamlit's `on_click="ignore"` behavior to avoid unnecessary reruns when downloading the prepared allocation, CSV, and decision report.

## Follow-up implementation slice - safe data refresh

- Skill applied: `carbovision-data-engineering`, with `carbovision-quality-assurance` for contract and failure-path tests.
- `scripts/import_datasets.py` now stages the selected official-source imports, validates output schemas, coverage, identifiers, numeric bounds, motorization consistency, historical keys/dates, and GeoJSON geometry, and records source URLs, reference periods, geography, units, transformations, row/feature counts, SHA-256 values, and join diagnostics in `import_manifest.json`.
- The default command validates and adopts as a rollback-safe batch; `--dry-run` never adopts files. An optional review artifact must be a new directory outside the dataset target. The manifest is adopted last, and prior files are restored if adoption fails.
- `.github/workflows/import-official-datasets.yml` now runs manually or weekly, only stages and validates, and publishes a seven-day review artifact. Its third-party actions are pinned to verified full commit SHAs. It has read-only repository contents permission and does not commit or push.
- The importer currently refreshes analytical inputs and the sampled historical panel; it does not refresh the checked-in live `prix.csv` / `stations.csv` snapshot. Its freshness remains a known limitation. No network import, real dataset refresh, or hosted workflow was run in this session.

### Follow-up verification

- `python -X utf8 -m pytest -q`: **102 passed** after the regional constraint and export changes, including importer dry-run, successful adoption, rollback, GeoJSON validation, join diagnostics, regional feasibility, and scenario -> exposure allocation -> Copilot -> PDF integration.
- The importer-focused tests: **8 passed**. Workflow YAML parsed with the locally installed PyYAML 6.0.3; its `on` key is interpreted as a boolean by YAML 1.1 parsing, so this parser result confirms syntax only, not GitHub Actions semantics.
- `python -m pip check`: no broken requirements; `python -X utf8 -m compileall -q src tests scripts` and `git diff --check` passed.
- Local Playwright flow from the dashboard through the simulator into the exposure-aware allocation completed with a 100 M EUR scenario and 100 commune candidates. It rendered the gross proxy, objective, strategy comparison, fairness diagnostics, and period-specific cap. The displayed scenario allocated 100 M EUR, left 0 M EUR, funded 60/100 communes, and had commune-envelope Gini 0.683; these are model outputs, not household outcomes.
- Desktop 1440 px and mobile 390 px document widths matched their viewport widths. No browser console errors, page errors, failed HTTP requests, or external requests were observed in this run. Screenshots were visually reviewed: `output/playwright/budget-exposure-desktop.png` and `output/playwright/budget-exposure-mobile.png`.
- The two verification Streamlit processes on ports 8770 and 8771 were stopped after capture. The pre-existing server on port 8767 was left alone. Screenshots are retained; temporary debug captures and logs were removed.
- No current fuel data were fetched or written. No hosted workflow, deployment, or push was run.

### Remaining work in the broader mission

- Expand burden and scenario-assumption sensitivity analysis with clear scope, units, and ecological limitations.
- Review a reliable source and contract for refreshing the live `prix.csv` / `stations.csv` snapshot without weakening the existing checked-in data workflow.
- Continue accessibility, privacy/telemetry, security, and performance assessment. Keep the deterministic Copilot usable without credentials; add any optional model provider only with explicit configuration, mocked tests, and source-grounded tool access.
- Preserve the stale local fuel snapshot warning; it was not refreshed here.

## Delivered

- Audited the repository, public datasets, dependencies, tests, and agent setup. Installed the selected external and project-specific skills under `.agents/skills/`; pinned sources, licenses, and prerequisites are recorded in `docs/agent-skills-inventory.md`.
- Applied the relevant project skills for data contracts, vulnerability interpretation, budget allocation, scenario calculations, deterministic copilot behavior, and QA. Used the Streamlit and UI/UX guidance for the interface, Playwright/browser guidance for route and scenario checks, and PDF/scientific-writing guidance for the local decision report. GeoPandas and inferential/modeling packages were not added because this implementation uses the existing GeoJSON/Pandas/Plotly stack and the price series does not support a defensible 2027 forecast.
- Added the official RP2023 motorization import as a separate source contract, retained leading-zero identifiers, added 2026 regional contours, and documented provenance and missingness.
- Reworked the executive dashboard and created vulnerability, simulator, territorial allocation, decision laboratory, forecast diagnostics, and deterministic Copilot views while retaining the Streamlit/Python architecture. Translated the remaining English page titles into French.
- Implemented pure, tested score preparation, fuel-shock calculations, allocation objectives and constraints, budget reconciliation, baseline/strategy comparisons, fairness summaries, and weight sensitivity.
- Added a local deterministic Copilot with schema-validated allowlisted tools and safe unsupported-question behavior. It does not call an LLM or read API credentials.
- Added a local ReportLab decision report with scenario assumptions, commune profile, allocation, fairness, sensitivity, source links, and limitations. The report fits two A4 pages in the verified crisis flow.
- Set `browser.gatherUsageStats = false` in `.streamlit/config.toml`. A later live-browser trace still observed a Streamlit `viewReport` POST to a Fivetran endpoint. The inspected request contained browser, app, session, machine, and route metadata, with no project/scenario values or credentials. The setting does not establish network-free browser operation; strict offline use needs a separate telemetry-control review.
- Preserved the checked-in fuel-price snapshot. As of 2026-12-01 its latest row is 2026-11-02, so the interface reports a 29-day-old snapshot.

## Verification results

- Baseline before the follow-up slice: **86 passed**. Latest suite after regional allocation and safe-importer follow-ups: **102 passed**.
- `python -m pip check`: no broken requirements.
- `python -m streamlit config show`: confirms `gatherUsageStats = false` from the project config.
- `git diff --check`: passed; Git emitted only working-copy LF-to-CRLF notices for existing Windows line-ending settings.
- After the lazy-page-import change, all 12 routes were opened in live Chrome and each displayed its page heading without an app-level exception. `AppTest` rendered the dashboard without an exception; its `switch_page` API cannot navigate callable `st.Page` entries because those pages have no script path, so route coverage comes from the live browser check.
- The vulnerability page was visually inspected at emulated 390×844 mobile, 1366×768 laptop, and 1920×1080 desktop viewports. It retained its heading and had no document-level horizontal overflow. The browser accessibility inspector still reports Streamlit form-control label/autocomplete notices; controls expose accessible names in the accessibility tree and should receive a dedicated audit before a public deployment.
- Live Chrome flow: selected Baby (INSEE 77015), configured the severe 30% Gazole shock (baseline €2.25/L; 12,000 km/year; 6.5 L/100 km; 12 months), transmitted the €100 million public-budget assumption, ran the 100-commune allocation, compared five strategies, opened weight sensitivity, and obtained a deterministic budget/fairness explanation with six variants. The generated report was downloaded and visually reviewed on both pages.
- The verified session showed €526.50 annual gross modeled shock, €100 million allocated, €0 unallocated, 100/100 candidate communes funded, 4.2% maximum observed budget share, and commune-level Gini 0.498. These are scenario outputs, not household costs or recipient counts.
- The final browser-generated PDF is `C:\Users\hamza\Downloads\carbovision_rapport_decision (4).pdf`; `pypdf` confirmed 2 pages and source/assumption/allocation text, and Chrome's built-in PDF viewer was used for visual review.

## Local performance measurements

Measurements used the same Python 3.14.6 environment and checked-in data, comparing baseline commit `f03d278` with the current lazy-page-import implementation. These are local samples, not service-level objectives.

| Measure | Baseline | Current | Notes |
|---|---:|---:|---|
| Streamlit server ready | 2.820 s | 2.759 s | Loopback health ready; root returned HTTP 200. |
| First dashboard `AppTest` render | 2.017 s | 3.386 s | No uncaught exceptions; current render includes the expanded dashboard and source joins. |
| Sampled `AppTest` process RSS after render | 206.7 MiB | 241.8 MiB | Current application uses about 35 MiB more in this sample. |
| Warm price and commune data calls | n/a | 10 ms / 8 ms | Cache-warm calls; commune data includes the new motorization join. |
| Score preparation / 100-commune allocation | 12 ms / 17 ms | 19 ms / 16 ms | Deterministic calculations remain small relative to page/data loading. |

The lazy route wrapper improved the expanded dashboard render from 3.574 s to 3.386 s and sampled RSS from 248.5 MiB to 241.8 MiB versus the eager-import implementation. Further memory reduction may be useful for constrained hosting, but should be measured against the full browser flow and data coverage.

## Scientific limits and known prerequisites

- The vulnerability score is exploratory and ecological. Communal indicators cannot establish individual circumstances, eligibility, or causal effects. Suppressed poverty values remain missing.
- The allocation is a territorial-envelope prototype, not a beneficiary model or estimate of avoided household spending. Population is used only as a reference denominator for a user-selected cap.
- The historical fuel data is a sampled weekly station panel and does not support a national 2027 forecast. The forecast view reports backtests and conditional scenario paths, not forecasts.
- Fuel, distance, consumption, aid, and 2027 public budget values are explicit scenario assumptions. The checked-in price snapshot was not refreshed.
- The assistant is deterministic and local; no model, paid service, or credential is configured. Application code has no explicit Fivetran request path, but the live Streamlit browser emitted the metadata-only `viewReport` request noted above. External CI and deployment checks were intentionally not run.
- ReportLab is declared as the only new runtime dependency. Poppler, `pdfplumber`, and Kaleido remain absent. Chrome provided the PDF render check; Plotly static export and hosted browser CI were not tested.
- Directly loading a nested Streamlit route can produce route-prefixed `/_stcore/health` and `host-config` 404 probes before the root service endpoints return 200. In-app navigation and all tested views work; no display failure was observed.

## Next step

Continue with a read-only audit of an authoritative source and file contract for refreshing the checked-in `prix.csv` / `stations.csv` snapshot. Only add a stage-and-validate path if the official contract is suitable; do not refresh the checked-in snapshot or run a write-enabled workflow. Then address the recorded Streamlit accessibility notices and telemetry behavior. Keep the existing branch and working-tree changes; do not commit, push, or run remote workflows unless the user asks.

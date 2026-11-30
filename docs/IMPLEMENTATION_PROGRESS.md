# CARBOVISION 2027 — Implementation progress

Last updated: 2026-11-30
Branch: `codex/p0-budget-allocation`

## Current status

The requested local-first decision-support prototype is implemented and its mandatory dashboard-to-report scenario has been exercised in a live browser. The work remains on the existing feature branch. GitHub read-only review found no open repository issues or pull requests. No remote workflow, dataset refresh, deployment, or push was run.

## Delivered

- Audited the repository, public datasets, dependencies, tests, and agent setup. Installed the selected external and project-specific skills under `.agents/skills/`; pinned sources, licenses, and prerequisites are recorded in `docs/agent-skills-inventory.md`.
- Applied the relevant project skills for data contracts, vulnerability interpretation, budget allocation, scenario calculations, deterministic copilot behavior, and QA. Used the Streamlit and UI/UX guidance for the interface, Playwright/browser guidance for route and scenario checks, and PDF/scientific-writing guidance for the local decision report. GeoPandas and inferential/modeling packages were not added because this implementation uses the existing GeoJSON/Pandas/Plotly stack and the price series does not support a defensible 2027 forecast.
- Added the official RP2023 motorization import as a separate source contract, retained leading-zero identifiers, added 2026 regional contours, and documented provenance and missingness.
- Reworked the executive dashboard and created vulnerability, simulator, territorial allocation, decision laboratory, forecast diagnostics, and deterministic Copilot views while retaining the Streamlit/Python architecture. Translated the remaining English page titles into French.
- Implemented pure, tested score preparation, fuel-shock calculations, allocation objectives and constraints, budget reconciliation, baseline/strategy comparisons, fairness summaries, and weight sensitivity.
- Added a local deterministic Copilot with schema-validated allowlisted tools and safe unsupported-question behavior. It does not call an LLM or read API credentials.
- Added a local ReportLab decision report with scenario assumptions, commune profile, allocation, fairness, sensitivity, source links, and limitations. The report fits two A4 pages in the verified crisis flow.
- Set `browser.gatherUsageStats = false` in `.streamlit/config.toml`. A later live-browser trace still observed a Streamlit `viewReport` POST to a Fivetran endpoint. The inspected request contained browser, app, session, machine, and route metadata, with no project/scenario values or credentials. The setting does not establish network-free browser operation; strict offline use needs a separate telemetry-control review.
- Preserved the checked-in fuel-price snapshot. As of 2026-11-30 its latest row is 2026-11-02, so the interface reports a 28-day-old snapshot.

## Verification results

- `python -X utf8 -m pytest -q`: **86 passed**.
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

Review the final staged diff and make the authorized local commit on `codex/p0-budget-allocation`. Do not stage `.agents/`, root `AGENTS.md`, or `docs/agent-skills-inventory.md`; keep them available for local Codex discovery and audit. Do not push or run remote workflows unless separately requested.

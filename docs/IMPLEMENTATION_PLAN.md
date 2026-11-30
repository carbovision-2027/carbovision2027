# CARBOVISION Implementation Plan

This plan sequences work from the current Streamlit prototype toward a production-quality public-policy decision-support platform. It preserves the existing Streamlit entry point and local data workflow. Every modeled result remains conditional on explicit assumptions.

## Work packages and dependencies

| Priority | Work package | Dependencies | Deliverables | Acceptance criteria |
|---|---|---|---|---|
| P0 | Data provenance and quality foundation | Existing CSV/GeoJSON contracts and official source documentation | Corrected source vintages in UI/docs; coverage and missingness visible; validated inputs reused across analyses | Checked-in headers and source docs agree; suppressed values remain missing; vintage and join coverage are explicit; regression tests pass |
| P0 | Public budget allocation vertical slice | Validated commune data, existing exploratory score, documented allocation objective | Pure deterministic allocation engine; fairness and capacity constraints; baseline comparison; French Streamlit workspace; CSV/JSON export | Budget conservation; infeasible inputs reported; caps/floors independently validated; fixed inputs reproduce the same result; no individual eligibility claim |
| P0 | Executive dashboard and vulnerability intelligence | Data foundation; current public price and commune sources | Coverage-aware national summary, commune map/search, score explanations, sensitivity and comparison | KPIs trace to checked-in data; map distinguishes missingness; references and units visible; no ecological inference |
| P0 | Fuel crisis simulator refinement | Existing `src/simulation.py`; documented scenario assumptions | Percentage/euro shock controls, duration, assumptions, scenario comparison, consistent exports | Pure formula tests cover boundaries; annual/monthly units reconcile; results remain scenario calculations |
| P1 | Decision Lab | Stable score, simulation, and allocation engines | Reproducible saved configurations, cross-strategy and sensitivity comparison, deterministic explanations | Same inputs/data version reproduce results; recommendations name objective and trade-offs |
| P1 | Deterministic-first AI Copilot | Stable analytical functions and tool schemas | French assistant with allowlisted tools and useful no-key fallback | Quantities originate only from tools; invalid arguments and provider errors are handled; arbitrary code execution is impossible |
| P1 | Decision reports | Stable scenario and allocation schemas; verified PDF toolchain | National, regional, departmental, and commune report templates | French text and charts render; report uses selected configuration; page inspection finds no clipping or placeholders |
| P2 | Predictive intelligence | Sufficient historical duration, frequency, coverage, and representativeness | Baseline-first chronological backtests or clearly labeled scenario projections | Leakage-free walk-forward evaluation; forecasts only if validated against baselines; limits shown beside outputs |
| P2 | Performance, security, and release readiness | Stable user flows and representative datasets | Startup/data/map timings, dependency review, accessibility checks, end-to-end browser suite | Before/after measurements recorded; core flows verified at desktop, laptop, and mobile sizes; hosted CI status reported accurately |

## Implementation order

1. Audit the current data contracts, source vintages, and browser flow.
2. Correct stale provenance labels before using the data in policy views.
3. Implement and test the pure allocation model before wiring Streamlit controls.
4. Add a single French-language allocation workspace with transparent assumptions, strategy baselines, a map, fairness diagnostics, and reproducible exports.
5. Run the full test suite and exercise the new browser flow; fix issues before proceeding.
6. Resume the remaining P0 work in order, then P1, then P2. Do not add forecasting or an LLM until their required data and analytical contracts are established.

## Current slice acceptance criteria

- Uses the actual Filosofi 2023, RP 2022, and 2026 commune boundary files and reports their different vintages.
- Scores only complete observed indicator rows; does not impute suppressed poverty values or infer people eligible for aid.
- Defines allocations as hypothetical territorial envelopes, not person-level grants.
- Optimizes a named priority-weighted diminishing-returns objective subject to a total budget, per-territory ceiling, maximum budget share, and optional minimum floor.
- Leaves budget unused when modeled capacities are exhausted and reports infeasibility when the minimum floor conflicts with budget or caps.
- Compares the optimized result with uniform, income-priority, mobility-priority, and existing-index baselines using the same candidate set and constraints.
- Independently checks all returned constraints; tests zero budget, infeasible cases, caps, fairness limits, deterministic output, and budget reconciliation.
- Provides a map, searchable ranking, fairness diagnostics, and CSV plus JSON configuration exports in French.

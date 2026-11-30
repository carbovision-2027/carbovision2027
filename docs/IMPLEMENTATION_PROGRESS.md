# CARBOVISION Implementation Progress

Updated: 2026-11-30

## Current phase

P0 — public budget allocation vertical slice, on branch `codex/p0-budget-allocation`.

## Completed before this slice

- Project-local agent skills and root `AGENTS.md` are present under `.agents/skills/` and at the repository root.
- The initial Streamlit app had eight working pages: dashboard, department map, price analysis, historical-data diagnostic, communes, mobility, simulator, and Decision Lab. The allocation slice adds a ninth.
- Baseline `python -m pytest -q`: **36 passed** (14.55 seconds).
- Streamlit 1.67.0 starts on Python 3.14.6. All eight original routes rendered in Chrome DevTools at desktop size before changes.
- GitHub connector reported no open issues or pull requests for `carbovision-2027/carbovision2027`.

## Audit findings

- Existing architecture is modular: `essence.py`, `src/views/`, `src/ui.py`, `src/visualizations.py`, pure `src/metrics.py` and `src/simulation.py`, and `src/data_loader.py`.
- Checked-in commune income data has 35,014 rows (Filosofi 2023); 30,794 median-income values and 5,242 poverty-rate values are present. Poverty suppression/missingness is substantial and is not imputed.
- Checked-in mobility data has 34,960 rows (RP 2022); car-use share is missing in 246 rows and `taux_motorisation` is entirely missing.
- Commune boundaries are 2026. Mobility uses IRIS geography 2024 aggregated to commune; observed income and mobility vintages/geographies differ.
- For the three available indicators used in the first slice, a complete-case group exists. The existing min-max index is exploratory and uses the comparison population as its normalization reference.
- Existing visible labels that claimed Filosofi/RP 2021 and 2024 boundaries conflicted with source docs and checked-in `annee` values; affected views and README labels were corrected to the actual vintages.
- There is no allocation engine, beneficiary count by commune, individual eligibility field, or observed aid outcome. The first allocation feature must use a clearly labeled territorial planning proxy and cannot estimate recipient counts or real-world burden reduction.
- SciPy 1.18.0 is installed locally but is not declared in `requirements.txt`. The first allocation formulation is separable, concave, and has only one shared budget constraint plus independent bounds; a deterministic water-filling solution avoids adding an undeclared solver dependency.
- Browser inspection found non-blocking 404s for `/_stcore/health` and `/_stcore/host-config` under some directly opened nested route URLs. All route content ultimately rendered; the requests need confirmation in a normal deployment/browser path before treating them as an app defect.
- A dashboard screenshot was visually captured in the browser tool, but the tool denied saving it into the configured workspace. The visual review was therefore inspected inline and not committed as an artifact.

## Skills used for this slice

- `carbovision-data-engineering`: checked the actual CSV contracts, identifiers, vintages, and source documentation.
- `exploratory-data-analysis`: profiled row counts, coverage, missingness, and indicator availability from local public data only.
- `carbovision-vulnerability-modeling`: retained the existing min-max score as an exploratory baseline and documented its reference population and ecological limits.
- `carbovision-budget-optimization`: formulated the objective, constraints, feasibility logic, budget accounting, baselines, and fairness diagnostics before UI work.
- `carbovision-economic-simulation`: kept hypothetical scenario values distinct from observed household outcomes.
- `developing-with-streamlit`: confirmed the installed Streamlit skill route against Streamlit 1.67.0 and followed the existing multipage architecture.
- `ui-ux-pro-max`: applied its data-dense dashboard guidance and accessible control principles; Streamlit remains the implementation authority.
- `scientific-visualization`: applied explicit units, missing-data treatment, color-plus-label encoding, and accessible figure checks.
- `scientific-critical-thinking` and `scientific-writing`: bounded policy claims to the ecological data and recorded evidence, assumptions, and limitations.
- `carbovision-quality-assurance` and `playwright`/browser DevTools: mapped requirements to pure tests and real browser checks.

## Decisions

- No dataset refresh, hosted workflow, external LLM, paid API, or new geospatial package is needed for this slice.
- The optimizer will allocate only hypothetical territorial envelopes. Its cap is a user-selected euro-per-resident planning ceiling; it is not an observed household aid amount or a beneficiary count.
- The comparison objective is a priority-weighted concave utility of allocations. Report it as a modeled allocation objective, never as estimated euros of fuel burden reduced.
- Custom scoring uses observed poverty, inverse median living standard per consumption unit, and commute-by-car share. Rows missing any positively weighted field remain unavailable; suppressed values are not imputed.

## Completed in this slice

- Added `src/optimization.py` with complete-case normalized territorial priorities, deterministic water-filling for the concave objective, explicit floors/caps, infeasibility checks, cent-level budget reconciliation, strategy baselines, allocation Gini, and ±20% weight sensitivity.
- Added 14 focused synthetic tests covering directions and missingness, determinism, caps/floors, infeasibility, unused budgets, budget conservation, objective comparison, index alignment, and weight sensitivity.
- Added the French `/optimisation-aides` Streamlit page, a local subset commune choropleth with department outlines, candidate search, scenario diagnostics, and reproducible CSV/JSON exports. The strategy chart labels each strategy's own objective result.
- Corrected visible source vintages and data availability labels to Filosofi 2023, RP 2022, IRIS 2024, and commune boundaries 2026; kept missing poverty and motorization values missing.
- Added the route and documented the nine-page application and the new allocation module in the README.

## Next implementation steps after this slice

1. Build an executive dashboard with commune coverage, data freshness, verified KPIs, and a data-grounded summary.
2. Add a vulnerability intelligence map with search/drill-down, explicit index contributions, and sensitivity against the current score.
3. Extend the simulator only where formulas, units, and scenario assumptions remain traceable; connect simulator scenarios to budget configuration.
4. Expand Decision Lab, then deterministic no-key assistant and PDF reports after their analytical schemas stabilize.
5. Assess the historical panel for forecast suitability. If it cannot validate a forecast, retain scenario projections and do not label them predictions.
6. Add full end-to-end browser coverage, performance measurements, and release/security checks.

## Verification log

| Check | Result |
|---|---|
| Baseline `python -m pytest -q` | 36 passed in 14.55s |
| Final `python -m pytest -q` | 50 passed in 3.13s |
| Python compile check | `python -m compileall -q src tests essence.py` passed |
| Patch whitespace check | `git diff --check` passed |
| Streamlit `AppTest` | Default scenario and two Plotly charts rendered; €0 budget with a positive floor showed the infeasibility message; score threshold 100 showed the empty-candidate message; no uncaught exceptions |
| Browser route smoke check | All nine routes rendered; the mobility page needed a longer wait for its chart. No app traceback observed. |
| Responsive view check | 1920×949 and 1024×768 rendered; 390×844 request was constrained by Chrome to 500×844. No horizontal overflow; controls stacked at the narrow width. |
| Browser console/network | No JavaScript exception observed. Some direct nested-route opens requested nested `/_stcore/health` and `/_stcore/host-config` paths and received 404; the pages still rendered. |
| Data refresh or workflow | Not run; no dataset was downloaded or overwritten and no hosted workflow was triggered. |
| Performance before/after | No performance optimization was made in this slice, so no before/after improvement is claimed. |
| Hosted CI | Not queried; no workflow was triggered. |
| Baseline screenshot file | Not saved: browser tool denied workspace file output; screenshot reviewed inline |

## Remaining product work

- Finish the other P0 packages: executive dashboard/data-quality indicators, vulnerability map/drill-down, and simulator refinements connected to the allocation configuration.
- Build the wider Decision Lab features, then deterministic-first AI Copilot and PDF reports after analytical schemas stabilize.
- Evaluate historical data suitability before any forecast claim; add real browser end-to-end coverage, performance measurements, accessibility/release and security checks.
- The full pasted demonstration and production platform are not complete; this branch contains one verified P0 vertical slice.

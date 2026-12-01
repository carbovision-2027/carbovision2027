---
name: carbovision-economic-simulation
description: Build or review CARBOVISION fuel-price shock and aid scenarios, their economic assumptions, arithmetic, sensitivity, and public-facing interpretation.
---

# CARBOVISION Economic Simulation

## Activate when

Use this skill for fuel-price shock calculations, annual or monthly exposure, aid coverage, scenario profiles, or extending `src/simulation.py` and its Streamlit view.

## Current model

`src/simulation.py` exposes a validated `FuelShockScenario` and `simuler_scenario`. For a percentage shock, `delta_p = baseline_price × change_pct / 100`; for an absolute shock, `delta_p = change_eur_per_litre`. Then `annual_litres = annual_km × litres_per_100km / 100`, and `gross_period = annual_litres × delta_p × duration_months/12`. The modeled net is `max(0, gross_period - annual_aid × duration_months/12)`; annualized values divide by the period factor. The legacy pure helpers remain available and have their own distinct semantics.

Inputs validate fuel, baseline price, shock mode and bounds, distance up to 100,000 km/year, consumption up to 30 L/100 km, duration 1–60 months, nonnegative aid and budget, optional positive annual income, and geographic scope/code. Defaults are illustrative assumptions, not measured household behavior.

## Workflow

1. State the question, unit of analysis, time horizon, price change, usage assumptions, aid rule, and whether values are nominal or real.
2. Separate observed data from scenario inputs. Record sources, units, ranges, and rationale for each assumed value.
3. Implement equations in pure functions in `src/simulation.py`; keep Streamlit controls and presentation in `src/views/simulateur.py`.
4. Show gross period and annualized cost, aid, and the lower-bounded net result together. The current scenario model clips net cost at zero when aid exceeds modeled gross cost; explain that rule and do not imply that excess aid is modeled as cash income.
5. Vary the major assumptions and report how results change. Compare any new model with the existing deterministic formula.
6. Describe scope, limitations, and uncertainty beside outputs and in exports.

## Scientific and technical constraints

- A scenario is a conditional calculation, not a forecast of 2027 prices, travel, consumption, household costs, or policy impact.
- Actual household kilometres and fuel consumption for modest-income households are not observed in the project data. Do not portray illustrative profiles as measured household behavior.
- Check units through every operation: kilometres/year, litres/100 km, euros/litre, euros/year, and euros/month.
- Validate bounds and handle zero or negative gross cost change explicitly. Avoid dividing by zero or presenting undefined coverage as zero.
- A fixed aid amount can make net cost change negative. Preserve the arithmetic and explain the interpretation rather than clipping the net value.
- Fuel station price panels do not measure the price paid by a specific household.

## Validation and testing

- Add boundary tests for zero distance, zero consumption, no price change, a price decrease, aid equal to or above gross cost, and invalid ranges.
- Check the formula by hand with a small known example and verify monotonicity as price change or usage assumptions rise.
- Confirm annual and monthly quantities reconcile and aid coverage stays within its documented range.
- Run `python -m pytest` after changes and compare results with the current `tests/test_simulation.py` baseline.

## Common mistakes

- Calling hypothetical 2027 values predictions.
- Mixing total price with price change per litre.
- Labeling profile defaults as observed household statistics.
- Clipping negative net cost without disclosing it.
- Showing aid coverage without gross cost change or assumptions.

## Definition of done

Equations, units, assumptions, and scenario scope are visible; all input and edge cases are validated; outputs reconcile; sensitivity and baseline comparisons are available; tests pass; and no claim exceeds the modeled quantities.

## References

Use `src/simulation.py`, `src/views/simulateur.py`, `src/visualizations.py`, and `tests/test_simulation.py` as the current implementation contract.

---
name: carbovision-budget-optimization
description: Formulate, solve, explain, and validate public fuel-aid allocation scenarios with explicit objectives, constraints, budget accounting, feasibility, fairness, and baseline comparisons.
---

# CARBOVISION Budget Optimization

## Activate when

Use this skill for allocating a fixed public budget, selecting a targeting rule, comparing distribution policies, or validating an optimization model. Use it with `carbovision-vulnerability-modeling` when the objective relies on vulnerability indicators.

## Current project boundary

`src/optimization.py` implements deterministic territorial envelope scenarios. Its optimized strategy maximizes `Σ s_i C_i ln(1 + x_i/C_i)` using bounded water-filling and cent reconciliation. `src/views/optimisation_aides.py` compares it with uniform, low-income-priority, mobility-priority, and existing vulnerability-priority baselines. This is not a household eligibility or beneficiary-count model; no individual aid outcomes are present.

## Formulation workflow

1. Ask for or locate the authorized budget, policy objective, eligible unit, benefit amount or cost, caps, eligibility rules, geographic scope, and any fairness requirements.
2. Identify the unit of each variable. In the current optimizer `x_i` is a euro envelope for commune `i`; `C_i` is its territorial capacity; `s_i` is a normalized territorial priority; `B` is the hypothetical public budget. Never relabel these as household benefits.
3. Preserve the implemented optimization problem and explain it before comparing outputs. The current optimized allocation solves:

   `maximize Σ_i s_i C_i ln(1 + x_i/C_i)`

   subject to `Σ_i x_i ≤ B`, `floor_i ≤ x_i ≤ min(population_i × cap_per_resident, B × max_share)`.

   The water-filling solution uses cent-level reconciliation. Do not silently substitute a household-beneficiary formulation; if a future model needs integer beneficiary counts `z_i`, require sourced eligible counts `N_i` and fixed grant costs `a_i`.

4. For a different policy model only, write the proposed optimization problem before choosing a solver. For example, with allocation amount `x_i` for unit `i`, cost coefficient `c_i`, capacity `cap_i`, policy weight `w_i`, and concave utility `u_i`:

   `maximize Σ_i w_i u_i(x_i)`

   subject to `Σ_i c_i x_i ≤ B`, `0 ≤ x_i ≤ cap_i`, and every approved eligibility or fairness constraint.

   For a fixed grant `a_i` and integer count `z_i`, use `maximize Σ_i w_i z_i` subject to `Σ_i a_i z_i ≤ B`, `0 ≤ z_i ≤ N_i`, and `z_i` integer. `N_i` must be sourced; do not infer it from population or income aggregates.
5. Check dimensional consistency, bound validity, integer requirements, mutually conflicting rules, and feasible ranges before solving.
6. Solve only after feasibility is established. If constraints conflict, report the conflict and explicit policy trade-offs; do not silently relax a constraint.
7. Compare with all current baselines under identical candidates, budget, caps, and weights. Report objective share, allocations, unused budget, capacity, Gini, and funded communes.

## Budget and feasibility requirements

- Define spending as `spent = Σ_i c_i x_i` and unspent funds as `unused = B - spent`.
- Enforce `0 ≤ spent ≤ B`, `unused ≥ 0`, and `spent + unused = B` within a stated numerical tolerance. After currency rounding, reconcile any remainder explicitly.
- Require exact spending `spent = B` only when policy requires it and the feasible set can satisfy it. Otherwise retain and report the unspent amount.
- Validate all bounds and constraints on the returned solution independently of the solver. Reject non-finite values, violations, duplicate units, invalid costs, and infeasible solver statuses.
- A feasible result must satisfy caps, eligibility, budget, and declared fairness constraints. A solver's success flag alone is insufficient.

## Fairness analysis

- Define groups and denominators from lawful, available data before calculating fairness metrics.
- Compare benefit per eligible unit or per defined need unit, geographic distribution, coverage, and unmet need where those quantities exist.
- Show trade-offs between the primary objective and fairness constraints. Test outcomes under alternative reasonable weights and constraints.
- Commune-level poverty and mobility fields cannot identify eligible individuals. Keep a commune scenario labeled as territorial and exploratory unless person-level eligibility data and policy rules are provided and authorized.

## Technical and scientific constraints

- Do not invent beneficiaries, eligibility, costs, needs, or policy objectives.
- Keep allocation scenarios separate from observed outcomes and label every assumed input.
- Preserve the non-causal, ecological limits of the underlying data. Do not present an optimized score as a verified list of recipients.
- The current optimizer is implemented with NumPy and does not add a solver dependency. Inspect `requirements.txt` before changing the algorithm or introducing a solver.

## Validation and testing

- Test feasible and infeasible instances, zero budget, zero or invalid costs, caps, integer counts, exact-spend and at-most-spend modes, budget conservation, rounding, and fairness boundaries.
- Check each returned constraint independently and verify deterministic behavior for fixed inputs and solver settings.
- Compare every proposal with the stated baselines and repeat under sensitivity scenarios.
- Run `python -m pytest` and add focused tests for the optimizer before connecting it to the Streamlit interface.

## Common mistakes

- Optimizing a score before defining what the policy objective means.
- Treating a commune's population as its eligible beneficiary count.
- Spending beyond the authorized budget after rounding.
- Hiding infeasibility by dropping a constraint or changing a fairness definition.
- Reporting an optimization output without a baseline, unmet-need view, or sensitivity analysis.

## Definition of done

Inputs and policy assumptions are sourced, the objective and constraints are explicit, feasibility is checked, all budget arithmetic reconciles, fairness and baseline comparisons are visible, independent validation and tests pass, and the result is labeled at its supported unit of analysis.

## References

Use `src/simulation.py`, `tests/test_simulation.py`, `docs/data_card.md`, and `docs/SOURCES_IMPORT.md` for available calculations and data limits.

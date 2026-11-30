"""Deterministic territorial allocation scenarios (not beneficiary assignment).

The model allocates hypothetical euro envelopes across communes. It has no
commune-level eligible-household counts or observed aid outcomes, so its output
is a priority-weighted allocation scenario, not estimated burden reduction.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
import math

import numpy as np
import pandas as pd

from src import metrics

SCORE_REVENUS = "priorite_revenu"
SCORE_MOBILITE = "priorite_mobilite"
SCORE_VULNERABILITE = "priorite_vulnerabilite"
SCORE_PERSONNALISE = "priorite_personnalisee"

CHAMPS_SCORE = {
    "taux_pauvrete": {"sens": 1, "libelle": "Taux de pauvreté"},
    "revenu_median_uc": {"sens": -1, "libelle": "Niveau de vie médian par UC"},
    "part_voiture_travail": {"sens": 1, "libelle": "Voiture domicile-travail"},
}
POIDS_VULNERABILITE_BASE = {
    "taux_pauvrete": 1.0,
    "revenu_median_uc": 1.0,
    "part_voiture_travail": 1.0,
}
MODELE_VERSION = "allocation-territoriale-waterfill-log-v1"
TOLERANCE_EUR = 0.01


class AllocationInfeasibleError(ValueError):
    """Raised when declared floors, ceilings, and budget cannot all hold."""


@dataclass(frozen=True)
class AllocationControls:
    budget_eur: float
    plafond_eur_par_resident: float
    part_max_budget: float
    plancher_eur: float = 0.0


def _validate_controls(controls: AllocationControls) -> None:
    names = {
        "budget_eur": controls.budget_eur,
        "plafond_eur_par_resident": controls.plafond_eur_par_resident,
        "part_max_budget": controls.part_max_budget,
        "plancher_eur": controls.plancher_eur,
    }
    if any(not math.isfinite(float(v)) for v in names.values()):
        raise ValueError("Les paramètres budgétaires doivent être finis.")
    if controls.budget_eur < 0 or controls.plafond_eur_par_resident < 0 or controls.plancher_eur < 0:
        raise ValueError("Le budget, le plafond et le plancher doivent être positifs ou nuls.")
    if not 0 <= controls.part_max_budget <= 1:
        raise ValueError("La part maximale par commune doit être comprise entre 0 et 1.")


def _cents_round(value: float) -> int:
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _cents_floor(value: float) -> int:
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_FLOOR))


def _cents_ceil(value: float) -> int:
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_CEILING))


def recombiner_priorites(scores: pd.DataFrame, poids: dict[str, float]) -> pd.Series:
    """Combine normalized indicators while keeping the established min-max bounds."""
    unknown = set(poids) - set(CHAMPS_SCORE)
    if unknown:
        raise ValueError(f"Indicateurs inconnus : {', '.join(sorted(unknown))}")
    if any(not math.isfinite(float(v)) or float(v) < 0 for v in poids.values()):
        raise ValueError("Les poids doivent être finis et positifs ou nuls.")
    total = sum(float(v) for v in poids.values())
    if total <= 0:
        raise ValueError("Au moins un indicateur doit avoir un poids positif.")
    result = pd.Series(0.0, index=scores.index, dtype=float)
    for column, weight in poids.items():
        if weight > 0:
            score_column = f"score_{column}"
            if score_column not in scores:
                raise ValueError(f"Score normalisé absent : {score_column}")
            result = result + scores[score_column] * (float(weight) / total)
    return result


def preparer_scores(communes: pd.DataFrame, poids_personnalises: dict[str, float]) -> pd.DataFrame:
    """Add comparable 0–1 territorial priorities without imputing missing data.

    Min-max bounds are calculated on the full passed comparison population,
    before UI thresholds and top-N display limits are applied.
    """
    required = {"code_insee", "nom_commune", "population", *CHAMPS_SCORE}
    missing = sorted(required - set(communes.columns))
    if missing:
        raise ValueError(f"Colonnes communales manquantes : {', '.join(missing)}")
    if communes["code_insee"].isna().any() or communes["code_insee"].duplicated().any():
        raise ValueError("Chaque commune doit avoir un code INSEE unique et renseigné.")
    if not poids_personnalises:
        raise ValueError("Au moins un indicateur doit avoir un poids positif.")
    unknown = set(poids_personnalises) - set(CHAMPS_SCORE)
    if unknown:
        raise ValueError(f"Indicateurs inconnus : {', '.join(sorted(unknown))}")
    if any(not math.isfinite(float(v)) or float(v) < 0 for v in poids_personnalises.values()):
        raise ValueError("Les poids doivent être finis et positifs ou nuls.")
    if sum(float(v) for v in poids_personnalises.values()) <= 0:
        raise ValueError("Au moins un indicateur doit avoir un poids positif.")

    out = communes.copy()
    for column, spec in CHAMPS_SCORE.items():
        values = pd.to_numeric(out[column], errors="coerce")
        out[f"score_{column}"] = metrics.normaliser_min_max(values, spec["sens"])

    out[SCORE_REVENUS] = out["score_revenu_median_uc"]
    out[SCORE_MOBILITE] = out["score_part_voiture_travail"]
    out[SCORE_VULNERABILITE] = metrics.indice_vulnerabilite(
        out, POIDS_VULNERABILITE_BASE
    ) / 100.0
    out[SCORE_PERSONNALISE] = recombiner_priorites(out, poids_personnalises)
    out["donnees_completes"] = out[list(f"score_{column}" for column in CHAMPS_SCORE)].notna().all(axis=1)
    return out


def _equal_amounts(capacities: list[int], floors: list[int], target_cents: int,
                   codes: list[str]) -> list[int]:
    """Equal-euro baseline with caps, floor, and deterministic cent rounding."""
    allocated = floors.copy()
    remaining = target_cents - sum(allocated)
    active = [i for i, cap in enumerate(capacities) if cap > allocated[i]]
    while remaining > 0 and active:
        base, residual = divmod(remaining, len(active))
        if base == 0:
            for i in sorted(active, key=lambda j: codes[j])[:residual]:
                allocated[i] += 1
            remaining = 0
            break
        saturated = [i for i in active if capacities[i] - allocated[i] <= base]
        if saturated:
            for i in saturated:
                amount = capacities[i] - allocated[i]
                allocated[i] += amount
                remaining -= amount
            active = [i for i in active if i not in set(saturated)]
            continue
        for i in active:
            allocated[i] += base
        remaining -= base * len(active)
        for i in sorted(active, key=lambda j: codes[j])[:remaining]:
            allocated[i] += 1
        remaining = 0
    return allocated


def _round_solution(values: np.ndarray, floors: list[int], capacities: list[int],
                    target_cents: int, codes: list[str]) -> list[int]:
    rounded = [min(capacities[i], max(floors[i], int(math.floor(float(v) + 1e-7))))
               for i, v in enumerate(values)]
    remainder = target_cents - sum(rounded)
    fractions = [float(values[i]) - math.floor(float(values[i])) for i in range(len(values))]
    if remainder > 0:
        order = sorted(range(len(values)), key=lambda i: (-fractions[i], codes[i]))
        while remainder > 0:
            advanced = False
            for i in order:
                if rounded[i] < capacities[i]:
                    rounded[i] += 1
                    remainder -= 1
                    advanced = True
                    if remainder == 0:
                        break
            if not advanced:
                raise RuntimeError("Arrondi impossible sans dépasser un plafond.")
    elif remainder < 0:
        order = sorted(range(len(values)), key=lambda i: (fractions[i], codes[i]))
        while remainder < 0:
            advanced = False
            for i in order:
                if rounded[i] > floors[i]:
                    rounded[i] -= 1
                    remainder += 1
                    advanced = True
                    if remainder == 0:
                        break
            if not advanced:
                raise RuntimeError("Réconciliation impossible sans violer un plancher.")
    return rounded


def _weighted_log_allocation(priorities: list[float], capacities: list[int], floors: list[int],
                             target_cents: int, codes: list[str]) -> list[int]:
    """Maximize Σ pᵢ cᵢ log(1 + xᵢ/cᵢ) by exact KKT water filling.

    The utility is strictly concave for pᵢ > 0. If pᵢ is zero, that commune
    receives its declared floor; any otherwise-unassigned remainder is spread
    equally across zero-priority capacities as a lexicographic tie-break.
    """
    lower = np.asarray(floors, dtype=float)
    caps = np.asarray(capacities, dtype=float)
    p = np.asarray(priorities, dtype=float)
    target_cents = int(target_cents)
    floor_total = int(sum(floors))
    remainder = target_cents - floor_total
    positive = p > 0
    positive_extra_capacity = int(sum(capacities[i] - floors[i] for i in range(len(p)) if positive[i]))
    if remainder >= positive_extra_capacity:
        values = lower.copy()
        values[positive] = caps[positive]
        remaining_after_positive = remainder - positive_extra_capacity
        zero_indices = [i for i in range(len(p)) if not positive[i]]
        if remaining_after_positive > 0:
            if not zero_indices:
                raise RuntimeError("Le budget cible excède la capacité totale validée.")
            zero_cap = [capacities[i] for i in zero_indices]
            zero_floor = [floors[i] for i in zero_indices]
            zero_codes = [codes[i] for i in zero_indices]
            zero_target = sum(zero_floor) + remaining_after_positive
            zero_values = _equal_amounts(zero_cap, zero_floor, zero_target, zero_codes)
            values[zero_indices] = zero_values
    else:
        low = 0.0
        high = float(max(p))

        def at(multiplier: float) -> np.ndarray:
            if multiplier <= 0:
                return np.where(positive, caps, lower)
            raw = caps * (p / multiplier - 1.0)
            return np.maximum(lower, np.minimum(caps, raw))

        for _ in range(120):
            mid = (low + high) / 2.0
            current = at(mid)
            if float(current.sum()) > target_cents:
                low = mid
            else:
                high = mid
        values = at((low + high) / 2.0)

    return _round_solution(values, floors, capacities, target_cents, codes)


def _check_solution(allocations: list[int], capacities: list[int], floors: list[int],
                    budget_cents: int) -> None:
    if any(value < floors[i] for i, value in enumerate(allocations)):
        raise RuntimeError("La solution viole un plancher territorial.")
    if any(value > capacities[i] for i, value in enumerate(allocations)):
        raise RuntimeError("La solution dépasse un plafond territorial.")
    if any(value < 0 for value in allocations) or sum(allocations) > budget_cents:
        raise RuntimeError("La solution viole la contrainte budgétaire.")


def _gini(values: np.ndarray) -> float:
    if values.size == 0 or float(values.sum()) <= 0:
        return 0.0
    ordered = np.sort(values.astype(float))
    n = len(ordered)
    return float((2 * np.dot(np.arange(1, n + 1), ordered) / (n * ordered.sum())) - (n + 1) / n)


def comparer_allocations(candidates: pd.DataFrame, controls: AllocationControls,
                         priorities_personnalisees: pd.Series) -> dict[str, object]:
    """Compare five strategies under identical candidate set and constraints.

    All strategy outputs are annual territorial envelopes. `score_objectif_pct`
    evaluates every strategy using the same user-weighted concave objective.
    """
    _validate_controls(controls)
    required = {"code_insee", "nom_commune", "population", SCORE_REVENUS,
                SCORE_MOBILITE, SCORE_VULNERABILITE}
    missing = sorted(required - set(candidates.columns))
    if missing:
        raise ValueError(f"Colonnes de candidats manquantes : {', '.join(missing)}")
    if candidates.empty:
        raise ValueError("Aucune commune candidate à l'allocation.")
    if len(priorities_personnalisees) != len(candidates):
        raise ValueError("Le nombre de priorités ne correspond pas aux communes candidates.")
    if not priorities_personnalisees.index.equals(candidates.index):
        priorities_personnalisees = priorities_personnalisees.reindex(candidates.index)

    d = candidates.copy().sort_values("code_insee", kind="stable").reset_index(drop=True)
    if d["code_insee"].isna().any() or d["code_insee"].duplicated().any():
        raise ValueError("Les codes INSEE des candidats doivent être uniques et renseignés.")
    # Preserve priority alignment by code, not by the current dataframe index.
    custom_by_code = dict(zip(
        candidates["code_insee"].astype(str),
        pd.to_numeric(priorities_personnalisees, errors="coerce").to_numpy(dtype=float),
    ))
    d[SCORE_PERSONNALISE] = d["code_insee"].astype(str).map(custom_by_code)
    populations = pd.to_numeric(d["population"], errors="coerce").to_numpy(dtype=float)
    if (not np.isfinite(populations).all()) or (populations <= 0).any():
        raise ValueError("Les populations candidates doivent être finies et strictement positives.")

    priority_cols = [SCORE_REVENUS, SCORE_MOBILITE, SCORE_VULNERABILITE, SCORE_PERSONNALISE]
    for column in priority_cols:
        values = pd.to_numeric(d[column], errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(values).all() or (values < 0).any() or (values > 1).any():
            raise ValueError(f"Les priorités {column} doivent être finies et comprises entre 0 et 1.")
        d[column] = values

    budget_cents = _cents_round(controls.budget_eur)
    max_share_cents = _cents_floor(controls.budget_eur * controls.part_max_budget)
    capacities = [min(_cents_floor(pop * controls.plafond_eur_par_resident), max_share_cents)
                  for pop in populations]
    floors = [_cents_ceil(controls.plancher_eur)] * len(d)
    total_floor = sum(floors)
    target_cents = min(budget_cents, sum(capacities))

    if any(floors[i] > capacities[i] for i in range(len(d))):
        raise AllocationInfeasibleError(
            "Le plancher par commune dépasse au moins un plafond (population ou part maximale du budget)."
        )
    if total_floor > budget_cents:
        raise AllocationInfeasibleError(
            f"Le plancher total ({total_floor / 100:,.2f} €) dépasse le budget ({budget_cents / 100:,.2f} €)."
        )

    codes = d["code_insee"].astype(str).tolist()
    if target_cents < total_floor:
        raise AllocationInfeasibleError("La capacité totale ne permet pas de respecter le plancher déclaré.")

    strategy_priorities = {
        "revenu": d[SCORE_REVENUS].tolist(),
        "mobilite": d[SCORE_MOBILITE].tolist(),
        "vulnerabilite": d[SCORE_VULNERABILITE].tolist(),
        "optimisee": d[SCORE_PERSONNALISE].tolist(),
    }
    solutions: dict[str, list[int]] = {}
    solutions["uniforme"] = _equal_amounts(capacities, floors, target_cents, codes)
    for name, values in strategy_priorities.items():
        solutions[name] = _weighted_log_allocation(values, capacities, floors, target_cents, codes)
    for allocation in solutions.values():
        _check_solution(allocation, capacities, floors, budget_cents)

    cap_eur = np.asarray(capacities, dtype=float) / 100.0
    custom = d[SCORE_PERSONNALISE].to_numpy(dtype=float)
    maximum_objective = float(np.sum(custom * cap_eur * math.log(2.0)))
    detail = d[["code_insee", "nom_commune", "population", *priority_cols]].copy()
    detail["plafond_territorial_eur"] = cap_eur
    objective_rows = []
    allocation_cols = {
        "uniforme": "allocation_uniforme_eur",
        "revenu": "allocation_revenu_eur",
        "mobilite": "allocation_mobilite_eur",
        "vulnerabilite": "allocation_vulnerabilite_eur",
        "optimisee": "allocation_optimisee_eur",
    }
    for strategy, cents in solutions.items():
        allocated_eur = np.asarray(cents, dtype=float) / 100.0
        detail[allocation_cols[strategy]] = allocated_eur
        if maximum_objective > 0:
            objective_value = float(np.sum(
                custom * cap_eur * np.log1p(np.divide(
                    allocated_eur, cap_eur, out=np.zeros_like(allocated_eur), where=cap_eur > 0
                ))
            ))
            objective_share = objective_value / maximum_objective
        else:
            objective_value = 0.0
            objective_share = 0.0
        spent_cents = sum(cents)
        funded = allocated_eur > 0
        objective_rows.append({
            "strategie": strategy,
            "allocation_eur": spent_cents / 100.0,
            "reste_budget_eur": (budget_cents - spent_cents) / 100.0,
            "part_objectif_pct": objective_share * 100.0,
            "communes_financees": int(funded.sum()),
            "couverture_communes_pct": float(funded.mean() * 100.0),
            "gini_enveloppes_communales": _gini(allocated_eur),
            "part_max_budget_observee": (float(allocated_eur.max() / (budget_cents / 100.0))
                                           if budget_cents > 0 else 0.0),
            "utilite_modelee": objective_value,
        })

    detail["allocation_par_resident_eur"] = (
        detail["allocation_optimisee_eur"] / detail["population"]
    )
    detail["part_budget_optimisee_pct"] = (
        detail["allocation_optimisee_eur"] / (budget_cents / 100.0) * 100.0
        if budget_cents > 0 else 0.0
    )
    summary = pd.DataFrame(objective_rows)
    solution = solutions["optimisee"]
    spent_cents = sum(solution)
    unused_cents = budget_cents - spent_cents
    return {
        "status": "optimal",
        "modele": MODELE_VERSION,
        "detail": detail,
        "comparaison": summary,
        "budget_eur": budget_cents / 100.0,
        "alloue_eur": spent_cents / 100.0,
        "reste_eur": (budget_cents - spent_cents) / 100.0,
        "capacite_totale_eur": sum(capacities) / 100.0,
        "utilite_modelee": float(summary.loc[summary["strategie"] == "optimisee", "utilite_modelee"].iloc[0]),
        "utilite_max_theorique": maximum_objective,
        "controle_budget_ok": spent_cents <= budget_cents,
        "controle_plafonds_ok": all(solution[i] <= capacities[i] for i in range(len(solution))),
        "controle_planchers_ok": all(solution[i] >= floors[i] for i in range(len(solution))),
        "controle_reconciliation_ok": spent_cents + unused_cents == budget_cents,
        "gini_enveloppes_communales": _gini(np.asarray(solution, dtype=float) / 100.0),
    }


def sensibilite_ponderations(candidates: pd.DataFrame, controls: AllocationControls,
                             poids_base: dict[str, float], resultat_base: dict[str, object],
                             variation: float = 0.2) -> pd.DataFrame:
    """Vary each positive weight ±20%, fixing candidates and min-max bounds."""
    if not math.isfinite(variation) or not 0 < variation < 1:
        raise ValueError("La variation relative doit être comprise entre 0 et 1.")
    base = resultat_base["detail"].set_index("code_insee")["allocation_optimisee_eur"]
    lignes = []
    for indicator, value in poids_base.items():
        if value <= 0:
            continue
        for factor in (1.0 - variation, 1.0 + variation):
            weights = dict(poids_base)
            weights[indicator] = value * factor
            priority = recombiner_priorites(candidates, weights)
            alternative = comparer_allocations(candidates, controls, priority)
            allocation = alternative["detail"].set_index("code_insee")["allocation_optimisee_eur"]
            allocation = allocation.reindex(base.index).fillna(0.0)
            changes = (allocation - base).abs()
            base_spend = float(base.sum())
            moved_share = float(changes.sum() / (2 * base_spend) * 100) if base_spend > 0 else 0.0
            top_n = min(10, len(base))
            top_overlap = (
                len(set(base.nlargest(top_n).index) & set(allocation.nlargest(top_n).index)) / top_n
                if top_n > 0 and base_spend > 0 else math.nan
            )
            lignes.append({
                "indicateur": CHAMPS_SCORE[indicator]["libelle"],
                "variation_poids": f"{(factor - 1) * 100:+.0f} %",
                "part_budget_redistribuee_pct": moved_share,
                "communes_allocation_modifiee_pct": float((changes > TOLERANCE_EUR).mean() * 100),
                "part_top10_conservee": top_overlap,
            })
    return pd.DataFrame(lignes)

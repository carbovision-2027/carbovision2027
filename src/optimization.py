"""Deterministic territorial allocation scenarios (not beneficiary assignment).

The model allocates hypothetical euro envelopes across communes. Its optional
exposure mode caps envelopes at a clearly labeled gross-burden proxy; it does not
estimate eligible households or observed aid outcomes.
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
MODELE_EXPOSITION_VERSION = "allocation-priorite-lineaire-exposition-v1"
TOLERANCE_EUR = 0.01


class AllocationInfeasibleError(ValueError):
    """Raised when declared floors, ceilings, and budget cannot all hold."""


@dataclass(frozen=True)
class AllocationControls:
    budget_eur: float
    plafond_eur_par_resident: float
    part_max_budget: float
    plancher_eur: float = 0.0
    part_max_budget_region: float = 1.0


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
    if not 0 <= controls.part_max_budget_region <= 1:
        raise ValueError("La part maximale par région doit etre comprise entre 0 et 1.")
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


def _linear_priority_allocation(priorities: list[float], capacities: list[int], floors: list[int],
                                budget_cents: int, codes: list[str]) -> list[int]:
    """Maximize Σ priorityᵢ × allocationᵢ in cents.

    Higher-priority communes are filled first up to their exposure/capacity cap.
    Equal-priority ties are spread as evenly as possible for a deterministic
    lexicographic fairness tie-break. Zero-priority capacity is left unspent.
    """
    allocated = floors.copy()
    remaining = budget_cents - sum(allocated)
    if remaining < 0:
        raise AllocationInfeasibleError("Les planchers dépassent le budget disponible.")
    by_priority: dict[float, list[int]] = {}
    for i, priority in enumerate(priorities):
        if priority > 0 and capacities[i] > allocated[i]:
            by_priority.setdefault(float(priority), []).append(i)

    for priority in sorted(by_priority, reverse=True):
        if remaining <= 0:
            break
        indices = by_priority[priority]
        group_capacities = [capacities[i] for i in indices]
        group_floors = [allocated[i] for i in indices]
        group_codes = [codes[i] for i in indices]
        extra_capacity = sum(cap - floor for cap, floor in zip(group_capacities, group_floors))
        group_spend = min(remaining, extra_capacity)
        group_solution = _equal_amounts(
            group_capacities, group_floors, sum(group_floors) + group_spend, group_codes
        )
        for i, amount in zip(indices, group_solution):
            allocated[i] = amount
        remaining -= group_spend
    return allocated


def _region_indices(regions: list[str]) -> dict[str, list[int]]:
    grouped: dict[str, list[int]] = {}
    for index, region in enumerate(regions):
        grouped.setdefault(str(region), []).append(index)
    return grouped


def _round_region_values(values: np.ndarray, floors: list[int], capacities: list[int],
                         target_cents: int, regions: list[str], region_caps: dict[str, int],
                         codes: list[str]) -> list[int]:
    """Reconcile a continuous solution to cents while retaining commune and region caps."""
    rounded = [min(capacities[i], max(floors[i], int(math.floor(float(value) + 1e-7))))
               for i, value in enumerate(values)]
    groups = _region_indices(regions)
    region_totals = {region: sum(rounded[i] for i in indices)
                     for region, indices in groups.items()}
    fractions = [float(values[i]) - math.floor(float(values[i])) for i in range(len(values))]
    remainder = int(target_cents) - sum(rounded)
    if remainder > 0:
        order = sorted(range(len(values)), key=lambda i: (-fractions[i], regions[i], codes[i]))
        while remainder > 0:
            advanced = False
            for index in order:
                region = regions[index]
                if rounded[index] < capacities[index] and region_totals[region] < region_caps[region]:
                    rounded[index] += 1
                    region_totals[region] += 1
                    remainder -= 1
                    advanced = True
                    if remainder == 0:
                        break
            if not advanced:
                raise RuntimeError("Cent reconciliation would exceed a regional cap.")
    elif remainder < 0:
        order = sorted(range(len(values)), key=lambda i: (fractions[i], regions[i], codes[i]))
        while remainder < 0:
            advanced = False
            for index in order:
                if rounded[index] > floors[index]:
                    rounded[index] -= 1
                    remainder += 1
                    advanced = True
                    if remainder == 0:
                        break
            if not advanced:
                raise RuntimeError("Cent reconciliation would violate a territorial floor.")
    return rounded


def _equal_values_at_level(capacities: np.ndarray, floors: np.ndarray, level: float) -> np.ndarray:
    return np.maximum(floors, np.minimum(capacities, level))


def _regional_equal_allocation(capacities: list[int], floors: list[int], target_cents: int,
                               regions: list[str], region_caps: dict[str, int],
                               codes: list[str]) -> list[int]:
    """Equalize envelope amounts subject to commune floors/caps and regional ceilings."""
    caps = np.asarray(capacities, dtype=float)
    lower = np.asarray(floors, dtype=float)
    groups = _region_indices(regions)
    floor_total = sum(floors)
    if target_cents < floor_total:
        raise AllocationInfeasibleError("Territorial floors exceed the available budget.")

    def values_at(level: float) -> np.ndarray:
        values = _equal_values_at_level(caps, lower, level)
        for region, indices_list in groups.items():
            indices = np.asarray(indices_list, dtype=int)
            if float(values[indices].sum()) <= region_caps[region]:
                continue
            low, high = 0.0, float(caps[indices].max(initial=0.0))
            for _ in range(100):
                mid = (low + high) / 2.0
                local = _equal_values_at_level(caps[indices], lower[indices], mid)
                if float(local.sum()) > region_caps[region]:
                    high = mid
                else:
                    low = mid
            values[indices] = _equal_values_at_level(caps[indices], lower[indices], (low + high) / 2.0)
        return values

    if target_cents == floor_total:
        return floors.copy()
    low, high = 0.0, float(max(capacities, default=0))
    for _ in range(120):
        mid = (low + high) / 2.0
        if float(values_at(mid).sum()) < target_cents:
            low = mid
        else:
            high = mid
    values = values_at((low + high) / 2.0)
    return _round_region_values(values, floors, capacities, target_cents, regions, region_caps, codes)


def _log_values_at_multiplier(priorities: np.ndarray, capacities: np.ndarray,
                              floors: np.ndarray, multiplier: float) -> np.ndarray:
    positive = priorities > 0
    if multiplier <= 0:
        return np.where(positive, capacities, floors)
    raw = capacities * (priorities / multiplier - 1.0)
    return np.maximum(floors, np.minimum(capacities, np.where(positive, raw, floors)))


def _regional_log_values_at_multiplier(priorities: np.ndarray, capacities: np.ndarray,
                                       floors: np.ndarray, regions: list[str],
                                       region_caps: dict[str, int], multiplier: float) -> np.ndarray:
    values = _log_values_at_multiplier(priorities, capacities, floors, multiplier)
    for region, indices_list in _region_indices(regions).items():
        indices = np.asarray(indices_list, dtype=int)
        if float(values[indices].sum()) <= region_caps[region] + 1e-8:
            continue
        local_priorities = priorities[indices]
        low = multiplier
        high = max(float(local_priorities.max(initial=0.0)), low)
        for _ in range(120):
            mid = (low + high) / 2.0
            local = _log_values_at_multiplier(local_priorities, capacities[indices], floors[indices], mid)
            if float(local.sum()) > region_caps[region]:
                low = mid
            else:
                high = mid
        values[indices] = _log_values_at_multiplier(
            local_priorities, capacities[indices], floors[indices], (low + high) / 2.0
        )
    return values


def _regional_log_allocation(priorities: list[float], capacities: list[int], floors: list[int],
                             target_cents: int, regions: list[str], region_caps: dict[str, int],
                             codes: list[str]) -> list[int]:
    """KKT water filling with a regional budget ceiling and equal zero-priority tie-break."""
    p = np.asarray(priorities, dtype=float)
    caps = np.asarray(capacities, dtype=float)
    lower = np.asarray(floors, dtype=float)
    floor_total = sum(floors)
    if target_cents == floor_total:
        return floors.copy()

    max_positive = _regional_log_values_at_multiplier(p, caps, lower, regions, region_caps, 0.0)
    positive_target = min(target_cents, int(round(float(max_positive.sum()))))
    if positive_target == floor_total:
        allocated = floors.copy()
    else:
        low, high = 0.0, float(p.max(initial=0.0))
        for _ in range(120):
            mid = (low + high) / 2.0
            current = _regional_log_values_at_multiplier(p, caps, lower, regions, region_caps, mid)
            if float(current.sum()) > positive_target:
                low = mid
            else:
                high = mid
        values = _regional_log_values_at_multiplier(
            p, caps, lower, regions, region_caps, (low + high) / 2.0
        )
        allocated = _round_region_values(values, floors, capacities, positive_target,
                                         regions, region_caps, codes)

    remaining = target_cents - sum(allocated)
    zero_indices = [i for i, priority in enumerate(priorities) if priority <= 0]
    if remaining > 0:
        zero_regions = [regions[i] for i in zero_indices]
        zero_codes = [codes[i] for i in zero_indices]
        zero_capacities = [capacities[i] for i in zero_indices]
        zero_floors = [allocated[i] for i in zero_indices]
        zero_region_caps = {
            region: region_caps[region] - sum(
                allocated[i] for i, code in enumerate(regions)
                if code == region and priorities[i] > 0
            )
            for region in set(zero_regions)
        }
        zero_allocations = _regional_equal_allocation(
            zero_capacities, zero_floors, sum(zero_floors) + remaining,
            zero_regions, zero_region_caps, zero_codes,
        )
        for index, value in zip(zero_indices, zero_allocations):
            allocated[index] = value
    return allocated


def _regional_linear_priority_allocation(priorities: list[float], capacities: list[int],
                                         floors: list[int], target_cents: int,
                                         regions: list[str], region_caps: dict[str, int],
                                         codes: list[str]) -> list[int]:
    """Maximize linear weighted coverage with ceilings and equal-priority regional ties."""
    allocated = floors.copy()
    remaining = max(0, target_cents - sum(allocated))
    by_priority: dict[float, list[int]] = {}
    for index, priority in enumerate(priorities):
        if priority > 0 and capacities[index] > allocated[index]:
            by_priority.setdefault(float(priority), []).append(index)

    for priority in sorted(by_priority, reverse=True):
        if remaining <= 0:
            break
        indices = by_priority[priority]
        regional_remaining = {
            region: max(0, cap - sum(allocated[i] for i, code in enumerate(regions) if code == region))
            for region, cap in region_caps.items()
        }
        tier_regions = [regions[i] for i in indices]
        tier_capacities = [capacities[i] - allocated[i] for i in indices]
        feasible = sum(min(
            sum(tier_capacities[j] for j, code in enumerate(tier_regions) if code == region),
            regional_remaining[region],
        ) for region in set(tier_regions))
        tier_spend = min(remaining, feasible)
        tier_region_caps = {region: regional_remaining[region] for region in set(tier_regions)}
        additions = _regional_equal_allocation(
            tier_capacities, [0] * len(indices), tier_spend, tier_regions,
            tier_region_caps, [codes[i] for i in indices],
        )
        for index, amount in zip(indices, additions):
            allocated[index] += amount
        remaining -= tier_spend
    return allocated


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
                         priorities_personnalisees: pd.Series,
                         burden_proxy_eur: pd.Series | None = None) -> dict[str, object]:
    """Compare five strategies under identical candidate set and constraints.

    All strategy outputs are territorial envelopes on the selected scenario horizon. With `burden_proxy_eur`, the
    optimized objective is max Σ priorityᵢ × min(allocationᵢ, burden_proxyᵢ),
    under identical population, budget-share, burden, and floor caps. This is a
    modeled weighted-envelope proxy, not measured household relief.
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
    if burden_proxy_eur is not None:
        if len(burden_proxy_eur) != len(candidates):
            raise ValueError("Le nombre de valeurs d’exposition ne correspond pas aux communes candidates.")
        exposure_by_code = dict(zip(
            candidates["code_insee"].astype(str),
            pd.to_numeric(burden_proxy_eur, errors="coerce").to_numpy(dtype=float),
        ))
        d["exposition_brute_modelee_eur"] = d["code_insee"].astype(str).map(exposure_by_code)
        exposure = d["exposition_brute_modelee_eur"].to_numpy(dtype=float)
        if not np.isfinite(exposure).all() or (exposure < 0).any():
            raise ValueError("Chaque commune candidate doit avoir une exposition finie et positive ou nulle.")
    else:
        d["exposition_brute_modelee_eur"] = np.nan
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
    population_capacities = [min(_cents_floor(pop * controls.plafond_eur_par_resident), max_share_cents)
                             for pop in populations]
    capacities = population_capacities.copy()
    if burden_proxy_eur is not None:
        exposures = d["exposition_brute_modelee_eur"].to_numpy(dtype=float)
        capacities = [min(capacity, _cents_floor(exposure))
                      for capacity, exposure in zip(capacities, exposures)]
    floors = [_cents_ceil(controls.plancher_eur)] * len(d)
    total_floor = sum(floors)
    has_region_codes = "code_region" in d and d["code_region"].notna().all()
    if has_region_codes:
        raw_regions = d["code_region"].astype(str).str.strip()
        has_region_codes = raw_regions.ne("").all()
    if controls.part_max_budget_region < 1 and not has_region_codes:
        raise ValueError("Un code région complet est requis pour activer le plafond regional.")
    regions = (raw_regions.str.zfill(2).tolist() if has_region_codes else ["__ensemble__"] * len(d))
    regional_budget_ceiling = _cents_floor(controls.budget_eur * controls.part_max_budget_region)
    regional_caps = {
        region: min(sum(capacities[i] for i in indices), regional_budget_ceiling)
        for region, indices in _region_indices(regions).items()
    }
    if controls.part_max_budget_region < 1:
        for region, indices in _region_indices(regions).items():
            if sum(floors[i] for i in indices) > regional_caps[region]:
                raise AllocationInfeasibleError(
                    f"The commune floors in region {region} exceed its regional budget cap."
                )
    target_cents = min(budget_cents, sum(capacities), sum(regional_caps.values()))

    if any(floors[i] > capacities[i] for i in range(len(d))):
        raise AllocationInfeasibleError(
            "Le plancher par commune dépasse au moins un plafond (population, part maximale du budget ou exposition)."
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
    regional_constraint_active = controls.part_max_budget_region < 1
    if regional_constraint_active:
        solutions["uniforme"] = _regional_equal_allocation(
            capacities, floors, target_cents, regions, regional_caps, codes
        )
        for name, values in strategy_priorities.items():
            solutions[name] = _regional_log_allocation(
                values, capacities, floors, target_cents, regions, regional_caps, codes
            )
        if burden_proxy_eur is not None:
            solutions["optimisee"] = _regional_linear_priority_allocation(
                d[SCORE_PERSONNALISE].tolist(), capacities, floors, target_cents,
                regions, regional_caps, codes,
            )
    else:
        solutions["uniforme"] = _equal_amounts(capacities, floors, target_cents, codes)
        for name, values in strategy_priorities.items():
            solutions[name] = _weighted_log_allocation(values, capacities, floors, target_cents, codes)
        if burden_proxy_eur is not None:
            solutions["optimisee"] = _linear_priority_allocation(
                d[SCORE_PERSONNALISE].tolist(), capacities, floors, budget_cents, codes
            )
    for allocation in solutions.values():
        _check_solution(allocation, capacities, floors, budget_cents)
        for region, indices in _region_indices(regions).items():
            if sum(allocation[i] for i in indices) > regional_caps[region]:
                raise RuntimeError("La solution viole le plafond budgetaire regional.")

    cap_eur = np.asarray(capacities, dtype=float) / 100.0
    population_cap_eur = np.asarray(population_capacities, dtype=float) / 100.0
    custom = d[SCORE_PERSONNALISE].to_numpy(dtype=float)
    if burden_proxy_eur is not None:
        theoretical_solution = (
            _regional_linear_priority_allocation(custom.tolist(), capacities, floors, target_cents,
                                                  regions, regional_caps, codes)
            if regional_constraint_active else
            _linear_priority_allocation(custom.tolist(), capacities, floors, budget_cents, codes)
        )
        maximum_objective = float(np.dot(custom, np.asarray(theoretical_solution, dtype=float) / 100.0))
        objective_type = "benefice_pondere_exposition_proxy"
    else:
        if regional_constraint_active:
            theoretical_solution = solutions["optimisee"]
            theoretical_eur = np.asarray(theoretical_solution, dtype=float) / 100.0
            maximum_objective = float(np.sum(
                custom * cap_eur * np.log1p(np.divide(
                    theoretical_eur, cap_eur, out=np.zeros_like(theoretical_eur), where=cap_eur > 0
                ))
            ))
        else:
            maximum_objective = float(np.sum(custom * cap_eur * math.log(2.0)))
        objective_type = "utilite_concave_priorite"
    detail = d[["code_insee", "nom_commune", "population", *priority_cols]].copy()
    if has_region_codes:
        detail["code_region"] = regions
    detail["capacite_population_budget_eur"] = population_cap_eur
    detail["exposition_brute_modelee_eur"] = d["exposition_brute_modelee_eur"].to_numpy(dtype=float)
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
        if burden_proxy_eur is not None:
            objective_value = float(np.dot(custom, allocated_eur))
            objective_share = objective_value / maximum_objective if maximum_objective > 0 else 0.0
        elif maximum_objective > 0:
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
        region_spends = [sum(cents[i] for i in indices) for indices in _region_indices(regions).values()]
        regional_max_share = (max(region_spends, default=0) / budget_cents
                              if budget_cents > 0 else 0.0)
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
            "part_region_max_budget_observee": regional_max_share,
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
    regional_rows = []
    if has_region_codes:
        for region, indices in sorted(_region_indices(regions).items()):
            allocated_region = sum(solution[i] for i in indices)
            regional_rows.append({
                "code_region": region,
                "communes_candidates": len(indices),
                "population_reference": float(populations[indices].sum()),
                "capacite_communes_eur": sum(capacities[i] for i in indices) / 100.0,
                "plafond_region_eur": regional_caps[region] / 100.0,
                "enveloppe_optimisee_eur": allocated_region / 100.0,
                "part_budget_pct": (allocated_region / budget_cents * 100.0 if budget_cents else 0.0),
                "plafond_actif": regional_constraint_active,
                "respect_plafond": allocated_region <= regional_caps[region],
            })
    regional_detail = pd.DataFrame(regional_rows)
    spent_cents = sum(solution)
    unused_cents = budget_cents - spent_cents
    return {
        "status": "optimal",
        "modele": MODELE_EXPOSITION_VERSION if burden_proxy_eur is not None else MODELE_VERSION,
        "objectif_type": objective_type,
        "detail": detail,
        "comparaison": summary,
        "regional_detail": regional_detail,
        "part_max_budget_region": controls.part_max_budget_region,
        "budget_eur": budget_cents / 100.0,
        "alloue_eur": spent_cents / 100.0,
        "reste_eur": (budget_cents - spent_cents) / 100.0,
        "capacite_totale_eur": sum(capacities) / 100.0,
        "capacite_regionale_totale_eur": sum(regional_caps.values()) / 100.0,
        "utilite_modelee": float(summary.loc[summary["strategie"] == "optimisee", "utilite_modelee"].iloc[0]),
        "utilite_max_theorique": maximum_objective,
        "controle_budget_ok": spent_cents <= budget_cents,
        "controle_plafonds_ok": all(solution[i] <= capacities[i] for i in range(len(solution))),
        "controle_planchers_ok": all(solution[i] >= floors[i] for i in range(len(solution))),
        "controle_regions_ok": all(
            sum(solution[i] for i in indices) <= regional_caps[region]
            for region, indices in _region_indices(regions).items()
        ),
        "controle_reconciliation_ok": spent_cents + unused_cents == budget_cents,
        "gini_enveloppes_communales": _gini(np.asarray(solution, dtype=float) / 100.0),
    }


def sensibilite_ponderations(candidates: pd.DataFrame, controls: AllocationControls,
                             poids_base: dict[str, float], resultat_base: dict[str, object],
                             variation: float = 0.2,
                             burden_proxy_eur: pd.Series | None = None) -> pd.DataFrame:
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
            alternative = comparer_allocations(candidates, controls, priority, burden_proxy_eur)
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

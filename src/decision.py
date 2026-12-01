"""Pure helpers for reproducible scenario comparisons in the Decision Lab."""
from __future__ import annotations

import math

import pandas as pd

from src import optimization as opt
from src.territories import code_region_par_commune


def preparer_candidats(communes: pd.DataFrame, geojson_communes: dict | None,
                       geographic_scope: str, geographic_code: str | None,
                       weights: dict[str, float], minimum_population: int,
                       minimum_priority: float, maximum_candidates: int) -> dict[str, object]:
    """Prepare one scenario's candidate set with fixed inputs and no imputation.

    Min-max bounds are calculated over positive-population communes in the
    requested geography before the priority threshold and top-N limit.
    """
    if geographic_scope not in ("France entière", "Région", "Département"):
        raise ValueError("Périmètre géographique inconnu.")
    if geographic_scope != "France entière" and not geographic_code:
        raise ValueError("Un code géographique est requis pour ce périmètre.")
    if minimum_population < 0:
        raise ValueError("La population minimale ne peut pas être négative.")
    if not math.isfinite(float(minimum_priority)) or not 0 <= minimum_priority <= 100:
        raise ValueError("Le seuil de priorité doit être compris entre 0 et 100.")
    if not 1 <= maximum_candidates <= 200:
        raise ValueError("Le nombre maximal de communes doit être compris entre 1 et 200.")

    data = communes.copy()
    if geojson_communes is not None:
        data["code_insee"] = data["code_insee"].astype(str)
        lookup = code_region_par_commune(geojson_communes)
        if not lookup.empty:
            data = data.merge(lookup, on="code_insee", how="left", validate="one_to_one")
    if geographic_scope == "Département":
        if "code_departement" not in data:
            raise ValueError("Le code départemental n'est pas disponible dans les communes.")
        data = data[data["code_departement"].astype(str).eq(str(geographic_code))]
    elif geographic_scope == "Région":
        if geojson_communes is None:
            raise ValueError("Les contours communaux sont requis pour sélectionner une région.")
        if "code_region" not in data:
            raise ValueError("Les codes regionaux communaux ne sont pas disponibles.")
        data = data[data["code_region"].astype(str).str.zfill(2).eq(str(geographic_code).zfill(2))]

    data["population"] = pd.to_numeric(data["population"], errors="coerce")
    data = data[data["population"].gt(0) & data["population"].ge(minimum_population)].copy()
    scoped_count = len(data)
    if data.empty:
        empty = data.copy()
        return {"scoped_count": scoped_count, "complete_count": 0, "threshold_count": 0,
                "candidates": empty, "complete": empty}

    scored = opt.preparer_scores(data, weights)
    complete = scored[scored["donnees_completes"] & scored[opt.SCORE_PERSONNALISE].notna()].copy()
    passing = complete[complete[opt.SCORE_PERSONNALISE] * 100 >= minimum_priority]
    candidates = (passing.sort_values([opt.SCORE_PERSONNALISE, "code_insee"],
                                     ascending=[False, True], kind="stable")
                  .head(maximum_candidates).copy())
    return {
        "scoped_count": scoped_count,
        "complete_count": len(complete),
        "threshold_count": len(passing),
        "candidates": candidates,
        "complete": complete,
    }

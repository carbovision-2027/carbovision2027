"""Shared, deterministic territory score preparation for CARBOVISION views."""
from __future__ import annotations

import pandas as pd

from src.metrics import decomposer_indice_vulnerabilite

POIDS_VULNERABILITE_PAR_DEFAUT = {
    "revenu_median_uc": 1.0,
    "part_voiture_travail": 1.0,
    "taux_motorisation": 1.0,
}


def code_region_par_commune(geojson: dict) -> pd.DataFrame:
    """Return the commune-to-region lookup contained in the 2026 COG boundaries."""
    rows = []
    for feature in geojson.get("features", []):
        properties = feature.get("properties", {})
        code = properties.get("code")
        region = properties.get("region")
        if code is not None and region is not None:
            rows.append({"code_insee": str(code), "code_region": str(region).zfill(2)})
    return pd.DataFrame(rows, columns=["code_insee", "code_region"]).drop_duplicates("code_insee")


def score_territoires(communes: pd.DataFrame, geojson_communes: dict,
                      poids: dict[str, float] | None = None) -> pd.DataFrame:
    """Add the exploratory score and 2026 region code without imputing source values."""
    weights = POIDS_VULNERABILITE_PAR_DEFAUT if poids is None else poids
    components = decomposer_indice_vulnerabilite(
        communes, weights, reference=communes, minimum_indicateurs=3)
    result = communes.copy()
    for column in components:
        result[column] = components[column]
    lookup = code_region_par_commune(geojson_communes)
    return result.merge(lookup, on="code_insee", how="left", validate="one_to_one")


def resume_regions(data: pd.DataFrame, noms_regions: dict[str, str]) -> pd.DataFrame:
    """Summarize commune scores with equal commune weight, never population weight."""
    scored = data[data["score_vulnerabilite"].notna() & data["code_region"].notna()]
    columns = ["code_region", "nom_region", "score_median", "score_q1", "score_q3",
               "communes_scorees"]
    if scored.empty:
        return pd.DataFrame(columns=columns)
    result = (scored.groupby("code_region")["score_vulnerabilite"]
              .agg(score_median="median", score_q1=lambda values: values.quantile(0.25),
                   score_q3=lambda values: values.quantile(0.75), communes_scorees="size")
              .reset_index())
    result["nom_region"] = result["code_region"].map(
        lambda code: noms_regions.get(str(code).zfill(2), f"Région {code}"))
    result["communes_scorees"] = result["communes_scorees"].astype(int)
    return result[columns].sort_values("score_median", ascending=False).reset_index(drop=True)


def classement_descriptif(score: float, scores_nationaux: pd.Series) -> tuple[str, int, int]:
    """Return a descriptive national quartile and rank (rank 1 is the highest score)."""
    values = pd.to_numeric(scores_nationaux, errors="coerce").dropna()
    if pd.isna(score) or values.empty:
        return "Non calculable", 0, len(values)
    rank = int((values > score).sum() + 1)
    percentile = float((values <= score).mean() * 100)
    quartile = min(4, max(1, int((percentile - 1e-12) // 25) + 1))
    descriptions = {
        1: "Q1 · quartile des scores les plus faibles",
        2: "Q2 · deuxième quartile",
        3: "Q3 · troisième quartile",
        4: "Q4 · quartile des scores les plus élevés",
    }
    return descriptions[quartile], rank, len(values)

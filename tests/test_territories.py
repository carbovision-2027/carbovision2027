import pandas as pd

from src.territories import (POIDS_VULNERABILITE_PAR_DEFAUT, classement_descriptif,
                             resume_regions, score_territoires)


def test_score_territoires_keeps_incomplete_communes_unscored_and_adds_region():
    communes = pd.DataFrame({
        "code_insee": ["01001", "01002", "01003"],
        "revenu_median_uc": [20_000, 30_000, 25_000],
        "part_voiture_travail": [80.0, 60.0, 70.0],
        "taux_motorisation": [90.0, 80.0, None],
    })
    geojson = {"type": "FeatureCollection", "features": [
        {"properties": {"code": "01001", "region": "84"}},
        {"properties": {"code": "01002", "region": "84"}},
        {"properties": {"code": "01003", "region": "84"}},
    ]}

    scored = score_territoires(communes, geojson)

    assert scored["score_vulnerabilite"].notna().tolist() == [True, True, False]
    assert scored["code_region"].tolist() == ["84", "84", "84"]
    assert scored.loc[0, "score_vulnerabilite"] > scored.loc[1, "score_vulnerabilite"]
    summary = resume_regions(scored, {"84": "Auvergne-Rhône-Alpes"})
    assert summary.loc[0, "nom_region"] == "Auvergne-Rhône-Alpes"
    assert summary.loc[0, "communes_scorees"] == 2
    assert set(POIDS_VULNERABILITE_PAR_DEFAUT) == {
        "revenu_median_uc", "part_voiture_travail", "taux_motorisation"}


def test_descriptive_rank_uses_highest_score_as_rank_one_and_reports_quartile():
    scores = pd.Series([10.0, 20.0, 30.0, 40.0])

    class_label, rank, population = classement_descriptif(40.0, scores)

    assert class_label.startswith("Q4")
    assert rank == 1
    assert population == 4


def test_descriptive_rank_handles_missing_score():
    class_label, rank, population = classement_descriptif(float("nan"), pd.Series([10.0, 20.0]))
    assert class_label == "Non calculable"
    assert rank == 0
    assert population == 2

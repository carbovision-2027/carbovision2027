import math

import pandas as pd
import pytest

from src import metrics as m


@pytest.fixture
def df():
    """Petit jeu synthétique de test (aucun lien avec des valeurs réelles)."""
    lignes = []
    for i, p in enumerate([2.00, 2.10, 2.20]):          # dép. 01 : 3 stations
        lignes.append(("s1" + str(i), "01", "Ain", "Gazole", p, 1, "Route"))
    for i, p in enumerate([2.30, 2.40]):                # dép. 2A : 2 stations dont 1 autoroute
        lignes.append(("s2" + str(i), "2A", "Corse-du-Sud", "Gazole", p, 2, "Autoroute" if i else "Route"))
    lignes.append(("s30", "01", "Ain", "Gazole", 2.90, 20, "Route"))  # prix périmé
    lignes.append(("s10", "01", "Ain", "E85", 0.90, 1, "Route"))
    out = pd.DataFrame(lignes, columns=["id_station", "code_departement", "departement", "carburant",
                                        "prix_eur_litre", "anciennete_jours", "type_route"])
    out["prix_atypique"] = False
    return out


def test_filtrer_fraicheur_autoroute(df):
    d = m.filtrer(df, "Gazole", anciennete_max=7)
    assert len(d) == 5
    assert len(m.filtrer(df, "Gazole", anciennete_max=7, sans_autoroute=True)) == 4
    assert len(m.filtrer(df, "Gazole", anciennete_max=None)) == 6
    assert len(m.filtrer(df, ["Gazole", "E85"], anciennete_max=7)) == 6


def test_stats_departement(df):
    par_dep = m.stats_departement(m.filtrer(df, "Gazole"), seuil=3).set_index("code_departement")
    assert par_dep.loc["01", "prix_median"] == pytest.approx(2.10)
    assert par_dep.loc["01", "nb_stations"] == 3
    assert par_dep.loc["2A", "prix_median"] == pytest.approx(2.35)
    assert par_dep.loc["01", "fiabilite"] == "Suffisant"
    assert par_dep.loc["2A", "fiabilite"].startswith("Faible effectif")


def test_stats_departement_vide(df):
    vide = m.stats_departement(df.iloc[0:0])
    assert vide.empty and "prix_median" in vide.columns


def test_ecart_national(df):
    d = m.filtrer(df, "Gazole")
    med = m.mediane_nationale(d)
    assert med == pytest.approx(2.20)
    par_dep = m.ajouter_ecart_national(m.stats_departement(d), med).set_index("code_departement")
    assert par_dep.loc["01", "ecart_eur"] == pytest.approx(-0.10)
    assert par_dep.loc["2A", "ecart_pct"] == pytest.approx(0.15 / 2.20 * 100)


def test_mediane_vide_nan(df):
    assert math.isnan(m.mediane_nationale(df.iloc[0:0]))


def test_spearman():
    x = pd.Series([1, 2, 3, 4])
    assert m.correlation_spearman(x, x ** 2) == pytest.approx(1.0)
    assert m.correlation_spearman(x, -x) == pytest.approx(-1.0)
    assert math.isnan(m.correlation_spearman(x[:2], x[:2]))


def test_diagnostic_instantane_vs_historique():
    inst = pd.DataFrame({"id_station": ["a", "b"], "carburant": ["E10", "E10"],
                         "date_maj": pd.to_datetime(["2026-01-01", "2026-03-01"])})
    assert m.diagnostic_historique(inst)["est_instantane"]
    hist = pd.DataFrame({"id_station": ["a", "a"], "carburant": ["E10", "E10"],
                         "date_maj": pd.to_datetime(["2026-01-01", "2026-01-02"])})
    assert not m.diagnostic_historique(hist)["est_instantane"]


def test_serie_et_variation():
    dates = pd.date_range("2026-01-01", periods=10, freq="D")
    hist = pd.DataFrame({"id_station": "a", "carburant": "E10", "date_maj": dates,
                         "prix_eur_litre": [2.0 + 0.01 * i for i in range(10)]})
    serie = m.serie_mediane(hist)
    assert len(serie) == 10
    var = m.variation(serie, "2026-01-01", "2026-01-10").iloc[0]
    assert var["variation_eur"] == pytest.approx(0.09)
    assert var["variation_pct"] == pytest.approx(4.5)
    mm = m.ajouter_moyenne_mobile(serie, 7)
    assert mm["moyenne_mobile"].isna().sum() == 6
    comp = m.comparer_periodes(serie, ("2026-01-01", "2026-01-05"), ("2026-01-06", "2026-01-10")).iloc[0]
    assert comp["ecart_eur"] == pytest.approx(0.05)


def test_indice_vulnerabilite_bornes_et_sens():
    c = pd.DataFrame({"taux_pauvrete": [10, 20, 30], "revenu_median_uc": [30000, 20000, 10000]})
    score = m.indice_vulnerabilite(c, {"taux_pauvrete": 1, "revenu_median_uc": 1})
    assert score.tolist() == pytest.approx([0, 50, 100])
    # le revenu a un sens inversé : revenu élevé = moins vulnérable
    assert m.indice_vulnerabilite(c, {"revenu_median_uc": 1}).iloc[0] == pytest.approx(0)


def test_indice_sans_imputation():
    c = pd.DataFrame({"taux_pauvrete": [10, None, 30], "revenu_median_uc": [3, 2, 1]})
    assert pd.isna(m.indice_vulnerabilite(c, {"taux_pauvrete": 1, "revenu_median_uc": 1}).iloc[1])


def test_normalisation_reperage_national_garde_les_absences():
    reference = pd.Series([0.0, 10.0, 20.0])
    values = pd.Series([5.0, None, 15.0])
    result = m.normaliser_min_max(values, sens=1, reference=reference)
    assert result.iloc[0] == pytest.approx(0.25)
    assert pd.isna(result.iloc[1])
    assert result.iloc[2] == pytest.approx(0.75)


def test_decomposer_indice_somme_contributions_et_complete_case():
    data = pd.DataFrame({
        "taux_pauvrete": [0.0, 10.0, 20.0, 30.0],
        "revenu_median_uc": [40000.0, 30000.0, 20000.0, 10000.0],
        "part_voiture_travail": [20.0, 40.0, 60.0, None],
    })
    weights = {"taux_pauvrete": 1, "revenu_median_uc": 1,
               "part_voiture_travail": 1}
    result = m.decomposer_indice_vulnerabilite(data, weights, reference=data.iloc[:3])
    assert result["score_vulnerabilite"].iloc[:3].tolist() == pytest.approx([0, 50, 100])
    assert pd.isna(result["score_vulnerabilite"].iloc[3])
    contributions = [c for c in result if c.startswith("contribution_")]
    assert result.loc[1, contributions].sum() == pytest.approx(50)


def test_decomposer_indice_exige_minimum_et_poids_valides():
    data = pd.DataFrame({"taux_pauvrete": [1, 2], "revenu_median_uc": [2, 1]})
    with pytest.raises(ValueError, match="Au moins 3 indicateurs"):
        m.decomposer_indice_vulnerabilite(data, {"taux_pauvrete": 1,
                                                 "revenu_median_uc": 1})
    with pytest.raises(ValueError, match="poids"):
        m.decomposer_indice_vulnerabilite(data, {"taux_pauvrete": -1})


def test_sensibilite():
    c = pd.DataFrame({"taux_pauvrete": range(20), "revenu_median_uc": range(20, 0, -1)})
    sens = m.sensibilite_classement(c, {"taux_pauvrete": 1, "revenu_median_uc": 1}, top_n=5)
    assert len(sens) == 4
    assert (sens["top_n_conserve"] == 1).all()  # indicateurs concordants : classement stable

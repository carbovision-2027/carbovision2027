import pandas as pd
import pytest

from src import cleaning


def test_codes_departement_zeros_et_corse():
    s = pd.Series(["1", "05", "2a", "2B", "971", None, " 13 "])
    assert cleaning.normaliser_code_departement(s).tolist() == ["01", "05", "2A", "2B", "971", None, "13"]


def test_codes_insee_cinq_caracteres():
    s = pd.Series(["1004", "01004", "2a004", "75056", None])
    assert cleaning.normaliser_code_insee(s).tolist() == ["01004", "01004", "2A004", "75056", None]


@pytest.mark.parametrize("code,attendu", [("2A", "Corse"), ("2B", "Corse"), ("974", "Outre-mer"),
                                          ("75", "Métropole (hors Corse)"), (None, "Non renseigné")])
def test_classer_territoire(code, attendu):
    assert cleaning.classer_territoire(code) == attendu


def test_valider_colonnes():
    df = pd.DataFrame(columns=["a", "b"])
    assert cleaning.valider_colonnes(df, ["a", "c"]) == ["c"]


def test_nettoyer_prix_retire_invalides_et_marque_atypiques():
    prix = [2.0, 2.01, 2.02, 2.03, 2.04, 2.05, 2.06, 2.07, 9.99, -1, "abc", 0.0, 3.5]
    df = pd.DataFrame({"id_station": [str(i) for i in range(len(prix))],
                       "carburant": "Gazole", "prix_eur_litre": prix})
    out = cleaning.nettoyer_prix(df)
    # 9.99 (> 5), -1, 'abc' et 0 sont retirés
    assert len(out) == 9
    assert out["prix_eur_litre"].between(0.1, 5).all()
    # 3.5 €/L est hors [Q1 - 3 IQR ; Q3 + 3 IQR] : conservé mais marqué
    assert out.loc[out["prix_eur_litre"] == 3.5, "prix_atypique"].item()
    assert not out.loc[out["prix_eur_litre"] < 3, "prix_atypique"].any()


def test_atypiques_calcules_par_carburant():
    # 0.9 €/L est normal pour l'E85 mais serait atypique pour le gazole
    df = pd.DataFrame({"id_station": list("abcdefgh"),
                       "carburant": ["E85"] * 4 + ["Gazole"] * 4,
                       "prix_eur_litre": [0.88, 0.89, 0.90, 0.91, 2.20, 2.21, 2.22, 2.23]})
    assert not cleaning.nettoyer_prix(df)["prix_atypique"].any()


def test_id_station_reste_texte():
    df = pd.DataFrame({"id_station": ["0123"], "carburant": ["E10"], "prix_eur_litre": [2.0]})
    assert cleaning.nettoyer_prix(df)["id_station"].iloc[0] == "0123"


def test_actualiser_fraicheur_recalcule_age_a_la_date_reference():
    prices = pd.DataFrame({
        "date_maj": pd.to_datetime(["2026-11-02 14:30", "2026-11-23 09:00", None, "2026-12-01 00:00"]),
        "anciennete_jours": [0, 0, 0, 0],
        "prix_perime": ["À jour"] * 4,
    })

    refreshed = cleaning.actualiser_fraicheur_prix(prices, "2026-11-30")

    assert refreshed["anciennete_jours"].iloc[:2].tolist() == [28.0, 7.0]
    assert refreshed["prix_perime"].tolist() == [
        "Périmé (> 7 j)", "À jour", "Date inconnue", "Date future"]
    assert prices["anciennete_jours"].tolist() == [0, 0, 0, 0]

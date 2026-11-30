import pandas as pd
import pytest

from scripts import import_datasets as imports


def test_calculer_motorisation_utilise_comptes_et_preserve_absences():
    avec_voiture = pd.Series([80.0, 42.87179, 0.0, pd.NA],
                             index=["01001", "01002", "01003", "01004"], dtype="Float64")
    total = pd.Series([100.0, 42.87179, 0.0, 40.0],
                      index=["01001", "01002", "01003", "01004"], dtype="Float64")

    result = imports.calculer_motorisation(avec_voiture, total).set_index("code_insee")

    assert result.loc["01001", "taux_motorisation"] == pytest.approx(80.0)
    assert result.loc["01002", "taux_motorisation"] == 100
    assert pd.isna(result.loc["01003", "taux_motorisation"])
    assert pd.isna(result.loc["01004", "taux_motorisation"])
    assert result["annee_motorisation"].eq(2023).all()


def test_calculer_motorisation_rejette_un_numerateur_superieur_au_total():
    avec_voiture = pd.Series([101.0], index=["01001"])
    total = pd.Series([100.0], index=["01001"])

    with pytest.raises(ValueError, match="Effectif avec voiture incohérent"):
        imports.calculer_motorisation(avec_voiture, total)


def test_calculer_motorisation_rejette_codes_dupliques():
    avec_voiture = pd.Series([10.0, 20.0], index=["01001", "01001"])
    total = pd.Series([30.0], index=["01001"])

    with pytest.raises(ValueError, match="Codes INSEE dupliqués"):
        imports.calculer_motorisation(avec_voiture, total)

import pandas as pd
import pytest

from src.decision import preparer_candidats


@pytest.fixture
def communes():
    return pd.DataFrame({
        "code_insee": ["01001", "01002", "02001", "09001"],
        "code_departement": ["01", "01", "02", "09"],
        "nom_commune": ["A", "B", "C", "D"],
        "population": [1000, 2000, 3000, 0],
        "revenu_median_uc": [5000, 15000, 10000, 8000],
        "taux_pauvrete": [20, 10, None, 15],
        "part_voiture_travail": [90, 50, 70, 60],
    })


@pytest.fixture
def geojson():
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"code": "01001", "region": "11"},
         "geometry": {"type": "Polygon", "coordinates": []}},
        {"type": "Feature", "properties": {"code": "01002", "region": "11"},
         "geometry": {"type": "Polygon", "coordinates": []}},
        {"type": "Feature", "properties": {"code": "02001", "region": "24"},
         "geometry": {"type": "Polygon", "coordinates": []}},
        {"type": "Feature", "properties": {"code": "09001", "region": "76"},
         "geometry": {"type": "Polygon", "coordinates": []}},
    ]}


@pytest.fixture
def weights():
    return {"taux_pauvrete": 0.4, "revenu_median_uc": 0.3,
            "part_voiture_travail": 0.3}


def test_preparer_candidats_respecte_la_region_et_ne_complete_pas_les_manquants(communes, geojson, weights):
    result = preparer_candidats(communes, geojson, "Région", "11", weights, 0, 0, 10)

    assert result["scoped_count"] == 2
    assert result["complete_count"] == 2
    assert result["threshold_count"] == 2
    assert set(result["candidates"]["code_insee"]) == {"01001", "01002"}


def test_preparer_candidats_exclut_communes_sans_population_positive(communes, geojson, weights):
    result = preparer_candidats(communes, geojson, "France entière", None, weights, 0, 0, 10)

    assert result["scoped_count"] == 3
    assert result["complete_count"] == 2
    assert "09001" not in set(result["candidates"]["code_insee"])


def test_preparer_candidats_retains_region_codes_for_france_and_department_scopes(communes, geojson, weights):
    france = preparer_candidats(communes, geojson, "France entière", None, weights, 0, 0, 10)
    department = preparer_candidats(communes, geojson, "Département", "01", weights, 0, 0, 10)

    assert france["candidates"]["code_region"].notna().all()
    assert set(department["candidates"]["code_region"]) == {"11"}


def test_preparer_candidats_valide_les_codes_et_seuils(communes, geojson, weights):
    with pytest.raises(ValueError, match="code géographique"):
        preparer_candidats(communes, geojson, "Département", None, weights, 0, 0, 10)
    with pytest.raises(ValueError, match="seuil"):
        preparer_candidats(communes, geojson, "France entière", None, weights, 0, 101, 10)

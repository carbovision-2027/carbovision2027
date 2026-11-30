import pandas as pd
import pytest

from src import data_loader as dl

PRIX_CSV = ("id_station;prix_eur_litre;date_maj;carburant;anciennete_jours;prix_perime\n"
            "0100001;2,199;2026-11-01 10:00;Gazole;1;À jour\n"
            "2000002;2,299;2026-11-01 11:00;Gazole;1;À jour\n")
STATIONS_CSV = ("id_station;latitude;longitude;code_postal;ville;adresse;departement;code_departement;"
                "region;type_route\n"
                "0100001;46,2;5,2;01000;Bourg;1 rue A;Ain;1;ARA;Route\n"
                "2000002;41,9;8,7;20000;Ajaccio;2 rue B;Corse-du-Sud;2A;Corse;Route\n")


@pytest.fixture
def fichiers(tmp_path):
    (tmp_path / "prix.csv").write_text(PRIX_CSV, encoding="utf-8")
    (tmp_path / "stations.csv").write_text(STATIONS_CSV, encoding="utf-8")
    return tmp_path


def test_lecture_conventions(fichiers):
    prix = dl.lire_prix(fichiers / "prix.csv")
    st = dl.lire_stations(fichiers / "stations.csv")
    assert prix["id_station"].tolist() == ["0100001", "2000002"]       # zéros initiaux conservés
    assert prix["prix_eur_litre"].tolist() == pytest.approx([2.199, 2.299])  # décimale « , »
    assert pd.api.types.is_datetime64_any_dtype(prix["date_maj"])
    assert st["code_departement"].tolist() == ["01", "2A"]
    assert st["code_postal"].tolist() == ["01000", "20000"]


def test_fusion_sur_id_station(fichiers):
    d = dl.fusionner(dl.lire_prix(fichiers / "prix.csv"), dl.lire_stations(fichiers / "stations.csv"))
    assert len(d) == 2 and set(d["code_departement"]) == {"01", "2A"}


def test_colonne_manquante(tmp_path):
    (tmp_path / "prix.csv").write_text("id_station;prix_eur_litre\n1;2,0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="colonnes manquantes"):
        dl.lire_prix(tmp_path / "prix.csv")


def test_source_optionnelle_absente(tmp_path):
    df, pb = dl.lire_source_optionnelle("communes", racine=tmp_path)
    assert df is None and pb == []


def test_source_optionnelle_incomplete(tmp_path):
    chemin = tmp_path / dl.SOURCES_OPTIONNELLES["communes"]["fichier"]
    chemin.parent.mkdir(parents=True)
    chemin.write_text("code_insee;nom_commune\n1004;Ambérieu\n", encoding="utf-8")
    df, pb = dl.lire_source_optionnelle("communes", racine=tmp_path)
    assert df is None and "Colonnes manquantes" in pb[0]


def test_source_optionnelle_valide_codes_insee(tmp_path):
    chemin = tmp_path / dl.SOURCES_OPTIONNELLES["communes"]["fichier"]
    chemin.parent.mkdir(parents=True)
    chemin.write_text("code_insee;nom_commune;code_departement;population;revenu_median_uc;taux_pauvrete\n"
                      "1004;Commune test;1;1000;20000,5;12,3\n2A004;Commune test 2;2A;500;19000;\n",
                      encoding="utf-8")
    df, pb = dl.lire_source_optionnelle("communes", racine=tmp_path)
    assert pb == []
    assert df["code_insee"].tolist() == ["01004", "2A004"]
    assert df["revenu_median_uc"].iloc[0] == pytest.approx(20000.5)
    assert pd.isna(df["taux_pauvrete"].iloc[1])     # secret statistique : pas d'imputation


def test_source_motorisation_valide_et_vintage_distinct(tmp_path):
    chemin = tmp_path / dl.SOURCES_OPTIONNELLES["motorisation"]["fichier"]
    chemin.parent.mkdir(parents=True)
    chemin.write_text(
        "code_insee;residences_principales;residences_principales_avec_voiture;"
        "taux_motorisation;annee_motorisation\n"
        "1004;1000,5;800,4;80,0;2023\n2A004;20,0;18,0;90,0;2023\n",
        encoding="utf-8")
    df, pb = dl.lire_source_optionnelle("motorisation", racine=tmp_path)
    assert pb == []
    assert df["code_insee"].tolist() == ["01004", "2A004"]
    assert df["residences_principales"].iloc[0] == pytest.approx(1000.5)
    assert df["taux_motorisation"].tolist() == pytest.approx([80, 90])
    assert df["annee_motorisation"].tolist() == [2023, 2023]


def test_fusion_communes_conserve_codes_sans_motorisation():
    communes = pd.DataFrame({"code_insee": ["01001", "01002"], "population": [100, 200]})
    motorisation = pd.DataFrame({"code_insee": ["01001"], "taux_motorisation": [80.0],
                                 "residences_principales": [10.0],
                                 "residences_principales_avec_voiture": [8.0],
                                 "annee_motorisation": [2023]})
    result = dl.fusionner_communes_sources(communes, None, motorisation)
    assert result["code_insee"].tolist() == ["01001", "01002"]
    assert result["taux_motorisation"].iloc[0] == 80
    assert pd.isna(result["taux_motorisation"].iloc[1])
    assert pd.isna(result["annee_motorisation"].iloc[1])


@pytest.mark.skipif(not (dl.DATASET / "prix.csv").exists(), reason="jeu de données réel absent")
def test_donnees_reelles_coherentes():
    prix = dl.lire_prix(dl.DATASET / "prix.csv")
    stations = dl.lire_stations(dl.DATASET / "stations.csv")
    d = dl.fusionner(prix, stations)
    assert len(d) == len(prix)                               # aucune station orpheline
    assert not prix.duplicated(["id_station", "carburant"]).any()
    codes_geo = {f["properties"]["code"] for f in dl.lire_geojson(dl.GEOJSON_DEP)["features"]}
    assert set(stations["code_departement"].dropna()) <= codes_geo

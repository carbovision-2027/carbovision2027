"""Chargement des fichiers de données.

Deux familles de fonctions :
- `lire_*` : fonctions pures (pandas uniquement), testables sans Streamlit ;
- `charger_*` : mêmes lectures, mises en cache par Streamlit pour l'application.

Conventions des CSV du projet (à préserver) : séparateur `;`, décimale `,`, UTF-8,
identifiants et codes géographiques lus comme chaînes (zéros initiaux conservés).
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from src.cleaning import (
    normaliser_code_departement,
    normaliser_code_insee,
    actualiser_fraicheur_prix,
    nettoyer_prix,
    valider_colonnes,
)

RACINE = Path(__file__).resolve().parent.parent
DATASET = RACINE / "dataset"
GEOJSON_DEP = RACINE / "dep.geojson"
GEOJSON_REG = DATASET / "insee" / "regions.geojson"

CSV_OPTS = {"sep": ";", "decimal": ",", "encoding": "utf-8"}

# --------------------------------------------------------------------------- #
# Schémas : sources présentes et sources attendues (documentation + validation)
# --------------------------------------------------------------------------- #
COLONNES_PRIX = ["id_station", "prix_eur_litre", "date_maj", "carburant",
                 "anciennete_jours", "prix_perime"]
COLONNES_STATIONS = ["id_station", "latitude", "longitude", "code_postal", "ville",
                     "adresse", "departement", "code_departement", "region", "type_route"]

SOURCES_OPTIONNELLES: dict[str, dict] = {
    "historique": {
        "titre": "Historique des prix par station (panel hebdomadaire)",
        "fichier": "dataset/historique/prix_historique.csv",
        "source": "data.gouv.fr — archives annuelles prix-carburants (donnees.roulez-eco.fr), "
                  "importées par `scripts/import_datasets.py` (panel échantillonné).",
        "colonnes": {
            "id_station": "Identifiant de la station (texte, identique à stations.csv)",
            "date_maj": "Date et heure du relevé (AAAA-MM-JJ HH:MM)",
            "carburant": "Gazole, E10, SP95, SP98, E85 ou GPLc",
            "prix_eur_litre": "Prix affiché en €/L (décimale « , »)",
        },
        "exemple": "id_station;date_maj;carburant;prix_eur_litre\n"
                   "<id>;<AAAA-MM-JJ HH:MM>;<carburant>;<prix>",
    },
    "communes": {
        "titre": "Revenus et pauvreté par commune (INSEE Filosofi)",
        "fichier": "dataset/insee/communes_revenus.csv",
        "source": "INSEE — Filosofi 2023, base communale : niveau de vie médian par UC et taux de pauvreté. "
                  "Le taux de pauvreté n'est diffusé que pour les communes assez peuplées (secret statistique).",
        "colonnes": {
            "code_insee": "Code officiel géographique de la commune, 5 caractères (ex. 01004, 2A004)",
            "nom_commune": "Libellé de la commune",
            "code_departement": "Code département (01…95, 2A, 2B, 971…976)",
            "population": "Personnes dans les ménages fiscaux (Filosofi)",
            "nb_menages": "Nombre de ménages fiscaux (optionnel)",
            "revenu_median_uc": "Niveau de vie médian par unité de consommation (€/an)",
            "taux_pauvrete": "Taux de pauvreté au seuil de 60 % (%) — vide si secret statistique",
            "annee": "Millésime Filosofi (2023 dans le dépôt)",
        },
        "exemple": "code_insee;nom_commune;code_departement;population;nb_menages;revenu_median_uc;taux_pauvrete;annee",
    },
    "mobilite": {
        "titre": "Mobilité domicile-travail par commune (INSEE RP)",
        "fichier": "dataset/insee/communes_mobilite.csv",
        "source": "INSEE — Recensement de la population 2022, activité des résidents : tableaux IRIS "
                  "agrégés à la commune pour la part des actifs allant travailler en voiture.",
        "colonnes": {
            "code_insee": "Code officiel géographique de la commune, 5 caractères",
            "actifs_occupes": "Nombre d'actifs occupés de 15 ans ou plus",
            "part_voiture_travail": "Part des actifs utilisant voiture/camion/fourgonnette pour aller travailler (%)",
            "annee": "Millésime du recensement (2022 dans le dépôt)",
        },
        "exemple": "code_insee;actifs_occupes;part_voiture_travail;annee",
    },
    "motorisation": {
        "titre": "Équipement automobile des résidences principales (INSEE RP)",
        "fichier": "dataset/insee/communes_motorisation.csv",
        "source": "INSEE — Recensement de la population 2023, base Logement - principaux indicateurs "
                  "(DS_RP_LOGEMENT_PRINC), géographie au 01/01/2026. Part des résidences principales "
                  "avec au moins une voiture; millésime distinct de la mobilité domicile-travail.",
        "colonnes": {
            "code_insee": "Code officiel géographique de la commune, 5 caractères",
            "residences_principales": "Effectif INSEE estimé des résidences principales",
            "residences_principales_avec_voiture": "Effectif INSEE estimé avec au moins une voiture",
            "taux_motorisation": "Part des résidences principales avec au moins une voiture (%)",
            "annee_motorisation": "Millésime RP logement (2023 dans le dépôt)",
        },
        "exemple": "code_insee;residences_principales;residences_principales_avec_voiture;"
                   "taux_motorisation;annee_motorisation",
    },
    "communes_geojson": {
        "titre": "Contours des communes (GeoJSON)",
        "fichier": "dataset/insee/communes.geojson",
        "source": "Etalab — contours administratifs, millésime 2026 (version simplifiée), "
                  "avec `properties.code` = code INSEE.",
        "colonnes": {"properties.code": "Code INSEE de la commune", "properties.nom": "Libellé"},
        "exemple": '{"type": "FeatureCollection", "features": [{"properties": {"code": "…", "nom": "…"}, …}]}',
    },
}
COLONNES_REQUISES_OPTION = {
    "historique": ["id_station", "date_maj", "carburant", "prix_eur_litre"],
    "communes": ["code_insee", "nom_commune", "code_departement", "population",
                 "revenu_median_uc", "taux_pauvrete"],
    "mobilite": ["code_insee", "part_voiture_travail"],
    "motorisation": ["code_insee", "residences_principales",
                     "residences_principales_avec_voiture", "taux_motorisation",
                     "annee_motorisation"],
}


# --------------------------------------------------------------------------- #
# Lectures pures
# --------------------------------------------------------------------------- #
def lire_prix(chemin: Path | str) -> pd.DataFrame:
    df = pd.read_csv(chemin, dtype={"id_station": str, "carburant": str,
                                    "prix_perime": str}, **CSV_OPTS)
    manquantes = valider_colonnes(df, COLONNES_PRIX)
    if manquantes:
        raise ValueError(f"prix.csv : colonnes manquantes {manquantes}")
    df["date_maj"] = pd.to_datetime(df["date_maj"], errors="coerce")
    return actualiser_fraicheur_prix(nettoyer_prix(df))


def lire_stations(chemin: Path | str) -> pd.DataFrame:
    df = pd.read_csv(chemin, dtype={"id_station": str, "code_postal": str,
                                    "code_departement": str}, **CSV_OPTS)
    manquantes = valider_colonnes(df, COLONNES_STATIONS)
    if manquantes:
        raise ValueError(f"stations.csv : colonnes manquantes {manquantes}")
    df["code_departement"] = normaliser_code_departement(df["code_departement"])
    df["code_postal"] = df["code_postal"].str.zfill(5)
    return df


def fusionner(prix: pd.DataFrame, stations: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par (station, carburant), enrichie des attributs de la station."""
    cols = ["id_station", "ville", "adresse", "code_postal", "departement",
            "code_departement", "region", "type_route", "latitude", "longitude"]
    return prix.merge(stations[cols], on="id_station", how="inner", validate="many_to_one")


def lire_geojson(chemin: Path | str) -> dict:
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def lire_source_optionnelle(nom: str, racine: Path | None = None) -> tuple[pd.DataFrame | None, list[str]]:
    """Lit une source optionnelle. Renvoie (df ou None, liste de problèmes).

    None + liste vide = fichier absent (état d'attente normal).
    """
    chemin = (racine or RACINE) / SOURCES_OPTIONNELLES[nom]["fichier"]
    if not chemin.exists():
        return None, []
    dtypes = {"id_station": str, "code_insee": str, "code_departement": str}
    try:
        df = pd.read_csv(chemin, dtype=dtypes, **CSV_OPTS)
    except Exception as exc:  # fichier illisible : on le signale, on ne plante pas
        return None, [f"Lecture impossible : {exc}"]
    manquantes = valider_colonnes(df, COLONNES_REQUISES_OPTION[nom])
    if manquantes:
        return None, [f"Colonnes manquantes : {', '.join(manquantes)}"]
    if "code_insee" in df:
        df["code_insee"] = normaliser_code_insee(df["code_insee"])
    if "code_departement" in df:
        df["code_departement"] = normaliser_code_departement(df["code_departement"])
    if nom == "historique":
        df["date_maj"] = pd.to_datetime(df["date_maj"], errors="coerce")
        df = nettoyer_prix(df)
    for col in ("population", "nb_menages", "revenu_median_uc", "taux_pauvrete", "actifs_occupes",
                "part_voiture_travail", "taux_motorisation", "residences_principales",
                "residences_principales_avec_voiture", "annee_motorisation"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if nom == "motorisation":
        if df["code_insee"].duplicated().any():
            return None, ["Codes INSEE dupliqués dans la source motorisation"]
        rate = df["taux_motorisation"]
        if (~rate.dropna().between(0, 100)).any():
            return None, ["Taux de motorisation hors de l'intervalle 0–100 %"]
        if {"residences_principales", "residences_principales_avec_voiture"} <= set(df.columns):
            den = df["residences_principales"]
            num = df["residences_principales_avec_voiture"]
            invalid = num.notna() & den.notna() & ((num < 0) | (den < 0) | (num > den + 1e-6))
            if invalid.any():
                return None, ["Effectifs motorisation incohérents"]
    return df, []


def geojson_communes_present(racine: Path | None = None) -> bool:
    return ((racine or RACINE) / SOURCES_OPTIONNELLES["communes_geojson"]["fichier"]).exists()


def fusionner_communes_sources(communes: pd.DataFrame,
                               mobilite: pd.DataFrame | None,
                               motorisation: pd.DataFrame | None) -> pd.DataFrame:
    """Left-join public indicators by COG code and preserve unavailable values."""
    result = communes.copy()
    if mobilite is not None:
        cols = [c for c in ("code_insee", "actifs_occupes", "part_voiture_travail")
                if c in mobilite]
        result = result.merge(mobilite[cols], on="code_insee", how="left", validate="one_to_one")
    if motorisation is not None:
        cols = [c for c in ("code_insee", "residences_principales",
                            "residences_principales_avec_voiture", "taux_motorisation",
                            "annee_motorisation") if c in motorisation]
        result = result.merge(motorisation[cols], on="code_insee", how="left", validate="one_to_one")
    for col in ("taux_motorisation", "annee_motorisation"):
        if col not in result:
            result[col] = float("nan")
    return result


# --------------------------------------------------------------------------- #
# Versions mises en cache pour l'application
# --------------------------------------------------------------------------- #
@st.cache_data(ttl=3600, show_spinner="Chargement des prix et des stations…")
def charger_prix_stations() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    prix = lire_prix(DATASET / "prix.csv")
    stations = lire_stations(DATASET / "stations.csv")
    return prix, stations, fusionner(prix, stations)


@st.cache_data
def charger_geojson_dep() -> dict:
    return lire_geojson(GEOJSON_DEP)


@st.cache_data
def charger_geojson_communes() -> dict | None:
    if not geojson_communes_present():
        return None
    return lire_geojson(RACINE / SOURCES_OPTIONNELLES["communes_geojson"]["fichier"])


@st.cache_data
def charger_geojson_regions() -> dict | None:
    if not GEOJSON_REG.exists():
        return None
    return lire_geojson(GEOJSON_REG)


@st.cache_data
def charger_source(nom: str) -> tuple[pd.DataFrame | None, list[str]]:
    return lire_source_optionnelle(nom)


def charger_communes_completes() -> tuple[pd.DataFrame | None, list[str]]:
    """Communes INSEE (revenus) + mobilité si disponible, jointes sur le code INSEE."""
    return _communes_completes()


@st.cache_data(show_spinner="Chargement des données communales…")
def _communes_completes() -> tuple[pd.DataFrame | None, list[str]]:
    communes, pb = charger_source("communes")
    if communes is None:
        return None, pb
    mobilite, pb_mob = charger_source("mobilite")
    motorisation, pb_motorisation = charger_source("motorisation")
    communes = fusionner_communes_sources(communes, mobilite, motorisation)
    return communes, pb + pb_mob + pb_motorisation



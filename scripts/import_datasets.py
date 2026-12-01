"""Prépare les CSV publics de CARBOVISION (INSEE, Etalab, prix-carburants).

Usage: python scripts/import_datasets.py --sources communes revenus mobilite historique
Jamais de données fictives : une source indisponible fait échouer l'import.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dataset"
GEO_URL = "https://etalab-datasets.geo.data.gouv.fr/2026/geojson/communes-1000m.geojson"
GEO_REG_URL = "https://etalab-datasets.geo.data.gouv.fr/2026/geojson/regions-1000m.geojson"
MOB_URL = "https://www.insee.fr/fr/statistiques/fichier/8647006/base-ic-activite-residents-2022_csv.zip"
API_URL = "https://api.insee.fr/melodi/data/"
FUEL_URLS = ["https://donnees.roulez-eco.fr/opendata/annee/2025",
             "https://donnees.roulez-eco.fr/opendata/annee"]
FUEL_CODES = {"1": "Gazole", "2": "SP95", "3": "E85",
              "4": "GPLc", "5": "E10", "6": "SP98"}
IMPORTER_VERSION = "2026-11-30.1"
SOURCE_OUTPUTS = {
    "communes": ("insee/communes.geojson",),
    "regions": ("insee/regions.geojson",),
    "revenus": ("insee/communes_revenus.csv",),
    "mobilite": ("insee/communes_mobilite.csv",),
    "motorisation": ("insee/communes_motorisation.csv",),
    "historique": ("historique/prix_historique.csv",),
}
CSV_CONTRACTS = {
    "insee/communes_revenus.csv": {
        "columns": {"code_insee", "nom_commune", "code_departement", "population",
                    "revenu_median_uc", "taux_pauvrete", "annee"},
        "minimum_rows": 20_000,
        "unique": ("code_insee",),
        "numeric": {"population": "nonnegative", "revenu_median_uc": "nonnegative",
                    "taux_pauvrete": "percent"},
    },
    "insee/communes_mobilite.csv": {
        "columns": {"code_insee", "actifs_occupes", "part_voiture_travail", "annee"},
        "minimum_rows": 25_000,
        "unique": ("code_insee",),
        "numeric": {"actifs_occupes": "nonnegative", "part_voiture_travail": "percent"},
    },
    "insee/communes_motorisation.csv": {
        "columns": {"code_insee", "residences_principales",
                    "residences_principales_avec_voiture", "taux_motorisation",
                    "annee_motorisation"},
        "minimum_rows": 30_000,
        "unique": ("code_insee",),
        "numeric": {"residences_principales": "nonnegative",
                    "residences_principales_avec_voiture": "nonnegative",
                    "taux_motorisation": "percent"},
    },
    "historique/prix_historique.csv": {
        "columns": {"id_station", "date_maj", "carburant", "prix_eur_litre"},
        "minimum_rows": 1_000,
        "unique": ("id_station", "date_maj", "carburant"),
        "numeric": {"prix_eur_litre": "fuel_price"},
    },
}
SOURCE_URLS = {
    "insee/communes.geojson": (GEO_URL,),
    "insee/regions.geojson": (GEO_REG_URL,),
    "insee/communes_revenus.csv": (
        API_URL + "DS_FILOSOFI_CC", API_URL + "DS_POPULATIONS_HISTORIQUES"),
    "insee/communes_mobilite.csv": (MOB_URL,),
    "insee/communes_motorisation.csv": (API_URL + "DS_RP_LOGEMENT_PRINC",),
    "historique/prix_historique.csv": tuple(FUEL_URLS),
}
OUTPUT_METADATA = {
    "insee/communes.geojson": {
        "reference_period": "2026", "geography": "commune, contours simplifiés",
        "unit": "commune geometry", "transformation": "Source GeoJSON conservée après validation des codes et géométries.",
    },
    "insee/regions.geojson": {
        "reference_period": "2026", "geography": "région et territoire",
        "unit": "region geometry", "transformation": "Source GeoJSON conservée après validation des codes et libellés.",
    },
    "insee/communes_revenus.csv": {
        "reference_period": "2023", "geography": "commune, diffusion Filosofi",
        "unit": "niveau de vie €/UC/an; taux de pauvreté %; population personnes",
        "transformation": "MED_SL, PR_MD60 et PMUN alignés par code INSEE; valeurs masquées restent manquantes.",
    },
    "insee/communes_mobilite.csv": {
        "reference_period": "2022", "geography": "IRIS 2024 agrégé à la commune",
        "unit": "actifs occupés personnes; part voiture %",
        "transformation": "Sommes des effectifs IRIS par commune; taux recalculé après agrégation.",
    },
    "insee/communes_motorisation.csv": {
        "reference_period": "2023", "geography": "commune, COG 2026",
        "unit": "résidences principales estimées; part avec voiture %",
        "transformation": "Effectifs C_GE1 et _T alignés par code INSEE; dénominateur nul reste manquant.",
    },
    "historique/prix_historique.csv": {
        "reference_period": "2025–date d'import", "geography": "stations, préfixe départemental de code postal",
        "unit": "prix €/L, observation hebdomadaire reconstruite",
        "transformation": "Cinq stations choisies par hash et prix en vigueur reporté jusqu'au prochain relevé.",
    },
}
HTTP = requests.Session()
HTTP.headers.update({"User-Agent": "CARBOVISION2027/1.0 (academic open data)"})


def telecharger(url, timeout=240):
    print("Téléchargement:", url, flush=True)
    r = HTTP.get(url, timeout=timeout)
    r.raise_for_status()
    if not r.content:
        raise ValueError("Fichier vide: " + url)
    return r.content


def _display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        try:
            return (Path("staging") / path.relative_to(DATA)).as_posix()
        except ValueError:
            return path.name


def exporter(df, name):
    if df.empty:
        raise ValueError("Résultat vide: " + name)
    path = DATA / name
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, sep=";", decimal=",", encoding="utf-8", index=False, na_rep="")
    print(f"OK: {_display_path(path)} — {len(df)} lignes", flush=True)


def code_insee(value):
    x = str(value).strip().upper().split("-")[-1]
    if re.fullmatch(r"\d{1,5}", x):
        x = x.zfill(5)
    if not re.fullmatch(r"(?:\d{5}|2[AB]\d{3})", x):
        raise ValueError("Code commune invalide: " + repr(value))
    return x


def dep(code):
    return code[:3] if code.startswith(("97", "98")) else code[:2]


def communes():
    raw = telecharger(GEO_URL)
    data = json.loads(raw)
    feats = data.get("features", [])
    codes = [f.get("properties", {}).get("code") for f in feats]
    if data.get("type") != "FeatureCollection" or len(feats) < 30000:
        raise ValueError("GeoJSON insuffisant ou non conforme")
    if None in codes or len(codes) != len(set(codes)):
        raise ValueError("Codes INSEE manquants ou doublonnés dans le GeoJSON")
    dest = DATA / "insee/communes.geojson"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    print(f"OK: {_display_path(dest)} — {len(feats)} communes")


def regions():
    """Import official 2026 region contours used for comparison and map labels."""
    raw = telecharger(GEO_REG_URL)
    data = json.loads(raw)
    features = data.get("features", [])
    codes = [f.get("properties", {}).get("code") for f in features]
    names = [f.get("properties", {}).get("nom") for f in features]
    if data.get("type") != "FeatureCollection" or len(features) < 20:
        raise ValueError("GeoJSON régional insuffisant ou non conforme")
    if None in codes or None in names or len(codes) != len(set(codes)):
        raise ValueError("Codes ou noms de région manquants/dupliqués")
    dest = DATA / "insee/regions.geojson"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    print(f"OK: {_display_path(dest)} — {len(features)} régions/territoires")


def melodi(dataset, dimension, code):
    return melodi_series(dataset, {"GEO": "COM", dimension: code,
                                  "TIME_PERIOD": 2023, "maxResult": 40000})


def melodi_series(dataset, params, minimum=1000):
    """Fetch one unambiguous Melodi slice as a code-INSEE-indexed Series."""
    r = HTTP.get(API_URL + dataset, params=params, timeout=180)
    r.raise_for_status()
    items = r.json().get("observations", [])
    limit = int(params.get("maxResult", 40000))
    if not items or len(items) >= limit:
        raise ValueError(f"Réponse Melodi vide ou potentiellement tronquée: {dataset}")
    vals = {}
    for obs in items:
        try:
            geo = code_insee(obs["dimensions"]["GEO"])
        except (KeyError, ValueError):
            continue
        val = obs.get("measures", {}).get("OBS_VALUE_NIVEAU", {}).get("value")
        if geo in vals:
            raise ValueError(f"Plusieurs observations pour une commune dans {dataset}: {geo}")
        vals[geo] = pd.to_numeric(val, errors="coerce")
    if len(vals) < minimum:
        raise ValueError(f"Couverture insuffisante pour {dataset}: {len(vals)} communes")
    print("INSEE/Melodi:", dataset, len(vals), "communes")
    return pd.Series(vals, dtype="float64")


def calculer_motorisation(avec_voiture: pd.Series,
                          residences_principales: pd.Series) -> pd.DataFrame:
    """Derive the RP2023 share of main residences with at least one car."""
    if avec_voiture.index.has_duplicates or residences_principales.index.has_duplicates:
        raise ValueError("Codes INSEE dupliqués dans les séries de motorisation")
    d = pd.concat([residences_principales.rename("residences_principales"),
                   avec_voiture.rename("residences_principales_avec_voiture")], axis=1)
    den = d["residences_principales"]
    num = d["residences_principales_avec_voiture"]
    invalid = num.notna() & den.notna() & ((num < 0) | (den < 0) | (num > den + 1e-6))
    if invalid.any():
        raise ValueError("Effectif avec voiture incohérent avec le total des résidences principales")
    # The API publishes rounded estimates; clamp floating-point dust at 100 after validation.
    d["taux_motorisation"] = (100 * num / den.where(den > 0)).clip(lower=0, upper=100)
    d.loc[~d["taux_motorisation"].between(0, 100), "taux_motorisation"] = float("nan")
    d["annee_motorisation"] = 2023
    d.index.name = "code_insee"
    return d.reset_index()


def motorisation():
    """Import RP2023 household car equipment on the aligned commune geography."""
    dimensions = {"GEO": "COM", "TIME_PERIOD": 2023, "RP_MEASURE": "DWELLINGS",
                  "OCS": "DW_MAIN", "BUILD_END": "_T", "NRG_SRC": "_T",
                  "TDW": "_T", "TSH": "_T", "CARPARK": "_T", "NOR": "_T",
                  "L_STAY": "_T", "maxResult": 40000}
    dataset = "DS_RP_LOGEMENT_PRINC"
    avec_voiture = melodi_series(dataset, {**dimensions, "CARS": "C_GE1"}, minimum=30000)
    total = melodi_series(dataset, {**dimensions, "CARS": "_T"}, minimum=30000)
    out = calculer_motorisation(avec_voiture, total)
    if out["taux_motorisation"].notna().sum() < 30000:
        raise ValueError("Couverture RP2023 insuffisante pour la motorisation communale")
    exporter(out, "insee/communes_motorisation.csv")


def revenus():
    geo = DATA / "insee/communes.geojson"
    if not geo.exists():
        communes()
    features = json.loads(geo.read_text(encoding="utf-8"))["features"]
    entries = []
    for f in features:
        props = f["properties"]
        c = code_insee(props["code"])
        entries.append({"code_insee": c,
                        "nom_commune": props.get("nom") or props.get("libelle") or c,
                        "code_departement": dep(c)})
    df = pd.DataFrame(entries).drop_duplicates("code_insee").set_index("code_insee")
    df["revenu_median_uc"] = melodi("DS_FILOSOFI_CC", "FILOSOFI_MEASURE", "MED_SL")
    df["taux_pauvrete"] = melodi("DS_FILOSOFI_CC", "FILOSOFI_MEASURE", "PR_MD60")
    df["population"] = melodi("DS_POPULATIONS_HISTORIQUES", "POPREF_MEASURE", "PMUN")
    df["annee"] = 2023
    out = df.reset_index()[["code_insee", "nom_commune", "code_departement",
                            "population", "revenu_median_uc", "taux_pauvrete", "annee"]]
    if out.revenu_median_uc.notna().sum() < 20000:
        raise ValueError("Trop de revenus manquants: contrôler l'API INSEE")
    exporter(out, "insee/communes_revenus.csv")
    print("Pauvreté non diffusée pour", out.taux_pauvrete.isna().sum(), "communes")


def zip_table(payload, required):
    with ZipFile(BytesIO(payload)) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".csv", ".txt"))]
        for name in sorted(names, key=lambda n: z.getinfo(n).file_size, reverse=True):
            try:
                with z.open(name) as fh:
                    d = pd.read_csv(fh, sep=";", dtype=str, encoding="utf-8-sig",
                                    low_memory=False)
            except UnicodeError:
                with z.open(name) as fh:
                    d = pd.read_csv(fh, sep=";", dtype=str, encoding="latin1",
                                    low_memory=False)
            d.columns = d.columns.str.strip().str.replace("\ufeff", "", regex=False)
            if required.issubset(set(d.columns)):
                return d
        raise ValueError("Champs attendus absents des CSV INSEE: " + repr(sorted(required)))


def mobilite():
    # RP 2022, sommes des IRIS par commune (la source n'est PAS 2023).
    source = zip_table(telecharger(MOB_URL, timeout=360),
                       {"COM", "C22_ACTOCC15P", "C22_ACTOCC15P_VOIT"})
    d = source[["COM", "C22_ACTOCC15P", "C22_ACTOCC15P_VOIT"]].copy()
    d["code_insee"] = d.COM.map(code_insee)
    for c in ("C22_ACTOCC15P", "C22_ACTOCC15P_VOIT"):
        d[c] = pd.to_numeric(d[c].str.replace(",", ".", regex=False), errors="coerce")
    g = d.groupby("code_insee", as_index=False)[["C22_ACTOCC15P",
                                                "C22_ACTOCC15P_VOIT"]].sum(min_count=1)
    g = g.rename(columns={"C22_ACTOCC15P": "actifs_occupes"})
    g["part_voiture_travail"] = (100 * g["C22_ACTOCC15P_VOIT"]
                                  / g["actifs_occupes"].where(g["actifs_occupes"] > 0))
    g.loc[~g["part_voiture_travail"].between(0, 100), "part_voiture_travail"] = float("nan")
    g["annee"] = 2022
    out = g[["code_insee", "actifs_occupes", "part_voiture_travail",
             "annee"]]
    if out.part_voiture_travail.notna().sum() < 25000:
        raise ValueError("Couverture mobilité insuffisante (IRIS/communes)")
    exporter(out, "insee/communes_mobilite.csv")


def lire_prix_xml(blob):
    with ZipFile(BytesIO(blob)) as z:
        xmls = [n for n in z.namelist() if n.lower().endswith(".xml")]
        if not xmls:
            raise ValueError("Archive prix-carburants sans XML")
        name = max(xmls, key=lambda x: z.getinfo(x).file_size)
        with z.open(name) as fh:
            for _, pdv in ET.iterparse(fh, events=("end",)):
                if pdv.tag != "pdv":
                    continue
                sid = pdv.attrib.get("id")
                cp = pdv.attrib.get("cp", "")
                if not sid or len(cp) < 2:
                    pdv.clear()
                    continue
                departement = cp[:3] if cp.startswith(("97", "98")) else cp[:2]
                records = []
                for elt in pdv.iter("prix"):
                    a = elt.attrib
                    fuel = a.get("nom") or FUEL_CODES.get(a.get("id", ""))
                    stamp = a.get("maj") or a.get("date")
                    value = a.get("valeur")
                    if fuel and stamp and value:
                        records.append((sid, departement, fuel, stamp, value))
                yield sid, departement, records
                pdv.clear()


def historique():
    # Hebdomadaire : prix en vigueur à la date de référence, pas les seuls changements.
    # 5 stations tirées par préfixe départemental: panel échantillonné, NON exhaustif.
    series = defaultdict(list)
    deps = {}
    for url in FUEL_URLS:
        for sid, d, events in lire_prix_xml(telecharger(url, timeout=360)):
            deps[sid] = d
            series[sid].extend(events)
    by_dep = defaultdict(list)
    for sid, d in deps.items():
        if len(d) == 2 and d not in ("97", "98"):
            by_dep[d].append(sid)
    selected = set()
    for d, ids in by_dep.items():
        selected.update(sorted(ids, key=lambda v: sha256(v.encode()).hexdigest())[:5])
    rows = [e for sid in selected for e in series[sid]]
    if len(rows) < 1000:
        raise ValueError("Panel prix historique trop petit")
    data = pd.DataFrame(rows, columns=["id_station", "departement", "carburant",
                                        "horodatage", "prix_eur_litre"])
    data["date"] = pd.to_datetime(data.horodatage, errors="coerce")
    data["prix_eur_litre"] = pd.to_numeric(
        data.prix_eur_litre.astype(str).str.replace(",", ".", regex=False), errors="coerce")
    data = data[data.prix_eur_litre.between(.1, 5) & data.date.notna()]
    if data.empty:
        raise ValueError("Prix historiques inexploitable")
    dates = pd.date_range("2025-01-05", datetime.now().date().isoformat(), freq="7D")
    frames = []
    for (sid, carb), g in data.groupby(["id_station", "carburant"]):
        vals = (g.sort_values("date").drop_duplicates("date", keep="last")
                  .set_index("date")["prix_eur_litre"])
        snap = vals.reindex(vals.index.union(dates)).sort_index().ffill().reindex(dates).dropna()
        if not snap.empty:
            frames.append(pd.DataFrame({"id_station": sid, "date_maj": snap.index,
                                        "carburant": carb, "prix_eur_litre": snap.values}))
    if not frames:
        raise ValueError("Reconstitution historique vide")
    final = pd.concat(frames, ignore_index=True)
    final["date_maj"] = final.date_maj.dt.strftime("%Y-%m-%d %H:%M")
    exporter(final, "historique/prix_historique.csv")
    print("IMPORTANT:", len(selected), "stations échantillonnées, historique NON exhaustif")


def _valid_position(value) -> bool:
    if (not isinstance(value, list) or len(value) < 2
            or any(not isinstance(item, (int, float)) or isinstance(item, bool) for item in value)):
        return False
    position = [float(item) for item in value]
    return (all(math.isfinite(item) for item in position)
            and -180 <= position[0] <= 180 and -90 <= position[1] <= 90)


def _valid_line(value) -> bool:
    return isinstance(value, list) and len(value) >= 2 and all(_valid_position(position) for position in value)


def _valid_polygon(value) -> bool:
    if not isinstance(value, list) or not value:
        return False
    for ring in value:
        if not isinstance(ring, list) or len(ring) < 4 or not all(_valid_position(position) for position in ring):
            return False
        if ring[0][:2] != ring[-1][:2]:
            return False
    return True


def _valid_geometry(geometry) -> bool:
    if not isinstance(geometry, dict):
        return False
    geometry_type = geometry.get("type")
    if geometry_type == "GeometryCollection":
        children = geometry.get("geometries")
        return isinstance(children, list) and all(_valid_geometry(item) for item in children)
    coordinates = geometry.get("coordinates")
    if geometry_type == "Point":
        return _valid_position(coordinates)
    if geometry_type == "MultiPoint":
        return isinstance(coordinates, list) and bool(coordinates) and all(_valid_position(pos) for pos in coordinates)
    if geometry_type == "LineString":
        return _valid_line(coordinates)
    if geometry_type == "MultiLineString":
        return isinstance(coordinates, list) and bool(coordinates) and all(_valid_line(line) for line in coordinates)
    if geometry_type == "Polygon":
        return _valid_polygon(coordinates)
    if geometry_type == "MultiPolygon":
        return isinstance(coordinates, list) and bool(coordinates) and all(_valid_polygon(poly) for poly in coordinates)
    return False


def _validate_staged_file(relative: str, path: Path) -> dict[str, object]:
    """Validate the staged file against the application-facing contract."""
    if relative.endswith(".geojson"):
        data = json.loads(path.read_text(encoding="utf-8"))
        features = data.get("features", [])
        minimum = 30_000 if relative.endswith("communes.geojson") else 20
        if data.get("type") != "FeatureCollection" or len(features) < minimum:
            raise ValueError(f"GeoJSON insuffisant ou invalide : {relative} ({len(features)} objets)")
        codes = [feature.get("properties", {}).get("code") for feature in features]
        if any(not value for value in codes) or len(codes) != len(set(codes)):
            raise ValueError(f"Codes absents ou dupliqués dans {relative}")
        if relative.endswith("regions.geojson") and any(
            not feature.get("properties", {}).get("nom") for feature in features
        ):
            raise ValueError("Noms de régions manquants dans le GeoJSON")
        if any(not _valid_geometry(feature.get("geometry")) for feature in features):
            raise ValueError(f"Géométrie GeoJSON absente ou invalide dans {relative}")
        if relative.endswith("communes.geojson"):
            if any(not isinstance(value, str) or code_insee(value) != value for value in codes):
                raise ValueError("Code INSEE communal non canonique dans le GeoJSON")
        return {"path": relative, "features": len(features), "sha256": _sha256_file(path)}

    contract = CSV_CONTRACTS.get(relative)
    if contract is None:
        raise ValueError(f"Aucun contrat d'import défini pour {relative}")
    frame = pd.read_csv(path, sep=";", decimal=",", dtype=str, encoding="utf-8-sig",
                        keep_default_na=True, low_memory=False)
    missing_columns = contract["columns"] - set(frame.columns)
    if missing_columns:
        raise ValueError(f"Colonnes absentes dans {relative} : {', '.join(sorted(missing_columns))}")
    if frame.empty:
        raise ValueError(f"CSV vide : {relative}")
    for key in contract["unique"]:
        if frame[key].isna().any() or frame[key].astype(str).str.strip().eq("").any():
            raise ValueError(f"Identifiant vide dans {relative} : {key}")
        if frame.duplicated(list(contract["unique"])).any():
            raise ValueError(f"Clé dupliquée dans {relative} : {', '.join(contract['unique'])}")
    if "code_insee" in frame:
        normalized = frame["code_insee"].map(code_insee)
        if normalized.ne(frame["code_insee"].astype(str).str.strip().str.upper()).any():
            raise ValueError(f"Codes INSEE non canoniques dans {relative}")
    if len(frame) < contract["minimum_rows"]:
        raise ValueError(
            f"Couverture insuffisante dans {relative}: {len(frame)} lignes "
            f"(minimum {contract['minimum_rows']})"
        )

    numeric: dict[str, pd.Series] = {}
    for column, rule in contract["numeric"].items():
        raw = frame[column].fillna("").astype(str).str.strip()
        values = pd.to_numeric(raw.str.replace(",", ".", regex=False), errors="coerce")
        if (raw.ne("") & values.isna()).any():
            raise ValueError(f"Valeur numérique invalide dans {relative} : {column}")
        numeric[column] = values
        present = values.dropna()
        if rule == "nonnegative" and (present < 0).any():
            raise ValueError(f"Valeur négative interdite dans {relative} : {column}")
        if rule == "percent" and (~present.between(0, 100)).any():
            raise ValueError(f"Pourcentage hors de 0–100 dans {relative} : {column}")
        if rule == "fuel_price" and (~present.between(0.1, 5)).any():
            raise ValueError(f"Prix carburant hors de 0,1–5 €/L dans {relative}")
    if relative == "insee/communes_motorisation.csv":
        total = numeric["residences_principales"]
        with_car = numeric["residences_principales_avec_voiture"]
        invalid = total.notna() & with_car.notna() & ((with_car < 0) | (with_car > total + 1e-6))
        if invalid.any():
            raise ValueError("Effectifs de résidences incohérents dans le CSV de motorisation")
    if relative == "historique/prix_historique.csv":
        dates = pd.to_datetime(frame["date_maj"], errors="coerce")
        if dates.isna().any() or frame["id_station"].isna().any() or frame["carburant"].isna().any():
            raise ValueError("Identifiant, date ou carburant absent du panel historique")
    return {"path": relative, "rows": len(frame), "sha256": _sha256_file(path)}


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _diagnostiquer_jointures(stage: Path, generated: list[str]) -> list[dict[str, object]]:
    geometry_path = stage / "insee/communes.geojson"
    if not geometry_path.is_file():
        return []
    features = json.loads(geometry_path.read_text(encoding="utf-8"))["features"]
    geometry_codes = {feature["properties"]["code"] for feature in features}
    diagnostics = []
    for relative in generated:
        if not relative.startswith("insee/") or not relative.endswith(".csv"):
            continue
        codes_frame = pd.read_csv(stage / relative, sep=";", dtype={"code_insee": str},
                                  usecols=["code_insee"], encoding="utf-8-sig")
        data_codes = set(codes_frame["code_insee"].dropna().astype(str))
        matched = len(geometry_codes & data_codes)
        diagnostics.append({
            "data_file": relative,
            "geometry_communes": len(geometry_codes),
            "data_communes": len(data_codes),
            "matched_communes": matched,
            "data_codes_without_geometry": len(data_codes - geometry_codes),
            "geometry_without_data_code": len(geometry_codes - data_codes),
            "data_match_pct": 100 * matched / len(data_codes) if data_codes else 0.0,
        })
    return diagnostics


def _adopter_atomiquement(stage: Path, target: Path, relative_paths: list[str],
                          backup_root: Path) -> None:
    """Atomically replace individual files and roll back all earlier replacements on failure."""
    committed: list[tuple[Path, Path | None]] = []
    ordered = [rel for rel in relative_paths if rel != "import_manifest.json"]
    if "import_manifest.json" in relative_paths:
        ordered.append("import_manifest.json")
    try:
        for relative in ordered:
            source = stage / relative
            destination = (target / relative).resolve()
            destination.relative_to(target)
            if not source.is_file():
                raise ValueError(f"Fichier staged absent : {relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if destination.exists():
                backup = backup_root / relative
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, backup)
            os.replace(source, destination)
            committed.append((destination, backup))
    except BaseException as exc:
        rollback_errors: list[str] = []
        for destination, backup in reversed(committed):
            try:
                if backup is not None and backup.exists():
                    os.replace(backup, destination)
                else:
                    destination.unlink(missing_ok=True)
            except OSError as rollback_exc:
                rollback_errors.append(f"{destination}: {rollback_exc}")
        if rollback_errors:
            raise RuntimeError(
                "Échec de l'import et restauration incomplète : " + "; ".join(rollback_errors)
            ) from exc
        raise


SOURCE_FUNCTIONS = {
    "communes": communes,
    "regions": regions,
    "revenus": revenus,
    "mobilite": mobilite,
    "motorisation": motorisation,
    "historique": historique,
}


def executer_import(sources: list[str], dry_run: bool = False,
                    target_dir: Path | str | None = None,
                    staging_output: Path | str | None = None) -> dict[str, object]:
    """Stage, validate, and optionally adopt official-source outputs as one rollback-safe batch."""
    global DATA
    valid_sources = set(SOURCE_OUTPUTS)
    if not sources or any(source not in valid_sources for source in sources):
        raise ValueError("La liste des sources est vide ou contient une source inconnue.")
    if len(sources) != len(set(sources)):
        raise ValueError("Une même source ne peut être importée plusieurs fois dans un lot.")
    if staging_output is not None and not dry_run:
        raise ValueError("--staging-output n'est autorisé qu'avec --dry-run.")

    target = Path(target_dir or DATA).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    staging_destination = Path(staging_output).resolve() if staging_output is not None else None
    if staging_destination is not None:
        if staging_destination == target or target in staging_destination.parents:
            raise ValueError("Le staging de revue doit se trouver hors du répertoire dataset.")
        if staging_destination.exists():
            raise FileExistsError(f"Le staging de revue existe déjà : {staging_destination}")

    with tempfile.TemporaryDirectory(prefix="carbovision-import-", dir=target.parent) as temp_name:
        temporary_root = Path(temp_name)
        stage = temporary_root / "dataset"
        backup_root = temporary_root / "backup"
        stage.mkdir()
        copied_dependencies: set[str] = set()
        commune_geo = "insee/communes.geojson"
        if "revenus" in sources and "communes" not in sources:
            existing_geo = target / commune_geo
            if existing_geo.is_file():
                (stage / commune_geo).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(existing_geo, stage / commune_geo)
                copied_dependencies.add(commune_geo)

        previous_data = DATA
        try:
            DATA = stage
            for source in sources:
                print("\n===", source, "===", flush=True)
                SOURCE_FUNCTIONS[source]()
        finally:
            DATA = previous_data

        for source in sources:
            for relative in SOURCE_OUTPUTS[source]:
                if not (stage / relative).is_file():
                    raise ValueError(f"La source {source} n'a pas produit le fichier attendu : {relative}")

        generated = sorted(
            path.relative_to(stage).as_posix()
            for path in stage.rglob("*")
            if path.is_file() and path.relative_to(stage).as_posix() not in copied_dependencies
        )
        if not generated:
            raise ValueError("Aucun fichier de données n'a été produit.")
        file_records = []
        for relative in generated:
            record = _validate_staged_file(relative, stage / relative)
            record["source_urls"] = list(SOURCE_URLS.get(relative, ()))
            record.update(OUTPUT_METADATA[relative])
            file_records.append(record)

        extracted_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        manifest: dict[str, object] = {
            "format_version": 1,
            "importer_version": IMPORTER_VERSION,
            "status": "dry_run_validated" if dry_run else "adopted",
            "generated_at_utc": extracted_at,
            "sources": list(sources),
            "outputs": file_records,
            "join_diagnostics": _diagnostiquer_jointures(stage, generated),
            "notes": [
                "Le manifest décrit uniquement les fichiers validés dans ce lot.",
                "Les données historiques de carburant sont un panel hebdomadaire échantillonné, non exhaustif.",
            ],
        }
        manifest_path = stage / "import_manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        relative_paths = [*generated, "import_manifest.json"]

        if staging_destination is not None:
            staging_destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(stage, staging_destination)
        if dry_run:
            print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)
            return manifest

        _adopter_atomiquement(stage, target, relative_paths, backup_root)
        print("Import validé et adopté; manifest :", target / "import_manifest.json", flush=True)
        return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", nargs="+",
                        choices=["communes", "regions", "revenus", "mobilite", "motorisation", "historique"],
                        default=["communes", "regions", "revenus", "mobilite", "motorisation", "historique"])
    parser.add_argument("--dry-run", action="store_true",
                        help="Télécharge en staging, valide les schémas et n'adopte aucun fichier dans dataset/.")
    parser.add_argument("--target-dir", type=Path, default=DATA,
                        help="Répertoire de données cible (dataset/ par défaut).")
    parser.add_argument("--staging-output", type=Path,
                        help="Copie le staging validé vers un nouveau dossier hors dataset/ (avec --dry-run seulement).")
    args = parser.parse_args()
    executer_import(args.sources, dry_run=args.dry_run, target_dir=args.target_dir,
                    staging_output=args.staging_output)
    print("Terminé — interpréter les résultats avec docs/SOURCES_IMPORT.md")


if __name__ == "__main__":
    main()

"""Prépare les CSV publics de CARBOVISION (INSEE, Etalab, prix-carburants).

Usage: python scripts/import_datasets.py --sources communes revenus mobilite historique
Jamais de données fictives : une source indisponible fait échouer l'import.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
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
HTTP = requests.Session()
HTTP.headers.update({"User-Agent": "CARBOVISION2027/1.0 (academic open data)"})


def telecharger(url, timeout=240):
    print("Téléchargement:", url, flush=True)
    r = HTTP.get(url, timeout=timeout)
    r.raise_for_status()
    if not r.content:
        raise ValueError("Fichier vide: " + url)
    return r.content


def exporter(df, name):
    if df.empty:
        raise ValueError("Résultat vide: " + name)
    path = DATA / name
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, sep=";", decimal=",", encoding="utf-8", index=False, na_rep="")
    print(f"OK: {path.relative_to(ROOT)} — {len(df)} lignes", flush=True)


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
    print(f"OK: {dest.relative_to(ROOT)} — {len(feats)} communes")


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
    print(f"OK: {dest.relative_to(ROOT)} — {len(features)} régions/territoires")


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", nargs="+",
                        choices=["communes", "regions", "revenus", "mobilite", "motorisation", "historique"],
                        default=["communes", "regions", "revenus", "mobilite", "motorisation", "historique"])
    args = parser.parse_args()
    for source in args.sources:
        print("\n===", source, "===", flush=True)
        globals()[source]()
    print("Terminé — interpréter les résultats avec docs/SOURCES_IMPORT.md")


if __name__ == "__main__":
    main()

"""Nettoyage et contrôles de qualité (pandas pur, sans Streamlit)."""
from __future__ import annotations

import pandas as pd

PRIX_MIN_VALIDE = 0.10   # €/L : en dessous, valeur considérée comme une erreur de saisie
PRIX_MAX_VALIDE = 5.00   # €/L : au-dessus, idem
FACTEUR_IQR = 3.0        # règle des prix « atypiques » : hors [Q1 - 3·IQR ; Q3 + 3·IQR]
CODES_OUTRE_MER = {"971", "972", "973", "974", "976"}


def valider_colonnes(df: pd.DataFrame, requises: list[str]) -> list[str]:
    """Liste des colonnes requises absentes du DataFrame."""
    return [c for c in requises if c not in df.columns]


def normaliser_code_departement(codes: pd.Series) -> pd.Series:
    """'1' -> '01', '2a' -> '2A', '971' inchangé ; les valeurs manquantes restent manquantes."""
    s = codes.astype("string").str.strip().str.upper()
    est_num = s.str.fullmatch(r"\d+").fillna(False)
    s = s.where(~est_num, s.str.zfill(2))
    return s.astype(object).where(s.notna(), None)


def normaliser_code_insee(codes: pd.Series) -> pd.Series:
    """Code commune INSEE sur 5 caractères : '1004' -> '01004', '2a004' -> '2A004'."""
    s = codes.astype("string").str.strip().str.upper()
    est_num = s.str.fullmatch(r"\d+").fillna(False)
    s = s.where(~est_num, s.str.zfill(5))
    return s.astype(object).where(s.notna(), None)


def classer_territoire(code_departement: str | None) -> str:
    if code_departement is None or pd.isna(code_departement):
        return "Non renseigné"
    if code_departement in ("2A", "2B"):
        return "Corse"
    if code_departement in CODES_OUTRE_MER:
        return "Outre-mer"
    return "Métropole (hors Corse)"


def nettoyer_prix(df: pd.DataFrame) -> pd.DataFrame:
    """Convertit les prix, retire les valeurs invalides et marque les prix atypiques.

    - prix non numériques, <= 0,10 €/L ou >= 5 €/L : supprimés (erreurs manifestes) ;
    - prix atypiques par carburant (règle 3 x IQR) : conservés, mais marqués
      `prix_atypique=True` pour pouvoir les exclure à la demande.
    """
    out = df.copy()
    out["id_station"] = out["id_station"].astype(str)
    out["prix_eur_litre"] = pd.to_numeric(out["prix_eur_litre"], errors="coerce")
    valide = out["prix_eur_litre"].between(PRIX_MIN_VALIDE, PRIX_MAX_VALIDE, inclusive="neither")
    out = out[valide].copy()

    q = out.groupby("carburant")["prix_eur_litre"].quantile([0.25, 0.75]).unstack()
    bornes = pd.DataFrame({"bas": q[0.25] - FACTEUR_IQR * (q[0.75] - q[0.25]),
                           "haut": q[0.75] + FACTEUR_IQR * (q[0.75] - q[0.25])})
    b = bornes.reindex(out["carburant"]).set_index(out.index)
    out["prix_atypique"] = (out["prix_eur_litre"] < b["bas"]) | (out["prix_eur_litre"] > b["haut"])
    return out


def actualiser_fraicheur_prix(df: pd.DataFrame,
                              date_reference: pd.Timestamp | str | None = None) -> pd.DataFrame:
    """Recalculate age and freshness labels at read time, not at file creation time."""
    out = df.copy()
    if date_reference is None:
        reference = pd.Timestamp.now(tz="Europe/Paris").normalize().tz_localize(None)
    else:
        reference = pd.Timestamp(date_reference).normalize()
        if reference.tz is not None:
            reference = reference.tz_convert("Europe/Paris").tz_localize(None)
    dates = pd.to_datetime(out["date_maj"], errors="coerce").dt.normalize()
    ages = (reference - dates).dt.days.astype("float64")
    out["anciennete_jours"] = ages
    status = pd.Series("Date inconnue", index=out.index, dtype="string")
    status.loc[ages < 0] = "Date future"
    status.loc[ages.between(0, 7)] = "À jour"
    status.loc[ages > 7] = "Périmé (> 7 j)"
    out["prix_perime"] = status
    return out


def rapport_qualite(prix_brut: pd.DataFrame, prix: pd.DataFrame, stations: pd.DataFrame,
                    codes_geojson: set[str]) -> pd.DataFrame:
    """Tableau des contrôles de qualité : contrôle, résultat, statut."""
    lignes: list[tuple[str, str, str]] = []

    def ajout(controle: str, resultat: str, ok: bool) -> None:
        lignes.append((controle, resultat, "OK" if ok else "À surveiller"))

    ajout("Colonnes obligatoires de prix.csv", "toutes présentes", True)
    ajout("Colonnes obligatoires de stations.csv", "toutes présentes", True)
    n_retires = len(prix_brut) - len(prix)
    ajout("Prix non numériques ou hors [0,10 ; 5] €/L", f"{n_retires} ligne(s) retirée(s)", n_retires == 0)
    n_atyp = int(prix["prix_atypique"].sum())
    ajout("Prix atypiques (règle 3 × IQR par carburant)",
          f"{n_atyp} prix marqué(s) ({n_atyp / len(prix):.2%})", n_atyp / max(len(prix), 1) < 0.01)
    dup = int(prix.duplicated(["id_station", "carburant"]).sum())
    ajout("Doublons (station, carburant) dans prix.csv", f"{dup}", dup == 0)
    dup_s = int(stations["id_station"].duplicated().sum())
    ajout("Doublons d'identifiant dans stations.csv", f"{dup_s}", dup_s == 0)
    orphelins = int((~prix["id_station"].isin(stations["id_station"])).sum())
    ajout("Prix sans station correspondante (clé id_station)", f"{orphelins}", orphelins == 0)
    dates_nulles = int(prix["date_maj"].isna().sum())
    ajout("Dates de mise à jour illisibles", f"{dates_nulles}", dates_nulles == 0)
    sans_dep = int(stations["code_departement"].isna().sum())
    ajout("Stations sans département", f"{sans_dep} (exclues des agrégats départementaux)", sans_dep == 0)
    codes = set(stations["code_departement"].dropna())
    hors_geo = sorted(codes - codes_geojson)
    ajout("Codes département absents du GeoJSON", ", ".join(hors_geo) or "aucun", not hors_geo)
    sans_station = sorted(codes_geojson - codes)
    ajout("Départements du GeoJSON sans station", ", ".join(sans_station) or "aucun", not sans_station)
    corse = sorted(c for c in codes if c in ("2A", "2B"))
    ajout("Corse (codes 2A / 2B) conservée en texte", ", ".join(corse) or "absente", len(corse) == 2)
    dom = sorted(c for c in codes if c in CODES_OUTRE_MER)
    ajout("Départements d'outre-mer", ", ".join(dom) or "absents du jeu de données et du GeoJSON", bool(dom))
    if "anciennete_jours" in prix and "prix_perime" in prix:
        age = prix["anciennete_jours"]
        status = prix["prix_perime"]
        attendu = pd.Series("Date inconnue", index=prix.index, dtype="string")
        attendu.loc[age < 0] = "Date future"
        attendu.loc[age.between(0, 7)] = "À jour"
        attendu.loc[age > 7] = "Périmé (> 7 j)"
        incoherents = int((status.astype("string") != attendu).sum())
        ajout("Cohérence « ancienneté > 7 j » ↔ « Périmé »", f"{incoherents} incohérence(s)", incoherents == 0)
    return pd.DataFrame(lignes, columns=["Contrôle", "Résultat", "Statut"])


def valeurs_manquantes(df: pd.DataFrame, nom: str) -> pd.DataFrame:
    n = df.isna().sum()
    return pd.DataFrame({"Fichier": nom, "Colonne": n.index, "Valeurs manquantes": n.values,
                         "Part": (n.values / max(len(df), 1))})

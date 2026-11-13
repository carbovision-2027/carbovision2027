"""Indicateurs statistiques (pandas pur, sans Streamlit).

Rappels de méthode :
- les prix sont des prix AFFICHÉS en station (€/L), à la date de dernière mise à jour ;
- la maille départementale agrège des stations : une médiane départementale n'est pas un
  prix communal ni le prix payé par un ménage ;
- les départements à faible effectif de stations sont signalés (`fiabilite`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ORDRE_CARBURANTS = ["Gazole", "E10", "SP95", "SP98", "E85", "GPLc"]
SEUIL_FAIBLE_EFFECTIF = 10  # stations : en dessous, la médiane départementale est fragile

FRAICHEUR = {  # libellé -> ancienneté maximale du prix en jours (None = pas de filtre)
    "≤ 1 jour": 1,
    "≤ 3 jours": 3,
    "≤ 7 jours (prix « à jour »)": 7,
    "Tous les prix": None,
}


def carburants_disponibles(df: pd.DataFrame) -> list[str]:
    presents = set(df["carburant"].unique())
    return [c for c in ORDRE_CARBURANTS if c in presents] + sorted(presents - set(ORDRE_CARBURANTS))


def filtrer(df: pd.DataFrame, carburants: str | list[str] | None = None,
            anciennete_max: int | None = 7, sans_autoroute: bool = False,
            exclure_atypiques: bool = False) -> pd.DataFrame:
    d = df
    if carburants is not None:
        liste = [carburants] if isinstance(carburants, str) else list(carburants)
        d = d[d["carburant"].isin(liste)]
    if anciennete_max is not None:
        d = d[d["anciennete_jours"] <= anciennete_max]
    if sans_autoroute:
        d = d[d["type_route"] != "Autoroute"]
    if exclure_atypiques and "prix_atypique" in d:
        d = d[~d["prix_atypique"]]
    return d


def mediane_nationale(d: pd.DataFrame) -> float:
    return float(d["prix_eur_litre"].median()) if len(d) else float("nan")


def stats_departement(d: pd.DataFrame, seuil: int = SEUIL_FAIBLE_EFFECTIF) -> pd.DataFrame:
    """Statistiques par département pour UN carburant (prix en €/L)."""
    cols = ["code_departement", "departement", "prix_median", "q1", "q3", "iqr",
            "prix_min", "prix_max", "nb_stations", "fiabilite"]
    d = d.dropna(subset=["code_departement"])
    if d.empty:
        return pd.DataFrame(columns=cols)
    g = d.groupby(["code_departement", "departement"])["prix_eur_litre"]
    out = pd.DataFrame({
        "prix_median": g.median(),
        "q1": g.quantile(0.25),
        "q3": g.quantile(0.75),
        "prix_min": g.min(),
        "prix_max": g.max(),
        "nb_stations": d.groupby(["code_departement", "departement"])["id_station"].nunique(),
    }).reset_index()
    out["iqr"] = out["q3"] - out["q1"]
    out["fiabilite"] = np.where(out["nb_stations"] < seuil,
                                f"Faible effectif (< {seuil} stations)", "Suffisant")
    return out[cols]


def ajouter_ecart_national(par_dep: pd.DataFrame, med_nat: float) -> pd.DataFrame:
    out = par_dep.copy()
    out["ecart_eur"] = out["prix_median"] - med_nat
    out["ecart_pct"] = out["ecart_eur"] / med_nat * 100
    return out


def stats_carburant(d: pd.DataFrame) -> pd.DataFrame:
    """Prix médian, quartiles et nombre de stations par carburant."""
    if d.empty:
        return pd.DataFrame(columns=["carburant", "prix_median", "q1", "q3", "nb_stations"])
    g = d.groupby("carburant")["prix_eur_litre"]
    out = pd.DataFrame({"prix_median": g.median(), "q1": g.quantile(0.25),
                        "q3": g.quantile(0.75),
                        "nb_stations": d.groupby("carburant")["id_station"].nunique()})
    out = out.reindex([c for c in carburants_disponibles(d)]).reset_index()
    return out.rename(columns={"index": "carburant"})


def correlation_spearman(x: pd.Series, y: pd.Series) -> float:
    """Corrélation de rang (robuste aux valeurs extrêmes, ne suppose pas de linéarité)."""
    paire = pd.concat([x, y], axis=1).dropna()
    if len(paire) < 3:
        return float("nan")
    return float(paire.corr(method="spearman").iloc[0, 1])


def comparer_types_route(d: pd.DataFrame) -> pd.DataFrame:
    if d.empty:
        return pd.DataFrame(columns=["type_route", "prix_median", "nb_stations"])
    g = d.groupby("type_route")
    return pd.DataFrame({"prix_median": g["prix_eur_litre"].median(),
                         "nb_stations": g["id_station"].nunique()}).reset_index()


# --------------------------------------------------------------------------- #
# Historique
# --------------------------------------------------------------------------- #
MIN_JOURS_HISTORIQUE = 14   # dates distinctes nécessaires pour tracer une évolution
MIN_JOURS_MOYENNE_MOBILE = 28


def diagnostic_historique(prix: pd.DataFrame) -> dict:
    """Le fichier contient-il une série temporelle, ou un instantané ?"""
    obs = prix.groupby(["id_station", "carburant"]).size()
    return {
        "nb_obs_max_par_couple": int(obs.max()) if len(obs) else 0,
        "est_instantane": bool(len(obs) and obs.max() == 1),
        "date_min": prix["date_maj"].min(),
        "date_max": prix["date_maj"].max(),
        "nb_jours_distincts": int(prix["date_maj"].dt.normalize().nunique()),
    }


def serie_mediane(hist: pd.DataFrame, freq: str = "D") -> pd.DataFrame:
    """Prix médian national par période et carburant (une ligne par (date, carburant))."""
    h = hist.dropna(subset=["date_maj"]).copy()
    h["date"] = h["date_maj"].dt.to_period(freq).dt.to_timestamp()
    return (h.groupby(["date", "carburant"])
             .agg(prix_median=("prix_eur_litre", "median"),
                  nb_releves=("prix_eur_litre", "size"))
             .reset_index())


def ajouter_moyenne_mobile(serie: pd.DataFrame, fenetre: int = 7) -> pd.DataFrame:
    out = serie.sort_values("date").copy()
    out["moyenne_mobile"] = (out.groupby("carburant")["prix_median"]
                                .transform(lambda s: s.rolling(fenetre, min_periods=fenetre).mean()))
    return out


def variation(serie: pd.DataFrame, debut, fin) -> pd.DataFrame:
    """Variation absolue (€/L) et relative (%) entre la première et la dernière
    valeur disponible de chaque carburant dans [debut, fin]."""
    s = serie[(serie["date"] >= pd.Timestamp(debut)) & (serie["date"] <= pd.Timestamp(fin))]
    lignes = []
    for carb, g in s.sort_values("date").groupby("carburant"):
        if len(g) < 2:
            continue
        v0, v1 = g["prix_median"].iloc[0], g["prix_median"].iloc[-1]
        lignes.append({"carburant": carb, "date_debut": g["date"].iloc[0], "prix_debut": v0,
                       "date_fin": g["date"].iloc[-1], "prix_fin": v1,
                       "variation_eur": v1 - v0, "variation_pct": (v1 - v0) / v0 * 100})
    return pd.DataFrame(lignes)


def comparer_periodes(serie: pd.DataFrame, p1: tuple, p2: tuple) -> pd.DataFrame:
    """Médiane des prix médians quotidiens sur deux périodes, par carburant."""
    def med(p):
        s = serie[(serie["date"] >= pd.Timestamp(p[0])) & (serie["date"] <= pd.Timestamp(p[1]))]
        return s.groupby("carburant")["prix_median"].median()
    out = pd.DataFrame({"periode_1": med(p1), "periode_2": med(p2)}).dropna()
    out["ecart_eur"] = out["periode_2"] - out["periode_1"]
    out["ecart_pct"] = out["ecart_eur"] / out["periode_1"] * 100
    return out.reset_index().rename(columns={"index": "carburant"})


# --------------------------------------------------------------------------- #
# Indice exploratoire de vulnérabilité communale
# --------------------------------------------------------------------------- #
# sens +1 : une valeur élevée augmente la vulnérabilité ; -1 : la diminue
INDICATEURS_INDICE = {
    "taux_pauvrete": {"libelle": "Taux de pauvreté (%)", "sens": +1},
    "revenu_median_uc": {"libelle": "Revenu médian par UC (€/an)", "sens": -1},
    "part_voiture_travail": {"libelle": "Part des actifs allant travailler en voiture (%)", "sens": +1},
    "taux_motorisation": {"libelle": "Ménages avec au moins une voiture (%)", "sens": +1},
}


def normaliser_min_max(s: pd.Series, sens: int) -> pd.Series:
    lo, hi = s.min(), s.max()
    if pd.isna(lo) or hi == lo:
        return pd.Series(np.nan if pd.isna(lo) else 0.5, index=s.index)
    z = (s - lo) / (hi - lo)
    return z if sens > 0 else 1 - z


def indice_vulnerabilite(df: pd.DataFrame, poids: dict[str, float]) -> pd.Series:
    """Score exploratoire 0-100 : moyenne pondérée d'indicateurs normalisés (min-max).

    Les communes à qui il manque un indicateur pondéré obtiennent NaN (pas d'imputation).
    """
    poids = {k: v for k, v in poids.items() if v > 0 and k in df}
    if not poids:
        return pd.Series(np.nan, index=df.index)
    total = sum(poids.values())
    score = sum(normaliser_min_max(df[k], INDICATEURS_INDICE[k]["sens"]) * (v / total)
                for k, v in poids.items())
    return score * 100


def sensibilite_classement(df: pd.DataFrame, poids: dict[str, float], top_n: int = 50,
                           delta: float = 0.5) -> pd.DataFrame:
    """Robustesse du top N quand chaque poids varie de ±delta (en proportion).

    Renvoie, pour chaque variante, la part du top N de référence conservée et la
    corrélation de rang de Spearman avec le classement de référence.
    """
    ref = indice_vulnerabilite(df, poids)
    top_ref = set(ref.nlargest(top_n).index)
    lignes = []
    for k, v in poids.items():
        if v <= 0 or k not in df:
            continue
        for facteur in (1 - delta, 1 + delta):
            p = dict(poids)
            p[k] = v * facteur
            alt = indice_vulnerabilite(df, p)
            lignes.append({
                "indicateur": INDICATEURS_INDICE[k]["libelle"],
                "variation_poids": f"{(facteur - 1) * 100:+.0f} %",
                "top_n_conserve": len(top_ref & set(alt.nlargest(top_n).index)) / max(len(top_ref), 1),
                "spearman": correlation_spearman(ref, alt),
            })
    return pd.DataFrame(lignes)

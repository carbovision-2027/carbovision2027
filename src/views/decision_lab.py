"""Vue 8 — Decision Lab : indicateurs, ciblage exploratoire, qualité et méthodologie."""
import pandas as pd
import streamlit as st

from src import cleaning
from src import metrics as m
from src import ui
from src.data_loader import (CSV_OPTS, DATASET, SOURCES_OPTIONNELLES, charger_communes_completes,
                             charger_geojson_dep, charger_prix_stations,
                             charger_source, geojson_communes_present)


@st.cache_data
def _nb_lignes_prix_brut() -> int:
    return len(pd.read_csv(DATASET / "prix.csv", usecols=["id_station"], dtype=str, **CSV_OPTS))


def _statut(present: bool) -> str:
    return "Disponible" if present else "En attente de données"


def _annees_source(frame: pd.DataFrame | None) -> str:
    if frame is None or "annee" not in frame:
        return "non précisé"
    annees = sorted(pd.to_numeric(frame["annee"], errors="coerce").dropna().astype(int).unique())
    return ", ".join(str(annee) for annee in annees) or "non précisé"


def _indicateurs(df: pd.DataFrame) -> pd.DataFrame:
    hist = charger_source("historique")[0] is not None
    communes, _ = charger_source("communes")
    mobilite, _ = charger_source("mobilite")
    com = communes is not None
    mob = mobilite is not None
    annee_com = _annees_source(communes)
    annee_mob = _annees_source(mobilite)
    motorisation = bool(mobilite is not None and "taux_motorisation" in mobilite
                        and mobilite["taux_motorisation"].notna().any())
    periode = f"Dernier prix connu, au plus tard le {df['date_maj'].max():%d/%m/%Y}"
    h = charger_source("historique")[0]
    periode_hist = (f"Du {h['date_maj'].min():%d/%m/%Y} au {h['date_maj'].max():%d/%m/%Y} (panel hebdomadaire)"
                    if h is not None else "—")
    lignes = [
        ("Prix affiché par station", "€/L", "Station", periode, "Flux prix-carburants", _statut(True)),
        ("Prix médian départemental", "€/L", "Département", periode, "Calcul (médiane des stations)", _statut(True)),
        ("Écart à la médiane nationale", "€/L et %", "Département", periode, "Calcul", _statut(True)),
        ("Écart interquartile départemental", "€/L", "Département", periode, "Calcul (Q3 − Q1)", _statut(True)),
        ("Évolution du prix médian", "€/L, %", "France, département", periode_hist,
         "Archives annuelles prix-carburants", _statut(hist)),
        ("Taux de pauvreté (seuil 60 %)", "%", "Commune", annee_com,
         f"INSEE Filosofi {annee_com}", _statut(com)),
        ("Niveau de vie médian par UC", "€/an", "Commune", annee_com,
         f"INSEE Filosofi {annee_com}", _statut(com)),
        ("Part des actifs allant travailler en voiture", "%", "Commune (IRIS agrégés)", annee_mob,
         f"INSEE RP {annee_mob} — activité des résidents", _statut(mob)),
        ("Taux de motorisation des ménages", "%", "Commune", annee_mob,
         "Non renseigné dans le fichier mobilité actuel" if not motorisation else f"INSEE RP {annee_mob}",
         "Disponible" if motorisation else "Non disponible"),
        ("Surcoût annuel simulé", "€/an", "Ménage type (scénario)", "2027 (hypothèse)", "Calcul — simulation",
         _statut(True)),
        ("Indice exploratoire de vulnérabilité", "score 0–100", "Commune", f"Filosofi {annee_com}; RP {annee_mob}", "Calcul — estimé",
         _statut(com)),
    ]
    return pd.DataFrame(lignes, columns=["Indicateur", "Unité", "Maille", "Période", "Source", "Statut"])


def _ciblage() -> None:
    communes, probleme = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", probleme)
        return
    st.warning("**Analyse exploratoire.** Ce classement dépend entièrement des pondérations choisies. "
               "Ce n'est **pas** une liste officielle de communes bénéficiaires.", icon=":material/gavel:")
    dispo = [k for k in m.INDICATEURS_INDICE if k in communes and communes[k].notna().any()]
    cols = st.columns(len(dispo))
    poids = {k: cols[i].slider(m.INDICATEURS_INDICE[k]["libelle"], 0.0, 1.0, 0.5 if i else 1.0, 0.05,
                               key=f"poids_{k}") for i, k in enumerate(dispo)}
    if sum(poids.values()) == 0:
        st.warning("Donnez un poids non nul à au moins un indicateur.")
        return
    total = sum(poids.values())
    st.caption("Méthode : chaque indicateur est normalisé entre 0 et 1 (min-max, sens inversé pour le revenu), "
               "puis pondéré : " + " · ".join(f"{m.INDICATEURS_INDICE[k]['libelle']} {v / total:.0%}"
                                               for k, v in poids.items() if v > 0)
               + ". Les communes sans valeur pour un indicateur pondéré sont exclues (pas d'imputation).")
    pop_min = st.select_slider("Taille minimale des communes (personnes)", [0, 500, 1_000, 2_000, 5_000, 10_000],
                               value=1_000, key="lab_pop",
                               help="Les très petites communes ont des indicateurs plus instables.")
    metro = st.toggle("Limiter à la métropole et à la Corse (territoires couverts par les prix)", value=True,
                      key="lab_metro", help="Les prix du carburant de l'observatoire ne couvrent pas "
                                            "l'outre-mer, où la fiscalité et les prix sont différents.")
    c = communes[communes["population"].fillna(0) >= pop_min]
    if metro:
        c = c[c["code_departement"].map(cleaning.classer_territoire) != "Outre-mer"]
    c = c.copy()
    c["indice_exploratoire"] = m.indice_vulnerabilite(c, poids)
    c = c.dropna(subset=["indice_exploratoire"])
    top_n = st.slider("Taille du groupe de communes examiné", 10, 200, 50, 10, key="lab_top")
    top = c.nlargest(top_n, "indice_exploratoire")
    st.dataframe(top, hide_index=True, width="stretch", height=380, column_config={
        "indice_exploratoire": st.column_config.ProgressColumn("Indice (0–100)", min_value=0, max_value=100,
                                                               format="%.1f")})
    ui.telecharger_csv(top, "ciblage_exploratoire.csv", cle="dl_top")

    st.markdown("**Analyse de sensibilité** — chaque poids varie de ±50 % :")
    sens = m.sensibilite_classement(c, poids, top_n)
    st.dataframe(sens, hide_index=True, width="stretch", column_config={
        "top_n_conserve": st.column_config.NumberColumn(f"Part du top {top_n} conservée", format="percent"),
        "spearman": st.column_config.NumberColumn("ρ de Spearman vs référence", format="%.3f")})
    ui.note("Une part conservée faible signifie que le classement dépend fortement de ce poids : "
            "le ciblage serait alors fragile.")


def _qualite(prix: pd.DataFrame, stations: pd.DataFrame) -> None:
    geojson = charger_geojson_dep()
    codes_geo = {f["properties"]["code"] for f in geojson["features"]}
    brut = pd.DataFrame(index=range(_nb_lignes_prix_brut()))
    rapport = cleaning.rapport_qualite(brut, prix, stations, codes_geo)
    st.dataframe(rapport, hide_index=True, width="stretch")
    ui.telecharger_csv(rapport, "rapport_qualite.csv", cle="dl_qual")

    st.markdown("**Valeurs manquantes par colonne**")
    manq = pd.concat([cleaning.valeurs_manquantes(prix.drop(columns=["prix_atypique"]), "prix.csv"),
                      cleaning.valeurs_manquantes(stations, "stations.csv")])
    st.dataframe(manq, hide_index=True, width="stretch",
                 column_config={"Part": st.column_config.NumberColumn(format="percent")})

    st.markdown("**Couverture**")
    terr = stations["code_departement"].map(cleaning.classer_territoire).value_counts()
    c = st.columns(3)
    c[0].metric("Stations — métropole hors Corse", ui.nombre(terr.get("Métropole (hors Corse)", 0)))
    c[1].metric("Stations — Corse", ui.nombre(terr.get("Corse", 0)))
    c[2].metric("Stations — outre-mer", ui.nombre(terr.get("Outre-mer", 0)))
    anc = prix["anciennete_jours"].describe(percentiles=[0.5, 0.9])
    ui.note(f"Ancienneté des prix : médiane {anc['50%']:.0f} j, 90e centile {anc['90%']:.0f} j, "
            f"maximum {anc['max']:.0f} j. Dates du {prix['date_maj'].min():%d/%m/%Y} au "
            f"{prix['date_maj'].max():%d/%m/%Y} (dates de dernière mise à jour, pas un historique).")


METHODO = """
#### Sources
- **Prix des carburants** : flux instantané prix-carburants (data.gouv.fr), fichiers `prix.csv` et
  `stations.csv` dérivés du fichier brut `prix-des-carburants-en-france-flux-instantane-v2.csv`.
- **Contours départementaux** : `dep.geojson` (gregoiredavid/france-geojson), clé `properties.code`.
- **Historique des prix** : archives annuelles 2025 et 2026 de prix-carburants (tous les relevés).
- **Communes** : INSEE Filosofi 2023 (niveau de vie médian par UC, taux de pauvreté à 60 %),
  INSEE RP 2022 (part des actifs occupés allant travailler en voiture, agrégée depuis les IRIS),
  contours communaux Etalab 2026. Le champ de motorisation est vide dans le fichier mobilité actuel.
  Liens et dates de téléchargement : onglet *Qualité des données*.

#### Choix statistiques
- **Médiane** plutôt que moyenne : robuste aux prix extrêmes et aux erreurs de saisie.
- **Prix invalides** (non numériques, ≤ 0,10 €/L ou ≥ 5 €/L) retirés ; **prix atypiques**
  (hors [Q1 − 3·IQR ; Q3 + 3·IQR] par carburant) conservés mais excluables.
- **Fraîcheur** : par défaut, seuls les prix mis à jour depuis 7 jours au plus sont retenus.
- **Effectif** : un département de moins de 10 stations est signalé comme fragile.
- **Corrélations** : ρ de Spearman (rangs), sans hypothèse de linéarité.

#### Limites et risques de biais
1. **Une médiane départementale n'est pas un prix communal.**
2. **Un prix affiché n'est pas le prix payé** : remises, cartes carburant, choix de station.
3. **Un taux de pauvreté communal n'identifie pas les ménages modestes automobilistes** (erreur
   écologique) : il décrit une population, pas des individus.
4. **Corrélation n'est pas causalité.**
5. **Historique reconstruit** : chaque jour, dernier prix connu de chaque station (valable 7 jours) ;
   les 7 premiers jours de 2025 sont écartés (période de mise en route). Contrôle : à la date de
   `prix.csv`, la médiane reconstruite coïncide avec celle de l'instantané.
6. **Couverture** : départements d'outre-mer absents des prix et de `dep.geojson` ; Guadeloupe,
   Guyane et Mayotte absentes de Filosofi.
7. **Décalage temporel et géographique** : Filosofi 2023 et mobilité RP 2022 (IRIS en géographie 2024,
   contours communaux 2026), prix de 2025-2026 : la situation sociale a pu évoluer depuis et les
   unités géographiques ne sont pas parfaitement comparables. Taux de pauvreté non diffusé pour de
   nombreuses petites communes; ces valeurs ne sont pas imputées.
8. **Simulations** : kilométrage et consommation sont des hypothèses explicites, pas des mesures.
9. **Indice exploratoire** : dépend des pondérations, d'où l'analyse de sensibilité.

#### Reproductibilité
Le code de calcul est dans `src/` (fonctions pures testées dans `tests/`). Import explicite des données :
`python scripts/import_datasets.py --sources communes revenus mobilite historique`. Lancer : `streamlit run essence.py` ;
tests : `python -m pytest`.
"""


def afficher() -> None:
    prix, stations, df = charger_prix_stations()
    ui.bandeau("Decision Lab", "Indicateurs, ciblage exploratoire, qualité des données et méthodologie.")
    t1, t2, t3, t4, t5 = st.tabs(["Indicateurs", "Ciblage exploratoire", "Qualité des données",
                                  "Méthodologie & limites", "Téléchargements"])
    with t1:
        ind = _indicateurs(df)
        st.dataframe(ind, hide_index=True, width="stretch")
        manquants = [s["fichier"] for k, s in SOURCES_OPTIONNELLES.items()
                     if (k == "communes_geojson" and not geojson_communes_present())
                     or (k != "communes_geojson" and charger_source(k)[0] is None)]
        if manquants:
            st.info("Fichiers attendus pour compléter l'observatoire : "
                    + ", ".join(f"`{f}`" for f in manquants), icon=":material/hourglass_empty:")
    with t2:
        _ciblage()
    with t3:
        _qualite(prix, stations)
    with t4:
        st.markdown(METHODO)
    with t5:
        st.markdown("Indicateurs départementaux pour tous les carburants (prix ≤ 7 jours, toutes routes) :")
        d = m.filtrer(df, None, 7)
        tous = pd.concat([m.stats_departement(d[d["carburant"] == c]).assign(carburant=c)
                          for c in m.carburants_disponibles(d)])
        ui.telecharger_csv(tous, "indicateurs_departementaux.csv", cle="dl_tous")
        ui.telecharger_csv(m.stats_carburant(d), "indicateurs_carburants.csv", cle="dl_carbs")
        ui.telecharger_csv(_indicateurs(df), "catalogue_indicateurs.csv", cle="dl_cat")

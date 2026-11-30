"""Vue 4 — Évolution historique des prix (activée seulement si un vrai historique existe)."""
import pandas as pd
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import charger_prix_stations, charger_source


def _diagnostic(prix: pd.DataFrame) -> None:
    diag = m.diagnostic_historique(prix)
    with st.container(border=True):
        st.markdown("**Diagnostic de `dataset/prix.csv`**")
        c = st.columns(3)
        c[0].metric("Relevés max. par (station, carburant)", diag["nb_obs_max_par_couple"])
        c[1].metric("Dates de mise à jour", f"{diag['date_min']:%d/%m/%Y} → {diag['date_max']:%d/%m/%Y}")
        c[2].metric("Jours distincts", diag["nb_jours_distincts"])
        if diag["est_instantane"]:
            st.markdown(
                "Le fichier contient **un seul prix par station et par carburant** : c'est un "
                "**instantané**. L'étalement des dates ne décrit pas une évolution : ce sont les dates "
                "de *dernière* mise à jour, différentes d'une station à l'autre. Tracer une courbe à "
                "partir de ces dates mélangerait des stations différentes et produirait une fausse "
                "tendance. **Aucun historique n'est donc affiché.**")


def afficher() -> None:
    prix, _, _ = charger_prix_stations()
    ui.bandeau("Évolution historique des prix",
               "Évolution indicative des prix d’un panel de stations échantillonné, variations et périodes.")
    st.info("**Couverture historique : échantillon de stations, non exhaustif.** "
            "Le fichier produit par `scripts/import_datasets.py` reconstruit des instantanés hebdomadaires "
            "à partir des archives officielles. Ses médianes sont celles du panel, pas les médianes "
            "nationales officielles. Les stations et carburants couverts peuvent changer selon les dates.")

    _diagnostic(prix)
    hist, probleme = charger_source("historique")
    if hist is None:
        ui.etat_attente("historique", probleme)
        return

    diag = m.diagnostic_historique(hist)
    if diag["nb_jours_distincts"] < m.MIN_JOURS_HISTORIQUE:
        st.warning(f"L'historique ne couvre que {diag['nb_jours_distincts']} jour(s) distinct(s) : "
                   f"au moins {m.MIN_JOURS_HISTORIQUE} sont nécessaires pour une courbe interprétable.")
        return

    st.success(f"Historique chargé : {ui.nombre(len(hist))} relevés du {diag['date_min']:%d/%m/%Y} "
               f"au {diag['date_max']:%d/%m/%Y}.", icon=":material/check_circle:")
    carbs = m.carburants_disponibles(hist)
    c1, c2, c3 = st.columns([2, 2, 1])
    choix = c1.multiselect("Carburants", carbs, default=carbs[:3], key="hist_carb")
    dmin, dmax = diag["date_min"].date(), diag["date_max"].date()
    periode = c2.slider("Période", dmin, dmax, (dmin, dmax), format="DD/MM/YYYY", key="hist_per")
    pas = c3.radio("Pas de temps", ["Jour", "Semaine", "Mois"], key="hist_pas")
    if not choix:
        st.warning("Choisissez au moins un carburant.")
        return

    serie = m.serie_mediane(hist[hist["carburant"].isin(choix)], {"Jour": "D", "Semaine": "W", "Mois": "M"}[pas])
    serie = serie[(serie["date"] >= pd.Timestamp(periode[0])) & (serie["date"] <= pd.Timestamp(periode[1]))]
    if ui.vide_si_necessaire(serie):
        return
    mm_possible = pas == "Jour" and serie["date"].nunique() >= m.MIN_JOURS_MOYENNE_MOBILE
    mm = st.toggle("Afficher la moyenne mobile sur 7 jours", value=False, disabled=not mm_possible,
                   help=None if mm_possible else
                   f"Disponible au pas journalier avec au moins {m.MIN_JOURS_MOYENNE_MOBILE} jours.")
    if mm:
        serie = m.ajouter_moyenne_mobile(serie)
    st.plotly_chart(viz.courbes_historique(serie, mm), width="stretch",
                    alt="Évolution temporelle des médianes de prix affichés dans le panel historique échantillonné.")
    ui.note("Médiane des prix du panel échantillonné (et non médiane nationale exhaustive). "
            "Le nombre de stations et la composition du panel peuvent varier selon les dates. "
            "Les observations de l’importeur sont hebdomadaires, pas quotidiennes.")

    st.subheader("Variation sur la période sélectionnée")
    var = m.variation(serie, periode[0], periode[1])
    st.dataframe(var, hide_index=True, width="stretch",
                 alt="Variations des prix du panel entre la première et la dernière observation de la période choisie.",
                 column_config={
        "prix_debut": st.column_config.NumberColumn("Début (€/L)", format="%.3f"),
        "prix_fin": st.column_config.NumberColumn("Fin (€/L)", format="%.3f"),
        "variation_eur": st.column_config.NumberColumn("Variation (€/L)", format="%+.3f"),
        "variation_pct": st.column_config.NumberColumn("Variation (%)", format="%+.1f")})

    st.subheader("Comparer deux périodes")
    a, b = st.columns(2)
    p1 = a.slider("Période 1", dmin, dmax, (dmin, dmin + (dmax - dmin) / 2), format="DD/MM/YYYY", key="hist_p1")
    p2 = b.slider("Période 2", dmin, dmax, (dmin + (dmax - dmin) / 2, dmax), format="DD/MM/YYYY", key="hist_p2")
    comp = m.comparer_periodes(m.serie_mediane(hist[hist["carburant"].isin(choix)]), p1, p2)
    st.dataframe(comp, hide_index=True, width="stretch",
                 alt="Comparaison des médianes de prix du panel entre les deux périodes choisies.", column_config={
        "periode_1": st.column_config.NumberColumn("Période 1 (€/L)", format="%.3f"),
        "periode_2": st.column_config.NumberColumn("Période 2 (€/L)", format="%.3f"),
        "ecart_eur": st.column_config.NumberColumn("Écart (€/L)", format="%+.3f"),
        "ecart_pct": st.column_config.NumberColumn("Écart (%)", format="%+.1f")})
    ui.telecharger_csv(serie, "serie_prix_medians.csv", cle="dl_hist")

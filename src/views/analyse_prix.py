"""Vue 3 — Analyse avancée des prix."""
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import charger_prix_stations


def afficher() -> None:
    _, _, df = charger_prix_stations()
    ui.bandeau("Analyse avancée des prix",
               "Distributions, écarts entre départements et dispersion locale des prix affichés.")

    f = ui.filtres_prix(df, "ana")
    seuil = st.slider("Effectif minimal pour comparer un département (stations)", 1, 40,
                      m.SEUIL_FAIBLE_EFFECTIF, key="ana_seuil",
                      help="Les départements sous ce seuil sont signalés (hachures / croix).")
    toutes = m.filtrer(df, None, f["anciennete_max"], f["sans_autoroute"], f["exclure_atypiques"])
    d = m.filtrer(toutes, f["carburants"])
    if ui.vide_si_necessaire(d):
        return
    par_dep = m.stats_departement(d, seuil)

    st.subheader("1. Comment les prix se répartissent-ils selon le carburant ?")
    st.plotly_chart(viz.boite_prix(toutes, "carburant", "Carburant", m.carburants_disponibles(toutes)),
                    width="stretch", alt="Distribution des prix affichés par carburant, avec médiane, quartiles et valeurs extrêmes.")
    ui.note("Boîte : 50 % central des prix (Q1 → Q3), trait : médiane, moustaches : 1,5 × IQR, "
            "points : valeurs au-delà. Toutes stations retenues par les filtres.")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader(f"2. Distribution — {f['carburants']}")
        st.plotly_chart(viz.histogramme_prix(d, m.mediane_nationale(d)), width="stretch",
                        alt="Histogramme des prix affichés du carburant sélectionné et médiane nationale.")
        q = d["prix_eur_litre"].quantile([0.1, 0.5, 0.9])
        ui.note(f"P10 = {viz.eur(q[0.1])} · médiane = {viz.eur(q[0.5])} · P90 = {viz.eur(q[0.9])}. "
                f"Écart P90 − P10 : {viz.eur(q[0.9] - q[0.1])}.")
    with c2:
        st.subheader("3. Stations d'autoroute vs autres routes")
        st.plotly_chart(viz.boite_prix(m.filtrer(df, f["carburants"], f["anciennete_max"], False,
                                                 f["exclure_atypiques"]), "type_route", "Type de route"),
                        width="stretch", alt="Distribution des prix affichés selon le type de route.")
        ui.note("Comparaison indépendante du filtre « Exclure les autoroutes ».")

    st.subheader("4. Départements aux prix médians les plus élevés et les plus faibles")
    n = st.select_slider("Nombre de départements de chaque côté", [5, 10, 15], 10, key="ana_n")
    st.plotly_chart(viz.barres_extremes(par_dep, n), width="stretch",
                    alt="Départements ayant les médianes de prix affichés les plus hautes et les plus basses.")
    faibles = (par_dep["nb_stations"] < seuil).sum()
    ui.note(f"Barres hachurées : moins de {seuil} stations ({faibles} département(s) concernés) — "
            "comparaison fragile. L'écart entre extrêmes reste de quelques centimes par litre.")

    c3, c4 = st.columns(2)
    with c3:
        st.subheader("5. Plus de stations, prix plus bas ?")
        rho = m.correlation_spearman(par_dep["nb_stations"], par_dep["prix_median"])
        st.plotly_chart(viz.nuage_stations_prix(par_dep, rho), width="stretch",
                        alt="Nuage de points comparant le nombre de stations et la médiane des prix par département.")
        ui.note("ρ de Spearman : corrélation de rang (−1 à +1). Le nombre de stations reflète surtout "
                "la population et la superficie : une corrélation n'est pas une relation de cause.")
    with c4:
        st.subheader("6. Dispersion des prix au sein des départements")
        st.plotly_chart(viz.dispersion_departements(par_dep, 20), width="stretch",
                        alt="Dispersion des prix par département, médiane et intervalle interquartile.")
        ui.note("Les 20 départements à l'écart interquartile le plus large : le prix payé dépend "
                "fortement de la station choisie, la médiane y est moins représentative.")

    with st.expander("Données départementales détaillées"):
        st.dataframe(par_dep, hide_index=True, width="stretch",
                     alt="Statistiques départementales de prix, effectifs et fiabilité des médianes.")
        ui.telecharger_csv(par_dep, f"stats_departements_{f['carburants']}.csv", cle="dl_ana")

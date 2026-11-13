"""Vue 5 — Communes modestes (revenus et pauvreté INSEE)."""
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import charger_communes_completes, charger_geojson_communes

VARIABLES = {"taux_pauvrete": "Taux de pauvreté (%)",
             "revenu_median_uc": "Revenu médian par UC (€/an)"}


def afficher() -> None:
    ui.bandeau("Communes modestes",
               "Niveau de vie et pauvreté des habitants, commune par commune (INSEE Filosofi).")
    st.markdown("Cette vue répond à la dimension sociale de la problématique. Les jointures se font "
                "sur le **code INSEE** de la commune (et non sur le code postal ou le nom). Les données "
                "de pauvreté ne sont **jamais** déduites des prix du carburant.")

    communes, probleme = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", probleme)
        ui.etat_attente("communes_geojson")
        return

    annee = communes["annee"].dropna().unique() if "annee" in communes else []
    secret = communes["taux_pauvrete"].isna().sum()
    k = st.columns(4)
    k[0].metric("Communes", ui.nombre(len(communes)))
    k[1].metric("Taux de pauvreté non diffusé", ui.nombre(secret),
                help="Secret statistique : non diffusé pour les petites communes. Ces communes "
                     "sont exclues des analyses de pauvreté, sans imputation.")
    k[2].metric("Revenu médian (médiane des communes)",
                f"{communes['revenu_median_uc'].median():,.0f} €".replace(",", " "))
    k[3].metric("Millésime", ", ".join(str(int(a)) for a in annee) or "non précisé")

    deps = sorted(communes["code_departement"].dropna().unique())
    c1, c2 = st.columns([1, 2])
    var = c1.radio("Indicateur", list(VARIABLES), format_func=VARIABLES.get, key="com_var")
    dep = c2.multiselect("Départements (vide = tous)", deps, key="com_dep")
    sel = communes[communes["code_departement"].isin(dep)] if dep else communes
    sel = sel.dropna(subset=[var])
    if ui.vide_si_necessaire(sel):
        return

    geo = charger_geojson_communes()
    if geo is not None:
        st.plotly_chart(viz.carte_communes(sel, geo, var, VARIABLES[var]), width="stretch")
    else:
        ui.etat_attente("communes_geojson")

    c3, c4 = st.columns(2)
    with c3:
        st.subheader("Distribution")
        st.plotly_chart(viz.histogramme_variable(sel, var, VARIABLES[var]), width="stretch")
    with c4:
        st.subheader("Par département")
        st.plotly_chart(viz.boite_par_departement(sel, var, VARIABLES[var]), width="stretch")
    rho = m.correlation_spearman(communes["revenu_median_uc"], communes["taux_pauvrete"])
    ui.note(f"Corrélation de rang revenu médian ↔ taux de pauvreté : ρ = {rho:.2f}. "
            "Maille : commune · Indicateurs INSEE observés (pas d'estimation dans cette vue).")

    st.subheader("Rechercher et comparer des communes")
    recherche = st.text_input("Nom ou code INSEE", key="com_rech", placeholder="ex. 2A004 ou Ajaccio")
    res = communes
    if recherche:
        r = recherche.strip()
        res = communes[communes["code_insee"].str.startswith(r.upper())
                       | communes["nom_commune"].str.contains(r, case=False, na=False, regex=False)]
    choix = st.multiselect("Communes à comparer", res["code_insee"].head(500).tolist(),
                           format_func=lambda c: f"{c} — {communes.set_index('code_insee').at[c, 'nom_commune']}",
                           key="com_choix", max_selections=10)
    tableau = communes[communes["code_insee"].isin(choix)] if choix else res.head(200)
    st.dataframe(tableau, hide_index=True, width="stretch")
    ui.telecharger_csv(tableau, "communes_selection.csv", cle="dl_com")

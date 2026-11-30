"""Vue 5 — Communes modestes (revenus et pauvreté INSEE Filosofi)."""
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import charger_communes_completes, charger_geojson_communes, charger_geojson_dep

VARIABLES = {"taux_pauvrete": "Taux de pauvreté (%)",
             "revenu_median_uc": "Niveau de vie médian par UC (€/an)"}
MAX_COMMUNES_CARTE = 6_000  # au-delà, la carte devient trop lourde pour le navigateur


def _sous_geojson(geo: dict, codes: set[str]) -> dict:
    return {"type": "FeatureCollection",
            "features": [f for f in geo["features"] if f["properties"]["code"] in codes]}


def afficher() -> None:
    ui.bandeau("Communes modestes",
               "Niveau de vie et pauvreté des habitants, commune par commune (INSEE Filosofi 2023).")
    st.markdown("Cette vue répond à la dimension sociale de la problématique. Les jointures se font "
                "sur le **code INSEE** de la commune (et non sur le code postal ou le nom). Les données "
                "de pauvreté ne sont **jamais** déduites des prix du carburant.")

    communes, probleme = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", probleme)
        ui.etat_attente("communes_geojson")
        return

    annee = communes["annee"].dropna().unique() if "annee" in communes else []
    nb_tp = int(communes["taux_pauvrete"].notna().sum())
    k = st.columns(4)
    k[0].metric("Communes", ui.nombre(len(communes)))
    k[1].metric("Taux de pauvreté diffusé", f"{ui.nombre(nb_tp)} communes",
                help="Secret statistique : l'INSEE ne diffuse le taux de pauvreté que pour les communes "
                     "assez peuplées. Les autres sont exclues des analyses de pauvreté, sans imputation.")
    k[2].metric("Revenu médian (médiane des communes)",
                f"{communes['revenu_median_uc'].median():,.0f} €/an".replace(",", " "))
    k[3].metric("Millésime", ", ".join(str(int(a)) for a in annee) or "non précisé")
    st.info(f"Le taux de pauvreté n'est connu que pour {ui.nombre(nb_tp)} communes sur "
            f"{ui.nombre(len(communes))}, surtout urbaines : ses statistiques ne représentent pas les "
            "petites communes rurales. Le revenu médian, lui, est diffusé pour "
            f"{ui.nombre(communes['revenu_median_uc'].notna().sum())} communes.", icon=":material/info:")

    noms_dep = {f["properties"]["code"]: f["properties"]["nom"] for f in charger_geojson_dep()["features"]}
    deps = sorted(communes["code_departement"].dropna().unique())
    c1, c2 = st.columns([1, 2])
    var = c1.radio("Indicateur", list(VARIABLES), format_func=VARIABLES.get, key="com_var")
    dep = c2.multiselect("Départements (vide = France entière)", deps, key="com_dep",
                         format_func=lambda c: f"{c} — {noms_dep.get(c, c)}")
    sel = communes[communes["code_departement"].isin(dep)] if dep else communes
    sel = sel.dropna(subset=[var])
    if ui.vide_si_necessaire(sel):
        return

    geo = charger_geojson_communes()
    if geo is None:
        ui.etat_attente("communes_geojson")
    elif len(sel) > MAX_COMMUNES_CARTE:
        st.info(f"{ui.nombre(len(sel))} communes sélectionnées : choisissez un ou plusieurs départements "
                "pour afficher la carte communale (trop lourde à l'échelle nationale).",
                icon=":material/map:")
    else:
        st.plotly_chart(viz.carte_communes(sel, _sous_geojson(geo, set(sel["code_insee"])), var,
                                           VARIABLES[var], centrer=True), width="stretch",
                        alt="Carte communale de l’indicateur social sélectionné; les valeurs indisponibles restent sans couleur.")
        ui.note("Communes en gris clair ou absentes : valeur non diffusée (secret statistique).")

    c3, c4 = st.columns(2)
    with c3:
        st.subheader("Distribution")
        st.plotly_chart(viz.histogramme_variable(sel, var, VARIABLES[var]), width="stretch",
                        alt="Distribution communale de l’indicateur social sélectionné.")
    with c4:
        st.subheader("Par département")
        st.plotly_chart(viz.boite_par_departement(sel, var, VARIABLES[var]), width="stretch",
                        alt="Distribution de l’indicateur social sélectionné, par département.")
    rho = m.correlation_spearman(communes["revenu_median_uc"], communes["taux_pauvrete"])
    ui.note(f"Corrélation de rang revenu médian ↔ taux de pauvreté : ρ = {rho:.2f}".replace(".", ",")
            + ". Maille : commune · Indicateurs Filosofi observés en 2023 (pas d'estimation dans cette vue).")

    st.subheader("Rechercher et comparer des communes")
    recherche = st.text_input("Nom ou code INSEE", key="com_rech", placeholder="ex. 2A004 ou Ajaccio")
    res = communes
    if recherche:
        r = recherche.strip()
        res = communes[communes["code_insee"].str.startswith(r.upper())
                       | communes["nom_commune"].str.contains(r, case=False, na=False, regex=False)]
    libelles = dict(zip(res["code_insee"], res["nom_commune"]))
    choix = st.multiselect("Communes à comparer (10 au plus)", list(libelles)[:500],
                           format_func=lambda c: f"{c} — {libelles[c]}", key="com_choix", max_selections=10)
    tableau = communes[communes["code_insee"].isin(choix)] if choix else res.head(200)
    st.dataframe(tableau, hide_index=True, width="stretch",
                 alt="Tableau des indicateurs de revenu, pauvreté, mobilité et motorisation par commune.",
                 column_config={
        "code_insee": "Code INSEE", "nom_commune": "Commune", "code_departement": "Dép.",
        "population": st.column_config.NumberColumn("Personnes (ménages fiscaux)", format="%d"),
        "nb_menages": st.column_config.NumberColumn("Ménages", format="%d"),
        "revenu_median_uc": st.column_config.NumberColumn("Niveau de vie médian (€/an/UC)", format="%d"),
        "taux_pauvrete": st.column_config.NumberColumn("Pauvreté (%)", format="%.0f"),
        "part_voiture_travail": st.column_config.NumberColumn("Voiture travail (%)", format="%.1f"),
        "taux_motorisation": st.column_config.NumberColumn("Ménages motorisés (%)", format="%.1f"),
        "actifs_occupes": st.column_config.NumberColumn("Actifs occupés", format="%d"),
        "annee": st.column_config.NumberColumn("Millésime", format="%d")})
    ui.telecharger_csv(tableau, "communes_selection.csv", cle="dl_com")

"""Vue 7 — Fuel Shock Simulator 2027."""
import numpy as np
import streamlit as st

from src import metrics as m
from src import simulation as sim
from src import ui
from src import visualizations as viz
from src.data_loader import charger_communes_completes, charger_prix_stations


def afficher() -> None:
    _, _, df = charger_prix_stations()
    ui.bandeau("Fuel Shock Simulator 2027",
               "Surcoût annuel d'une hausse hypothétique du prix du carburant, avant et après aide.")
    st.warning("**Simulation, pas prévision.** Les résultats découlent uniquement des hypothèses "
               "ci-dessous. Le kilométrage et la consommation réels des ménages modestes ne sont pas "
               "observés dans les données du projet.", icon=":material/science:")

    with st.container(border=True):
        st.markdown("**Hypothèses**")
        c1, c2, c3 = st.columns(3)
        hausse = c1.slider("Hausse du prix (€/L)", 0.0, 0.60, 0.20, 0.01, key="sim_h")
        km = c2.slider("Distance annuelle (km)", 3_000, 30_000, 12_000, 500, key="sim_km")
        conso = c3.slider("Consommation (L/100 km)", 3.0, 12.0, 6.5, 0.5, key="sim_c")
        c4, c5, c6 = st.columns(3)
        aide = c4.slider("Aide carburant hypothétique (€/an par bénéficiaire)", 0, 600, 100, 10, key="sim_a")
        budget_m = c5.slider("Budget public fictif (M€)", 0, 2_000, 300, 50, key="sim_b",
                             help="Montant purement illustratif, sans lien avec une loi de finances.")
        ref = c6.selectbox("Carburant de référence", m.carburants_disponibles(df), key="sim_ref",
                           help="Sert uniquement à exprimer la hausse en % du prix médian actuel.")

    prix_ref = m.mediane_nationale(m.filtrer(df, ref, anciennete_max=7))
    r = sim.simuler(km, conso, hausse, aide)

    k = st.columns(4)
    k[0].metric("Surcoût annuel estimé", viz.eur(r["surcout_annuel"], 0, " €"),
                help=f"{r['litres_annuels']:.0f} L/an × {hausse:.2f} €/L".replace(".", ","))
    k[1].metric("Surcoût mensuel estimé", viz.eur(r["surcout_mensuel"], 0, " €"))
    k[2].metric("Reste à charge après aide", viz.eur(max(r["surcout_net_annuel"], 0), 0, " €/an"),
                delta=None if np.isnan(r["taux_couverture"]) else
                f"aide = {r['taux_couverture']:.0%} du surcoût", delta_color="off")
    k[3].metric("Bénéficiaires finançables", ui.nombre(sim.beneficiaires_finances(budget_m * 1e6, aide))
                if aide else "—", help="Budget ÷ aide unitaire, hors frais de gestion.")
    part = f"{hausse / prix_ref * 100:+.1f} %".replace(".", ",")
    ui.note(f"Hausse de {viz.eur(hausse, 2)} = {part} du prix médian actuel du {ref} "
            f"({viz.eur(prix_ref)}, prix « à jour » de l'instantané).")

    profils = dict(sim.PROFILS_SCENARIOS)
    profils["Votre hypothèse"] = (km, conso)
    hausses = sorted(set(np.round(np.arange(0, 0.601, 0.02), 2)) | {round(hausse, 2)})
    grille = sim.grille_scenarios(profils, hausses, aide)

    c7, c8 = st.columns([2, 1])
    with c7:
        st.subheader("Surcoût selon la hausse, par scénario d'usage")
        st.plotly_chart(viz.courbes_scenarios(grille, hausse, aide), width="stretch")
        ui.note("Scénarios A, B et C : profils d'usage illustratifs choisis pour encadrer les cas, "
                "pas des mesures. Au-dessus de la ligne d'aide, l'aide ne couvre pas tout le surcoût.")
    with c8:
        st.subheader("Avant / après aide")
        st.plotly_chart(viz.barres_avant_apres(r), width="stretch")

    st.subheader("Tableau des simulations")
    st.caption("Formule : surcoût annuel = km annuels × consommation / 100 × hausse (€/L).")
    tableau = grille[grille["hausse_eur_litre"].isin([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, round(hausse, 2)])]
    st.dataframe(tableau, hide_index=True, width="stretch", column_config={
        "surcout_annuel": st.column_config.NumberColumn("Surcoût annuel (€)", format="%.0f"),
        "surcout_mensuel": st.column_config.NumberColumn("Surcoût mensuel (€)", format="%.1f"),
        "surcout_net_annuel": st.column_config.NumberColumn("Net après aide (€/an)", format="%.0f"),
        "surcout_net_mensuel": st.column_config.NumberColumn("Net après aide (€/mois)", format="%.1f"),
        "taux_couverture": st.column_config.NumberColumn("Couverture par l'aide", format="percent")})
    ui.telecharger_csv(grille, "simulations_fuel_shock_2027.csv", "Télécharger toutes les simulations (CSV)",
                       cle="dl_sim")

    st.subheader("Exposition des territoires (selon vos hypothèses)")
    communes, _ = charger_communes_completes()
    if communes is None:
        st.info("Disponible lorsque les données communales INSEE (revenu médian) seront déposées "
                "— voir la vue « Communes modestes ».", icon=":material/hourglass_empty:")
        return
    c = communes.dropna(subset=["revenu_median_uc"]).copy()
    c["part_revenu_surcout_pct"] = r["surcout_annuel"] / c["revenu_median_uc"] * 100
    ui.note("Indicateur ESTIMÉ : surcoût de votre scénario rapporté au revenu médian par UC de la "
            "commune. Le même kilométrage est supposé partout : il ne mesure pas l'exposition réelle.")
    cols = [x for x in ["code_insee", "nom_commune", "code_departement", "revenu_median_uc", "taux_pauvrete",
                        "part_voiture_travail", "part_revenu_surcout_pct"] if x in c]
    st.dataframe(c.nlargest(50, "part_revenu_surcout_pct")[cols], hide_index=True, width="stretch",
                 column_config={"part_revenu_surcout_pct": st.column_config.NumberColumn(
                     "Surcoût / revenu médian (%)", format="%.2f")})

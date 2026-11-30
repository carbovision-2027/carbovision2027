"""Vue 1 — Tableau de bord général."""
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import charger_geojson_dep, charger_prix_stations


def afficher() -> None:
    _, stations, df = charger_prix_stations()
    geojson = charger_geojson_dep()
    date_donnees = df["date_maj"].max()

    ui.bandeau("Tableau de bord",
               "Où les ménages modestes sont-ils les plus exposés à la hausse du carburant ? "
               "Point de départ : les prix affichés en station.")

    with st.container(border=True):
        st.markdown(
            "**Problématique.** *Dans quelles communes les ménages modestes sont-ils les plus touchés "
            "par la hausse de l'essence, pour que l'État y cible son aide carburant en 2027 ?*  \n"
            "**Décision publique visée.** Éclairer un ciblage territorial de l'aide carburant 2027 en "
            "croisant trois dimensions : le **prix** du carburant (instantané et historique 2025-2026), "
            "le **niveau de vie** des habitants (INSEE Filosofi 2023) et leur **dépendance à la voiture** "
            "pour les trajets domicile-travail (INSEE RP 2022). Les contours communaux sont au millésime 2026. "
            "L'observatoire explore des scénarios, il ne désigne pas de bénéficiaires."
        )

    f = ui.filtres_prix(df, "acc", avec_atypiques=False)
    d = m.filtrer(df, f["carburants"], f["anciennete_max"], f["sans_autoroute"])
    toutes = m.filtrer(df, None, f["anciennete_max"], f["sans_autoroute"])
    if ui.vide_si_necessaire(d):
        return

    nb_dep = d["code_departement"].nunique()
    k = st.columns(4)
    k[0].metric(f"Prix médian national — {f['carburants']}", viz.eur(m.mediane_nationale(d)),
                help="Médiane des prix affichés par les stations retenues (€/L).")
    k[1].metric("Stations analysées", ui.nombre(d["id_station"].nunique()),
                help=f"Stations proposant ce carburant, sur {ui.nombre(len(stations))} stations du fichier.")
    k[2].metric("Départements couverts", f"{nb_dep} / {len(geojson['features'])}",
                help="Métropole et Corse. Les départements d'outre-mer ne figurent pas dans le jeu de données.")
    k[3].metric("Date des données", f"{date_donnees:%d/%m/%Y}",
                help="Date de mise à jour la plus récente : le fichier est un instantané, pas un historique.")

    stats = m.stats_carburant(toutes)
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Prix médian par carburant")
        st.plotly_chart(viz.barres_prix_carburants(stats), width="stretch")
        ui.note("Barres : médiane nationale. Traits : 50 % central des prix (Q1 → Q3). "
                "E85 et GPLc sont moins taxés, d'où leur prix plus bas.")
    with c2:
        st.subheader("Stations par carburant proposé")
        st.plotly_chart(viz.barres_stations_carburant(stats), width="stretch")
        ui.note("Une station propose en général plusieurs carburants. E85 et GPLc sont "
                "beaucoup moins disponibles : leur prix bas ne profite pas à tous.")

    st.subheader(f"Distribution des prix — {f['carburants']}")
    st.plotly_chart(viz.histogramme_prix(d, m.mediane_nationale(d)), width="stretch")
    ui.note(f"{ui.nombre(len(d))} prix · filtre fraîcheur : {f['libelle_fraicheur']} · "
            f"{'hors' if f['sans_autoroute'] else 'y compris'} autoroutes. "
            "Un prix affiché n'est pas nécessairement le prix payé par chaque ménage.")
    with st.expander("Tableau des indicateurs par carburant"):
        st.dataframe(stats.rename(columns={"carburant": "Carburant", "prix_median": "Médiane (€/L)",
                                           "q1": "Q1 (€/L)", "q3": "Q3 (€/L)",
                                           "nb_stations": "Stations"}),
                     hide_index=True, width="stretch",
                     column_config={c: st.column_config.NumberColumn(format="%.3f")
                                    for c in ("Médiane (€/L)", "Q1 (€/L)", "Q3 (€/L)")})

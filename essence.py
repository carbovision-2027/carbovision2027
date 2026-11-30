"""CARBOVISION 2027 — Observatoire décisionnel de la vulnérabilité au carburant.

Lancer avec :  streamlit run essence.py
Données : dossier dataset/ (prix.csv + stations.csv, issus du flux prix-carburants),
contours départementaux dans dep.geojson. Le code de calcul est dans src/.
"""
import streamlit as st

from src import ui
from src.views import (accueil, analyse_prix, carte, communes, decision_lab, historique,
                       mobilite, optimisation_aides, simulateur)

st.set_page_config(page_title="CARBOVISION 2027", page_icon=":material/local_gas_station:",
                   layout="wide")
ui.injecter_css()

pages = {
    "Prix des carburants": [
        st.Page(accueil.afficher, title="Tableau de bord", icon=":material/dashboard:",
                url_path="tableau-de-bord", default=True),
        st.Page(carte.afficher, title="Carte des départements", icon=":material/map:", url_path="carte"),
        st.Page(analyse_prix.afficher, title="Analyse des prix", icon=":material/query_stats:",
                url_path="analyse-prix"),
        st.Page(historique.afficher, title="Évolution historique", icon=":material/timeline:",
                url_path="historique"),
    ],
    "Territoires et ménages": [
        st.Page(communes.afficher, title="Communes modestes", icon=":material/location_city:",
                url_path="communes"),
        st.Page(mobilite.afficher, title="Mobilité et analyse croisée", icon=":material/directions_car:",
                url_path="mobilite"),
    ],
    "Aide à la décision": [
        st.Page(simulateur.afficher, title="Fuel Shock Simulator 2027", icon=":material/tune:",
                url_path="simulateur"),
        st.Page(optimisation_aides.afficher, title="Optimisation des aides", icon=":material/account_balance:",
                url_path="optimisation-aides"),
        st.Page(decision_lab.afficher, title="Decision Lab & méthodologie", icon=":material/fact_check:",
                url_path="decision-lab"),
    ],
}

with st.sidebar:
    st.markdown("### CARBOVISION 2027")
    st.caption("Observatoire décisionnel de la vulnérabilité au carburant — projet universitaire.")

st.navigation(pages, position="sidebar").run()

with st.sidebar:
    st.divider()
    st.html('<div class="cv-pied">Données : prix-carburants (data.gouv.fr). Les simulations et '
            'indices sont exploratoires : ils ne constituent ni une prévision, ni une liste '
            'officielle de bénéficiaires.</div>')

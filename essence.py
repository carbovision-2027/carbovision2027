"""CARBOVISION 2027 — Observatoire décisionnel de la vulnérabilité au carburant.

Lancer avec :  streamlit run essence.py
Données : dossier dataset/ (prix.csv + stations.csv, issus du flux prix-carburants),
contours départementaux dans dep.geojson. Le code de calcul est dans src/.
"""
from importlib import import_module

import streamlit as st

from src import ui

st.set_page_config(page_title="CARBOVISION 2027", page_icon=":material/local_gas_station:",
                   layout="wide")
ui.injecter_css()


def _vue_differee(nom: str):
    """Import only the active view so the dashboard does not load every page module."""
    def afficher() -> None:
        module = import_module(f"src.views.{nom}")
        module.afficher()

    afficher.__name__ = nom
    afficher.__qualname__ = nom
    return afficher

pages = {
    "Prix des carburants": [
        st.Page(_vue_differee("accueil"), title="Tableau de bord", icon=":material/dashboard:",
                url_path="tableau-de-bord", default=True),
        st.Page(_vue_differee("carte"), title="Carte des départements", icon=":material/map:", url_path="carte"),
        st.Page(_vue_differee("analyse_prix"), title="Analyse des prix", icon=":material/query_stats:",
                url_path="analyse-prix"),
        st.Page(_vue_differee("historique"), title="Évolution historique", icon=":material/timeline:",
                url_path="historique"),
    ],
    "Territoires et ménages": [
        st.Page(_vue_differee("vulnerabilite"), title="Carte de vulnérabilité", icon=":material/public:",
                url_path="vulnerabilite"),
        st.Page(_vue_differee("communes"), title="Communes modestes", icon=":material/location_city:",
                url_path="communes"),
        st.Page(_vue_differee("mobilite"), title="Mobilité et analyse croisée", icon=":material/directions_car:",
                url_path="mobilite"),
    ],
    "Aide à la décision": [
        st.Page(_vue_differee("simulateur"), title="Simulateur de crise carburant 2027", icon=":material/tune:",
                url_path="simulateur"),
        st.Page(_vue_differee("optimisation_aides"), title="Optimisation des aides", icon=":material/account_balance:",
                url_path="optimisation-aides"),
        st.Page(_vue_differee("previsions"), title="Intelligence prédictive", icon=":material/monitoring:",
                url_path="previsions"),
        st.Page(_vue_differee("copilote"), title="Copilote analytique", icon=":material/assistant:",
                url_path="copilote"),
        st.Page(_vue_differee("decision_lab"), title="Laboratoire de décision & méthodologie", icon=":material/fact_check:",
                url_path="decision-lab"),
    ],
}

with st.sidebar:
    st.html('<div class="cv-sidebar-brand"><strong>CARBOVISION 2027</strong>'
            '<p>Observatoire décisionnel des vulnérabilités énergétiques territoriales.</p></div>')

st.navigation(pages, position="sidebar").run()

with st.sidebar:
    st.divider()
    st.html('<div class="cv-pied">Données : prix-carburants (data.gouv.fr). Les simulations et '
            'indices sont exploratoires : ils ne constituent ni une prévision, ni une liste '
            'officielle de bénéficiaires.</div>')

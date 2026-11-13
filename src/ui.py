"""Composants d'interface Streamlit partagés par les vues."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src.data_loader import SOURCES_OPTIONNELLES
from src.metrics import FRAICHEUR, carburants_disponibles

CSS = """
<style>
.cv-bandeau {background: linear-gradient(90deg, #0d366b 0%, #1c5cab 60%, #2a78d6 100%);
  color: #ffffff; padding: 1.1rem 1.4rem; border-radius: 10px; margin-bottom: 1.2rem;}
.cv-bandeau .cv-marque {font-size: .78rem; letter-spacing: .14em; font-weight: 700; opacity: .9;}
.cv-bandeau h1 {color: #ffffff; font-size: 1.65rem; margin: .15rem 0 .2rem 0; padding: 0;}
.cv-bandeau p {margin: 0; opacity: .92; font-size: .95rem;}
[data-testid="stMetric"] {border: 1px solid rgba(128,128,128,.25); border-radius: 10px;
  padding: .7rem .9rem;}
[data-testid="stMetricLabel"] p {font-size: .85rem;}
.cv-pied {font-size: .8rem; opacity: .75;}
</style>
"""


def injecter_css() -> None:
    st.html(CSS)


def bandeau(titre: str, sous_titre: str) -> None:
    st.html(f'<div class="cv-bandeau"><div class="cv-marque">CARBOVISION 2027 · '
            f'OBSERVATOIRE DE LA VULNÉRABILITÉ AU CARBURANT</div>'
            f'<h1>{titre}</h1><p>{sous_titre}</p></div>')


def nombre(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def filtres_prix(df: pd.DataFrame, cle: str, multi: bool = False, defaut: str = "Gazole",
                 avec_atypiques: bool = True) -> dict:
    """Ligne de filtres commune : carburant(s), fraîcheur, autoroutes, prix atypiques."""
    carbs = carburants_disponibles(df)
    cols = st.columns([1.3, 1.2, 1, 1] if avec_atypiques else [1.3, 1.2, 1])
    if multi:
        carburant = cols[0].multiselect("Carburants", carbs, default=carbs, key=f"{cle}_carb")
    else:
        carburant = cols[0].selectbox("Carburant", carbs,
                                      index=carbs.index(defaut) if defaut in carbs else 0,
                                      key=f"{cle}_carb")
    fraicheur = cols[1].selectbox("Fraîcheur du prix", list(FRAICHEUR), index=2, key=f"{cle}_fr",
                                  help="Ancienneté maximale de la dernière mise à jour du prix.")
    sans_autoroute = cols[2].toggle("Exclure les autoroutes", key=f"{cle}_aut",
                                    help="Les stations d'autoroute affichent souvent des prix plus élevés.")
    atypiques = False
    if avec_atypiques:
        atypiques = cols[3].toggle("Exclure les prix atypiques", key=f"{cle}_aty",
                                   help="Prix hors [Q1 − 3·IQR ; Q3 + 3·IQR] pour leur carburant.")
    return {"carburants": carburant, "anciennete_max": FRAICHEUR[fraicheur],
            "sans_autoroute": sans_autoroute, "exclure_atypiques": atypiques,
            "libelle_fraicheur": fraicheur}


def etat_attente(nom_source: str, probleme: list[str] | None = None) -> None:
    """Message explicite quand une source nécessaire est absente (aucune donnée inventée)."""
    src = SOURCES_OPTIONNELLES[nom_source]
    if probleme:
        st.error(f"**{src['titre']}** : le fichier `{src['fichier']}` existe mais n'est pas "
                 f"exploitable. " + " ; ".join(probleme))
    else:
        st.info(f"**Données nécessaires absentes : {src['titre']}.** Cette analyse s'activera "
                f"automatiquement dès que le fichier `{src['fichier']}` sera déposé. "
                "Aucune valeur n'est simulée ou inventée en attendant.", icon=":material/hourglass_empty:")
    with st.expander(f"Format attendu pour `{src['fichier']}`", expanded=not probleme):
        st.markdown(f"**Source recommandée** : {src['source']}")
        st.markdown("Conventions : séparateur `;`, décimale `,`, encodage UTF-8, codes en texte "
                    "(zéros initiaux conservés).")
        st.dataframe(pd.DataFrame({"Colonne": list(src["colonnes"]),
                                   "Description": list(src["colonnes"].values())}),
                     hide_index=True, width="stretch")
        st.code(src["exemple"], language="text")


def telecharger_csv(df: pd.DataFrame, nom_fichier: str, libelle: str = "Télécharger (CSV)",
                    cle: str | None = None) -> None:
    st.download_button(libelle, df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       file_name=nom_fichier, mime="text/csv", icon=":material/download:",
                       key=cle or nom_fichier)


def note(texte: str) -> None:
    st.caption(texte)


def vide_si_necessaire(d: pd.DataFrame, message: str = "Aucune donnée ne correspond à ces filtres.") -> bool:
    """Affiche un avertissement et renvoie True si le DataFrame est vide."""
    if d is None or d.empty:
        st.warning(message, icon=":material/filter_alt_off:")
        return True
    return False

"""Vue 6 — Mobilité et analyse croisée pauvreté × dépendance automobile."""
import streamlit as st
import pandas as pd

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import charger_communes_completes, charger_source


def afficher() -> None:
    ui.bandeau("Mobilité et analyse croisée",
               "Dépendance à la voiture pour aller travailler, croisée avec la pauvreté communale.")

    communes, probleme = charger_communes_completes()
    mobilite, pb_mob = charger_source("mobilite")
    if communes is None or mobilite is None:
        if communes is None:
            ui.etat_attente("communes", probleme)
        if mobilite is None:
            ui.etat_attente("mobilite", pb_mob)
        return

    d = communes.dropna(subset=["part_voiture_travail"])
    if ui.vide_si_necessaire(d, "Aucune commune commune aux deux fichiers (vérifier les codes INSEE)."):
        return

    years = sorted(pd.to_numeric(mobilite["annee"], errors="coerce").dropna().astype(int).unique()) \
        if "annee" in mobilite else []
    year_label = ", ".join(map(str, years)) or "millésime non précisé"
    st.info(f"**Observations directes** (INSEE RP {year_label}) : taux de pauvreté, niveau de vie médian "
            "et part des actifs occupés allant travailler en voiture. Le taux de motorisation des ménages "
            "n'est pas renseigné dans le fichier actuel. **Limite** : ces indicateurs décrivent l'ensemble "
            "des habitants d'une commune. Ils ne permettent pas d'identifier les ménages modestes qui utilisent une voiture.",
            icon=":material/info:")

    k = st.columns(3)
    k[0].metric("Communes appariées", ui.nombre(len(d)))
    k[1].metric("Part voiture domicile-travail (médiane)", f"{d['part_voiture_travail'].median():.1f} %"
                .replace(".", ","))
    if "taux_motorisation" in d and d["taux_motorisation"].notna().any():
        k[2].metric("Taux de motorisation (médiane)", f"{d['taux_motorisation'].median():.1f} %".replace(".", ","))
    else:
        k[2].metric("Taux de motorisation", "non fourni")

    deps = sorted(d["code_departement"].dropna().unique())
    dep = st.multiselect("Départements (vide = tous)", deps, key="mob_dep")
    sel = d[d["code_departement"].isin(dep)] if dep else d
    if ui.vide_si_necessaire(sel):
        return
    libelles = dict(zip(sel["code_insee"], sel["nom_commune"]))
    choix = st.multiselect("Communes à mettre en évidence (tapez un nom)", list(libelles),
                           format_func=lambda c: f"{libelles[c]} ({c})", max_selections=8, key="mob_choix")

    st.subheader("Niveau de vie et usage de la voiture pour aller travailler")
    axes = {"taux_pauvrete": "Taux de pauvreté (%)",
            "revenu_median_uc": "Revenu disponible médian par UC (€/an)"}
    x = st.radio("Indicateur social en abscisse", list(axes), format_func=axes.get, horizontal=True,
                 key="mob_x")
    paire = sel.dropna(subset=[x])
    rho = m.correlation_spearman(paire[x], paire["part_voiture_travail"])
    st.plotly_chart(viz.nuage_communes(paire, x, "part_voiture_travail", axes[x],
                                       "Actifs allant travailler en voiture (%)", choix, rho), width="stretch",
                    alt="Nuage de communes comparant l’indicateur social choisi et la part des actifs allant travailler en voiture.")
    ui.note(f"{ui.nombre(len(paire))} communes. Chaque point est une commune. "
            + ("Le taux de pauvreté n'est diffusé que pour les communes assez peuplées : ce nuage "
               "sous-représente les communes rurales, souvent les plus dépendantes de la voiture. "
               if x == "taux_pauvrete" else "")
            + "Une corrélation, même forte, ne prouve pas de lien causal et ne décrit pas les "
              "comportements individuels (risque d'erreur écologique).")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Distribution de la part voiture")
        st.plotly_chart(viz.histogramme_variable(sel, "part_voiture_travail", "Part voiture (%)"),
                        width="stretch", alt="Distribution communale de la part des actifs allant travailler en voiture.")
    with c2:
        st.subheader("Par département")
        st.plotly_chart(viz.boite_par_departement(sel, "part_voiture_travail", "Part voiture (%)"),
                        width="stretch", alt="Distribution départementale de la part des actifs allant travailler en voiture.")

    st.subheader("Tableau multicritère")
    cols = [c for c in ["code_insee", "nom_commune", "code_departement", "population", "revenu_median_uc",
                        "taux_pauvrete", "part_voiture_travail", "taux_motorisation"] if c in sel]
    tableau = sel[sel["code_insee"].isin(choix)] if choix else sel
    st.dataframe(tableau[cols].sort_values("taux_pauvrete", ascending=False), hide_index=True,
                 width="stretch", height=420,
                 alt="Tableau multicritère des indicateurs de revenu, pauvreté, mobilité et motorisation par commune.")
    ui.telecharger_csv(tableau[cols], "communes_mobilite.csv", cle="dl_mob")

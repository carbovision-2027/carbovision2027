"""Executive dashboard grounded in the checked-in public data."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import (charger_communes_completes, charger_geojson_communes,
                             charger_geojson_regions, charger_prix_stations,
                             charger_source)
from src.territories import (POIDS_VULNERABILITE_PAR_DEFAUT, resume_regions,
                             score_territoires)

SEUIL_SCORE_DESCRIPTIF = 80.0


def _nombre_fr(value: float, decimals: int = 0) -> str:
    if pd.isna(value):
        return "—"
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def _noms_regions(geojson: dict) -> dict[str, str]:
    return {str(feature.get("properties", {}).get("code", "")).zfill(2):
            str(feature.get("properties", {}).get("nom", ""))
            for feature in geojson.get("features", [])
            if feature.get("properties", {}).get("code") is not None}


def _couverture(communes: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    rows = []
    for key in keys:
        available = int(pd.to_numeric(communes[key], errors="coerce").notna().sum())
        rows.append({
            "Indicateur": m.INDICATEURS_INDICE[key]["libelle"],
            "Valeurs disponibles": available,
            "Communes": len(communes),
            "Couverture (%)": 100 * available / max(len(communes), 1),
        })
    return pd.DataFrame(rows)


def afficher() -> None:
    _, stations, prix = charger_prix_stations()
    ui.bandeau(
        "Vue d’ensemble",
        "Prix affichés, dépendance automobile et niveaux de vie : repères vérifiables pour explorer les territoires.",
    )
    st.caption(
        "Les indicateurs communaux sont descriptifs. Ils ne mesurent pas les dépenses réelles des ménages, "
        "n’établissent pas de causalité et ne déterminent pas l’éligibilité à une aide."
    )

    filters = ui.filtres_prix(prix, "dashboard", avec_atypiques=False,
                              fraicheur_defaut="Tous les prix")
    selected_prices = m.filtrer(
        prix, filters["carburants"], filters["anciennete_max"], filters["sans_autoroute"])
    if ui.vide_si_necessaire(selected_prices, "Aucun prix ne correspond aux filtres choisis."):
        return

    departments = m.stats_departement(selected_prices)
    national_median = m.mediane_nationale(selected_prices)
    department_spread = (float(departments["prix_median"].max() - departments["prix_median"].min())
                         if not departments.empty else float("nan"))

    communes, commune_issues = charger_communes_completes()
    geo_communes = charger_geojson_communes()
    geo_regions = charger_geojson_regions()
    score_data = None
    regional = pd.DataFrame()
    if communes is not None and geo_communes is not None and geo_regions is not None:
        score_data = score_territoires(communes, geo_communes, POIDS_VULNERABILITE_PAR_DEFAUT)
        regional = resume_regions(score_data, _noms_regions(geo_regions))

    scored = (score_data.dropna(subset=["score_vulnerabilite"])
              if score_data is not None else pd.DataFrame())
    total_communes = len(communes) if communes is not None else 0
    coverage = len(scored) / max(total_communes, 1) * 100 if total_communes else 0.0
    high_score_count = int((scored["score_vulnerabilite"] >= SEUIL_SCORE_DESCRIPTIF).sum()) if len(scored) else 0

    metrics = st.columns(2)
    metrics_secondary = st.columns(2)
    metrics[0].metric(f"Médiane nationale · {filters['carburants']}", viz.eur(national_median),
                      help=f"{ui.nombre(len(selected_prices))} prix affichés retenus selon les filtres.")
    metrics[1].metric("Écart entre départements", viz.eur(department_spread),
                      help="Différence entre la médiane départementale la plus haute et la plus basse; chaque station compte une fois.")
    metrics_secondary[0].metric("Communes avec score", f"{ui.nombre(len(scored))} / {ui.nombre(total_communes)}",
                                help=f"Couverture complète des trois indicateurs actifs : {_nombre_fr(coverage, 1)} %. Aucune valeur n’est imputée.")
    metrics_secondary[1].metric("Scores ≥ 80 / 100", ui.nombre(high_score_count),
                                help="Seuil descriptif choisi pour lire la distribution; il ne représente ni un seuil légal ni une éligibilité.")
    freshest_age = (int(selected_prices.loc[selected_prices["date_maj"].eq(selected_prices["date_maj"].max()),
                                           "anciennete_jours"].min())
                    if not selected_prices.empty else 0)
    freshness_metrics = st.columns(2)
    freshness_metrics[0].metric("Fraîcheur du dernier prix", f"{freshest_age} jours",
                                delta="relevé ancien" if freshest_age > 7 else "≤ 7 jours",
                                delta_color="inverse" if freshest_age > 7 else "normal",
                                help="Âge recalculé à la date d’ouverture de l’application, depuis la dernière mise à jour du prix.")
    freshness_metrics[1].metric("Date du relevé le plus récent", f"{selected_prices['date_maj'].max():%d/%m/%Y}")

    latest = selected_prices["date_maj"].max()
    if not departments.empty:
        highest = departments.nlargest(1, "prix_median").iloc[0]
        lowest = departments.nsmallest(1, "prix_median").iloc[0]
        disparity_text = (
            f"Pour le {filters['carburants']}, l’écart entre les médianes départementales extrêmes est "
            f"de **{viz.eur(department_spread)}** : {highest['departement']} ({viz.eur(highest['prix_median'])}) "
            f"et {lowest['departement']} ({viz.eur(lowest['prix_median'])})."
        )
    else:
        disparity_text = "Les données filtrées ne couvrent pas assez de départements pour comparer les médianes."

    if len(scored):
        top_region = regional.iloc[0]
        summary_parts = [
            f"Au **{latest:%d/%m/%Y}**, la médiane des prix affichés retenus pour le **{filters['carburants']}** "
            f"est de **{viz.eur(national_median)}** (n = {ui.nombre(len(selected_prices))} prix).",
            disparity_text,
            f"L’indice exploratoire à trois indicateurs couvre **{ui.nombre(len(scored))} communes sur "
            f"{ui.nombre(total_communes)}** ({_nombre_fr(coverage, 1)} %). La médiane communale la plus élevée "
            f"est observée en **{top_region['nom_region']}** ({_nombre_fr(top_region['score_median'], 1)}/100; "
            f"{ui.nombre(top_region['communes_scorees'])} communes scorées).",
        ]
        st.markdown("#### Repères pour la décision")
        with st.container(border=True):
            for item in summary_parts:
                st.markdown(f"- {item}")
            st.caption(
                "Score régional : médiane non pondérée des scores communaux; millésimes des indicateurs : "
                "Filosofi 2023, mobilité RP 2022 (IRIS agrégés) et équipement automobile RP 2023. "
                "Les conclusions sont descriptives et dépendent des variables retenues."
            )
    else:
        st.info("Le score territorial n’est pas calculable : consultez les messages de disponibilité des sources.")

    st.subheader("Prix affichés par carburant")
    all_fuel_prices = m.filtrer(
        prix, None, filters["anciennete_max"], filters["sans_autoroute"])
    if not all_fuel_prices.empty:
        st.plotly_chart(
            viz.barres_prix_carburants(m.stats_carburant(all_fuel_prices)), width="stretch",
            alt="Médiane nationale des prix affichés par carburant, avec l’intervalle interquartile.",
        )
        st.caption("Comparaison calculée sur le même filtre de fraîcheur et de type de route; une station peut proposer plusieurs carburants.")

    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("Indice territorial · vue régionale")
        if score_data is not None and geo_regions is not None and not regional.empty:
            st.plotly_chart(
                viz.carte_regions_vulnerabilite(regional, geo_regions), width="stretch",
                alt="Carte de France des médianes régionales des scores communaux, de 0 à 100; gris signifie données insuffisantes.",
            )
            st.caption(
                "Les régions sont comparées par médiane non pondérée des scores des communes disponibles. "
                "Les territoires gris n’ont pas de score exploitable. Ouvrez la carte de vulnérabilité pour le détail communal."
            )
        else:
            ui.etat_attente("communes", commune_issues)
    with right:
        st.subheader(f"Évolution du {filters['carburants']} · panel historique")
        history, history_issues = charger_source("historique")
        if history is not None:
            series = m.serie_mediane(history[history["carburant"].eq(filters["carburants"])], freq="W-SUN")
            if series.empty:
                st.info(f"Aucune observation historique disponible pour {filters['carburants']}.")
            else:
                st.plotly_chart(
                    viz.courbes_historique(series, avec_moyenne_mobile=False), width="stretch",
                    alt=f"Évolution hebdomadaire du prix médian affiché du {filters['carburants']} dans le panel historique échantillonné.",
                )
                st.caption(
                    "Panel hebdomadaire reconstitué d’un échantillon de stations : il n’est ni exhaustif ni "
                    "représentatif de l’ensemble des prix nationaux. Les valeurs sont des prix affichés."
                )
        else:
            st.info("Historique non disponible; la vue reste centrée sur l’instantané courant.")
            if history_issues:
                st.caption(" · ".join(history_issues))

    if score_data is not None and not scored.empty:
        st.subheader("Distribution et territoires les plus élevés dans le score")
        c1, c2 = st.columns([1, 1.15])
        with c1:
            st.plotly_chart(
                viz.distribution_vulnerabilite(scored["score_vulnerabilite"], SEUIL_SCORE_DESCRIPTIF),
                width="stretch",
                alt="Histogramme des scores exploratoires des communes; la ligne à 80 est un seuil descriptif.",
            )
            st.caption(f"{ui.nombre(high_score_count)} communes sur {ui.nombre(len(scored))} ont un score ≥ 80; ce seuil est uniquement descriptif.")
        with c2:
            top = scored.nlargest(10, "score_vulnerabilite").copy()
            columns = ["code_insee", "nom_commune", "code_departement", "score_vulnerabilite",
                       "revenu_median_uc", "part_voiture_travail", "taux_motorisation"]
            top = top[columns].rename(columns={
                "code_insee": "Code INSEE", "nom_commune": "Commune", "code_departement": "Département",
                "score_vulnerabilite": "Score (0–100)", "revenu_median_uc": "Niveau de vie médian (€/an/UC)",
                "part_voiture_travail": "Voiture domicile-travail (%)",
                "taux_motorisation": "Résidences principales motorisées (%)",
            })
            st.dataframe(top, hide_index=True, width="stretch", height=390,
                         alt="Dix communes ayant les scores exploratoires les plus élevés, avec les indicateurs observés.",
                         column_config={
                             "Score (0–100)": st.column_config.NumberColumn(format="%.1f"),
                             "Niveau de vie médian (€/an/UC)": st.column_config.NumberColumn(format="%.0f"),
                             "Voiture domicile-travail (%)": st.column_config.NumberColumn(format="%.1f"),
                             "Résidences principales motorisées (%)": st.column_config.NumberColumn(format="%.1f"),
                         })
            st.caption("Classement communal exploratoire, à lire avec les millésimes et les valeurs manquantes; aucune ligne n’identifie une personne ou un ménage.")

    with st.expander("Fraîcheur et couverture des données", expanded=False):
        fresh = pd.DataFrame([
            {"Source": "Prix des carburants", "Période / millésime": f"Dernière mise à jour : {latest:%d/%m/%Y}",
             "Lignes retenues": len(selected_prices), "Couverture / statut": f"{departments['code_departement'].nunique()} départements"},
            {"Source": "Revenus et pauvreté", "Période / millésime": "Filosofi 2023",
             "Lignes retenues": len(communes) if communes is not None else 0,
             "Couverture / statut": f"{ui.nombre(int(communes['revenu_median_uc'].notna().sum()))} niveaux de vie disponibles" if communes is not None else "Indisponible"},
            {"Source": "Mobilité domicile-travail", "Période / millésime": "RP 2022; IRIS agrégés",
             "Lignes retenues": len(communes) if communes is not None else 0,
             "Couverture / statut": f"{ui.nombre(int(communes['part_voiture_travail'].notna().sum()))} valeurs disponibles" if communes is not None else "Indisponible"},
            {"Source": "Équipement automobile", "Période / millésime": "RP logement 2023; géographie 2026",
             "Lignes retenues": len(communes) if communes is not None else 0,
             "Couverture / statut": f"{ui.nombre(int(communes['taux_motorisation'].notna().sum()))} valeurs disponibles" if communes is not None else "Indisponible"},
        ])
        st.dataframe(fresh, hide_index=True, width="stretch",
                     alt="Tableau des millésimes et couvertures des sources utilisées par le tableau de bord.")
        if communes is not None:
            coverage_table = _couverture(communes, list(POIDS_VULNERABILITE_PAR_DEFAUT))
            st.dataframe(coverage_table, hide_index=True, width="stretch",
                         alt="Couverture communale, indicateur par indicateur, sans imputation des valeurs absentes.",
                         column_config={
                             "Couverture (%)": st.column_config.NumberColumn(format="%.1f %%"),
                         })
        st.caption(
            f"Stations sources : {ui.nombre(len(stations))}. Filtre de fraîcheur actif : {filters['libelle_fraicheur']}. "
            "Un niveau de couverture élevé ne garantit pas la représentativité des données."
        )

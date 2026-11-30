"""Indice territorial explicable, sa carte et son analyse de sensibilite."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src import metrics as m
from src import ui
from src import visualizations as viz
from src.data_loader import (charger_communes_completes, charger_geojson_communes,
                             charger_geojson_dep, charger_geojson_regions,
                             charger_prix_stations)
from src.territories import (POIDS_VULNERABILITE_PAR_DEFAUT, resume_regions,
                             classement_descriptif, score_territoires)

MINIMUM_INDICATEURS = 3
POIDS_PAR_DEFAUT = list(POIDS_VULNERABILITE_PAR_DEFAUT)


def _sous_geojson(geojson: dict, codes: set[str]) -> dict:
    return {"type": "FeatureCollection",
            "features": [f for f in geojson.get("features", [])
                         if str(f.get("properties", {}).get("code", "")) in codes]}


def _contributions_ligne(row: pd.Series, indicateurs: list[str], poids: dict[str, float]) -> pd.DataFrame:
    total = sum(poids.values())
    rows = []
    for key in indicateurs:
        rows.append({
            "indicateur": m.INDICATEURS_INDICE[key]["libelle"],
            "valeur": row[key],
            "poids_pct": 100 * poids[key] / total,
            "contribution_points": row[f"contribution_{key}"],
        })
    return pd.DataFrame(rows)


def afficher() -> None:
    ui.bandeau("Carte de vulnérabilité",
               "Explorer où les indicateurs territoriaux de revenu, de motorisation et de mobilité se cumulent.")
    st.warning(
        "Cet indice est exploratoire et communal. Il ne décrit pas les ménages individuellement, "
        "n’établit pas de causalité et ne détermine pas l’éligibilité à une aide.",
        icon=":material/info:")

    communes, problemes = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", problemes)
        return
    geo_communes = charger_geojson_communes()
    geo_regions = charger_geojson_regions()
    if geo_communes is None or geo_regions is None:
        st.error("Les contours communaux ou régionaux 2026 sont absents. Relancez l’import officiel des contours.")
        return

    st.subheader("Définir l’indice")
    options = list(m.INDICATEURS_INDICE)
    indicateurs = st.multiselect(
        "Indicateurs inclus (au moins trois requis)", options=options,
        default=POIDS_PAR_DEFAUT,
        format_func=lambda key: m.INDICATEURS_INDICE[key]["libelle"],
        help=("Pauvreté est facultative : INSEE ne la diffuse que pour une partie des communes. "
              "Les communes sans valeur pour un indicateur sélectionné restent non scorées."))
    if len(indicateurs) < MINIMUM_INDICATEURS:
        st.info(f"Sélectionnez au moins {MINIMUM_INDICATEURS} indicateurs pour calculer un score comparable.")
        return

    weight_cols = st.columns(len(indicateurs))
    poids = {}
    for i, key in enumerate(indicateurs):
        poids[key] = weight_cols[i].number_input(
            f"Poids — {m.INDICATEURS_INDICE[key]['libelle']}", min_value=0.0, max_value=10.0,
            value=1.0, step=0.25, key=f"vuln-poids-{key}",
            help="Un poids nul retire l’indicateur du score; les autres poids sont renormalisés.")
    actifs = [key for key in indicateurs if poids[key] > 0]
    if len(actifs) < MINIMUM_INDICATEURS:
        st.info(f"Il faut au moins {MINIMUM_INDICATEURS} poids non nuls.")
        return

    weights = {key: poids[key] for key in actifs}
    data = score_territoires(communes, geo_communes, weights)

    nom_region = {str(f["properties"]["code"]).zfill(2): str(f["properties"]["nom"])
                  for f in geo_regions.get("features", [])
                  if f.get("properties", {}).get("code") is not None
                  and f.get("properties", {}).get("nom") is not None}
    region_summary = resume_regions(data, nom_region)
    scored = data[data["score_vulnerabilite"].notna()].copy()
    coverage = len(scored) / max(len(data), 1) * 100
    metric_cols = st.columns(4)
    metric_cols[0].metric("Communes avec score", ui.nombre(len(scored)))
    metric_cols[1].metric("Couverture", f"{coverage:.1f} %",
                          help="Part des lignes communales qui ont toutes les valeurs requises pour les indicateurs actifs.")
    metric_cols[2].metric("Médiane des scores communaux",
                          f"{scored['score_vulnerabilite'].median():.1f} / 100" if not scored.empty else "—")
    metric_cols[3].metric("Indicateurs actifs", f"{len(actifs)} / {len(m.INDICATEURS_INDICE)}")

    normalized_weights = pd.DataFrame({
        "Indicateur": [m.INDICATEURS_INDICE[k]["libelle"] for k in actifs],
        "Sens dans l’indice": ["Valeur élevée → vulnérabilité accrue" if m.INDICATEURS_INDICE[k]["sens"] > 0
                               else "Valeur faible → vulnérabilité accrue" for k in actifs],
        "Poids normalisé (%)": [100 * weights[k] / sum(weights.values()) for k in actifs],
    })
    with st.expander("Méthode, pondérations et couverture", expanded=False):
        st.markdown(
            "Chaque variable est normalisée par min–max sur l’ensemble des communes disponibles, "
            "puis orientée pour que les valeurs plus élevées correspondent à une vulnérabilité plus forte. "
            "Le score est la somme des contributions pondérées, sur une échelle de 0 à 100. "
            "Un score n’est calculé que si toutes les variables actives sont présentes; aucune donnée n’est imputée.")
        st.dataframe(normalized_weights, hide_index=True, width="stretch",
                     alt="Tableau des indicateurs de l’indice et de leurs poids normalisés.")
        st.caption(
            "Niveau de vie médian par UC (Filosofi 2023); voiture pour les trajets domicile-travail "
            "(RP 2022, IRIS agrégés); motorisation des résidences principales (RP 2023). "
            "Les millésimes et géographies diffèrent. L’indicateur de motorisation ne décrit pas "
            "les ménages modestes automobilistes."
        )
        st.caption(
            f"{ui.nombre(len(communes) - len(scored))} communes restent non scorées pour au moins un "
            "indicateur actif. Le taux de pauvreté (Filosofi 2023) est supprimé pour de nombreuses petites communes; "
            "ne l’ajoutez que si cette couverture plus faible est acceptable pour l’analyse."
        )

    st.subheader("Comparaison régionale")
    if region_summary.empty:
        st.warning("Aucune région ne dispose de communes scorées avec les indicateurs actifs.")
        return
    st.plotly_chart(viz.comparaison_regions_vulnerabilite(region_summary), width="stretch",
                    alt="Classement des régions selon la médiane non pondérée de leurs scores communaux.")
    st.caption("Médiane non pondérée des scores communaux; la ligne est une commune, pas une personne ni un ménage.")
    st.dataframe(region_summary.rename(columns={
        "nom_region": "Région", "code_region": "Code région", "score_median": "Médiane (0–100)",
        "score_q1": "Q1", "score_q3": "Q3", "communes_scorees": "Communes scorées",
    }), hide_index=True, width="stretch",
        alt="Tableau des médianes et quartiles régionaux des scores communaux, avec les effectifs scorés.")

    st.subheader("Carte communale et recherche")
    _, _, price_data = charger_prix_stations()
    fuel_reference = st.selectbox("Carburant pour le repère de prix départemental",
                                  m.carburants_disponibles(price_data), index=0, key="vuln-carburant")
    region_options = region_summary["code_region"].tolist()
    default_region = next((code for code in region_options if nom_region.get(code) == "Île-de-France"),
                          region_options[0])
    selected_region = st.selectbox(
        "Région à examiner", region_options, index=region_options.index(default_region),
        format_func=lambda code: f"{nom_region.get(code, code)} — code {code}", key="vuln-region")
    view = data[data["code_region"].eq(selected_region)].copy()
    dep_geo = charger_geojson_dep()
    dep_names = {str(f["properties"]["code"]): str(f["properties"]["nom"])
                 for f in dep_geo.get("features", [])}
    dep_options = sorted(view.loc[view["score_vulnerabilite"].notna(),
                                  "code_departement"].dropna().astype(str).unique())
    dep_choice = st.selectbox(
        "Département (facultatif)", ["Tous"] + dep_options,
        format_func=lambda code: "Toute la région" if code == "Tous" else
        f"{dep_names.get(code, code)} — {code}", key="vuln-departement")
    if dep_choice != "Tous":
        view = view[view["code_departement"].astype(str).eq(dep_choice)]

    map_layers = ["score_vulnerabilite", *actifs]
    map_layer = st.selectbox(
        "Couche cartographique", map_layers,
        format_func=lambda key: "Indice composite" if key == "score_vulnerabilite"
        else m.INDICATEURS_INDICE[key]["libelle"], key="vuln-couche")
    if map_layer == "score_vulnerabilite":
        map_column = "score_vulnerabilite"
        map_indicators = actifs
        map_label = "Indice exploratoire (0–100)"
    else:
        map_column = "valeur_carte_0_100"
        view[map_column] = m.normaliser_min_max(
            view[map_layer], m.INDICATEURS_INDICE[map_layer]["sens"], data[map_layer]) * 100
        map_indicators = [map_layer]
        map_label = "Indicateur orienté (0–100)"

    query = st.text_input("Rechercher une commune par nom ou code INSEE", key="vuln-recherche")
    candidates = view
    if query.strip():
        value = query.strip()
        candidates = view[view["code_insee"].str.startswith(value.upper())
                         | view["nom_commune"].str.contains(value, case=False, na=False, regex=False)]
    candidates = candidates.sort_values("score_vulnerabilite", ascending=False, na_position="last")
    code_label = dict(zip(candidates["code_insee"], candidates["nom_commune"]))

    shown_codes = set(view["code_insee"].astype(str))
    local_geojson = _sous_geojson(geo_communes, shown_codes)
    if not local_geojson.get("features"):
        st.info("Aucun contour communal ne correspond à cette sélection.")
    else:
        st.plotly_chart(viz.carte_vulnerabilite_communes(
            view, local_geojson, map_column, map_indicators, libelle_couleur=map_label), width="stretch",
            alt="Carte communale de la couche sélectionnée, normalisée de 0 à 100; les communes grises ont une valeur manquante.")
        st.caption("Pour les indicateurs seuls, les valeurs sont orientées et normalisées sur la France; gris signifie donnée absente. "
                   "Survolez une commune grise pour voir le motif.")

    if candidates.empty:
        st.info("Aucune commune ne correspond à cette recherche.")
        return
    selected_code = st.selectbox(
        "Commune à détailler", candidates["code_insee"].tolist(),
        format_func=lambda code: f"{code_label.get(code, code)} — {code}", key="vuln-commune")
    selected_row = data.loc[data["code_insee"].eq(selected_code)].iloc[0]
    missing = [m.INDICATEURS_INDICE[key]["libelle"] for key in m.INDICATEURS_INDICE
               if pd.isna(selected_row.get(key))]
    sources_years = {
        "taux_pauvrete": "Filosofi 2023",
        "revenu_median_uc": "Filosofi 2023",
        "part_voiture_travail": "RP 2022; IRIS 2024 agrégés à la commune",
        "taux_motorisation": "RP logement 2023; géographie 2026",
    }
    score_value = selected_row.get("score_vulnerabilite")
    classified = (classement_descriptif(score_value, data["score_vulnerabilite"])
                  if pd.notna(score_value) else ("Non calculable", 0, int(data["score_vulnerabilite"].notna().sum())))
    st.session_state["carbovision_selected_commune"] = {
        "code_insee": str(selected_code),
        "nom_commune": str(selected_row["nom_commune"]),
        "code_departement": str(selected_row["code_departement"]),
        "code_region": str(selected_row.get("code_region", "")),
        "score_vulnerabilite": float(score_value) if pd.notna(score_value) else None,
        "classement": classified[0],
        "rang": int(classified[1]),
        "communes_reference": int(classified[2]),
        "indicateurs": {
            key: {
                "valeur": float(selected_row[key]) if pd.notna(selected_row.get(key)) else None,
                "contribution_points": (float(selected_row[f"contribution_{key}"])
                                        if pd.notna(selected_row.get(f"contribution_{key}")) else None),
                "poids_pct": (100 * weights[key] / sum(weights.values()) if key in weights else None),
                "source": sources_years[key],
            }
            for key in m.INDICATEURS_INDICE
        },
        "indicateurs_manquants": missing,
    }
    details = pd.DataFrame([
        {"Indicateur": m.INDICATEURS_INDICE[key]["libelle"],
         "Valeur": selected_row.get(key),
         "Référence": sources_years[key],
         "Poids dans l’indice (%)": 100 * weights[key] / sum(weights.values()) if key in weights else None,
         "Contribution (points)": selected_row.get(f"contribution_{key}")}
        for key in m.INDICATEURS_INDICE
    ])
    if pd.isna(selected_row["score_vulnerabilite"]):
        st.warning("Cette commune n’a pas de score complet. Indicateurs manquants : "
                   + (", ".join(missing) if missing else "score indisponible pour une autre raison")
                   + ". Les valeurs absentes ne sont pas remplacées.")
        st.dataframe(details, hide_index=True, width="stretch",
                     alt="Valeurs disponibles, valeurs manquantes, millésimes et contributions éventuelles pour la commune sélectionnée.",
                     column_config={
                         "Valeur": st.column_config.NumberColumn(format="%.2f"),
                         "Poids dans l’indice (%)": st.column_config.NumberColumn(format="%.1f %%"),
                         "Contribution (points)": st.column_config.NumberColumn(format="%.2f"),
                     })
    else:
        dept = str(selected_row["code_departement"])
        region = str(selected_row["code_region"])
        st.markdown(f"**{selected_row['nom_commune']}** · département {dept} · "
                    f"{nom_region.get(region, region)}")
        classification, rank, rank_total = classement_descriptif(
            selected_row["score_vulnerabilite"], data["score_vulnerabilite"])
        department_prices = m.stats_departement(m.filtrer(price_data, fuel_reference, 7))
        department_row = department_prices[
            department_prices["code_departement"].astype(str).eq(dept)]
        price_label = (viz.eur(department_row.iloc[0]["prix_median"])
                       if not department_row.empty else "Indisponible")
        profile_metrics = st.columns(2)
        profile_metrics_secondary = st.columns(2)
        profile_metrics[0].metric("Indice exploratoire", f"{selected_row['score_vulnerabilite']:.1f} / 100")
        profile_metrics[1].metric("Classe descriptive", classification)
        profile_metrics_secondary[0].metric("Rang national", f"{rank} / {rank_total}",
                                            help="Rang calculé sur les communes scorées avec les poids affichés; 1 correspond au score le plus élevé.")
        profile_metrics_secondary[1].metric(f"Prix médian départemental · {fuel_reference}", price_label)
        st.caption(
            "Le prix est une médiane récente des stations du département, pas un prix communal ni un prix payé par les habitants. "
            "Il n’entre pas dans le calcul du score. Les quartiles sont descriptifs, non des catégories d’éligibilité."
        )
        st.dataframe(details, hide_index=True, width="stretch",
                     alt="Valeurs des indicateurs de la commune, leurs millésimes, poids et contributions au score.",
                     column_config={
                         "Valeur": st.column_config.NumberColumn(format="%.2f"),
                         "Poids dans l’indice (%)": st.column_config.NumberColumn(format="%.1f %%"),
                         "Contribution (points)": st.column_config.NumberColumn(format="%.2f"),
                     })
        profile = _contributions_ligne(selected_row, actifs, weights)
        st.plotly_chart(viz.contributions_vulnerabilite(profile), width="stretch",
                        alt="Contributions pondérées des indicateurs au score exploratoire de la commune sélectionnée.")
        st.caption("La contribution (points) résulte de la valeur normalisée × poids normalisé. "
                   "La direction de chaque variable est indiquée dans la méthode.")
        st.dataframe(profile, hide_index=True, width="stretch",
                     alt="Valeurs, poids normalisés et contributions des indicateurs de la commune sélectionnée.")

    st.subheader("Classement et comparaison")
    st.markdown("Les rangs sont descriptifs et dépendent du périmètre, des indicateurs et des poids choisis.")
    compare = st.multiselect(
        "Comparer jusqu’à 10 communes", candidates["code_insee"].tolist(), max_selections=10,
        format_func=lambda code: f"{code_label.get(code, code)} — {code}", key="vuln-comparaison")
    table = (data[data["code_insee"].isin(compare)] if compare else
             candidates.head(200))
    export_cols = ["code_insee", "nom_commune", "code_departement", "code_region",
                   "revenu_median_uc", "taux_pauvrete", "part_voiture_travail",
                   "taux_motorisation", "score_vulnerabilite"]
    export_cols += [f"contribution_{key}" for key in actifs]
    export = table[[col for col in export_cols if col in table]].sort_values(
        "score_vulnerabilite", ascending=False, na_position="last")
    st.dataframe(export, hide_index=True, width="stretch",
                 alt="Tableau des indicateurs observés, scores et contributions pour les communes comparées.",
                 column_config={
        "code_insee": "Code INSEE", "nom_commune": "Commune", "code_departement": "Département",
        "code_region": "Code région",
        "revenu_median_uc": st.column_config.NumberColumn("Niveau de vie médian (€/an/UC)", format="%.0f"),
        "taux_pauvrete": st.column_config.NumberColumn("Pauvreté (%)", format="%.1f"),
        "part_voiture_travail": st.column_config.NumberColumn("Voiture domicile-travail (%)", format="%.1f"),
        "taux_motorisation": st.column_config.NumberColumn("Résidences principales motorisées (%)", format="%.1f"),
        "score_vulnerabilite": st.column_config.NumberColumn("Indice (0–100)", format="%.1f"),
    })
    ui.telecharger_csv(export, "indice_vulnerabilite_communes.csv", cle="vuln-csv")
    st.download_button("Télécharger (JSON)", export.to_json(orient="records", force_ascii=False, indent=2),
                       file_name="indice_vulnerabilite_communes.json", mime="application/json",
                       key="vuln-json")

    with st.expander("Sensibilité du classement"):
        sensitivity = m.sensibilite_classement(
            data, weights, top_n=min(100, max(len(scored), 1)), delta=0.2)
        st.markdown("Chaque poids varie de −20 % puis +20 % séparément. Les valeurs restent normalisées "
                    "sur la France; les rangs du top 100 et la corrélation de Spearman indiquent la stabilité.")
        st.dataframe(sensitivity.rename(columns={
            "indicateur": "Indicateur modifié", "variation_poids": "Variation du poids",
            "top_n_conserve": "Part du top 100 conservée", "spearman": "Corrélation de rang (ρ)",
        }), hide_index=True, width="stretch",
            alt="Analyse de sensibilité du classement lorsque chaque poids varie de plus ou moins vingt pour cent.",
            column_config={
            "Part du top 100 conservée": st.column_config.NumberColumn(format="%.0%"),
            "Corrélation de rang (ρ)": st.column_config.NumberColumn(format="%.2f"),
        })

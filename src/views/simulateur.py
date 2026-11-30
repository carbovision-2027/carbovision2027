"""Interactive, deterministic fuel-crisis scenarios and territory context."""
from __future__ import annotations

from dataclasses import replace
import json

import numpy as np
import pandas as pd
import streamlit as st

from src import metrics as m
from src import simulation as sim
from src import ui
from src import visualizations as viz
from src.data_loader import (charger_communes_completes, charger_geojson_communes,
                             charger_geojson_dep, charger_geojson_regions,
                             charger_prix_stations)
from src.territories import code_region_par_commune

SCENARIO_TYPES = ["Personnalisé", "Sans intervention", "Crise modérée", "Crise sévère",
                  "Crise extrême", "Intervention ciblée"]
PRESETS = {
    "Sans intervention": ("percent", 30.0, 0.0),
    "Crise modérée": ("percent", 10.0, 0.0),
    "Crise sévère": ("percent", 30.0, 0.0),
    "Crise extrême": ("percent", 50.0, 0.0),
    "Intervention ciblée": ("percent", 30.0, 100.0),
}
MAX_COMMUNES_CARTE = 6_000


def _appliquer_preset() -> None:
    preset = PRESETS.get(st.session_state.get("sim_type"))
    if preset:
        st.session_state["sim_change_mode"], st.session_state["sim_change_value"], st.session_state["sim_aid"] = preset


def _queue_restore() -> None:
    saved = st.session_state.get("sim_saved_scenarios", {})
    selected = st.session_state.get("sim_restore")
    if selected in saved:
        st.session_state["sim_pending_restore"] = saved[selected]


def _restaurer_etat() -> None:
    saved = st.session_state.pop("sim_pending_restore", None)
    if not saved:
        return
    widget_keys = {
        "name": "sim_name", "fuel": "sim_fuel",
        "baseline_price_eur_litre": "sim_baseline", "change_mode": "sim_change_mode",
        "change_value": "sim_change_value", "annual_distance_km": "sim_distance",
        "consumption_l_100km": "sim_consumption", "duration_months": "sim_duration",
        "annual_aid_eur": "sim_aid", "annual_income_eur": "sim_income",
        "geographic_scope": "sim_scope", "geographic_code": "sim_scope_code",
        "public_budget_eur": "sim_budget",
    }
    for field, key in widget_keys.items():
        value = saved.get(field)
        if key == "sim_income":
            st.session_state["sim_income_enabled"] = value is not None
            if value is not None:
                st.session_state[key] = value
        elif key == "sim_budget":
            st.session_state[key] = float(value or 0.0) / 1_000_000
        elif key == "sim_scope_code":
            st.session_state[key] = value or ""
        else:
            st.session_state[key] = value
    st.session_state["sim_type"] = "Personnalisé"


def _sous_geojson(geojson: dict, codes: set[str]) -> dict:
    return {"type": "FeatureCollection",
            "features": [feature for feature in geojson.get("features", [])
                         if str(feature.get("properties", {}).get("code", "")) in codes]}


def _region_names(geojson: dict) -> dict[str, str]:
    return {str(feature["properties"]["code"]).zfill(2): str(feature["properties"]["nom"])
            for feature in geojson.get("features", [])
            if feature.get("properties", {}).get("code") is not None
            and feature.get("properties", {}).get("nom") is not None}


def _build_comparison(scenario: sim.FuelShockScenario,
                      saved: dict[str, dict], selected: list[str]) -> list[sim.FuelShockScenario]:
    scenarios = []
    if "Scénario courant" in selected:
        scenarios.append(scenario)
    for name in selected:
        if name != "Scénario courant" and name in saved:
            scenarios.append(sim.fuel_scenario_from_dict(saved[name]))
    return scenarios


def afficher() -> None:
    _restaurer_etat()
    prices, _, price_frame = charger_prix_stations()
    ui.bandeau(
        "Simulateur de crise carburant 2027",
        "Évaluer des hypothèses explicites de prix, de mobilité, de durée et d’aide, sans les présenter comme des prévisions.",
    )
    st.warning(
        "**Simulation, pas prévision.** Le kilométrage et la consommation des ménages ne sont pas observés. "
        "Les résultats décrivent un scénario représentatif choisi par l’utilisateur, pas des dépenses réelles ni des bénéficiaires.",
        icon=":material/science:",
    )
    feedback = st.session_state.pop("sim_feedback", None)
    if feedback:
        st.success(feedback)

    saved: dict[str, dict] = st.session_state.setdefault("sim_saved_scenarios", {})
    restore_options = ["—"] + sorted(saved)
    with st.expander("Restaurer un scénario enregistré dans cette session", expanded=False):
        st.selectbox("Scénarios enregistrés", restore_options, key="sim_restore",
                     disabled=not saved, on_change=_queue_restore,
                     help="Les scénarios restent dans cette session. Téléchargez le JSON pour les conserver ailleurs.")

    fuels = m.carburants_disponibles(price_frame)
    if not fuels:
        st.error("Aucun carburant n’est disponible dans les données chargées.")
        return
    st.session_state.setdefault("sim_fuel", "Gazole" if "Gazole" in fuels else fuels[0])
    if st.session_state["sim_fuel"] not in fuels:
        st.session_state["sim_fuel"] = fuels[0]
    if "sim_baseline" not in st.session_state:
        initial_prices = m.filtrer(price_frame, st.session_state["sim_fuel"], anciennete_max=None)
        initial_median = m.mediane_nationale(initial_prices)
        st.session_state["sim_baseline"] = round(initial_median, 3) if pd.notna(initial_median) else 0.1
    st.session_state.setdefault("sim_type", "Personnalisé")
    st.session_state.setdefault("sim_name", "Crise nationale — hypothèse personnalisée")
    st.session_state.setdefault("sim_change_mode", "percent")
    st.session_state.setdefault("sim_change_value", 20.0)
    st.session_state.setdefault("sim_distance", 12_000)
    st.session_state.setdefault("sim_consumption", 6.5)
    st.session_state.setdefault("sim_duration", 12)
    st.session_state.setdefault("sim_aid", 100.0)
    st.session_state.setdefault("sim_income_enabled", False)
    st.session_state.setdefault("sim_income", 24_000.0)
    st.session_state.setdefault("sim_budget", 100.0)
    st.session_state.setdefault("sim_scope", "France entière")
    st.session_state.setdefault("sim_scope_code", "")

    with st.container(border=True):
        st.markdown("**Configurer un scénario**")
        st.caption("Les scénarios préconfigurés sont des hypothèses illustratives, modifiables avant calcul.")
        name_col, type_col = st.columns([1.5, 1])
        name_col.text_input("Nom du scénario", max_chars=80, key="sim_name")
        type_col.selectbox("Type de scénario", SCENARIO_TYPES, key="sim_type", on_change=_appliquer_preset)

        c1, c2, c3 = st.columns(3)
        fuel = c1.selectbox("Carburant", fuels, key="sim_fuel")
        snapshot = m.filtrer(price_frame, fuel, anciennete_max=None)
        reference_price = m.mediane_nationale(snapshot)
        c2.number_input("Prix de référence (€/L)", min_value=0.01, max_value=5.0,
                        step=0.01, format="%.3f", key="sim_baseline",
                        help="Valeur issue du fichier local si disponible; modifiable pour un scénario.")
        c3.radio("Type de hausse", ["percent", "absolute"], key="sim_change_mode",
                 format_func=lambda value: "Pourcentage du prix" if value == "percent" else "Montant en €/L",
                 horizontal=True)
        if st.session_state["sim_change_mode"] == "percent":
            st.slider("Hausse du prix (%)", 0.0, 300.0, step=1.0, key="sim_change_value")
        else:
            st.slider("Hausse du prix (€/L)", 0.0, 5.0, step=0.05, key="sim_change_value")

        d1, d2, d3 = st.columns(3)
        d1.slider("Distance annuelle (km)", 0, 100_000, step=500, key="sim_distance")
        d2.slider("Consommation (L/100 km)", 0.0, 30.0, step=0.1, key="sim_consumption")
        d3.slider("Durée de la simulation (mois)", 1, 60, step=1, key="sim_duration")

        a1, a2, a3 = st.columns(3)
        a1.number_input("Aide annuelle hypothétique par ménage (€)", min_value=0.0, max_value=100_000.0,
                        step=10.0, key="sim_aid")
        a2.number_input("Budget public hypothétique pour l’allocation (M€)", min_value=0.0,
                        max_value=10_000.0, step=10.0, key="sim_budget",
                        help="Transmis au module d’allocation comme budget total; il ne représente pas un budget voté.")
        use_income = a3.toggle("Calculer le poids dans un revenu annuel", key="sim_income_enabled")
        if use_income:
            st.number_input("Revenu annuel de référence (€)", min_value=1_000.0, max_value=1_000_000.0,
                            step=1_000.0, key="sim_income",
                            help="Hypothèse utilisateur. Aucune valeur n’est imputée à un ménage.")

        scope_col, geography_col = st.columns([1, 2])
        scope = scope_col.selectbox("Périmètre géographique", ["France entière", "Région", "Département"],
                                    key="sim_scope")
        region_geo = charger_geojson_regions()
        department_geo = charger_geojson_dep()
        regions = _region_names(region_geo or {})
        departments = {str(f["properties"]["code"]): str(f["properties"]["nom"])
                       for f in department_geo.get("features", [])}
        geography_code = None
        if scope == "Région":
            codes = sorted(regions)
            selected_default = next((code for code, label in regions.items() if label == "Île-de-France"), codes[0])
            if st.session_state.get("sim_scope_code") not in codes:
                st.session_state["sim_scope_code"] = selected_default
            geography_code = geography_col.selectbox(
                "Région", codes, key="sim_scope_code",
                format_func=lambda code: f"{regions.get(code, code) } — {code}")
        elif scope == "Département":
            codes = sorted(departments)
            if st.session_state.get("sim_scope_code") not in codes:
                st.session_state["sim_scope_code"] = "75" if "75" in codes else codes[0]
            geography_code = geography_col.selectbox(
                "Département", codes, key="sim_scope_code",
                format_func=lambda code: f"{departments.get(code, code) } — {code}")
        else:
            st.session_state["sim_scope_code"] = ""
            geography_col.caption("France entière — les prix et les données communales restent à leurs mailles observées.")

    annual_income = float(st.session_state["sim_income"]) if use_income else None
    scenario = sim.FuelShockScenario(
        name=st.session_state["sim_name"].strip(), fuel=fuel,
        baseline_price_eur_litre=float(st.session_state["sim_baseline"]),
        change_mode=st.session_state["sim_change_mode"],
        change_value=float(st.session_state["sim_change_value"]),
        annual_distance_km=float(st.session_state["sim_distance"]),
        consumption_l_100km=float(st.session_state["sim_consumption"]),
        duration_months=int(st.session_state["sim_duration"]),
        annual_aid_eur=float(st.session_state["sim_aid"]), annual_income_eur=annual_income,
        geographic_scope=scope, geographic_code=geography_code,
        public_budget_eur=float(st.session_state["sim_budget"]) * 1_000_000,
    )
    try:
        result = sim.simuler_scenario(scenario)
    except ValueError as exc:
        st.error(f"Scénario invalide : {exc}")
        return

    action_cols = st.columns(3)
    if action_cols[0].button("Enregistrer ce scénario", type="primary", key="sim_save"):
        saved = dict(st.session_state.get("sim_saved_scenarios", {}))
        saved[scenario.name] = scenario.to_dict()
        st.session_state["sim_saved_scenarios"] = saved
        st.session_state["sim_feedback"] = f"Scénario « {scenario.name} » enregistré dans cette session."
        st.rerun()
    if action_cols[1].button("Transmettre au module Optimisation des aides", key="sim_apply_alloc"):
        st.session_state["carbovision_active_scenario"] = scenario.to_dict()
        st.session_state["sim_feedback"] = "Cette configuration est disponible dans le module Optimisation des aides."
        st.rerun()
    if action_cols[2].button("Effacer les scénarios enregistrés", disabled=not saved, key="sim_clear"):
        st.session_state["sim_saved_scenarios"] = {}
        st.session_state["sim_restore"] = "—"
        st.session_state["sim_feedback"] = "Les scénarios enregistrés dans cette session ont été effacés."
        st.rerun()

    metric_rows = [st.columns(3), st.columns(3)]
    metric_rows[0][0].metric("Nouveau prix simulé", viz.eur(result["new_price_eur_litre"], 3))
    metric_rows[0][1].metric("Surcoût mensuel brut", viz.eur(result["gross_monthly_eur"], 2, " €"))
    metric_rows[0][2].metric("Surcoût annuel brut", viz.eur(result["gross_annualized_eur"], 2, " €/an"))
    metric_rows[1][0].metric(f"Surcoût brut sur {scenario.duration_months} mois",
                              viz.eur(result["gross_period_eur"], 2, " €"))
    metric_rows[1][1].metric("Reste à charge après aide", viz.eur(result["net_period_eur"], 2, " €"),
                              help=f"Aide sur la période : {viz.eur(result['aid_period_eur'], 2, ' €')}.")
    metric_rows[1][2].metric("Taux de compensation",
                              f"{result['compensation_rate']:.1%}".replace(".", ","))
    if annual_income is not None:
        st.metric("Reste à charge annualisé / revenu annuel de référence",
                  f"{result['net_income_share_pct']:.2f} %".replace(".", ","),
                  help="Rapport entre un coût annualisé et le revenu annuel saisi; ce n’est pas une prévision de dépense réelle.")

    price_snapshot_date = snapshot["date_maj"].max() if not snapshot.empty else pd.NaT
    if pd.notna(reference_price):
        age = int(snapshot.loc[snapshot["date_maj"].eq(price_snapshot_date), "anciennete_jours"].min())
        ui.note(f"Repère observé du {fuel} : médiane {viz.eur(reference_price)} au {price_snapshot_date:%d/%m/%Y} "
                f"({age} jour(s) au lancement). Le prix de référence est modifiable et n’est pas une donnée 2027.")
    else:
        ui.note("Aucun prix local n’est disponible pour ce carburant; le prix de référence doit être interprété comme une hypothèse saisie.")
    ui.note(
        f"Formules : consommation annuelle = {scenario.annual_distance_km:,.0f} km × "
        f"{scenario.consumption_l_100km:.1f} L/100 km; surcoût période = litres période × hausse €/L; "
        f"aide période = {scenario.annual_aid_eur:,.2f} €/an × {scenario.duration_months}/12. "
        "Les coûts relatifs au revenu utilisent des valeurs annualisées et n’apparaissent que si un revenu a été saisi."
    )

    curve_values = (np.linspace(0, 100, 26) if scenario.change_mode == "percent"
                    else np.linspace(0, max(1.0, scenario.change_value), 26))
    curve_rows = []
    for value in curve_values:
        point = sim.simuler_scenario(replace(scenario, change_value=float(value)))
        curve_rows.append({"change_value": value, "gross_period_eur": point["gross_period_eur"],
                           "net_period_eur": point["net_period_eur"]})
    st.subheader("Coûts selon la hausse de prix")
    st.plotly_chart(viz.courbe_choc_scenario(pd.DataFrame(curve_rows), scenario.change_mode),
                    width="stretch", alt="Surcoût brut et reste à charge simulés selon la hausse de prix, pour les hypothèses actives.")

    st.subheader("Comparer des configurations enregistrées")
    compare_options = ["Scénario courant"] + sorted(saved)
    selected_comparisons = st.multiselect(
        "Scénarios à comparer", compare_options, default=["Scénario courant"],
        key="sim_compare")
    compared = sim.comparer_scenarios(_build_comparison(scenario, saved, selected_comparisons))
    if len(compared) > 1:
        st.plotly_chart(viz.graphique_comparaison_scenarios(compared), width="stretch",
                        alt="Comparaison des surcoûts bruts et restes à charge des scénarios sélectionnés.")
    st.dataframe(compared, hide_index=True, width="stretch",
                 alt="Tableau comparatif des prix, coûts sur la période, compensation, revenu de référence et budget des scénarios.",
                 column_config={
                     "new_price_eur_litre": st.column_config.NumberColumn("Nouveau prix (€/L)", format="%.3f"),
                     "gross_period_eur": st.column_config.NumberColumn("Surcoût brut période (€)", format="%.2f"),
                     "net_period_eur": st.column_config.NumberColumn("Reste à charge période (€)", format="%.2f"),
                     "compensation_rate": st.column_config.NumberColumn("Compensation", format="percent"),
                     "net_income_share_pct": st.column_config.NumberColumn("Reste à charge annualisé / revenu (%)", format="%.2f"),
                     "public_budget_eur": st.column_config.NumberColumn("Budget public hypothétique (€)", format="%.0f"),
                 })

    export_data = {"scenario": scenario.to_dict(), "result": result}
    st.download_button("Télécharger la configuration et les résultats (JSON)",
                       json.dumps(export_data, ensure_ascii=False, indent=2),
                       file_name="scenario_crise_carburant.json", mime="application/json", key="sim_json")
    csv_data = compared.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    st.download_button("Télécharger la comparaison (CSV)", csv_data,
                       file_name="comparaison_scenarios_carburant.csv", mime="text/csv", key="sim_csv")

    st.subheader("Exposition territoriale indicative")
    communes, issues = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", issues)
        return
    geo_communes = charger_geojson_communes()
    geo_departments = charger_geojson_dep()
    if geo_communes is None:
        ui.etat_attente("communes_geojson")
        return
    exposure = communes.dropna(subset=["revenu_median_uc"]).copy()
    exposure["exposition_pct"] = (result["net_annualized_eur"]
                                  / exposure["revenu_median_uc"] * 100)
    exposure["exposition_pct"] = exposure["exposition_pct"].replace([np.inf, -np.inf], np.nan)
    region_lookup = code_region_par_commune(geo_communes)
    exposure = exposure.merge(region_lookup, on="code_insee", how="left", validate="one_to_one")
    if scope == "Région":
        scoped = exposure[exposure["code_region"].eq(geography_code)].copy()
    elif scope == "Département":
        scoped = exposure[exposure["code_departement"].astype(str).eq(str(geography_code))].copy()
    else:
        scoped = exposure

    ui.note(
        "Carte descriptive : le reste à charge annualisé du scénario est rapporté au niveau de vie médian communal par UC. "
        "Le même profil kilométrique est appliqué partout; cette proxy ne mesure ni les achats réels ni les ménages exposés."
    )
    if scope == "France entière":
        department_names = {str(feature["properties"]["code"]): str(feature["properties"]["nom"])
                            for feature in geo_departments.get("features", [])}
        dept_summary = (scoped.dropna(subset=["exposition_pct"])
                        .groupby("code_departement").agg(exposition_pct=("exposition_pct", "median"),
                                                          communes=("code_insee", "size")).reset_index())
        dept_summary["nom_departement"] = dept_summary["code_departement"].map(department_names)
        dept_summary = dept_summary.dropna(subset=["nom_departement"])
        if dept_summary.empty:
            st.info("Aucun département apparié ne dispose de revenus et d’une géométrie.")
        else:
            st.plotly_chart(viz.carte_exposition_departements(dept_summary, geo_departments),
                            width="stretch",
                            alt="Carte départementale du reste à charge annualisé simulé rapporté au niveau de vie médian communal.")
    elif len(scoped) > MAX_COMMUNES_CARTE:
        st.info("Ce périmètre contient trop de communes pour une carte réactive; choisissez un département plus restreint.")
    else:
        local_geojson = _sous_geojson(geo_communes, set(scoped["code_insee"].astype(str)))
        if local_geojson.get("features"):
            st.plotly_chart(viz.carte_communes(scoped, local_geojson, "exposition_pct",
                                               "Reste à charge annualisé / niveau de vie médian (%)",
                                               centrer=True), width="stretch",
                            alt="Carte communale du reste à charge simulé rapporté au niveau de vie médian par unité de consommation.")
        else:
            st.info("Aucun contour communal n’est apparié à ce périmètre.")
    top = scoped.nlargest(50, "exposition_pct")[[
        "code_insee", "nom_commune", "code_departement", "revenu_median_uc", "exposition_pct"]]
    st.dataframe(top, hide_index=True, width="stretch",
                 alt="Communes triées par ratio entre reste à charge simulé et niveau de vie médian communal.",
                 column_config={
                     "revenu_median_uc": st.column_config.NumberColumn("Niveau de vie médian (€/an/UC)", format="%.0f"),
                     "exposition_pct": st.column_config.NumberColumn("Reste à charge annualisé / niveau de vie (%)", format="%.2f"),
                 })
    if st.session_state.get("carbovision_active_scenario"):
        st.caption("Une configuration précédente a déjà été transmise au module Optimisation des aides; transmettez ce scénario à nouveau pour la mettre à jour.")

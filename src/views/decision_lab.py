"""Decision Lab : indicators, data quality, methodology, and policy scenarios."""
import json

import pandas as pd
import plotly.express as px
import streamlit as st

from src import cleaning
from src import decision as decision_tools
from src import metrics as m
from src import optimization as opt
from src import simulation as sim
from src import ui
from src.data_loader import (CSV_OPTS, DATASET, SOURCES_OPTIONNELLES, charger_communes_completes,
                             charger_geojson_communes, charger_geojson_dep, charger_prix_stations,
                             charger_source, geojson_communes_present)

OBJECTIFS = {
    "Équilibre vulnérabilités": {"taux_pauvrete": 0.4, "revenu_median_uc": 0.3,
                                  "part_voiture_travail": 0.3},
    "Priorité à la pauvreté": {"taux_pauvrete": 0.7, "revenu_median_uc": 0.2,
                                "part_voiture_travail": 0.1},
    "Priorité au niveau de vie": {"taux_pauvrete": 0.2, "revenu_median_uc": 0.7,
                                   "part_voiture_travail": 0.1},
    "Priorité à la mobilité": {"taux_pauvrete": 0.2, "revenu_median_uc": 0.2,
                                "part_voiture_travail": 0.6},
}
STRATEGIES_FR = {
    "uniforme": "Uniforme",
    "revenu": "Niveau de vie",
    "mobilite": "Mobilité",
    "vulnerabilite": "Indice vulnérabilité",
    "optimisee": "Objectif pondéré",
}


@st.cache_data
def _nb_lignes_prix_brut() -> int:
    return len(pd.read_csv(DATASET / "prix.csv", usecols=["id_station"], dtype=str, **CSV_OPTS))


def _statut(present: bool) -> str:
    return "Disponible" if present else "En attente de données"


def _annees_source(frame: pd.DataFrame | None) -> str:
    if frame is None or "annee" not in frame:
        return "non précisé"
    annees = sorted(pd.to_numeric(frame["annee"], errors="coerce").dropna().astype(int).unique())
    return ", ".join(str(annee) for annee in annees) or "non précisé"


def _indicateurs(df: pd.DataFrame) -> pd.DataFrame:
    hist = charger_source("historique")[0] is not None
    communes, _ = charger_source("communes")
    mobilite, _ = charger_source("mobilite")
    motorisation_source, _ = charger_source("motorisation")
    com = communes is not None
    mob = mobilite is not None
    motorisation = (motorisation_source is not None
                    and motorisation_source["taux_motorisation"].notna().any())
    annee_com = _annees_source(communes)
    annee_mob = _annees_source(mobilite)
    annee_motorisation = (_annees_source(motorisation_source.rename(
        columns={"annee_motorisation": "annee"})) if motorisation_source is not None else "non précisé")
    periode = f"Dernier prix connu, au plus tard le {df['date_maj'].max():%d/%m/%Y}"
    h = charger_source("historique")[0]
    periode_hist = (f"Du {h['date_maj'].min():%d/%m/%Y} au {h['date_maj'].max():%d/%m/%Y} (panel hebdomadaire)"
                    if h is not None else "—")
    lignes = [
        ("Prix affiché par station", "€/L", "Station", periode, "Flux prix-carburants", _statut(True)),
        ("Prix médian départemental", "€/L", "Département", periode, "Calcul (médiane des stations)", _statut(True)),
        ("Écart à la médiane nationale", "€/L et %", "Département", periode, "Calcul", _statut(True)),
        ("Écart interquartile départemental", "€/L", "Département", periode, "Calcul (Q3 − Q1)", _statut(True)),
        ("Évolution du prix médian", "€/L, %", "France, département", periode_hist,
         "Archives annuelles prix-carburants", _statut(hist)),
        ("Taux de pauvreté (seuil 60 %)", "%", "Commune", annee_com,
         f"INSEE Filosofi {annee_com}", _statut(com)),
        ("Niveau de vie médian par UC", "€/an", "Commune", annee_com,
         f"INSEE Filosofi {annee_com}", _statut(com)),
        ("Part des actifs allant travailler en voiture", "%", "Commune (IRIS agrégés)", annee_mob,
         f"INSEE RP {annee_mob} — activité des résidents", _statut(mob)),
        ("Résidences principales avec au moins une voiture", "%", "Commune", annee_motorisation,
         "INSEE RP logement 2023" if motorisation else "Source RP logement indisponible",
         "Disponible" if motorisation else "Non disponible"),
        ("Surcoût annuel simulé", "€/an", "Ménage type (scénario)", "2027 (hypothèse)", "Calcul — simulation",
         _statut(True)),
        ("Indice exploratoire de vulnérabilité", "score 0–100", "Commune", f"Filosofi {annee_com}; RP {annee_mob}", "Calcul — estimé",
         _statut(com)),
    ]
    return pd.DataFrame(lignes, columns=["Indicateur", "Unité", "Maille", "Période", "Source", "Statut"])


def _ciblage() -> None:
    communes, probleme = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", probleme)
        return
    st.warning("**Analyse exploratoire.** Ce classement dépend entièrement des pondérations choisies. "
               "Ce n'est **pas** une liste officielle de communes bénéficiaires.", icon=":material/gavel:")
    dispo = [k for k in m.INDICATEURS_INDICE if k in communes and communes[k].notna().any()]
    cols = st.columns(len(dispo))
    poids = {k: cols[i].slider(m.INDICATEURS_INDICE[k]["libelle"], 0.0, 1.0, 0.5 if i else 1.0, 0.05,
                               key=f"poids_{k}") for i, k in enumerate(dispo)}
    if sum(poids.values()) == 0:
        st.warning("Donnez un poids non nul à au moins un indicateur.")
        return
    total = sum(poids.values())
    st.caption("Méthode : chaque indicateur est normalisé entre 0 et 1 (min-max, sens inversé pour le revenu), "
               "puis pondéré : " + " · ".join(f"{m.INDICATEURS_INDICE[k]['libelle']} {v / total:.0%}"
                                               for k, v in poids.items() if v > 0)
               + ". Les communes sans valeur pour un indicateur pondéré sont exclues (pas d'imputation).")
    pop_min = st.select_slider("Taille minimale des communes (personnes)", [0, 500, 1_000, 2_000, 5_000, 10_000],
                               value=1_000, key="lab_pop",
                               help="Les très petites communes ont des indicateurs plus instables.")
    metro = st.toggle("Limiter à la métropole et à la Corse (territoires couverts par les prix)", value=True,
                      key="lab_metro", help="Les prix du carburant de l'observatoire ne couvrent pas "
                                            "l'outre-mer, où la fiscalité et les prix sont différents.")
    c = communes[communes["population"].fillna(0) >= pop_min]
    if metro:
        c = c[c["code_departement"].map(cleaning.classer_territoire) != "Outre-mer"]
    c = c.copy()
    c["indice_exploratoire"] = m.indice_vulnerabilite(c, poids)
    c = c.dropna(subset=["indice_exploratoire"])
    top_n = st.slider("Taille du groupe de communes examiné", 10, 200, 50, 10, key="lab_top")
    top = c.nlargest(top_n, "indice_exploratoire")
    st.dataframe(top, hide_index=True, width="stretch", height=380,
                 alt="Communes classées selon un indice exploratoire de vulnérabilité paramétré par les poids choisis.",
                 column_config={
        "indice_exploratoire": st.column_config.ProgressColumn("Indice (0–100)", min_value=0, max_value=100,
                                                               format="%.1f")})
    ui.telecharger_csv(top, "ciblage_exploratoire.csv", cle="dl_top")

    st.markdown("**Analyse de sensibilité** — chaque poids varie de ±50 % :")
    sens = m.sensibilite_classement(c, poids, top_n)
    st.dataframe(sens, hide_index=True, width="stretch",
                 alt="Sensibilité du classement quand les pondérations de l’indice varient séparément.", column_config={
        "top_n_conserve": st.column_config.NumberColumn(f"Part du top {top_n} conservée", format="percent"),
        "spearman": st.column_config.NumberColumn("ρ de Spearman vs référence", format="%.3f")})
    ui.note("Une part conservée faible signifie que le classement dépend fortement de ce poids : "
            "le ciblage serait alors fragile.")


def _catalogue_scenarios() -> tuple[dict[str, sim.FuelShockScenario], list[str]]:
    configurations: dict[str, sim.FuelShockScenario] = {}
    invalides = []
    fingerprintes = set()
    active = st.session_state.get("carbovision_active_scenario")
    if active:
        try:
            scenario = sim.fuel_scenario_from_dict(active)
            fingerprint = json.dumps(scenario.to_dict(), sort_keys=True, ensure_ascii=False)
            configurations[f"Transmis · {scenario.name}"] = scenario
            fingerprintes.add(fingerprint)
        except (TypeError, ValueError, KeyError):
            invalides.append("configuration transmise")
    saved = st.session_state.get("sim_saved_scenarios", {})
    for name, config in sorted(saved.items()):
        try:
            scenario = sim.fuel_scenario_from_dict(config)
            fingerprint = json.dumps(scenario.to_dict(), sort_keys=True, ensure_ascii=False)
            if fingerprint in fingerprintes:
                continue
            configurations[f"Enregistré · {name}"] = scenario
            fingerprintes.add(fingerprint)
        except (TypeError, ValueError, KeyError):
            invalides.append(name)
    return configurations, invalides


def _records_for_json(frame: pd.DataFrame) -> list[dict]:
    records = []
    for row in frame.to_dict(orient="records"):
        clean = {}
        for key, value in row.items():
            if pd.isna(value):
                clean[key] = None
            elif hasattr(value, "item"):
                clean[key] = value.item()
            else:
                clean[key] = value
        records.append(clean)
    return records


def _laboratoire_scenarios() -> None:
    st.markdown("Comparez plusieurs configurations enregistrées sous un objectif et des règles communs.")
    st.warning(
        "**Comparaison territoriale, sans estimation de bénéficiaires ni de baisse réelle des dépenses.** "
        "Le modèle compare des enveloppes par commune, pas des aides versées à des ménages.",
        icon=":material/gavel:",
    )
    configurations, invalides = _catalogue_scenarios()
    if invalides:
        st.caption("Configurations ignorées car invalides : " + ", ".join(invalides))
    if not configurations:
        st.info("Enregistrez un scénario dans le simulateur ou transmettez-en un pour commencer.")
        return

    selected = st.multiselect(
        "Configurations à comparer", list(configurations), default=list(configurations)[:3],
        max_selections=5, key="lab_scenarios",
        help="Les budgets et périmètres viennent des scénarios. L'objectif et les contraintes ci-dessous sont communs.",
    )
    if not selected:
        st.info("Sélectionnez au moins une configuration.")
        return

    objective_name = st.selectbox("Objectif de priorité", [*OBJECTIFS, "Personnalisé"], key="lab_objectif")
    if objective_name == "Personnalisé":
        w1, w2, w3 = st.columns(3)
        weights = {
            "taux_pauvrete": w1.slider("Taux de pauvreté", 0.0, 1.0, 0.4, 0.05, key="lab_w_poverty"),
            "revenu_median_uc": w2.slider("Niveau de vie médian", 0.0, 1.0, 0.3, 0.05,
                                           key="lab_w_income"),
            "part_voiture_travail": w3.slider("Dépendance automobile", 0.0, 1.0, 0.3, 0.05,
                                               key="lab_w_mobility"),
        }
    else:
        weights = OBJECTIFS[objective_name]
        st.caption("Poids normalisés : " + " · ".join(
            f"{opt.CHAMPS_SCORE[name]['libelle']} {weight:.0%}" for name, weight in weights.items()
        ))
    if sum(weights.values()) <= 0:
        st.error("Donnez un poids positif à au moins un indicateur.")
        return

    communes, problems = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", problems)
        return
    geojson = charger_geojson_communes()
    if geojson is None:
        st.session_state.pop("lab_regional_share", None)

    g1, g2, g3 = st.columns(3)
    minimum_population = g1.select_slider(
        "Population minimale", [0, 500, 1_000, 2_000, 5_000, 10_000], value=1_000,
        key="lab_scenario_population",
    )
    minimum_priority = g2.slider("Seuil de priorité (0–100)", 0, 100, 60, 5,
                                  key="lab_scenario_threshold")
    maximum_candidates = g3.slider("Maximum de communes candidates", 10, 200, 100, 10,
                                   key="lab_scenario_candidates")
    b1, b2, b3 = st.columns(3)
    cap_per_resident = b1.number_input("Plafond territorial par résident (€)", 0.0, 500.0, 100.0,
                                       step=10.0, key="lab_cap_resident")
    max_share = b2.slider("Part maximale du budget par commune (%)", 1, 100, 5, 1,
                          key="lab_max_share")
    minimum_grant = b3.number_input("Plancher par commune candidate (€)", 0.0, 100_000.0, 0.0,
                                    step=1_000.0, key="lab_min_grant")
    regional_share_pct = st.slider(
        "Part maximale du budget par r\u00e9gion (%)", 1, 100, 100, 1,
        key="lab_regional_share", disabled=geojson is None,
        help=("Le m\u00eame plafond s'applique aux r\u00e9gions repr\u00e9sent\u00e9es et aux cinq strat\u00e9gies. "
              "Un plafond peut limiter les priorit\u00e9s ou laisser un reliquat."),
    )
    if geojson is None:
        st.caption("Les contours communaux manquent : le plafond r\u00e9gional est indisponible.")
    st.caption(
        "La normalisation min-max est recalculée dans chaque périmètre avant le seuil et le top-N. "
        "Les communes sans les trois indicateurs complets sont exclues sans imputation. "
        "Le même objectif et les mêmes règles sont appliqués à chaque scénario."
    )

    comparisons = []
    summaries = []
    prepared_scenarios = {}
    errors = []
    strategy_order = {name: index for index, name in enumerate(STRATEGIES_FR)}
    for label in selected:
        scenario = configurations[label]
        try:
            prepared = decision_tools.preparer_candidats(
                communes, geojson, scenario.geographic_scope, scenario.geographic_code,
                weights, int(minimum_population), float(minimum_priority), int(maximum_candidates),
            )
            candidates = prepared["candidates"]
            if candidates.empty:
                errors.append(f"{scenario.name} : aucune commune candidate avec les données et le seuil actuels.")
                continue
            controls = opt.AllocationControls(
                budget_eur=scenario.public_budget_eur,
                plafond_eur_par_resident=float(cap_per_resident),
                part_max_budget=float(max_share / 100),
                plancher_eur=float(minimum_grant),
                part_max_budget_region=float(regional_share_pct / 100),
            )
            result = opt.comparer_allocations(candidates, controls, candidates[opt.SCORE_PERSONNALISE])
            if not all(result[key] for key in (
                "controle_budget_ok", "controle_plafonds_ok", "controle_planchers_ok",
                "controle_regions_ok", "controle_reconciliation_ok",
            )):
                raise ValueError("un contrôle indépendant des contraintes a échoué")
        except (ValueError, opt.AllocationInfeasibleError) as exc:
            errors.append(f"{scenario.name} : {exc}")
            continue

        comparison = result["comparaison"].copy()
        comparison["strategie_fr"] = comparison["strategie"].map(STRATEGIES_FR)
        comparison["scenario"] = label
        comparison["budget_eur"] = result["budget_eur"]
        comparisons.append(comparison)
        prepared_scenarios[label] = (scenario, candidates, controls, result, prepared)
        winner = (comparison.assign(_ordre=comparison["strategie"].map(strategy_order))
                  .sort_values(["part_objectif_pct", "gini_enveloppes_communales", "_ordre"],
                               ascending=[False, True, True], kind="stable").iloc[0])
        summaries.append({
            "scenario": label,
            "perimetre": ("France entière" if scenario.geographic_scope == "France entière"
                          else f"{scenario.geographic_scope} {scenario.geographic_code}"),
            "budget_eur": result["budget_eur"],
            "alloue_eur": result["alloue_eur"],
            "reste_eur": result["reste_eur"],
            "communes_perimetre": prepared["scoped_count"],
            "communes_completes": prepared["complete_count"],
            "communes_candidates": len(candidates),
            "strategie_recommandee": winner["strategie_fr"],
            "part_objectif_pct": winner["part_objectif_pct"],
            "gini_communal": winner["gini_enveloppes_communales"],
            "part_region_max_budget_pct": winner["part_region_max_budget_observee"] * 100,
        })

    if errors:
        for error in errors:
            st.warning(error)
    if not comparisons:
        return

    strategy_results = pd.concat(comparisons, ignore_index=True)
    summary = pd.DataFrame(summaries)
    st.subheader("Résultats comparables")
    st.dataframe(
        summary, hide_index=True, width="stretch",
        alt="Synthèse des enveloppes par scénario, du budget conservé, du nombre de communes comparables et de la recommandation déterministe.",
        column_config={
            "budget_eur": st.column_config.NumberColumn("Budget hypothétique (€)", format="%.0f"),
            "alloue_eur": st.column_config.NumberColumn("Enveloppes allouées (€)", format="%.0f"),
            "reste_eur": st.column_config.NumberColumn("Budget restant (€)", format="%.0f"),
            "part_objectif_pct": st.column_config.NumberColumn("Part de l’objectif (%)", format="%.2f"),
            "gini_communal": st.column_config.NumberColumn("Gini des enveloppes", format="%.3f"),
            "part_region_max_budget_pct": st.column_config.NumberColumn("Part max. region (%)", format="%.1f"),
        },
    )
    ui.note(
        "La recommandation retient la stratégie qui maximise l’objectif choisi; les égalités sont départagées "
        "par le Gini communal le plus faible puis par l’ordre des stratégies. Elle n’est pas un avis politique "
        "universel. La part de l’objectif théorique n’est pas une réduction de dépenses ou de charge observée."
    )

    st.subheader("Comparaison des stratégies")
    chart = px.bar(
        strategy_results, x="part_objectif_pct", y="scenario", color="strategie_fr",
        barmode="group", labels={"part_objectif_pct": "Part de l’objectif théorique (%)",
                                  "scenario": "Scénario", "strategie_fr": "Stratégie"},
        hover_data={"allocation_eur": ":,.0f", "reste_budget_eur": ":,.0f",
                    "communes_financees": True, "gini_enveloppes_communales": ":.3f"},
    )
    chart.update_xaxes(range=[0, 100], title="Part de l’objectif de répartition théorique (%)")
    chart.update_layout(legend_title_text="Stratégie")
    st.plotly_chart(chart, width="stretch",
                    alt="Comparaison des cinq stratégies selon leur part de l’objectif de répartition théorique, avec budget, communes financées et Gini en infobulle.")
    display = strategy_results[["scenario", "strategie_fr", "allocation_eur", "reste_budget_eur",
                                "part_objectif_pct", "communes_financees",
                                "gini_enveloppes_communales", "part_region_max_budget_observee"]].rename(columns={
        "scenario": "Scénario", "strategie_fr": "Stratégie", "allocation_eur": "Alloué (€)",
        "reste_budget_eur": "Reliquat (€)", "part_objectif_pct": "Objectif théorique (%)",
        "communes_financees": "Communes financées", "gini_enveloppes_communales": "Gini communal",
        "part_region_max_budget_observee": "Part max. region",
    })
    st.dataframe(display, hide_index=True, width="stretch",
                 alt="Résultats détaillés des stratégies sous les mêmes hypothèses et contraintes.")

    selected_for_sensitivity = st.selectbox("Scénario pour l’analyse de sensibilité", list(prepared_scenarios),
                                            key="lab_sensitivity_scenario")
    scenario, candidates, controls, base_result, prepared = prepared_scenarios[selected_for_sensitivity]
    try:
        sensitivity = opt.sensibilite_ponderations(candidates, controls, weights, base_result, variation=0.2)
    except ValueError as exc:
        st.info(f"Analyse de sensibilité indisponible : {exc}")
    else:
        st.markdown("#### Sensibilité des pondérations (±20 %, population de communes fixée)")
        st.dataframe(
            sensitivity, hide_index=True, width="stretch",
            alt="Sensibilité de l’allocation à une variation de vingt pour cent des pondérations, avec budget redistribué et recouvrement du top 10.",
            column_config={
                "part_budget_redistribuee_pct": st.column_config.NumberColumn("Budget redistribué (%)", format="%.1f"),
                "communes_allocation_modifiee_pct": st.column_config.NumberColumn("Communes modifiées (%)", format="%.1f"),
                "part_top10_conservee": st.column_config.NumberColumn("Top 10 conservé", format="percent"),
            },
        )
        ui.note("Une faible conservation du top 10 signale un classement ou une enveloppe sensible aux poids.")

    selected_strategy = st.selectbox("Stratégie à détailler", list(STRATEGIES_FR), index=4,
                                     format_func=lambda key: STRATEGIES_FR[key], key="lab_detail_strategy")
    allocation_column = {
        "uniforme": "allocation_uniforme_eur", "revenu": "allocation_revenu_eur",
        "mobilite": "allocation_mobilite_eur", "vulnerabilite": "allocation_vulnerabilite_eur",
        "optimisee": "allocation_optimisee_eur",
    }[selected_strategy]
    details = base_result["detail"].sort_values(
        [allocation_column, opt.SCORE_PERSONNALISE], ascending=[False, False], kind="stable"
    ).head(20)
    rank_chart = px.bar(details.sort_values(allocation_column), x=allocation_column,
                        y="nom_commune", orientation="h",
                        labels={allocation_column: "Enveloppe territoriale hypothétique (€)",
                                "nom_commune": "Commune"})
    st.plotly_chart(rank_chart, width="stretch",
                    alt="Classement des vingt communes avec les enveloppes territoriales les plus élevées selon la stratégie choisie.")

    csv = strategy_results.to_csv(index=False).encode("utf-8-sig")
    report_data = {
        "objective": objective_name,
        "weights": weights,
        "filters": {"population_minimum": int(minimum_population),
                    "priority_threshold": float(minimum_priority),
                    "maximum_candidates": int(maximum_candidates)},
        "constraints": {"cap_per_resident_eur": float(cap_per_resident),
                        "maximum_budget_share_per_commune": float(max_share / 100),
                        "maximum_budget_share_per_region": float(regional_share_pct / 100),
                        "minimum_allocation_eur": float(minimum_grant)},
        "scenario_summaries": _records_for_json(summary),
        "strategy_comparisons": _records_for_json(strategy_results),
        "sensitivity": _records_for_json(sensitivity) if "sensitivity" in locals() else [],
    }
    json_export = json.dumps(report_data, ensure_ascii=False, indent=2, default=lambda value: value.item()
                             if hasattr(value, "item") else str(value), allow_nan=False).encode("utf-8")
    d1, d2 = st.columns(2)
    d1.download_button("Télécharger la comparaison (CSV)", csv,
                       file_name="decision_lab_strategies.csv", mime="text/csv", key="dl_lab_csv")
    d2.download_button("Télécharger les hypothèses et résultats (JSON)", json_export,
                       file_name="decision_lab_scenarios.json", mime="application/json", key="dl_lab_json")


def _qualite(prix: pd.DataFrame, stations: pd.DataFrame) -> None:
    geojson = charger_geojson_dep()
    codes_geo = {f["properties"]["code"] for f in geojson["features"]}
    brut = pd.DataFrame(index=range(_nb_lignes_prix_brut()))
    rapport = cleaning.rapport_qualite(brut, prix, stations, codes_geo)
    st.dataframe(rapport, hide_index=True, width="stretch",
                 alt="Rapport de qualité des prix et stations, avec les anomalies et volumes traités.")
    ui.telecharger_csv(rapport, "rapport_qualite.csv", cle="dl_qual")

    st.markdown("**Valeurs manquantes par colonne**")
    manq = pd.concat([cleaning.valeurs_manquantes(prix.drop(columns=["prix_atypique"]), "prix.csv"),
                      cleaning.valeurs_manquantes(stations, "stations.csv")])
    st.dataframe(manq, hide_index=True, width="stretch",
                 alt="Nombre et part de valeurs manquantes par colonne des fichiers de prix et de stations.",
                 column_config={"Part": st.column_config.NumberColumn(format="percent")})

    st.markdown("**Couverture**")
    terr = stations["code_departement"].map(cleaning.classer_territoire).value_counts()
    c = st.columns(3)
    c[0].metric("Stations — métropole hors Corse", ui.nombre(terr.get("Métropole (hors Corse)", 0)))
    c[1].metric("Stations — Corse", ui.nombre(terr.get("Corse", 0)))
    c[2].metric("Stations — outre-mer", ui.nombre(terr.get("Outre-mer", 0)))
    anc = prix["anciennete_jours"].describe(percentiles=[0.5, 0.9])
    ui.note(f"Ancienneté des prix : médiane {anc['50%']:.0f} j, 90e centile {anc['90%']:.0f} j, "
            f"maximum {anc['max']:.0f} j. Dates du {prix['date_maj'].min():%d/%m/%Y} au "
            f"{prix['date_maj'].max():%d/%m/%Y} (dates de dernière mise à jour, pas un historique).")


METHODO = """
#### Sources
- **Prix des carburants** : flux instantané prix-carburants (data.gouv.fr), fichiers `prix.csv` et
  `stations.csv` dérivés du fichier brut `prix-des-carburants-en-france-flux-instantane-v2.csv`.
- **Contours départementaux** : `dep.geojson` (gregoiredavid/france-geojson), clé `properties.code`.
- **Historique des prix** : archives annuelles 2025 et 2026 de prix-carburants (tous les relevés).
- **Communes** : INSEE Filosofi 2023 (niveau de vie médian par UC, taux de pauvreté à 60 %),
  INSEE RP 2022 (part des actifs occupés allant travailler en voiture, agrégée depuis les IRIS),
  INSEE RP logement 2023 (résidences principales avec au moins une voiture), contours communaux Etalab 2026.
  Liens et dates de téléchargement : onglet *Qualité des données*.

#### Choix statistiques
- **Médiane** plutôt que moyenne : robuste aux prix extrêmes et aux erreurs de saisie.
- **Prix invalides** (non numériques, ≤ 0,10 €/L ou ≥ 5 €/L) retirés ; **prix atypiques**
  (hors [Q1 − 3·IQR ; Q3 + 3·IQR] par carburant) conservés mais excluables.
- **Fraîcheur** : par défaut, seuls les prix mis à jour depuis 7 jours au plus sont retenus.
- **Effectif** : un département de moins de 10 stations est signalé comme fragile.
- **Corrélations** : ρ de Spearman (rangs), sans hypothèse de linéarité.

#### Limites et risques de biais
1. **Une médiane départementale n'est pas un prix communal.**
2. **Un prix affiché n'est pas le prix payé** : remises, cartes carburant, choix de station.
3. **Un taux de pauvreté communal n'identifie pas les ménages modestes automobilistes** (erreur
   écologique) : il décrit une population, pas des individus.
4. **Corrélation n'est pas causalité.**
5. **Historique reconstruit** : chaque jour, dernier prix connu de chaque station (valable 7 jours) ;
   les 7 premiers jours de 2025 sont écartés (période de mise en route). Contrôle : à la date de
   `prix.csv`, la médiane reconstruite coïncide avec celle de l'instantané.
6. **Couverture** : départements d'outre-mer absents des prix et de `dep.geojson` ; Guadeloupe,
   Guyane et Mayotte absentes de Filosofi.
7. **Décalage temporel et géographique** : Filosofi 2023 et mobilité RP 2022 (IRIS en géographie 2024,
   contours communaux 2026), prix de 2025-2026 : la situation sociale a pu évoluer depuis et les
   unités géographiques ne sont pas parfaitement comparables. Taux de pauvreté non diffusé pour de
   nombreuses petites communes; ces valeurs ne sont pas imputées.
8. **Simulations** : kilométrage et consommation sont des hypothèses explicites, pas des mesures.
9. **Indice exploratoire** : dépend des pondérations, d'où l'analyse de sensibilité.

#### Reproductibilité
Le code de calcul est dans `src/` (fonctions pures testées dans `tests/`). Import explicite des données :
`python scripts/import_datasets.py --sources communes revenus mobilite motorisation regions historique`. Lancer : `streamlit run essence.py` ;
tests : `python -m pytest`.
"""


def afficher() -> None:
    prix, stations, df = charger_prix_stations()
    ui.bandeau("Laboratoire de décision", "Indicateurs, ciblage exploratoire, qualité des données et méthodologie.")
    t1, t2, t3, t4, t5, t6 = st.tabs(["Indicateurs", "Ciblage exploratoire", "Laboratoire de scénarios",
                                      "Qualité des données", "Méthodologie & limites", "Téléchargements"])
    with t1:
        ind = _indicateurs(df)
        st.dataframe(ind, hide_index=True, width="stretch",
                     alt="Catalogue des indicateurs, unités, géographies, périodes, sources et disponibilités.")
        manquants = [s["fichier"] for k, s in SOURCES_OPTIONNELLES.items()
                     if (k == "communes_geojson" and not geojson_communes_present())
                     or (k != "communes_geojson" and charger_source(k)[0] is None)]
        if manquants:
            st.info("Fichiers attendus pour compléter l'observatoire : "
                    + ", ".join(f"`{f}`" for f in manquants), icon=":material/hourglass_empty:")
    with t2:
        _ciblage()
    with t3:
        _laboratoire_scenarios()
    with t4:
        _qualite(prix, stations)
    with t5:
        st.markdown(METHODO)
    with t6:
        st.markdown("Indicateurs départementaux pour tous les carburants (prix ≤ 7 jours, toutes routes) :")
        d = m.filtrer(df, None, 7)
        department_tables = [m.stats_departement(d[d["carburant"] == c]).assign(carburant=c)
                             for c in m.carburants_disponibles(d)]
        tous = (pd.concat(department_tables, ignore_index=True) if department_tables else
                pd.DataFrame(columns=["code_departement", "departement", "prix_median", "q1", "q3",
                                      "iqr", "prix_min", "prix_max", "nb_stations", "fiabilite",
                                      "carburant"]))
        if d.empty:
            st.info(
                "Aucun prix ne répond actuellement au filtre de fraîcheur de 7 jours. "
                "Le fichier local le plus récent est plus ancien; aucune ligne n'est exportée pour ce filtre."
            )
        ui.telecharger_csv(tous, "indicateurs_departementaux.csv", cle="dl_tous")
        ui.telecharger_csv(m.stats_carburant(d), "indicateurs_carburants.csv", cle="dl_carbs")
        ui.telecharger_csv(_indicateurs(df), "catalogue_indicateurs.csv", cle="dl_cat")

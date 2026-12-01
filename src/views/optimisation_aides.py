"""Vue de planification d'enveloppes territoriales hypothétiques."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from src import cleaning, optimization as opt, simulation as sim, ui, visualizations as viz
from src.data_loader import (charger_communes_completes, charger_geojson_communes,
                              charger_geojson_dep, charger_geojson_regions, charger_source)
from src.territories import code_region_par_commune

STRATEGIES = {
    "uniforme": "Uniforme — même enveloppe par commune",
    "revenu": "Priorité au niveau de vie le plus faible",
    "mobilite": "Priorité à la dépendance automobile",
    "vulnerabilite": "Indice exploratoire existant",
    "optimisee": "Objectif pondéré choisi",
}
COULEURS_STRATEGIES = ["#898781", "#1c5cab", "#eb6834", "#1baf7a", "#0d366b"]


def _annees(frame: pd.DataFrame | None, column: str = "annee") -> str:
    if frame is None or column not in frame:
        return "non précisé"
    years = sorted(pd.to_numeric(frame[column], errors="coerce").dropna().astype(int).unique())
    return ", ".join(str(year) for year in years) or "non précisé"


def _sous_geojson(geojson: dict, codes: set[str]) -> dict:
    features = [feature for feature in geojson.get("features", [])
                if str(feature.get("properties", {}).get("code", "")) in codes]
    return {"type": "FeatureCollection", "features": features}


def _euro(value: float, decimals: int = 0) -> str:
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",") + " €"


def _euro_compact(value: float) -> str:
    absolute = abs(float(value))
    if absolute >= 1_000_000:
        return _euro(value / 1_000_000, 1).replace(" €", " M€")
    if absolute >= 1_000:
        return _euro(value / 1_000, 1).replace(" €", " k€")
    return _euro(value)


def _format_percent(value: float, decimals: int = 1) -> str:
    return f"{value:.{decimals}f}".replace(".", ",") + " %"


def _allocation_quartiles(detail: pd.DataFrame, budget_eur: float) -> pd.DataFrame:
    d = detail.copy()
    rank = d[opt.SCORE_PERSONNALISE].rank(method="average", pct=True)
    d["quartile"] = ("Q" + np.ceil(rank * 4).clip(1, 4).astype(int).astype(str))
    grouped = (d.groupby("quartile", sort=True)
              .agg(communes=("code_insee", "size"),
                   population_reference=("population", "sum"),
                   enveloppe_eur=("allocation_optimisee_eur", "sum"))
              .reindex(["Q1", "Q2", "Q3", "Q4"]).dropna(subset=["communes"]).reset_index())
    grouped["part_budget_pct"] = (grouped["enveloppe_eur"] / budget_eur * 100
                                  if budget_eur > 0 else 0.0)
    grouped["enveloppe_pour_1000_habitants_eur"] = (
        grouped["enveloppe_eur"] / grouped["population_reference"] * 1_000
    )
    grouped["niveau_score"] = grouped["quartile"].map({
        "Q1": "Priorité la plus faible",
        "Q2": "Priorité intermédiaire basse",
        "Q3": "Priorité intermédiaire haute",
        "Q4": "Priorité la plus élevée",
    })
    return grouped


def _sensibilite(candidates: pd.DataFrame, controls: opt.AllocationControls,
                 weights: dict[str, float], baseline: dict[str, object],
                 burden_proxy_eur: pd.Series | None = None) -> pd.DataFrame:
    return opt.sensibilite_ponderations(
        candidates, controls, weights, baseline, variation=0.2,
        burden_proxy_eur=burden_proxy_eur,
    )


def afficher() -> None:
    ui.bandeau(
        "Optimisation des aides",
        "Comparer des enveloppes territoriales hypothétiques sous un budget et des règles explicites.",
    )
    st.warning(
        "**Scénario territorial, pas attribution individuelle.** Les données ne contiennent ni nombre de ménages "
        "éligibles par commune, ni aides observées. Le mode exposition applique à chaque résidence motorisée "
        "un profil d'usage hypothétique; il ne mesure ni les dépenses réelles ni les économies d'aide.",
        icon=":material/gavel:",
    )

    scenario = None
    scenario_is_new = False
    active_config = st.session_state.get("carbovision_active_scenario")
    if active_config:
        try:
            scenario = sim.fuel_scenario_from_dict(active_config)
        except (TypeError, ValueError, KeyError) as exc:
            st.warning(f"La configuration transmise par le simulateur est invalide et ne sera pas appliquée : {exc}")
        if scenario is not None:
            fingerprint = json.dumps(scenario.to_dict(), sort_keys=True, ensure_ascii=False)
            scenario_is_new = st.session_state.get("allocation_scenario_fingerprint") != fingerprint
            if scenario_is_new:
                st.session_state["allocation_budget_m"] = scenario.public_budget_eur / 1_000_000
                st.session_state["allocation_scenario_fingerprint"] = fingerprint
                if scenario.geographic_scope == "France entière":
                    st.session_state["allocation_metro_only"] = False
    if scenario is not None:
        with st.expander("Configuration transmise par le simulateur", expanded=True):
            variation = (f"+{scenario.change_value:g} %" if scenario.change_mode == "percent"
                         else f"+{scenario.change_value:g} €/L")
            geo = ("France entière" if scenario.geographic_scope == "France entière"
                   else f"{scenario.geographic_scope} {scenario.geographic_code}")
            st.markdown(
                f"**{scenario.name}** · {scenario.fuel} {variation} · "
                f"{scenario.duration_months} mois · aide hypothétique {scenario.annual_aid_eur:,.0f} €/an · "
                f"budget {scenario.public_budget_eur / 1_000_000:,.2f} M€ · {geo}"
            )
            st.caption(
                "Le budget et le périmètre transmis initialisent ce calcul territorial. Les hypothèses de prix, "
                "distance, consommation et aide restent un contexte de scénario : faute de données sur les "
                "bénéficiaires, elles ne sont pas converties en allocations individuelles ni en économies réelles."
            )
    st.session_state.setdefault("allocation_budget_m", 100.0)

    communes, problems = charger_communes_completes()
    if communes is None:
        ui.etat_attente("communes", problems)
        return

    mobility, _ = charger_source("mobilite")
    income_years = _annees(communes)
    mobility_years = _annees(mobility)
    motorization_years = _annees(communes, "annee_motorisation")

    st.subheader("1 · Objectif de priorité")
    w1, w2, w3 = st.columns(3)
    weights = {
        "taux_pauvrete": w1.slider("Taux de pauvreté", 0.0, 1.0, 0.40, 0.05,
                                   help="Pauvreté plus élevée → priorité plus élevée."),
        "revenu_median_uc": w2.slider("Niveau de vie médian (sens inverse)", 0.0, 1.0, 0.30, 0.05,
                                       help="Niveau de vie par unité de consommation plus faible → priorité plus élevée."),
        "part_voiture_travail": w3.slider("Voiture domicile-travail", 0.0, 1.0, 0.30, 0.05,
                                           help="Part plus élevée des actifs allant travailler en voiture → priorité plus élevée."),
    }
    if sum(weights.values()) <= 0:
        st.error("Donnez un poids positif à au moins un indicateur.")
        return
    weights_share = {name: value / sum(weights.values()) for name, value in weights.items()}
    st.caption(
        "Les poids sont normalisés à 100 %. Le score combine les indicateurs min-max observés; "
        "il décrit un ordre de priorité territorial exploratoire. Il ne mesure pas l'éligibilité d'un ménage."
    )

    st.subheader("2 · Communes candidates au scénario")
    g1, g2, g3, g4 = st.columns([1.0, 1.1, 1.1, 1.2])
    min_population = g1.select_slider(
        "Population minimale (personnes)", [0, 500, 1_000, 2_000, 5_000, 10_000],
        value=1_000,
        help="Les communes sous ce seuil sont exclues de cet exercice; ce n'est pas un critère légal d'éligibilité.",
    )
    threshold = g2.slider("Score minimal de priorité (0–100)", 0, 100, 60, 5)
    top_n_max = g3.slider("Maximum de communes candidates", 10, 200, 100, 10)

    scoped = communes.copy()
    scoped["population"] = pd.to_numeric(scoped["population"], errors="coerce")
    scoped = scoped[scoped["population"].ge(min_population)]
    geojson_communes = charger_geojson_communes()
    region_lookup = (code_region_par_commune(geojson_communes)
                    if geojson_communes is not None else pd.DataFrame(columns=["code_insee", "code_region"]))
    if not region_lookup.empty:
        scoped["code_insee"] = scoped["code_insee"].astype(str)
        scoped = scoped.merge(region_lookup, on="code_insee", how="left", validate="one_to_one")
    else:
        scoped["code_region"] = pd.NA
    scenario_departments: list[str] = []
    if scenario is not None and scenario.geographic_scope != "France entière":
        if scenario.geographic_scope == "Département":
            scenario_departments = [str(scenario.geographic_code)]
        else:
            if geojson_communes is not None and not region_lookup.empty:
                scenario_departments = sorted(
                    scoped.loc[scoped["code_region"].astype(str).str.zfill(2).eq(scenario.geographic_code),
                               "code_departement"].dropna().astype(str).unique()
                )
            else:
                st.warning("Les contours communaux manquent : le périmètre régional transmis ne peut pas être appliqué.")
    if scenario_is_new:
        st.session_state["allocation_departments"] = scenario_departments
        if scenario_departments and any(cleaning.classer_territoire(code) == "Outre-mer"
                                        for code in scenario_departments):
            st.session_state["allocation_metro_only"] = False
    st.session_state.setdefault("allocation_departments", [])
    st.session_state.setdefault("allocation_metro_only", True)
    metro_only = g4.toggle(
        "Métropole et Corse uniquement",
        help="Le jeu de prix de l'observatoire ne couvre pas les départements d'outre-mer.",
        key="allocation_metro_only",
    )

    if metro_only and "code_departement" in scoped:
        scoped = scoped[scoped["code_departement"].map(cleaning.classer_territoire) != "Outre-mer"]
    dep_geojson = charger_geojson_dep()
    dep_features = dep_geojson.get("features", [])
    dep_names = {str(f.get("properties", {}).get("code", "")): str(f.get("properties", {}).get("nom", ""))
                 for f in dep_features}
    departments = sorted(scoped["code_departement"].dropna().astype(str).unique())
    if scenario_is_new and scenario is not None and scenario.geographic_scope == "Département":
        st.session_state["allocation_departments"] = scenario_departments
    available_departments = set(departments)
    st.session_state["allocation_departments"] = [
        code for code in st.session_state["allocation_departments"] if code in available_departments
    ]
    selected_departments = st.multiselect(
        "Départements (vide = tous ceux du périmètre)", departments,
        format_func=lambda code: f"{code} — {dep_names.get(code, code)}",
        help="Le filtre géographique modifie aussi la population utilisée pour la normalisation min-max.",
        key="allocation_departments",
    )
    if selected_departments:
        scoped = scoped[scoped["code_departement"].astype(str).isin(selected_departments)]
    if scoped.empty:
        st.warning("Aucune commune ne correspond à ces filtres.")
        return

    scored = opt.preparer_scores(scoped, weights_share)
    complete = scored[scored["donnees_completes"] & scored[opt.SCORE_PERSONNALISE].notna()].copy()
    passing = complete[complete[opt.SCORE_PERSONNALISE] * 100 >= threshold]
    if passing.empty:
        st.warning("Aucune commune ne franchit ce seuil avec les données disponibles.")
        return
    top_n = min(top_n_max, len(passing))
    candidates = (passing.sort_values([opt.SCORE_PERSONNALISE, "code_insee"],
                                      ascending=[False, True], kind="stable")
                  .head(top_n).copy())

    coverage_cols = st.columns(4)
    coverage_cols[0].metric("Communes dans le périmètre", ui.nombre(len(scoped)))
    coverage_cols[1].metric("Avec les 3 indicateurs", ui.nombre(len(complete)),
                            help="Pauvreté, niveau de vie et part voiture observés; aucune imputation.")
    coverage_cols[2].metric("Au-dessus du seuil", ui.nombre(len(passing)))
    coverage_cols[3].metric("Retenues dans ce scénario", ui.nombre(len(candidates)))
    st.caption(
        f"Normalisation min-max calculée sur les communes du périmètre ayant les trois indicateurs complets, "
        f"avant le seuil de priorité et le top {top_n_max}. Les valeurs supprimées ou manquantes ne sont pas imputées."
    )

    with st.expander("Données et limites de couverture", expanded=False):
        st.markdown(
            f"- Niveau de vie et pauvreté : INSEE Filosofi **{income_years}**, niveau de vie médian par UC; "
            f"les taux de pauvreté supprimés restent manquants.\n"
            f"- Dépendance automobile : INSEE RP **{mobility_years}**, part des actifs occupés allant travailler en voiture; "
            "cela ne représente pas tous les déplacements.\n"
            "- Contours communaux : millésime **2026**; les millésimes et géographies des indicateurs diffèrent.\n"
            f"- Motorisation RP **{motorization_years}** : le nombre de résidences principales avec voiture sert "
            "uniquement au proxy d'exposition lorsqu'il est activé; les valeurs manquantes ne sont pas imputées. "
            "Il n'entre pas dans le score de vulnérabilité.\n"
            "- Les données communales agrégées ne décrivent pas les ménages modestes automobilistes individuellement; "
            "l'association entre variables ne prouve pas un effet causal."
        )

    use_exposure_proxy = st.toggle(
        "Utiliser l'exposition brute modélisée comme plafond et objectif",
        value=scenario is not None,
        disabled=scenario is None,
        help=("Le scénario de prix, de distance et de consommation transmis par le simulateur est appliqué "
              "uniformément aux résidences principales INSEE avec voiture. Cette exposition n'est pas un "
              "nombre de ménages éligibles ni une dépense observée."),
        key="allocation_use_exposure_proxy",
    )
    burden_proxy = None
    if scenario is None:
        st.caption("Transmettez un scénario depuis le simulateur pour activer le plafond d'exposition.")
    elif use_exposure_proxy:
        count_column = "residences_principales_avec_voiture"
        if count_column not in candidates:
            st.error("La source INSEE de motorisation ne fournit pas le décompte requis; l'optimisation est arrêtée.")
            return
        missing_exposure = candidates[count_column].isna()
        if missing_exposure.any():
            st.warning(
                f"{int(missing_exposure.sum())} commune(s) candidate(s) sans décompte de résidences motorisées "
                "sont exclues de ce mode; aucune valeur n'est imputée."
            )
            candidates = candidates.loc[~missing_exposure].copy()
        if candidates.empty:
            st.warning("Aucune commune candidate ne dispose du décompte de motorisation requis.")
            return
        try:
            burden_proxy = sim.calculer_exposition_brute_motorisee(candidates, scenario)
        except ValueError as exc:
            st.error(f"Impossible de calculer le proxy d'exposition : {exc}")
            return
        gross_scenario = sim.simuler_scenario(scenario)
        st.info(
            f"Exposition brute hypothétique par résidence motorisée : "
            f"{gross_scenario['gross_period_eur']:,.2f} € sur {scenario.duration_months} mois. "
            f"Effectif de résidences motorisées : INSEE RP **{motorization_years}**, valeur estimée et agrégée. "
            "L'application n'observe pas le kilométrage, le véhicule, "
            "le revenu ni l'éligibilité des ménages concernés. L'aide individuelle du simulateur n'est pas "
            "déduite de ce plafond brut.",
            icon=":material/info:",
        )

    st.subheader("3 · Règles budgétaires du scénario")
    b1, b2, b3, b4 = st.columns(4)
    budget_m = b1.slider("Budget total (M€)", min_value=0.0, max_value=10_000.0,
                         step=1.0, key="allocation_budget_m",
                         help="Budget hypothétique; transmis depuis le simulateur s'il y a lieu; il ne correspond pas à une loi de finances.")
    cap_label = ("Plafond par résident sur la période (€)" if scenario is not None
                 else "Plafond territorial par résident (€)")
    per_resident_cap = b2.slider(
        cap_label, 0, 500, 100, 10,
        help="Capacité territoriale hypothétique basée sur la population, sur l’horizon retenu. "
             "Ce montant n'est pas une aide individuelle.",
    )
    max_share = b3.slider("Part maximale du budget par commune (%)", 1, 100, 5, 1)
    minimum_grant = b4.slider(
        "Plancher par commune candidate (€)", 0, 100_000, 0, 1_000,
        help="Garantie territoriale facultative. Son cumul doit rester compatible avec le budget et chaque plafond.",
    )
    regional_codes_available = (
        "code_region" in candidates and candidates["code_region"].notna().all()
        and candidates["code_region"].astype(str).str.strip().ne("").all()
    )
    if not regional_codes_available:
        st.session_state.pop("allocation_region_share_pct", None)
    regional_share_pct = st.slider(
        "Part maximale du budget par région (%)", 1, 100, 100, 1,
        key="allocation_region_share_pct",
        disabled=not regional_codes_available,
        help=("Plafond appliqué à chaque région représentée parmi les communes candidates. "
              "Les cinq stratégies respectent le même plafond; un plafond peut laisser un reliquat. "
              "Il s'agit d'une règle de répartition choisie, pas d'une mesure d'équité sociale."),
    )
    if not regional_codes_available:
        st.caption("Les contours communaux ne fournissent pas un code régional complet : le garde-fou régional est indisponible.")
    controls = opt.AllocationControls(
        budget_eur=float(budget_m * 1_000_000),
        plafond_eur_par_resident=float(per_resident_cap),
        part_max_budget=float(max_share / 100),
        plancher_eur=float(minimum_grant),
        part_max_budget_region=float(regional_share_pct / 100),
    )

    try:
        result = opt.comparer_allocations(
            candidates, controls, candidates[opt.SCORE_PERSONNALISE], burden_proxy_eur=burden_proxy
        )
    except opt.AllocationInfeasibleError as exc:
        st.error(f"**Scénario infaisable.** {exc}")
        st.info("Augmentez le budget, réduisez le plancher, ou ajustez les plafonds territoriaux et le plafond régional.")
        return
    except ValueError as exc:
        st.error(f"Impossible de calculer ce scénario : {exc}")
        return

    if not all(result[key] for key in (
        "controle_budget_ok", "controle_plafonds_ok", "controle_planchers_ok",
        "controle_regions_ok", "controle_reconciliation_ok",
    )):
        st.error("Le contrôle indépendant des contraintes a échoué; aucun résultat n'est présenté.")
        return

    st.subheader("4 · Résultat de répartition")
    kpis_main = st.columns(3)
    kpis_main[0].metric(
        "Budget total", _euro_compact(result["budget_eur"]),
        help=f"Budget hypothétique exact : {_euro(result['budget_eur'])}. Il ne correspond pas à une loi de finances.",
    )
    kpis_main[1].metric(
        "Enveloppes allouées", _euro_compact(result["alloue_eur"]),
        help=f"Montant exact alloué : {_euro(result['alloue_eur'])}.",
    )
    kpis_main[2].metric(
        "Reliquat", _euro_compact(result["reste_eur"]),
        help=(f"Montant exact non alloué : {_euro(result['reste_eur'])}. Le modèle laisse le reliquat "
              "disponible quand les plafonds de capacité sont atteints."),
    )
    optimized_comparison = result["comparaison"].set_index("strategie").loc["optimisee"]
    kpis_secondary = st.columns(2)
    kpis_secondary[0].metric("Communes candidates", ui.nombre(len(candidates)))
    objective_label = "Bénéfice proxy atteint" if burden_proxy is not None else "Objectif réalisé"
    objective_help = ("Part du maximum théorique de Σ priorité × enveloppe couverte par le proxy brut. "
                      "Ce pourcentage n'est pas une baisse observée des dépenses." if burden_proxy is not None
                      else "Part de l'utilité concave maximale théorique sous les plafonds territoriaux.")
    kpis_secondary[1].metric(
        objective_label, _format_percent(optimized_comparison["part_objectif_pct"]), help=objective_help
    )
    st.success("Statut du calcul : optimal — solution déterministe, budget et plafonds contrôlés après arrondi.")

    if burden_proxy is not None:
        st.markdown(
            "**Objectif mathématique du mode exposition.** Pour chaque commune *i*, "
            "*Bᵢ = résidences principales avec voiture × kilomètres annuels × consommation/100 × hausse €/L × durée/12*. "
            "Le calcul maximise *Σ sᵢ min(xᵢ, Bᵢ)*, où *sᵢ* est la priorité territoriale 0–1, sous "
            "*Σxᵢ ≤ budget*, *plancherᵢ ≤ xᵢ ≤ min(plafond population, part maximale du budget, Bᵢ)*, "
            "et *Σᵢ∈r xᵢ ≤ budget × plafond régional* lorsqu'il est activé. "
            "Le terme pondéré mesure un proxy d'enveloppe couvrant l'exposition brute simulée; ce n'est pas une "
            "réduction observée des dépenses des ménages."
        )
        ui.note(
            "La solution linéaire déterministe affecte d'abord les enveloppes aux priorités les plus élevées; "
            "les communes de même priorité sont départagées par un partage égal sous plafond. Les centimes sont "
            "réconciliés. Le plafond de concentration par commune reste une règle d'équité territoriale choisie, "
            "pas une garantie d'équité entre ménages."
        )
    else:
        st.markdown(
            "**Objectif mathématique de référence.** Pour chaque commune *i*, l'enveloppe *xᵢ* maximise "
            "*U = Σ sᵢ Cᵢ ln(1 + xᵢ/Cᵢ)*, où *sᵢ* est le score de priorité 0–1 et *Cᵢ* son plafond territorial. "
            "La fonction concave favorise les priorités tout en réduisant la concentration marginale. "
            "Contraintes : *Σxᵢ ≤ budget*, *plancherᵢ ≤ xᵢ ≤ min(populationᵢ × plafond/résident, budget × part maximale)*, "
            "et *Σᵢ∈r xᵢ ≤ budget × plafond régional* lorsqu'il est activé."
        )
        ui.note(
            "La solution est calculée par water-filling déterministe à partir des conditions KKT de cet objectif concave, "
            "puis arrondie au centime avec réconciliation. Le pourcentage présenté compare l'utilité modélisée à "
            "l'utilité maximale si tous les plafonds territoriaux étaient remplis; ce n'est pas une baisse de charge réelle."
        )

    comparison = result["comparaison"].copy()
    strategy_labels = dict(STRATEGIES)
    if burden_proxy is not None:
        strategy_labels["optimisee"] = "Priorité optimale au proxy"
    comparison["strategie_fr"] = comparison["strategie"].map(strategy_labels)
    comparison = comparison.set_index("strategie").loc[list(STRATEGIES)].reset_index()
    chart = px.bar(
        comparison, x="part_objectif_pct", y="strategie_fr", orientation="h",
        text="part_objectif_pct",
        color="strategie_fr", color_discrete_sequence=COULEURS_STRATEGIES,
        labels={"part_objectif_pct": ("Part du bénéfice pondéré maximal (%)" if burden_proxy is not None
                                       else "Part de l'objectif pondéré maximal (%)"),
                "strategie_fr": "Stratégie"},
        hover_data={"part_objectif_pct": ":.1f", "allocation_eur": ":,.0f",
                    "reste_budget_eur": ":,.0f", "communes_financees": True},
    )
    chart.update_traces(texttemplate="%{text:.1f} %", textposition="outside", cliponaxis=False)
    chart.update_layout(showlegend=False, xaxis=dict(range=[0, 108]), yaxis=dict(autorange="reversed"))
    chart.update_xaxes(title=("Bénéfice pondéré du proxy atteint (% du maximum théorique)"
                              if burden_proxy is not None
                              else "Objectif de répartition atteint (% du maximum théorique)"))

    detail = result["detail"].merge(
        candidates[["code_insee", opt.SCORE_PERSONNALISE]],
        on="code_insee", how="left", validate="one_to_one",
        suffixes=("", "_candidate"),
    )
    if f"{opt.SCORE_PERSONNALISE}_candidate" in detail:
        detail[opt.SCORE_PERSONNALISE] = detail[f"{opt.SCORE_PERSONNALISE}_candidate"]
        detail = detail.drop(columns=[f"{opt.SCORE_PERSONNALISE}_candidate"])

    fairness = result["comparaison"].set_index("strategie").loc["optimisee"]
    f1, f2, f3, f4, f5 = st.columns(5)
    f1.metric("Communes avec une enveloppe", f"{int(fairness['communes_financees'])} / {len(candidates)}")
    f2.metric("Part maximale constatée", _format_percent(fairness["part_max_budget_observee"] * 100))
    f3.metric("Gini des enveloppes communales", f"{result['gini_enveloppes_communales']:.3f}".replace(".", ","))
    f4.metric("Capacité territoriale totale", _euro(result["capacite_totale_eur"]))
    f5.metric("Part maximale d'une région",
              _format_percent(float(fairness["part_region_max_budget_observee"]) * 100))
    ui.note(
        "Le Gini décrit la concentration des enveloppes entre communes candidates, sans pondération par bénéficiaires. "
        "Le plafond et le plancher sont les règles d'équité paramétrées; aucun indicateur ne valide une équité individuelle."
    )

    left, right = st.columns([1.1, 1])
    with left:
        st.markdown("#### Comparaison des stratégies")
        st.plotly_chart(chart, width="stretch",
                        alt="Comparaison des enveloppes territoriales entre les stratégies d’allocation et leur objectif pondéré.")
        compare_display = comparison[["strategie_fr", "allocation_eur", "reste_budget_eur",
                                     "part_objectif_pct", "communes_financees",
                                     "gini_enveloppes_communales"]].rename(columns={
            "strategie_fr": "Stratégie",
            "allocation_eur": "Alloué (€)",
            "reste_budget_eur": "Reliquat (€)",
            "part_objectif_pct": ("Bénéfice proxy (%)" if burden_proxy is not None
                                   else "Objectif pondéré (%)"),
            "communes_financees": "Communes financées",
            "gini_enveloppes_communales": "Gini communal",
        })
        st.dataframe(compare_display, hide_index=True, width="stretch", height=225,
                     alt="Tableau comparatif des budgets alloués, reliquats, objectifs et concentrations par stratégie.",
                     column_config={
                         "Alloué (€)": st.column_config.NumberColumn(format="%.0f"),
                         "Reliquat (€)": st.column_config.NumberColumn(format="%.0f"),
                         ("Bénéfice proxy (%)" if burden_proxy is not None else "Objectif pondéré (%)"):
                             st.column_config.NumberColumn(format="%.1f"),
                         "Gini communal": st.column_config.NumberColumn(format="%.3f"),
                     })
    with right:
        st.markdown("#### Carte des enveloppes proposées")
        geojson = geojson_communes
        if geojson is None:
            ui.etat_attente("communes_geojson")
        else:
            geo_codes = {str(f.get("properties", {}).get("code", "")) for f in geojson.get("features", [])}
            map_rows = detail[detail["code_insee"].astype(str).isin(geo_codes)].copy()
            missing_shapes = len(detail) - len(map_rows)
            if map_rows.empty:
                st.warning("Aucun contour communal n'est apparié aux communes candidates.")
            else:
                map_geojson = _sous_geojson(geojson, set(map_rows["code_insee"].astype(str)))
                st.plotly_chart(
                    viz.carte_allocations_communes(map_rows, map_geojson, dep_geojson),
                    width="stretch",
                    alt="Carte des enveloppes territoriales proposées aux communes candidates.",
                )
                ui.note(
                    f"Contours appariés : {len(map_rows)} / {len(detail)} communes candidates. "
                    f"{missing_shapes} commune(s) sans géométrie ne sont pas dessinées. "
                    "Fond local avec limites départementales, sans tuiles cartographiques externes."
                )

    regional_detail = result["regional_detail"]
    if not regional_detail.empty:
        st.subheader("Contrôle des enveloppes par région")
        region_geojson = charger_geojson_regions()
        region_names = {
            str(feature.get("properties", {}).get("code", "")).zfill(2):
            str(feature.get("properties", {}).get("nom", ""))
            for feature in (region_geojson or {}).get("features", [])
        }
        regional_display = regional_detail.copy()
        regional_display["nom_region"] = regional_display["code_region"].map(
            lambda code: region_names.get(str(code).zfill(2), f"Région {code}")
        )
        regional_display = regional_display[[
            "code_region", "nom_region", "communes_candidates", "population_reference",
            "enveloppe_optimisee_eur", "part_budget_pct", "plafond_region_eur", "respect_plafond",
        ]].rename(columns={
            "code_region": "Code région",
            "nom_region": "Région",
            "communes_candidates": "Communes candidates",
            "population_reference": "Population de référence",
            "enveloppe_optimisee_eur": "Enveloppe optimisée (€)",
            "part_budget_pct": "Part du budget (%)",
            "plafond_region_eur": "Plafond régional (€)",
            "respect_plafond": "Plafond respecté",
        })
        st.dataframe(regional_display, hide_index=True, width="stretch",
                     alt="Enveloppes territoriales agrégées par code régional et contrôle du plafond commun.",
                     column_config={
            "Population de référence": st.column_config.NumberColumn(format="%.0f"),
            "Enveloppe optimisée (€)": st.column_config.NumberColumn(format="%.0f"),
            "Part du budget (%)": st.column_config.NumberColumn(format="%.1f"),
            "Plafond régional (€)": st.column_config.NumberColumn(format="%.0f"),
        })
        ui.note(
            "Les montants régionaux additionnent les enveloppes communales candidates; la population sert de dénominateur descriptif. "
            "Les contours 2026 définissent les codes. Un plafond uniforme peut limiter une allocation prioritaire; "
            "il ne démontre pas une équité entre personnes."
        )

    st.markdown("#### Répartition par quartile du score prioritaire")
    quartiles = _allocation_quartiles(detail, result["budget_eur"])
    quartile_display = quartiles[["quartile", "niveau_score", "communes", "population_reference",
                                  "enveloppe_eur", "part_budget_pct", "enveloppe_pour_1000_habitants_eur"]].rename(columns={
        "quartile": "Quartile",
        "niveau_score": "Priorité territoriale",
        "communes": "Communes candidates",
        "population_reference": "Population de référence",
        "enveloppe_eur": "Enveloppe totale (€)",
        "part_budget_pct": "Part du budget (%)",
        "enveloppe_pour_1000_habitants_eur": "Enveloppe / 1 000 habitants (€)",
    })
    st.dataframe(quartile_display, hide_index=True, width="stretch",
                 alt="Répartition de l’enveloppe entre quartiles de priorité territoriale.", column_config={
        "Population de référence": st.column_config.NumberColumn(format="%.0f"),
        "Enveloppe totale (€)": st.column_config.NumberColumn(format="%.0f"),
        "Part du budget (%)": st.column_config.NumberColumn(format="%.1f"),
        "Enveloppe / 1 000 habitants (€)": st.column_config.NumberColumn(format="%.2f"),
    })
    ui.note("Les habitants servent uniquement de dénominateur descriptif à une enveloppe communale; ils ne représentent pas des bénéficiaires éligibles.")

    with st.expander("Sensibilité aux pondérations (±20 %)", expanded=False):
        sensitivity_records: list[dict[str, object]] = []
        try:
            sensitivity = _sensibilite(candidates, controls, weights_share, result, burden_proxy)
        except (ValueError, opt.AllocationInfeasibleError) as exc:
            st.error(f"Analyse de sensibilité indisponible : {exc}")
        else:
            sensitivity_records = sensitivity.to_dict(orient="records")
            if sensitivity.empty:
                st.info("Aucun poids positif à faire varier.")
            else:
                sensitivity_display = sensitivity.rename(columns={
                    "indicateur": "Indicateur modifié",
                    "variation_poids": "Variation du poids",
                    "part_budget_redistribuee_pct": "Budget redistribué (%)",
                    "communes_allocation_modifiee_pct": "Communes modifiées (%)",
                    "part_top10_conservee": "Part du top 10 conservée",
                })
                st.dataframe(sensitivity_display, hide_index=True, width="stretch",
                             alt="Sensibilité des allocations territoriales quand chaque poids varie de plus ou moins vingt pour cent.",
                             column_config={
                    "Budget redistribué (%)": st.column_config.NumberColumn(format="%.1f"),
                    "Communes modifiées (%)": st.column_config.NumberColumn(format="%.1f"),
                    "Part du top 10 conservée": st.column_config.NumberColumn(format="percent"),
                })
                ui.note("Le même ensemble de communes et les mêmes bornes min-max sont conservés; seule la pondération indiquée varie.")

    strategy_records = comparison[[
        "strategie", "strategie_fr", "allocation_eur", "reste_budget_eur",
        "part_objectif_pct", "communes_financees", "gini_enveloppes_communales",
    ]].to_dict(orient="records")
    st.session_state["carbovision_allocation_result"] = {
        "scenario": scenario.to_dict() if scenario else None,
        "budget_eur": float(result["budget_eur"]),
        "alloue_eur": float(result["alloue_eur"]),
        "reste_eur": float(result["reste_eur"]),
        "communes_candidates": int(len(candidates)),
        "communes_completes": int(len(complete)),
        "communes_au_dessus_seuil": int(len(passing)),
        "communes_financees": int(fairness["communes_financees"]),
        "part_max_observee": float(fairness["part_max_budget_observee"]),
        "part_region_max_observee": float(fairness["part_region_max_budget_observee"]),
        "plafond_budget_region": float(result["part_max_budget_region"]),
        "gini": float(result["gini_enveloppes_communales"]),
        "capacite_totale_eur": float(result["capacite_totale_eur"]),
        "sensitivity": sensitivity_records,
        "strategies": strategy_records,
        "poids_normalises": {key: float(value) for key, value in weights_share.items()},
        "objectif": ("Maximiser Σ s_i min(x_i, B_i), B_i étant l'exposition brute motorisée simulée; "
                     "enveloppe pondérée proxy, pas une baisse de charge observée."
                     if burden_proxy is not None else
                     "Maximiser la somme s_i C_i ln(1 + x_i/C_i) sous budget, planchers et plafonds territoriaux."),
        "objectif_type": str(result["objectif_type"]),
        "exposition_brute_modelee_eur_total": (
            float(burden_proxy.sum()) if burden_proxy is not None else None
        ),
        "regles": {
            "population_minimale": int(min_population),
            "score_minimum_0_100": int(threshold),
            "maximum_communes": int(top_n_max),
            "metropole_corse_uniquement": bool(metro_only),
            "departements": [str(code) for code in selected_departments],
            "plafond_eur_par_resident": float(per_resident_cap),
            "part_max_budget_par_commune": float(max_share / 100),
            "part_max_budget_par_region": float(regional_share_pct / 100),
            "plancher_eur_par_commune": float(minimum_grant),
            "plafond_exposition_active": burden_proxy is not None,
            "kilometres_annuels_scenario": float(scenario.annual_distance_km) if burden_proxy is not None else None,
            "consommation_l_100km_scenario": float(scenario.consumption_l_100km) if burden_proxy is not None else None,
            "hausse_eur_litre_scenario": float(sim.simuler_scenario(scenario)["increase_eur_litre"])
            if burden_proxy is not None else None,
            "duree_mois_scenario": int(scenario.duration_months) if burden_proxy is not None else None,
        },
        "controle_budget_ok": bool(result["controle_budget_ok"]),
        "controle_plafonds_ok": bool(result["controle_plafonds_ok"]),
        "controle_planchers_ok": bool(result["controle_planchers_ok"]),
        "controle_reconciliation_ok": bool(result["controle_reconciliation_ok"]),
    }

    st.subheader("5 · Rechercher et comparer une commune candidate")
    search = st.text_input("Nom ou code INSEE", placeholder="ex. 2A004 ou Ajaccio", key="alloc_search")
    choices = candidates.copy()
    if search.strip():
        query = search.strip()
        choices = choices[
            choices["code_insee"].astype(str).str.startswith(query.upper())
            | choices["nom_commune"].astype(str).str.contains(query, case=False, na=False, regex=False)
        ]
    if choices.empty:
        st.info("Aucune commune candidate ne correspond à cette recherche.")
    else:
        code = st.selectbox(
            "Commune à examiner", choices["code_insee"].astype(str).tolist(),
            format_func=lambda value: f"{choices.loc[choices['code_insee'].astype(str).eq(value), 'nom_commune'].iloc[0]} ({value})",
            key="alloc_commune",
        )
        row = detail.loc[detail["code_insee"].astype(str).eq(code)].iloc[0]
        p1, p2, p3, p4 = st.columns(4)
        p1.metric("Score de priorité", f"{row[opt.SCORE_PERSONNALISE] * 100:.1f}/100".replace(".", ","))
        p2.metric("Enveloppe optimisée", _euro(row["allocation_optimisee_eur"]))
        p3.metric("Plafond territorial", _euro(row["plafond_territorial_eur"]))
        p4.metric("Enveloppe par résident", _euro(row["allocation_par_resident_eur"], 2))
        st.caption(
            f"Population de référence : {ui.nombre(row['population'])} personnes. "
            "Ces chiffres décrivent un scénario à la maille communale; ils ne caractérisent pas les ménages de la commune."
        )

    st.subheader("6 · Export reproductible")
    csv_export = detail.copy()
    csv_export["budget_scenario_eur"] = result["budget_eur"]
    csv_export["plafond_eur_par_resident"] = controls.plafond_eur_par_resident
    csv_export["part_max_budget_par_commune"] = controls.part_max_budget
    csv_export["part_max_budget_par_region"] = controls.part_max_budget_region
    csv_export["plancher_eur_par_commune"] = controls.plancher_eur
    for indicator, weight in weights_share.items():
        csv_export[f"poids_{indicator}"] = weight
    csv_export["millésime_revenus"] = income_years
    csv_export["millésime_mobilite"] = mobility_years
    ui.telecharger_csv(csv_export, "allocation_territoriale_scenario.csv", "Télécharger les allocations (CSV)", cle="dl_allocation")

    if burden_proxy is not None:
        allocation_formulation = {
            "objectif": "max sum_i score_i * min(allocation_i, exposure_proxy_i)",
            "contraintes": [
                "sum allocations <= budget",
                "allocation_i >= floor_i",
                "allocation_i <= min(population_capacity_i, commune_budget_share_cap_i, exposure_proxy_i)",
                "sum(allocation_i for i in region r) <= budget * regional_budget_share_cap",
            ],
            "interpretation": (
                "Weighted envelope coverage of gross scenario exposure proxy; not observed household spending, "
                "avoided cost, or beneficiary eligibility."
            ),
        }
    else:
        allocation_formulation = {
            "objectif": "max sum_i score_i * capacity_i * ln(1 + allocation_i / capacity_i)",
            "contraintes": [
                "sum allocations <= budget",
                "allocation_i >= floor_i",
                "allocation_i <= min(population_capacity_i, commune_budget_share_cap_i)",
                "sum(allocation_i for i in region r) <= budget * regional_budget_share_cap",
            ],
            "interpretation": (
                "Concave utility of a hypothetical territorial-envelope scenario; not observed household relief "
                "or recipient eligibility."
            ),
        }

    payload = {
        "modele": result["modele"],
        "objectif_type": result["objectif_type"],
        "unite": ("enveloppe territoriale communale sur la période du scénario" if scenario is not None
                  else "enveloppe territoriale communale hypothétique, horizon non spécifié"),
        "hypotheses": {
            "budget_eur": result["budget_eur"],
            "plafond_eur_par_resident": controls.plafond_eur_par_resident,
            "horizon_mois": scenario.duration_months if scenario is not None else None,
            "scenario": scenario.to_dict() if scenario is not None else None,
            "part_maximale_budget_par_commune": controls.part_max_budget,
            "part_maximale_budget_par_region": controls.part_max_budget_region,
            "plancher_eur_par_commune": controls.plancher_eur,
            "population_minimale": int(min_population),
            "score_minimum_0_100": int(threshold),
            "nombre_maximum_communes": int(top_n_max),
            "perimetre_metropole_corse_uniquement": bool(metro_only),
            "departements": selected_departments,
            "poids_normalises": weights_share,
        },
        "donnees": {
            "revenus_pauvrete": f"INSEE Filosofi {income_years}",
            "mobilite": f"INSEE RP {mobility_years}, part voiture domicile-travail",
            "contours": "Communes 2026",
            "missingness": "Complete cases for the three active indicators; no imputation.",
            "codes_communes_candidates": candidates["code_insee"].astype(str).tolist(),
        },
        "formulation": allocation_formulation,
        "comparaison_strategies": json.loads(result["comparaison"].to_json(orient="records")),
        "resultats_regions": json.loads(result["regional_detail"].to_json(orient="records")),
        "resultats_communes": json.loads(detail.to_json(orient="records")),
    }
    st.download_button(
        "Télécharger la configuration et les résultats (JSON)",
        data=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name="configuration_allocation_territoriale.json",
        mime="application/json",
        icon=":material/data_object:",
        key="dl_allocation_json",
        on_click="ignore",
    )

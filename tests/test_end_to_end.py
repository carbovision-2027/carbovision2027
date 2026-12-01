"""Data-backed integration of the mandatory local decision flow."""
import pandas as pd

from src import cleaning, copilot, metrics, optimization as opt, pdf_report, simulation
from src.data_loader import (charger_communes_completes, charger_geojson_communes,
                             charger_prix_stations)
from src.territories import POIDS_VULNERABILITE_PAR_DEFAUT, score_territoires


def test_national_crisis_scenario_reaches_copilot_and_pdf_report():
    communes, issues = charger_communes_completes()
    assert communes is not None, issues
    _, _, price_data = charger_prix_stations()
    gasoil_prices = metrics.filtrer(price_data, "Gazole", anciennete_max=None)
    baseline = metrics.mediane_nationale(gasoil_prices)
    assert pd.notna(baseline) and baseline > 0

    scenario = simulation.FuelShockScenario(
        name="Démo nationale — choc sévère", fuel="Gazole",
        baseline_price_eur_litre=baseline, change_mode="percent", change_value=30,
        annual_distance_km=12_000, consumption_l_100km=6.5, duration_months=12,
        annual_aid_eur=0, annual_income_eur=24_000,
        geographic_scope="France entière", geographic_code=None,
        public_budget_eur=100_000_000,
    )
    scenario_result = simulation.simuler_scenario(scenario)
    assert scenario_result["gross_period_eur"] > 0

    geojson = charger_geojson_communes() or {"type": "FeatureCollection", "features": []}
    territory_scores = score_territoires(communes, geojson, POIDS_VULNERABILITE_PAR_DEFAUT)
    selected = territory_scores.loc[territory_scores["score_vulnerabilite"].notna()].sort_values(
        ["score_vulnerabilite", "code_insee"], ascending=[False, True], kind="stable").iloc[0]
    commune_profile = copilot.executer_outil(
        "commune_profile", {"code_insee": str(selected["code_insee"])}
    )
    assert commune_profile["found"] is True
    assert commune_profile["score"] is not None

    weights = {"taux_pauvrete": 0.4, "revenu_median_uc": 0.3,
               "part_voiture_travail": 0.3}
    scoped = communes.copy()
    scoped["population"] = pd.to_numeric(scoped["population"], errors="coerce")
    scoped = scoped[scoped["population"].ge(1_000)]
    scoped = scoped[scoped["code_departement"].map(cleaning.classer_territoire) != "Outre-mer"]
    scored = opt.preparer_scores(scoped, weights)
    complete = scored[scored["donnees_completes"] & scored[opt.SCORE_PERSONNALISE].notna()]
    passing = complete[complete[opt.SCORE_PERSONNALISE] * 100 >= 60]
    candidates = (passing.sort_values([opt.SCORE_PERSONNALISE, "code_insee"],
                                     ascending=[False, True], kind="stable")
                 .head(100).copy())
    assert not candidates.empty

    controls = opt.AllocationControls(
        budget_eur=100_000_000, plafond_eur_par_resident=100,
        part_max_budget=0.05, plancher_eur=0,
    )
    burden_proxy = simulation.calculer_exposition_brute_motorisee(candidates, scenario)
    allocation = opt.comparer_allocations(
        candidates, controls, candidates[opt.SCORE_PERSONNALISE], burden_proxy_eur=burden_proxy
    )
    assert allocation["objectif_type"] == "benefice_pondere_exposition_proxy"
    assert allocation["controle_budget_ok"]
    assert allocation["controle_plafonds_ok"]
    assert allocation["controle_reconciliation_ok"]
    assert allocation["alloue_eur"] + allocation["reste_eur"] == controls.budget_eur
    sensitivity = opt.sensibilite_ponderations(
        candidates, controls, {key: value / sum(weights.values()) for key, value in weights.items()},
        allocation, variation=0.2, burden_proxy_eur=burden_proxy,
    )
    optimized = allocation["comparaison"].set_index("strategie").loc["optimisee"]
    allocation_result = {
        "budget_eur": float(allocation["budget_eur"]),
        "alloue_eur": float(allocation["alloue_eur"]),
        "reste_eur": float(allocation["reste_eur"]),
        "communes_candidates": int(len(candidates)),
        "communes_financees": int(optimized["communes_financees"]),
        "part_max_observee": float(optimized["part_max_budget_observee"]),
        "gini": float(allocation["gini_enveloppes_communales"]),
        "capacite_totale_eur": float(allocation["capacite_totale_eur"]),
        "objectif_type": allocation["objectif_type"],
        "exposition_brute_modelee_eur_total": float(burden_proxy.sum()),
        "strategies": allocation["comparaison"].to_dict(orient="records"),
        "sensitivity": sensitivity.to_dict(orient="records"),
    }
    context = {
        "active_scenario": scenario.to_dict(),
        "selected_commune": {
            "code_insee": commune_profile["code_insee"],
            "nom_commune": commune_profile["commune"],
            "score_vulnerabilite": commune_profile["score"],
            "classement": commune_profile["classification"],
            "rang": commune_profile["rank"],
            "communes_reference": commune_profile["scored_communes_reference"],
            "indicateurs": {
                key: {"valeur": item["value"], "poids_pct": item["weight_pct"],
                      "contribution_points": item["contribution_points"]}
                for key, item in commune_profile["indicators"].items()
            },
        },
        "allocation_result": allocation_result,
    }

    assistant_reply = copilot.repondre("résumer le scénario actif", context)
    allocation_reply = copilot.repondre("expliquer le budget et l'équité", context)
    assert assistant_reply["tool"] == "active_scenario"
    assert assistant_reply["result"]["calculation"]["gross_period_eur"] == scenario_result["gross_period_eur"]
    assert allocation_reply["tool"] == "allocation_summary"
    assert allocation_reply["result"]["sensitivity"]
    assert "exposition_i" in allocation_reply["message"]
    assert "nombre de ménages éligibles" in allocation_reply["message"]

    report = pdf_report.generer_rapport_decision(context)
    assert report.startswith(b"%PDF-")
    assert report.rstrip().endswith(b"%%EOF")
    assert len(report) > 4_000

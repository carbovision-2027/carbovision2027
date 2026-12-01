import math

import pandas as pd
import pytest

from src import optimization as opt


@pytest.fixture
def communes():
    return pd.DataFrame({
        "code_insee": ["00001", "2A002", "75056"],
        "nom_commune": ["Commune A", "Commune B", "Commune C"],
        "population": [1_000, 1_000, 2_000],
        "taux_pauvrete": [20.0, 10.0, 30.0],
        "revenu_median_uc": [20_000.0, 30_000.0, 10_000.0],
        "part_voiture_travail": [80.0, 60.0, 90.0],
    })


@pytest.fixture
def controls():
    return opt.AllocationControls(
        budget_eur=10_000,
        plafond_eur_par_resident=10,
        part_max_budget=1,
        plancher_eur=0,
    )


def test_score_directions_bounds_and_custom_weights(communes):
    scores = opt.preparer_scores(communes, {
        "taux_pauvrete": 0.4,
        "revenu_median_uc": 0.3,
        "part_voiture_travail": 0.3,
    })

    assert scores.loc[0, opt.SCORE_REVENUS] == pytest.approx(0.5)
    assert scores.loc[0, opt.SCORE_MOBILITE] == pytest.approx(2 / 3)
    assert scores.loc[2, opt.SCORE_PERSONNALISE] == pytest.approx(1.0)
    assert scores[[opt.SCORE_REVENUS, opt.SCORE_MOBILITE,
                   opt.SCORE_VULNERABILITE, opt.SCORE_PERSONNALISE]].min().min() >= 0
    assert scores[[opt.SCORE_REVENUS, opt.SCORE_MOBILITE,
                   opt.SCORE_VULNERABILITE, opt.SCORE_PERSONNALISE]].max().max() <= 1


def test_missing_indicators_stay_missing(communes):
    communes.loc[1, "taux_pauvrete"] = float("nan")
    scores = opt.preparer_scores(communes, {"taux_pauvrete": 1.0})

    assert not scores.loc[1, "donnees_completes"]
    assert pd.isna(scores.loc[1, opt.SCORE_VULNERABILITE])
    assert pd.isna(scores.loc[1, opt.SCORE_PERSONNALISE])


def test_weighted_solution_prioritizes_need_and_conserves_budget(communes, controls):
    scores = opt.preparer_scores(communes, {
        "taux_pauvrete": 0.4,
        "revenu_median_uc": 0.3,
        "part_voiture_travail": 0.3,
    })
    result = opt.comparer_allocations(scores, controls, scores[opt.SCORE_PERSONNALISE])
    allocations = result["detail"].set_index("code_insee")["allocation_optimisee_eur"]

    assert result["status"] == "optimal"
    assert result["alloue_eur"] <= controls.budget_eur
    assert result["alloue_eur"] + result["reste_eur"] == pytest.approx(controls.budget_eur)
    assert allocations["00001"] > allocations["2A002"]
    assert result["controle_budget_ok"]
    assert result["controle_plafonds_ok"]
    assert result["controle_planchers_ok"]
    assert result["controle_reconciliation_ok"]


def test_equal_priorities_and_equal_caps_allocate_equally():
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002"],
        "nom_commune": ["A", "B"],
        "population": [1_000, 1_000],
        opt.SCORE_REVENUS: [0.5, 0.5],
        opt.SCORE_MOBILITE: [0.5, 0.5],
        opt.SCORE_VULNERABILITE: [0.5, 0.5],
    })
    controls = opt.AllocationControls(1_000, 2, 1, 0)
    result = opt.comparer_allocations(candidates, controls, pd.Series([0.5, 0.5]))
    allocations = result["detail"]["allocation_optimisee_eur"].tolist()

    assert allocations == [500.0, 500.0]


def test_unspent_budget_when_all_capacities_are_exhausted(communes):
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002"],
        "nom_commune": ["A", "B"],
        "population": [100, 100],
        opt.SCORE_REVENUS: [0.5, 0.5],
        opt.SCORE_MOBILITE: [0.5, 0.5],
        opt.SCORE_VULNERABILITE: [0.5, 0.5],
    })
    controls = opt.AllocationControls(1_000, 1, 1, 0)
    result = opt.comparer_allocations(candidates, controls, pd.Series([0.5, 0.5]))

    assert result["alloue_eur"] == 200
    assert result["reste_eur"] == 800
    assert result["capacite_totale_eur"] == 200


def test_budget_share_is_a_hard_cap():
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002"],
        "nom_commune": ["A", "B"],
        "population": [10_000, 10_000],
        opt.SCORE_REVENUS: [1.0, 1.0],
        opt.SCORE_MOBILITE: [1.0, 1.0],
        opt.SCORE_VULNERABILITE: [1.0, 1.0],
    })
    controls = opt.AllocationControls(1_000, 100, 0.3, 0)
    result = opt.comparer_allocations(candidates, controls, pd.Series([1.0, 1.0]))

    assert result["alloue_eur"] == 600
    assert result["reste_eur"] == 400
    assert result["detail"]["allocation_optimisee_eur"].max() <= 300


def test_infeasible_minimum_floor_is_reported():
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002"],
        "nom_commune": ["A", "B"],
        "population": [1_000, 1_000],
        opt.SCORE_REVENUS: [0.5, 0.5],
        opt.SCORE_MOBILITE: [0.5, 0.5],
        opt.SCORE_VULNERABILITE: [0.5, 0.5],
    })
    controls = opt.AllocationControls(300, 1_000, 1, 200)

    with pytest.raises(opt.AllocationInfeasibleError, match="plancher total"):
        opt.comparer_allocations(candidates, controls, pd.Series([0.5, 0.5]))


def test_floor_above_one_territory_cap_is_infeasible():
    candidates = pd.DataFrame({
        "code_insee": ["00001"],
        "nom_commune": ["A"],
        "population": [10],
        opt.SCORE_REVENUS: [0.5],
        opt.SCORE_MOBILITE: [0.5],
        opt.SCORE_VULNERABILITE: [0.5],
    })
    controls = opt.AllocationControls(1_000, 1, 1, 20)

    with pytest.raises(opt.AllocationInfeasibleError, match="dépasse au moins un plafond"):
        opt.comparer_allocations(candidates, controls, pd.Series([0.5]))


def test_zero_budget_is_valid_and_allocates_zero(communes):
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002"],
        "nom_commune": ["A", "B"],
        "population": [1_000, 1_000],
        opt.SCORE_REVENUS: [0.5, 0.5],
        opt.SCORE_MOBILITE: [0.5, 0.5],
        opt.SCORE_VULNERABILITE: [0.5, 0.5],
    })
    result = opt.comparer_allocations(
        candidates,
        opt.AllocationControls(0, 100, 0.05, 0),
        pd.Series([0.5, 0.5]),
    )

    assert result["status"] == "optimal"
    assert result["alloue_eur"] == 0
    assert result["reste_eur"] == 0
    assert result["controle_reconciliation_ok"]


def test_optimized_strategy_is_best_for_its_declared_objective(communes):
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002"],
        "nom_commune": ["A", "B"],
        "population": [1_000, 1_000],
        opt.SCORE_REVENUS: [0.5, 0.5],
        opt.SCORE_MOBILITE: [0.5, 0.5],
        opt.SCORE_VULNERABILITE: [1.0, 0.1],
    })
    result = opt.comparer_allocations(
        candidates,
        opt.AllocationControls(1_000, 2, 1, 0),
        pd.Series([1.0, 0.1]),
    )
    comparison = result["comparaison"].set_index("strategie")

    assert comparison.loc["optimisee", "part_objectif_pct"] >= comparison.loc["uniforme", "part_objectif_pct"]
    assert comparison.loc["optimisee", "part_objectif_pct"] >= comparison.loc["revenu", "part_objectif_pct"]


def test_priority_alignment_survives_reordered_dataframe():
    candidates = pd.DataFrame({
        "code_insee": ["00002", "00001"],
        "nom_commune": ["B", "A"],
        "population": [1_000, 1_000],
        opt.SCORE_REVENUS: [0.5, 0.5],
        opt.SCORE_MOBILITE: [0.5, 0.5],
        opt.SCORE_VULNERABILITE: [0.5, 0.5],
    }, index=[1, 0])
    result = opt.comparer_allocations(
        candidates,
        opt.AllocationControls(1_000, 2, 1, 0),
        pd.Series([0.1, 1.0], index=candidates.index),
    )
    allocated = result["detail"].set_index("code_insee")["allocation_optimisee_eur"]

    assert allocated["00001"] > allocated["00002"]


def test_weight_sensitivity_reuses_candidate_universe(communes, controls):
    weights = {"taux_pauvrete": 0.4, "revenu_median_uc": 0.3, "part_voiture_travail": 0.3}
    scores = opt.preparer_scores(communes, weights)
    baseline = opt.comparer_allocations(scores, controls, scores[opt.SCORE_PERSONNALISE])
    sensitivity = opt.sensibilite_ponderations(scores, controls, weights, baseline)

    assert len(sensitivity) == 6
    assert set(sensitivity["variation_poids"]) == {"-20 %", "+20 %"}
    assert sensitivity["part_budget_redistribuee_pct"].between(0, 100).all()


def test_invalid_weights_and_duplicate_communes_fail_clearly(communes):
    with pytest.raises(ValueError, match="positif"):
        opt.preparer_scores(communes, {"taux_pauvrete": 0, "revenu_median_uc": 0})
    duplicate = pd.concat([communes, communes.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="code INSEE unique"):
        opt.preparer_scores(duplicate, {"taux_pauvrete": 1})


def test_invalid_controls_fail_clearly():
    candidates = pd.DataFrame({
        "code_insee": ["00001"],
        "nom_commune": ["A"],
        "population": [1_000],
        opt.SCORE_REVENUS: [0.5],
        opt.SCORE_MOBILITE: [0.5],
        opt.SCORE_VULNERABILITE: [0.5],
    })
    with pytest.raises(ValueError, match="entre 0 et 1"):
        opt.comparer_allocations(candidates, opt.AllocationControls(100, 10, 1.5), pd.Series([0.5]))
    with pytest.raises(ValueError, match="finis"):
        opt.comparer_allocations(candidates, opt.AllocationControls(math.inf, 10, 1), pd.Series([0.5]))


def _regional_candidates():
    return pd.DataFrame({
        "code_insee": ["00001", "00002", "00003", "00004"],
        "nom_commune": ["A", "B", "C", "D"],
        "population": [10_000] * 4,
        "code_region": ["01", "01", "02", "02"],
        opt.SCORE_REVENUS: [0.95, 0.85, 0.35, 0.25],
        opt.SCORE_MOBILITE: [0.95, 0.85, 0.35, 0.25],
        opt.SCORE_VULNERABILITE: [0.95, 0.85, 0.35, 0.25],
    })


def test_regional_budget_ceiling_applies_to_every_compared_strategy():
    candidates = _regional_candidates()
    controls = opt.AllocationControls(1_000, 1_000, 1, 0, 0.60)
    result = opt.comparer_allocations(
        candidates, controls, candidates[opt.SCORE_VULNERABILITE]
    )

    detail = result["detail"]
    regional = result["regional_detail"].set_index("code_region")
    assert result["controle_regions_ok"]
    assert result["alloue_eur"] == pytest.approx(1_000)
    assert regional.loc["01", "enveloppe_optimisee_eur"] == pytest.approx(600.0, abs=0.01)
    assert regional.loc["02", "enveloppe_optimisee_eur"] == pytest.approx(400.0, abs=0.01)
    assert regional["plafond_region_eur"].eq(600).all()
    assert regional["respect_plafond"].all()
    for column in (
        "allocation_uniforme_eur", "allocation_revenu_eur", "allocation_mobilite_eur",
        "allocation_vulnerabilite_eur", "allocation_optimisee_eur",
    ):
        grouped = detail.groupby("code_region")[column].sum()
        assert grouped.le(600).all()
        assert detail[column].sum() <= controls.budget_eur
    comparison = result["comparaison"].set_index("strategie")
    assert comparison["part_region_max_budget_observee"].max() <= 0.60


def test_regional_ceiling_can_leave_budget_unspent_when_capacity_is_limited():
    candidates = _regional_candidates().iloc[[0, 2]].copy()
    controls = opt.AllocationControls(1_000, 1_000, 1, 0, 0.25)
    result = opt.comparer_allocations(
        candidates, controls, candidates[opt.SCORE_VULNERABILITE]
    )

    assert result["alloue_eur"] == pytest.approx(500)
    assert result["reste_eur"] == pytest.approx(500)
    assert result["capacite_regionale_totale_eur"] == pytest.approx(500)
    assert result["controle_regions_ok"]


def test_regional_ceiling_rejects_missing_codes_and_infeasible_regional_floors():
    candidates = _regional_candidates()
    controls = opt.AllocationControls(1_000, 1_000, 1, 0, 0.25)
    missing = candidates.copy()
    missing.loc[0, "code_region"] = None
    with pytest.raises(ValueError, match="code région complet"):
        opt.comparer_allocations(missing, controls, missing[opt.SCORE_VULNERABILITE])

    floor_controls = opt.AllocationControls(1_000, 1_000, 1, 200, 0.25)
    with pytest.raises(opt.AllocationInfeasibleError, match="region 01"):
        opt.comparer_allocations(
            candidates, floor_controls, candidates[opt.SCORE_VULNERABILITE]
        )


def test_regional_exposure_objective_honors_caps_and_zero_priority_tiebreak():
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002", "00003"],
        "nom_commune": ["A", "B", "C"],
        "population": [10_000] * 3,
        "code_region": ["01", "02", "02"],
        opt.SCORE_REVENUS: [1.0, 0.8, 0.0],
        opt.SCORE_MOBILITE: [1.0, 0.8, 0.0],
        opt.SCORE_VULNERABILITE: [1.0, 0.8, 0.0],
    })
    result = opt.comparer_allocations(
        candidates,
        opt.AllocationControls(1_000, 1_000, 1, 0, 0.40),
        pd.Series([1.0, 0.8, 0.0]),
        burden_proxy_eur=pd.Series([1_000, 1_000, 1_000]),
    )

    detail = result["detail"].set_index("code_insee")
    assert detail["allocation_optimisee_eur"].to_dict() == {
        "00001": 400.0, "00002": 400.0, "00003": 0.0,
    }
    assert result["alloue_eur"] == pytest.approx(800)
    assert result["reste_eur"] == pytest.approx(200)
    assert result["controle_regions_ok"]


def test_exposure_objective_prioritizes_weighted_proxy_and_conserves_budget():
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002", "00003"],
        "nom_commune": ["A", "B", "C"],
        "population": [10_000, 10_000, 10_000],
        opt.SCORE_REVENUS: [0.2, 0.9, 0.5],
        opt.SCORE_MOBILITE: [0.2, 0.9, 0.5],
        opt.SCORE_VULNERABILITE: [0.2, 0.9, 0.5],
    })
    priorities = pd.Series([0.2, 0.9, 0.5], index=candidates.index)
    exposure = pd.Series([100, 500, 300], index=candidates.index)
    controls = opt.AllocationControls(600, 1_000, 1, 0)

    result = opt.comparer_allocations(candidates, controls, priorities, burden_proxy_eur=exposure)
    detail = result["detail"].set_index("code_insee")
    comparison = result["comparaison"].set_index("strategie")

    assert result["objectif_type"] == "benefice_pondere_exposition_proxy"
    assert result["modele"] == opt.MODELE_EXPOSITION_VERSION
    assert detail["allocation_optimisee_eur"].to_dict() == {"00001": 0.0, "00002": 500.0, "00003": 100.0}
    assert (detail["allocation_optimisee_eur"] <= detail["exposition_brute_modelee_eur"]).all()
    assert result["alloue_eur"] == 600
    assert result["alloue_eur"] + result["reste_eur"] == pytest.approx(controls.budget_eur)
    assert comparison.loc["optimisee", "part_objectif_pct"] == pytest.approx(100)
    assert comparison.loc["optimisee", "utilite_modelee"] >= comparison.loc["uniforme", "utilite_modelee"]
    assert result["controle_budget_ok"] and result["controle_plafonds_ok"]


def test_exposure_objective_spreads_equal_priority_and_leaves_zero_priority_budget():
    candidates = pd.DataFrame({
        "code_insee": ["00001", "00002", "00003"],
        "nom_commune": ["A", "B", "C"],
        "population": [1_000, 1_000, 1_000],
        opt.SCORE_REVENUS: [0.5, 0.5, 0.0],
        opt.SCORE_MOBILITE: [0.5, 0.5, 0.0],
        opt.SCORE_VULNERABILITE: [0.5, 0.5, 0.0],
    })
    exposure = pd.Series([300, 800, 1_000])
    result = opt.comparer_allocations(
        candidates,
        opt.AllocationControls(1_000, 2_000, 1, 0),
        pd.Series([0.5, 0.5, 0.0]),
        burden_proxy_eur=exposure,
    )
    allocated = result["detail"].set_index("code_insee")["allocation_optimisee_eur"]

    assert allocated.to_dict() == {"00001": 300.0, "00002": 700.0, "00003": 0.0}
    assert result["alloue_eur"] == 1_000


def test_exposure_floor_infeasible_and_invalid_proxy_rejected():
    candidates = pd.DataFrame({
        "code_insee": ["00001"],
        "nom_commune": ["A"],
        "population": [1_000],
        opt.SCORE_REVENUS: [0.5],
        opt.SCORE_MOBILITE: [0.5],
        opt.SCORE_VULNERABILITE: [0.5],
    })
    with pytest.raises(opt.AllocationInfeasibleError, match="plafond"):
        opt.comparer_allocations(
            candidates,
            opt.AllocationControls(1_000, 10, 1, 100),
            pd.Series([0.5]),
            burden_proxy_eur=pd.Series([50]),
        )
    with pytest.raises(ValueError, match="exposition finie"):
        opt.comparer_allocations(
            candidates,
            opt.AllocationControls(1_000, 10, 1, 0),
            pd.Series([0.5]),
            burden_proxy_eur=pd.Series([float("nan")]),
        )

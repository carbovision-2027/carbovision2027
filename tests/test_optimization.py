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

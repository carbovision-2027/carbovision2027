import pandas as pd
import pytest

from src import simulation as sim


def _scenario(**overrides):
    values = {
        "name": "Crise sévère",
        "fuel": "Gazole",
        "baseline_price_eur_litre": 2.0,
        "change_mode": "percent",
        "change_value": 30.0,
        "annual_distance_km": 12_000,
        "consumption_l_100km": 6.0,
        "duration_months": 12,
        "annual_aid_eur": 100.0,
        "annual_income_eur": 24_000.0,
        "geographic_scope": "France entière",
        "geographic_code": None,
        "public_budget_eur": 100_000_000.0,
    }
    values.update(overrides)
    return sim.FuelShockScenario(**values)


def test_formule_surcout():
    # 12 000 km × 6 L/100 km = 720 L ; × 0,30 €/L = 216 €
    assert sim.surcout_annuel(12_000, 6, 0.30) == pytest.approx(216)


def test_surcout_nul_sans_hausse():
    assert sim.surcout_annuel(20_000, 8, 0) == 0


def test_simuler_avant_apres_aide():
    r = sim.simuler(12_000, 6, 0.30, aide_annuelle=100)
    assert r["surcout_mensuel"] == pytest.approx(18)
    assert r["surcout_net_annuel"] == pytest.approx(116)
    assert r["taux_couverture"] == pytest.approx(100 / 216)


def test_aide_superieure_au_surcout():
    r = sim.simuler(3_000, 3, 0.10, aide_annuelle=100)  # surcoût 9 €
    assert r["taux_couverture"] == 1.0
    assert r["surcout_net_annuel"] < 0


def test_entrees_invalides():
    with pytest.raises(ValueError):
        sim.surcout_annuel(-1, 6, 0.1)
    with pytest.raises(ValueError):
        sim.simuler(10_000, 6, 0.1, aide_annuelle=-5)


def test_grille_scenarios():
    g = sim.grille_scenarios(sim.PROFILS_SCENARIOS, [0.0, 0.3, 0.6], 50)
    assert len(g) == len(sim.PROFILS_SCENARIOS) * 3
    b = g[(g["scenario"].str.startswith("Scénario B")) & (g["hausse_eur_litre"] == 0.3)].iloc[0]
    assert b["surcout_annuel"] == pytest.approx(216)
    # surcoût croissant avec la hausse pour chaque scénario
    assert all(grp["surcout_annuel"].is_monotonic_increasing for _, grp in g.groupby("scenario"))


def test_beneficiaires_finances():
    assert sim.beneficiaires_finances(1_000_000, 100) == 10_000
    assert sim.beneficiaires_finances(1_000, 0) == 0


def test_scenario_calculations_use_consistent_period_and_annual_units():
    result = sim.simuler_scenario(_scenario(duration_months=6))
    assert result["new_price_eur_litre"] == pytest.approx(2.6)
    assert result["period_litres"] == pytest.approx(360)
    assert result["gross_period_eur"] == pytest.approx(216)
    assert result["gross_monthly_eur"] == pytest.approx(36)
    assert result["aid_period_eur"] == pytest.approx(50)
    assert result["net_period_eur"] == pytest.approx(166)
    assert result["net_annualized_eur"] == pytest.approx(332)
    assert result["net_income_share_pct"] == pytest.approx(100 * 332 / 24_000)
    assert result["compensation_rate"] == pytest.approx(50 / 216)


@pytest.mark.parametrize("overrides", [
    {"change_value": 0},
    {"annual_distance_km": 0},
    {"consumption_l_100km": 0},
])
def test_scenario_zero_inputs_produce_zero_burden(overrides):
    result = sim.simuler_scenario(_scenario(**overrides))
    assert result["gross_period_eur"] == 0
    assert result["net_period_eur"] == 0
    assert result["compensation_rate"] == 0


def test_scenario_aid_above_burden_is_capped_and_net_burden_is_zero():
    result = sim.simuler_scenario(_scenario(annual_aid_eur=1_000))
    assert result["net_period_eur"] == 0
    assert result["net_annualized_eur"] == 0
    assert result["compensation_rate"] == 1


def test_scenario_allows_missing_income_and_requires_finite_valid_inputs():
    result = sim.simuler_scenario(_scenario(annual_income_eur=None))
    assert result["gross_income_share_pct"] is None
    assert result["net_income_share_pct"] is None
    with pytest.raises(ValueError, match="positif"):
        sim.simuler_scenario(_scenario(annual_income_eur=0))
    with pytest.raises(ValueError, match="finies"):
        sim.simuler_scenario(_scenario(change_value=float("inf")))
    with pytest.raises(ValueError, match="distance"):
        sim.simuler_scenario(_scenario(annual_distance_km=-1))


def test_scenario_serialization_and_comparison_are_reproducible():
    first = _scenario()
    restored = sim.fuel_scenario_from_dict(first.to_dict())
    second = _scenario(name="Intervention ciblée", annual_aid_eur=300)
    comparison = sim.comparer_scenarios([restored, second])
    assert comparison["scenario_name"].tolist() == ["Crise sévère", "Intervention ciblée"]
    assert comparison["net_period_eur"].tolist() == pytest.approx([332, 132])
    assert comparison["public_budget_eur"].tolist() == [100_000_000, 100_000_000]


def test_exposition_motorisee_est_un_proxy_brut_et_preserve_missing_counts():
    communes = pd.DataFrame({
        "residences_principales_avec_voiture": [3, float("nan"), 0],
    })
    exposure = sim.calculer_exposition_brute_motorisee(communes, _scenario())

    # 12 000 km × 6 L/100 km × 0,60 €/L = 432 € per motorized residence.
    assert exposure.iloc[0] == pytest.approx(1_296)
    assert pd.isna(exposure.iloc[1])
    assert exposure.iloc[2] == 0
    assert exposure.name == "exposition_brute_modelee_eur"


def test_exposition_motorisee_rejects_negative_counts_and_missing_contract():
    with pytest.raises(ValueError, match="négatifs"):
        sim.calculer_exposition_brute_motorisee(
            pd.DataFrame({"residences_principales_avec_voiture": [-1]}), _scenario()
        )
    with pytest.raises(ValueError, match="absente"):
        sim.calculer_exposition_brute_motorisee(pd.DataFrame({"autre": [1]}), _scenario())

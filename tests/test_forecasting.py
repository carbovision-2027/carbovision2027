import numpy as np
import pandas as pd
import pytest

from src.forecasting import (diagnostiquer_panel, evaluer_baselines,
                             projection_conditionnelle, weekly_price_panel)


def historical_frame(values):
    dates = pd.date_range("2024-01-07", periods=len(values), freq="7D")
    rows = []
    for i, (date, value) in enumerate(zip(dates, values)):
        rows.extend([
            {"date_maj": date, "carburant": "Gazole", "id_station": "S1",
             "prix_eur_litre": value - 0.01},
            {"date_maj": date, "carburant": "Gazole", "id_station": "S2",
             "prix_eur_litre": value + 0.01},
        ])
    return pd.DataFrame(rows)


def test_weekly_panel_diagnostics_report_actual_coverage():
    weekly = weekly_price_panel(historical_frame(np.arange(104, dtype=float) / 100 + 1), "Gazole")

    diagnostics = diagnostiquer_panel(weekly)

    assert diagnostics["weeks"] == 104
    assert diagnostics["expected_weeks"] == 104
    assert diagnostics["missing_weeks"] == 0
    assert diagnostics["unique_stations"] == 2
    assert diagnostics["stations_min"] == diagnostics["stations_max"] == 2


def test_walk_forward_baselines_use_only_prior_observations():
    values = np.arange(104, dtype=float) / 100 + 1
    weekly = pd.DataFrame({"date_maj": pd.date_range("2024-01-07", periods=104, freq="7D"),
                           "prix_median": values, "stations": 10})

    result = evaluer_baselines(weekly, horizons=(1,), minimum_training_weeks=52).set_index("modele")

    assert result.loc["Persistance (naïf)", "origines"] == 52
    assert result.loc["Persistance (naïf)", "mae_eur_litre"] == pytest.approx(0.01)
    assert result.loc["Persistance saisonnière (52 semaines)", "mae_eur_litre"] == pytest.approx(0.52)


def test_seasonal_baseline_detects_a_repeated_annual_cycle():
    seasonal = np.tile(np.linspace(1.0, 1.5, 52), 2)
    weekly = pd.DataFrame({"date_maj": pd.date_range("2024-01-07", periods=104, freq="7D"),
                           "prix_median": seasonal, "stations": 10})

    result = evaluer_baselines(weekly, horizons=(1,), minimum_training_weeks=52).set_index("modele")

    assert result.loc["Persistance saisonnière (52 semaines)", "mae_eur_litre"] == pytest.approx(0.0)
    assert result.loc["Persistance (naïf)", "mae_eur_litre"] > 0


def test_conditional_scenario_path_is_labeled_and_reconciles():
    weekly = weekly_price_panel(historical_frame(np.arange(60, dtype=float) / 100 + 1), "Gazole")

    path = projection_conditionnelle(weekly, hausse_pct=30, horizon_semaines=4)

    assert len(path) == 8
    assert set(path["trajectoire"]) == {
        "Référence figée (hypothèse)", "Hausse constante de 30 % (hypothèse)"
    }
    baseline = float(weekly["prix_median"].iloc[-1])
    shock = path[path["trajectoire"].str.startswith("Hausse")]["prix_eur_litre"]
    np.testing.assert_allclose(shock.to_numpy(), baseline * 1.3)


def test_forecast_helpers_reject_invalid_horizons_and_inputs():
    weekly = weekly_price_panel(historical_frame(np.arange(60, dtype=float) / 100 + 1), "Gazole")
    with pytest.raises(ValueError, match="52 semaines"):
        evaluer_baselines(weekly, horizons=(53,))
    with pytest.raises(ValueError, match="1 à 52"):
        projection_conditionnelle(weekly, 30, 0)
    with pytest.raises(ValueError, match="0 à 300"):
        projection_conditionnelle(weekly, 301, 1)

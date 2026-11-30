"""Historical-panel diagnostics and conditional fuel-price scenario paths."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def weekly_price_panel(history: pd.DataFrame, fuel: str) -> pd.DataFrame:
    """Return the observed weekly median and sample size for one fuel."""
    required = {"date_maj", "carburant", "prix_eur_litre", "id_station"}
    missing = sorted(required - set(history.columns))
    if missing:
        raise ValueError(f"Colonnes historiques manquantes : {', '.join(missing)}")
    if not fuel.strip():
        raise ValueError("Un carburant doit être sélectionné.")
    data = history[history["carburant"].astype(str).eq(fuel)].copy()
    if data.empty:
        return pd.DataFrame(columns=["date_maj", "prix_median", "stations"])
    data["date_maj"] = pd.to_datetime(data["date_maj"], errors="coerce")
    data["prix_eur_litre"] = pd.to_numeric(data["prix_eur_litre"], errors="coerce")
    data = data.dropna(subset=["date_maj", "prix_eur_litre", "id_station"])
    weekly = (data.groupby("date_maj", as_index=False)
              .agg(prix_median=("prix_eur_litre", "median"),
                   stations=("id_station", "nunique"))
              .sort_values("date_maj", kind="stable"))
    weekly.attrs["unique_stations"] = int(data["id_station"].nunique())
    return weekly.reset_index(drop=True)


def diagnostiquer_panel(weekly: pd.DataFrame) -> dict[str, object]:
    """Summarize duration, continuity, and changing station sample size."""
    if weekly.empty:
        return {"weeks": 0, "expected_weeks": 0, "missing_weeks": 0,
                "date_start": None, "date_end": None, "stations_min": 0,
                "stations_median": 0.0, "stations_max": 0, "unique_stations": 0}
    dates = pd.to_datetime(weekly["date_maj"], errors="coerce").dropna().sort_values()
    first, last = dates.iloc[0], dates.iloc[-1]
    expected_dates = pd.date_range(first, last, freq="7D")
    actual_dates = set(dates.dt.normalize())
    station_counts = pd.to_numeric(weekly["stations"], errors="coerce").dropna()
    return {
        "weeks": int(dates.nunique()),
        "expected_weeks": len(expected_dates),
        "missing_weeks": len(set(expected_dates.normalize()) - actual_dates),
        "date_start": first,
        "date_end": last,
        "stations_min": int(station_counts.min()) if not station_counts.empty else 0,
        "stations_median": float(station_counts.median()) if not station_counts.empty else 0.0,
        "stations_max": int(station_counts.max()) if not station_counts.empty else 0,
        "unique_stations": int(weekly.attrs.get("unique_stations", 0)),
    }


def evaluer_baselines(weekly: pd.DataFrame, horizons: tuple[int, ...] = (1, 4, 8),
                      minimum_training_weeks: int = 52) -> pd.DataFrame:
    """Walk-forward MAE/RMSE for persistence and 52-week seasonal persistence.

    Forecast origins are advanced by one week and each target is scored once per
    horizon. The origins overlap, so the resulting errors are not independent.
    """
    if minimum_training_weeks < 1:
        raise ValueError("La période minimale d'entraînement doit être positive.")
    if any(not isinstance(horizon, int) or not 1 <= horizon <= 52 for horizon in horizons):
        raise ValueError("Chaque horizon doit être compris entre 1 et 52 semaines.")
    if weekly.empty:
        return pd.DataFrame(columns=["modele", "horizon_semaines", "origines",
                                     "mae_eur_litre", "rmse_eur_litre"])

    values = pd.to_numeric(weekly["prix_median"], errors="coerce").to_numpy(dtype=float)
    rows = []
    for horizon in horizons:
        errors: dict[str, list[float]] = {"Persistance (naïf)": [],
                                         "Persistance saisonnière (52 semaines)": []}
        for origin in range(minimum_training_weeks, len(values) - horizon + 1):
            target = origin + horizon - 1
            actual = values[target]
            if not np.isfinite(actual):
                continue
            naive = values[origin - 1]
            seasonal = values[target - 52] if target >= 52 else np.nan
            if np.isfinite(naive):
                errors["Persistance (naïf)"].append(float(actual - naive))
            if np.isfinite(seasonal):
                errors["Persistance saisonnière (52 semaines)"].append(float(actual - seasonal))
        for model, residuals in errors.items():
            if not residuals:
                continue
            residuals_array = np.asarray(residuals, dtype=float)
            rows.append({
                "modele": model,
                "horizon_semaines": horizon,
                "origines": len(residuals_array),
                "mae_eur_litre": float(np.mean(np.abs(residuals_array))),
                "rmse_eur_litre": float(np.sqrt(np.mean(np.square(residuals_array)))),
            })
    return pd.DataFrame(rows, columns=["modele", "horizon_semaines", "origines",
                                      "mae_eur_litre", "rmse_eur_litre"])


def projection_conditionnelle(weekly: pd.DataFrame, hausse_pct: float,
                              horizon_semaines: int) -> pd.DataFrame:
    """Build an explicitly hypothetical flat price path from the latest sample median."""
    if not math.isfinite(float(hausse_pct)) or not 0 <= hausse_pct <= 300:
        raise ValueError("La hausse hypothétique doit être comprise entre 0 et 300 (0 à 300 %).")
    if not isinstance(horizon_semaines, int) or not 1 <= horizon_semaines <= 52:
        raise ValueError("L'horizon de scénario doit être compris entre 1 et 52 semaines (1 à 52).")
    if weekly.empty:
        raise ValueError("Aucun historique n'est disponible pour construire un scénario.")
    observed = weekly.dropna(subset=["date_maj", "prix_median"]).sort_values("date_maj")
    if observed.empty:
        raise ValueError("Aucun prix historique valide n'est disponible.")
    reference = float(observed["prix_median"].iloc[-1])
    last_date = pd.Timestamp(observed["date_maj"].iloc[-1])
    dates = pd.date_range(last_date + pd.Timedelta(days=7), periods=horizon_semaines, freq="7D")
    rows = []
    for date in dates:
        rows.append({"date_maj": date, "trajectoire": "Référence figée (hypothèse)",
                     "prix_eur_litre": reference})
        rows.append({"date_maj": date, "trajectoire": f"Hausse constante de {hausse_pct:g} % (hypothèse)",
                     "prix_eur_litre": reference * (1 + hausse_pct / 100)})
    return pd.DataFrame(rows, columns=["date_maj", "trajectoire", "prix_eur_litre"])

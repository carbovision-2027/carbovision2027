"""Fuel Shock Simulator 2027 — calculs (pandas pur, sans Streamlit).

Tous les résultats sont des SIMULATIONS à partir d'hypothèses choisies par
l'utilisateur, pas des prévisions : le kilométrage et la consommation réels des
ménages modestes ne sont pas observés dans les données du projet.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Literal

import pandas as pd

# Profils d'usage illustratifs (hypothèses explicites, pas des mesures)
PROFILS_SCENARIOS = {
    "Scénario A — 6 000 km/an, 6 L/100": (6_000, 6.0),
    "Scénario B — 12 000 km/an, 6 L/100": (12_000, 6.0),
    "Scénario C — 20 000 km/an, 7 L/100": (20_000, 7.0),
}


@dataclass(frozen=True)
class FuelShockScenario:
    """Reproducible, validated inputs for a representative-household scenario."""

    name: str
    fuel: str
    baseline_price_eur_litre: float
    change_mode: Literal["percent", "absolute"]
    change_value: float
    annual_distance_km: float
    consumption_l_100km: float
    duration_months: int
    annual_aid_eur: float
    annual_income_eur: float | None
    geographic_scope: str
    geographic_code: str | None
    public_budget_eur: float

    def validate(self) -> None:
        if not self.name.strip() or len(self.name) > 80:
            raise ValueError("Le nom du scénario doit contenir de 1 à 80 caractères.")
        if not self.fuel.strip():
            raise ValueError("Un carburant de référence est requis.")
        if self.change_mode not in ("percent", "absolute"):
            raise ValueError("Le type de variation doit être percent ou absolute.")
        finite_values = [self.baseline_price_eur_litre, self.change_value,
                         self.annual_distance_km, self.consumption_l_100km,
                         self.annual_aid_eur, self.public_budget_eur]
        if self.annual_income_eur is not None:
            finite_values.append(self.annual_income_eur)
        if any(not math.isfinite(float(value)) for value in finite_values):
            raise ValueError("Les valeurs numériques du scénario doivent être finies.")
        if not 0 < self.baseline_price_eur_litre <= 5:
            raise ValueError("Le prix de référence doit être supérieur à 0 et inférieur ou égal à 5 €/L.")
        max_change = 300 if self.change_mode == "percent" else 5
        if not 0 <= self.change_value <= max_change:
            raise ValueError(f"La hausse doit être comprise entre 0 et {max_change}.")
        if not 0 <= self.annual_distance_km <= 100_000:
            raise ValueError("La distance annuelle doit être comprise entre 0 et 100 000 km.")
        if not 0 <= self.consumption_l_100km <= 30:
            raise ValueError("La consommation doit être comprise entre 0 et 30 L/100 km.")
        if not isinstance(self.duration_months, int) or not 1 <= self.duration_months <= 60:
            raise ValueError("La durée doit être comprise entre 1 et 60 mois.")
        if self.annual_aid_eur < 0 or self.public_budget_eur < 0:
            raise ValueError("L’aide et le budget public ne peuvent pas être négatifs.")
        if self.annual_income_eur is not None and self.annual_income_eur <= 0:
            raise ValueError("Le revenu annuel doit être positif ou absent.")
        if self.geographic_scope not in ("France entière", "Région", "Département"):
            raise ValueError("Périmètre géographique inconnu.")
        if self.geographic_scope == "France entière" and self.geographic_code is not None:
            raise ValueError("Le périmètre France entière ne doit pas avoir de code géographique.")
        if self.geographic_scope != "France entière" and not self.geographic_code:
            raise ValueError("Un code officiel est requis pour la région ou le département sélectionné.")

    def to_dict(self) -> dict:
        self.validate()
        return asdict(self)


def fuel_scenario_from_dict(values: dict) -> FuelShockScenario:
    """Restore a scenario from a JSON-compatible dictionary and validate its inputs."""
    scenario = FuelShockScenario(**values)
    scenario.validate()
    return scenario


def simuler_scenario(scenario: FuelShockScenario) -> dict:
    """Calculate gross and net costs over a configured period and annualize them.

    Income-relative percentages compare annualized costs with annual income, so a
    six-month scenario remains comparable to a twelve-month scenario.
    """
    scenario.validate()
    if scenario.change_mode == "percent":
        increase_eur_litre = scenario.baseline_price_eur_litre * scenario.change_value / 100
    else:
        increase_eur_litre = scenario.change_value
    annual_litres = litres_annuels(scenario.annual_distance_km, scenario.consumption_l_100km)
    period_factor = scenario.duration_months / 12
    period_litres = annual_litres * period_factor
    gross_period = period_litres * increase_eur_litre
    gross_annualized = gross_period / period_factor
    aid_period = scenario.annual_aid_eur * period_factor
    net_period = max(0.0, gross_period - aid_period)
    net_annualized = max(0.0, gross_annualized - scenario.annual_aid_eur)
    income = scenario.annual_income_eur
    return {
        "scenario_name": scenario.name,
        "fuel": scenario.fuel,
        "baseline_price_eur_litre": scenario.baseline_price_eur_litre,
        "increase_eur_litre": increase_eur_litre,
        "new_price_eur_litre": scenario.baseline_price_eur_litre + increase_eur_litre,
        "annual_litres": annual_litres,
        "period_litres": period_litres,
        "duration_months": scenario.duration_months,
        "gross_monthly_eur": gross_period / scenario.duration_months,
        "gross_annualized_eur": gross_annualized,
        "gross_period_eur": gross_period,
        "annual_aid_eur": scenario.annual_aid_eur,
        "aid_period_eur": aid_period,
        "net_monthly_eur": net_period / scenario.duration_months,
        "net_annualized_eur": net_annualized,
        "net_period_eur": net_period,
        "compensation_rate": min(aid_period / gross_period, 1.0) if gross_period > 0 else 0.0,
        "gross_income_share_pct": 100 * gross_annualized / income if income else None,
        "net_income_share_pct": 100 * net_annualized / income if income else None,
        "geographic_scope": scenario.geographic_scope,
        "geographic_code": scenario.geographic_code,
        "public_budget_eur": scenario.public_budget_eur,
    }


def calculer_exposition_brute_motorisee(
    communes: pd.DataFrame,
    scenario: FuelShockScenario,
    count_column: str = "residences_principales_avec_voiture",
) -> pd.Series:
    """Estimate gross territorial exposure under one representative-use scenario.

    The INSEE count is an aggregate estimate of principal residences with at least
    one car. Applying one user-selected distance and consumption profile to every
    such residence is an explicit scenario proxy, not observed spending, a count
    of eligible households, or an estimate for low-income motorists. Missing INSEE
    counts remain missing.
    """
    scenario.validate()
    if count_column not in communes:
        raise ValueError(f"Colonne d'exposition absente : {count_column}")
    counts = pd.to_numeric(communes[count_column], errors="coerce")
    if (counts.dropna() < 0).any():
        raise ValueError("Les effectifs de résidences motorisées ne peuvent pas être négatifs.")

    shock = simuler_scenario(scenario)
    per_residence = shock["gross_period_eur"]
    exposure = (counts * per_residence).astype(float)
    exposure.name = "exposition_brute_modelee_eur"
    return exposure


def comparer_scenarios(scenarios: list[FuelShockScenario]) -> pd.DataFrame:
    """Return reproducible headline results for saved scenario configurations."""
    rows = []
    for scenario in scenarios:
        result = simuler_scenario(scenario)
        rows.append({
            "scenario_name": scenario.name,
            "fuel": scenario.fuel,
            "new_price_eur_litre": result["new_price_eur_litre"],
            "duration_months": scenario.duration_months,
            "gross_period_eur": result["gross_period_eur"],
            "net_period_eur": result["net_period_eur"],
            "compensation_rate": result["compensation_rate"],
            "net_income_share_pct": result["net_income_share_pct"],
            "public_budget_eur": scenario.public_budget_eur,
            "geographic_scope": scenario.geographic_scope,
        })
    return pd.DataFrame(rows, columns=["scenario_name", "fuel", "new_price_eur_litre",
                                     "duration_months", "gross_period_eur", "net_period_eur",
                                     "compensation_rate", "net_income_share_pct",
                                     "public_budget_eur", "geographic_scope"])


def _verifier(km_annuels: float, conso_l_100km: float, hausse_eur_litre: float) -> None:
    if km_annuels < 0 or conso_l_100km < 0:
        raise ValueError("Kilométrage et consommation doivent être positifs.")
    if hausse_eur_litre < -5 or hausse_eur_litre > 5:
        raise ValueError("Hausse de prix hors bornes plausibles (±5 €/L).")


def litres_annuels(km_annuels: float, conso_l_100km: float) -> float:
    return km_annuels * conso_l_100km / 100


def surcout_annuel(km_annuels: float, conso_l_100km: float, hausse_eur_litre: float) -> float:
    """surcoût annuel (€) = (km_annuels × consommation / 100) × hausse (€/L)"""
    _verifier(km_annuels, conso_l_100km, hausse_eur_litre)
    return litres_annuels(km_annuels, conso_l_100km) * hausse_eur_litre


def simuler(km_annuels: float, conso_l_100km: float, hausse_eur_litre: float,
            aide_annuelle: float = 0.0) -> dict:
    """Surcoût annuel/mensuel, avant et après une aide forfaitaire annuelle (€)."""
    if aide_annuelle < 0:
        raise ValueError("L'aide ne peut pas être négative.")
    brut = surcout_annuel(km_annuels, conso_l_100km, hausse_eur_litre)
    net = brut - aide_annuelle
    return {
        "litres_annuels": litres_annuels(km_annuels, conso_l_100km),
        "surcout_annuel": brut,
        "surcout_mensuel": brut / 12,
        "aide_annuelle": aide_annuelle,
        "surcout_net_annuel": net,
        "surcout_net_mensuel": net / 12,
        "taux_couverture": (min(aide_annuelle / brut, 1.0) if brut > 0 else float("nan")),
    }


def grille_scenarios(profils: dict[str, tuple[float, float]], hausses: list[float],
                     aide_annuelle: float = 0.0) -> pd.DataFrame:
    """Tableau long : une ligne par (profil, hausse)."""
    lignes = []
    for nom, (km, conso) in profils.items():
        for h in hausses:
            r = simuler(km, conso, h, aide_annuelle)
            lignes.append({"scenario": nom, "km_annuels": km, "conso_l_100km": conso,
                           "hausse_eur_litre": round(h, 4), **r})
    return pd.DataFrame(lignes)


def beneficiaires_finances(budget_eur: float, aide_par_beneficiaire: float) -> int:
    """Nombre de bénéficiaires qu'un budget permet de couvrir (hors frais de gestion)."""
    if aide_par_beneficiaire <= 0:
        return 0
    return int(budget_eur // aide_par_beneficiaire)

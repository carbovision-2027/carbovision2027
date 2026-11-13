"""Fuel Shock Simulator 2027 — calculs (pandas pur, sans Streamlit).

Tous les résultats sont des SIMULATIONS à partir d'hypothèses choisies par
l'utilisateur, pas des prévisions : le kilométrage et la consommation réels des
ménages modestes ne sont pas observés dans les données du projet.
"""
from __future__ import annotations

import pandas as pd

# Profils d'usage illustratifs (hypothèses explicites, pas des mesures)
PROFILS_SCENARIOS = {
    "Scénario A — 6 000 km/an, 6 L/100": (6_000, 6.0),
    "Scénario B — 12 000 km/an, 6 L/100": (12_000, 6.0),
    "Scénario C — 20 000 km/an, 7 L/100": (20_000, 7.0),
}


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

"""Deterministic, local-only analytical tools for the CARBOVISION copilot.

No language model, network request, dynamic import, or user-controlled execution
is used here. Every callable is an explicit allowlisted analysis operation.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Mapping

import pandas as pd

from src import forecasting, metrics, simulation
from src.data_loader import charger_communes_completes, charger_geojson_communes, charger_source
from src.territories import POIDS_VULNERABILITE_PAR_DEFAUT, classement_descriptif, score_territoires

MAX_QUESTION_LENGTH = 500
ALLOWED_TOOLS = frozenset({
    "commune_profile", "active_scenario", "allocation_summary", "source_catalog",
    "forecast_assessment",
})

SOURCES = (
    {
        "label": "Prix des carburants",
        "file": "dataset/prix.csv; dataset/historique/prix_historique.csv",
        "provenance": "État, flux et archives prix-carburants. Le panel historique est hebdomadaire, échantillonné et non représentatif.",
        "url": "https://www.prix-carburants.gouv.fr/rubrique/opendata/",
    },
    {
        "label": "Niveau de vie et pauvreté",
        "file": "dataset/insee/communes_revenus.csv",
        "provenance": "INSEE Filosofi 2023; le taux de pauvreté peut être absent pour secret statistique.",
        "url": "https://www.insee.fr/fr/statistiques/8984752",
    },
    {
        "label": "Mobilité domicile-travail",
        "file": "dataset/insee/communes_mobilite.csv",
        "provenance": "INSEE Recensement 2022; tableaux IRIS agrégés à la commune, géographie 2024.",
        "url": "https://www.insee.fr/fr/statistiques/8647006",
    },
    {
        "label": "Équipement automobile des résidences principales",
        "file": "dataset/insee/communes_motorisation.csv",
        "provenance": "INSEE Recensement 2023, base Logement; géographie 2026.",
        "url": "https://www.insee.fr/fr/statistiques/8997194",
    },
    {
        "label": "Contours administratifs",
        "file": "dataset/insee/communes.geojson; dataset/insee/regions.geojson",
        "provenance": "Etalab, contours administratifs 2026.",
        "url": "https://etalab-datasets.geo.data.gouv.fr/2026/geojson/",
    },
)

_ARGUMENTS = {
    "commune_profile": (frozenset({"code_insee"}), frozenset({"code_insee"})),
    "active_scenario": (frozenset(), frozenset()),
    "allocation_summary": (frozenset(), frozenset()),
    "source_catalog": (frozenset(), frozenset()),
    "forecast_assessment": (frozenset(), frozenset()),
}
_INDICATOR_LABELS = {
    "revenu_median_uc": "Niveau de vie médian par unité de consommation",
    "part_voiture_travail": "Part des actifs allant travailler en voiture",
    "taux_motorisation": "Résidences principales avec au moins une voiture",
    "taux_pauvrete": "Taux de pauvreté",
}


class ToolInputError(ValueError):
    """An invalid request to an allowlisted analytical tool."""


def _validate_tool_arguments(tool_name: str, arguments: object) -> dict:
    if tool_name not in ALLOWED_TOOLS:
        raise ToolInputError("Outil indisponible.")
    if not isinstance(arguments, dict):
        raise ToolInputError("Les arguments doivent être un objet structuré.")
    required, allowed = _ARGUMENTS[tool_name]
    keys = set(arguments)
    if keys - allowed:
        raise ToolInputError("Argument non autorisé.")
    if required - keys:
        raise ToolInputError("Argument requis manquant.")
    return arguments


def _number(value: object, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ToolInputError(f"Valeur invalide pour {label}.") from exc
    if not math.isfinite(number):
        raise ToolInputError(f"Valeur non finie pour {label}.")
    return number


def _format_euro(value: object) -> str:
    return f"{_number(value, 'montant'):,.0f}".replace(",", " ") + " €"


def _commune_profile(code_insee: str) -> dict[str, object]:
    code = str(code_insee).strip().upper()
    if not re.fullmatch(r"(?:\d{5}|2[AB]\d{3})", code):
        raise ToolInputError("Le code INSEE doit être un code communal de cinq caractères.")
    communes, issues = charger_communes_completes()
    if communes is None:
        return {"available": False, "reason": "Les données communales sont indisponibles.",
                "issues": list(issues)}
    communes = communes.copy()
    communes["code_insee"] = communes["code_insee"].astype(str).str.strip().str.upper()
    rows = communes.loc[communes["code_insee"].eq(code)]
    if rows.empty:
        return {"available": False, "found": False,
                "reason": "Ce code ne figure pas dans le fichier communal chargé.",
                "sources": ["dataset/insee/communes_revenus.csv", "dataset/insee/communes_mobilite.csv",
                            "dataset/insee/communes_motorisation.csv"]}
    boundaries = charger_geojson_communes() or {"type": "FeatureCollection", "features": []}
    scored = score_territoires(communes, boundaries, POIDS_VULNERABILITE_PAR_DEFAUT)
    row = scored.loc[scored["code_insee"].eq(code)].iloc[0]
    score = row.get("score_vulnerabilite")
    missing = [key for key in POIDS_VULNERABILITE_PAR_DEFAUT if pd.isna(row.get(key))]
    indicators = {}
    for key in POIDS_VULNERABILITE_PAR_DEFAUT:
        value = row.get(key)
        contribution = row.get(f"contribution_{key}")
        indicators[key] = {
            "label": _INDICATOR_LABELS[key],
            "value": None if pd.isna(value) else float(value),
            "weight_pct": 100 * POIDS_VULNERABILITE_PAR_DEFAUT[key]
                          / sum(POIDS_VULNERABILITE_PAR_DEFAUT.values()),
            "contribution_points": None if pd.isna(contribution) else float(contribution),
        }
    if pd.isna(score):
        classification, rank, population_size = "Non calculable", None, int(scored["score_vulnerabilite"].notna().sum())
    else:
        classification, rank, population_size = classement_descriptif(
            float(score), scored["score_vulnerabilite"])
    return {
        "available": True,
        "found": True,
        "code_insee": code,
        "commune": str(row["nom_commune"]),
        "departement": str(row.get("code_departement", "")),
        "score": None if pd.isna(score) else float(score),
        "classification": classification,
        "rank": rank,
        "scored_communes_reference": population_size,
        "indicators": indicators,
        "missing_indicators": [_INDICATOR_LABELS[key] for key in missing],
        "normalization": "Min-max sur la base communale chargée; données complètes uniquement; aucune imputation.",
        "limits": "Score territorial exploratoire; ne décrit pas un ménage, ne prouve pas une causalité et ne détermine aucune éligibilité.",
        "sources": [
            "INSEE Filosofi 2023 — niveau de vie médian par UC (dataset/insee/communes_revenus.csv)",
            "INSEE RP 2022 — voiture domicile-travail, IRIS agrégés à la commune (dataset/insee/communes_mobilite.csv)",
            "INSEE RP Logement 2023 — motorisation des résidences principales (dataset/insee/communes_motorisation.csv)",
            "Contours communaux Etalab 2026 (dataset/insee/communes.geojson)",
            "Calcul déterministe: src/metrics.py et src/territories.py",
        ],
    }


def _active_scenario(context: Mapping[str, object]) -> dict[str, object]:
    raw = context.get("active_scenario")
    if not isinstance(raw, dict):
        return {"available": False, "reason": "Aucun scénario actif n'a été transmis par le simulateur."}
    scenario = simulation.fuel_scenario_from_dict(raw)
    result = simulation.simuler_scenario(scenario)
    return {
        "available": True,
        "inputs": scenario.to_dict(),
        "calculation": result,
        "calculation_source": "src/simulation.py — litres × variation en €/L, pour la durée et les hypothèses saisies.",
        "limits": "Calcul conditionnel, pas une prévision ni une dépense observée. Le kilométrage et la consommation ne sont pas mesurés pour les ménages.",
    }


def _allocation_summary(context: Mapping[str, object]) -> dict[str, object]:
    raw = context.get("allocation_result")
    if not isinstance(raw, dict):
        return {"available": False, "reason": "Aucun résultat d'allocation n'a été calculé dans cette session."}
    required = {"budget_eur", "alloue_eur", "reste_eur", "communes_candidates",
                "strategies", "gini", "communes_financees", "part_max_observee",
                "capacite_totale_eur", "sensitivity"}
    if not required <= set(raw):
        return {"available": False, "reason": "Le résultat enregistré ne respecte pas le contrat attendu."}
    budget = _number(raw["budget_eur"], "budget")
    allocated = _number(raw["alloue_eur"], "enveloppes allouées")
    unused = _number(raw["reste_eur"], "reliquat")
    if min(budget, allocated, unused) < 0 or abs((allocated + unused) - budget) > 0.02:
        raise ToolInputError("La conservation du budget n'est pas vérifiée.")
    strategies = raw["strategies"]
    sensitivity = raw["sensitivity"]
    if not isinstance(strategies, list) or not isinstance(sensitivity, list):
        raise ToolInputError("Les diagnostics d'allocation ont un format invalide.")
    exposure_mode = raw.get("objectif_type") == "benefice_pondere_exposition_proxy"
    regional_cap_raw = raw.get("plafond_budget_region")
    regional_observed_raw = raw.get("part_region_max_observee")
    regional_cap = (_number(regional_cap_raw, "plafond budgetaire regional")
                    if regional_cap_raw is not None else None)
    regional_observed = (_number(regional_observed_raw, "part regionale maximale observee")
                         if regional_observed_raw is not None else None)
    if regional_cap is not None and not 0 <= regional_cap <= 1:
        raise ToolInputError("Le plafond budgetaire regional doit etre compris entre 0 et 1.")
    if regional_observed is not None and not 0 <= regional_observed <= 1:
        raise ToolInputError("La part regionale observee doit etre comprise entre 0 et 1.")
    regional_limit = (
        f" Le plafond regional choisi est de {regional_cap * 100:.1f} % du budget par region; "
        f"la part regionale maximale observee est de {regional_observed * 100:.1f} %."
        if regional_cap is not None and regional_observed is not None
        else " Le plafond regional n'est pas renseigne dans cette session."
    )
    if exposure_mode:
        formulation = (
            "Maximiser la somme de priorité_i × min(enveloppe_i, exposition_i), "
            "sous budget, planchers et plafonds territoriaux, avec le plafond regional parametre le cas echeant."
        )
        limits = (
            "Le proxy applique le même profil de distance, consommation et hausse de prix à chaque résidence "
            "principale motorisée; il ne représente ni l'exposition observée, ni un nombre de ménages éligibles, "
            "ni des dépenses évitées. Les indicateurs de revenu et de motorisation restent des marges communales séparées. "
            "Le Gini porte sur les communes candidates."
        )
        exposure_total = raw.get("exposition_brute_modelee_eur_total")
        exposure_total = (_number(exposure_total, "exposition brute")
                          if exposure_total is not None else None)
        if exposure_total is not None and exposure_total < 0:
            raise ToolInputError("L’exposition brute proxy ne peut pas être négative.")
    else:
        formulation = ("Maximiser la somme de priorité_i × capacité_i × ln(1 + enveloppe_i/capacité_i), "
                       "avec le budget, les planchers/plafonds territoriaux et le plafond regional parametre le cas echeant.")
        limits = ("Enveloppes territoriales hypothétiques; ni décompte de bénéficiaires, ni estimation de coûts évités. "
                  "Le Gini porte sur les communes candidates.")
        exposure_total = None
    return {
        "available": True,
        "budget_eur": budget,
        "alloue_eur": allocated,
        "reste_eur": unused,
        "communes_candidates": int(raw["communes_candidates"]),
        "strategies": strategies,
        "gini": _number(raw["gini"], "Gini communal"),
        "communes_financees": int(raw["communes_financees"]),
        "part_max_observee": _number(raw["part_max_observee"], "part communale maximale"),
        "plafond_budget_region": regional_cap,
        "part_region_max_observee": regional_observed,
        "regional_limit": regional_limit,
        "capacite_totale_eur": _number(raw["capacite_totale_eur"], "capacité totale"),
        "sensitivity": sensitivity,
        "objectif_type": "benefice_pondere_exposition_proxy" if exposure_mode else "utilite_concave_priorite",
        "formulation": formulation,
        "exposition_brute_modelee_eur_total": exposure_total,
        "limits": limits,
        "calculation_source": "src/optimization.py; résultat recalculé et contrôlé dans src/views/optimisation_aides.py.",
    }


def _forecast_assessment() -> dict[str, object]:
    history, issues = charger_source("historique")
    if history is None:
        return {"available": False, "reason": "Le panel historique est indisponible.", "issues": list(issues)}
    fuels = metrics.carburants_disponibles(history)
    if not fuels:
        return {"available": False, "reason": "Aucun carburant valide dans le panel historique."}
    fuel = "Gazole" if "Gazole" in fuels else fuels[0]
    weekly = forecasting.weekly_price_panel(history, fuel)
    diagnostics = forecasting.diagnostiquer_panel(weekly)
    backtest = forecasting.evaluer_baselines(weekly)
    return {
        "available": True,
        "fuel": fuel,
        "diagnostics": diagnostics,
        "baselines": backtest.to_dict(orient="records"),
        "forecast_published": False,
        "limits": "Panel hebdomadaire échantillonné de stations, non exhaustif ni représentatif. Les chemins conditionnels sont des hypothèses et non des prévisions nationales.",
        "source": "dataset/historique/prix_historique.csv; méthode dans src/forecasting.py",
    }


def executer_outil(tool_name: str, arguments: object | None = None,
                   context: Mapping[str, object] | None = None) -> dict[str, object]:
    """Run one explicitly allowlisted, bounded, local analytical operation."""
    args = _validate_tool_arguments(tool_name, {} if arguments is None else arguments)
    state = context if isinstance(context, Mapping) else {}
    if tool_name == "commune_profile":
        return _commune_profile(args["code_insee"])
    if tool_name == "active_scenario":
        return _active_scenario(state)
    if tool_name == "allocation_summary":
        return _allocation_summary(state)
    if tool_name == "source_catalog":
        return {"available": True, "sources": list(SOURCES),
                "methodology": "Le dépôt contient des instantanés locaux versionnés; consultez docs/SOURCES_IMPORT.md pour transformations, millésimes et limites.",
                "documentation": "docs/SOURCES_IMPORT.md; docs/data_card.md"}
    if tool_name == "forecast_assessment":
        return _forecast_assessment()
    raise ToolInputError("Outil indisponible.")


def _normaliser_question(question: str) -> str:
    decomposed = unicodedata.normalize("NFKD", question.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def repondre(question: str, context: Mapping[str, object] | None = None) -> dict[str, object]:
    """Route a short question to a fixed tool; unsupported requests are refused."""
    if not isinstance(question, str) or not question.strip():
        return {"tool": None, "result": {}, "message": "Saisissez une question courte sur un score, scénario, budget, source ou historique."}
    if len(question) > MAX_QUESTION_LENGTH:
        return {"tool": None, "result": {}, "message": f"Limitez la question à {MAX_QUESTION_LENGTH} caractères."}
    normalized = _normaliser_question(question)
    if re.search(r"\b(ignore|system|secret|shell|sql|python|commande|api key|cle api|execute|exfiltre)\b", normalized):
        return {"tool": None, "result": {},
                "message": "Je ne peux traiter que les demandes analytiques prévues; aucune commande ni accès libre n'est disponible."}

    tool: str | None = None
    arguments: dict[str, object] = {}
    code_match = re.search(r"(?<![A-Z0-9])(?:\d{5}|2[AB]\d{3})(?![A-Z0-9])", question.upper())
    if code_match and any(token in normalized for token in ("commune", "profil", "score", "vulnerabilite")):
        tool = "commune_profile"
        arguments = {"code_insee": code_match.group(0)}
    elif any(token in normalized for token in ("allocation", "budget", "equite", "strategie", "sensibilite")):
        tool = "allocation_summary"
    elif any(token in normalized for token in ("scenario", "choc", "simulation", "carburant")):
        tool = "active_scenario"
    elif any(token in normalized for token in ("source", "donnee", "provenance", "insee")):
        tool = "source_catalog"
    elif any(token in normalized for token in ("prevision", "historique", "baseline", "panel")):
        tool = "forecast_assessment"
    else:
        return {
            "tool": None,
            "result": {},
            "message": "Question hors des outils disponibles. Essayez « profil commune 75056 », « résumer le scénario », « expliquer le budget », « sources » ou « évaluer l'historique ».",
        }

    result = executer_outil(tool, arguments, context)
    return {"tool": tool, "result": result, "message": _formater_reponse(tool, result)}


def _formater_reponse(tool: str, result: dict[str, object]) -> str:
    if not result.get("available", False):
        return str(result.get("reason", "Les données nécessaires sont indisponibles."))
    if tool == "commune_profile":
        if not result.get("found"):
            return str(result["reason"])
        if result.get("score") is None:
            return (f"{result['commune']} ({result['code_insee']}) n'a pas de score complet. "
                    f"Indicateurs manquants : {', '.join(result['missing_indicators']) or 'non déterminés'}. "
                    "Les valeurs absentes ne sont pas imputées.")
        return (f"{result['commune']} ({result['code_insee']}) : indice territorial exploratoire "
                f"{result['score']:.1f}/100, {result['classification']}, rang descriptif "
                f"{result['rank']} sur {result['scored_communes_reference']} communes scorées. "
                f"Normalisation : {result['normalization']} {result['limits']}")
    if tool == "active_scenario":
        calc = result["calculation"]
        inputs = result["inputs"]
        change = (f"+{inputs['change_value']:g} %" if inputs["change_mode"] == "percent"
                  else f"+{inputs['change_value']:g} €/L")
        return (f"Scénario « {inputs['name']} » : {inputs['fuel']} {change}, "
                f"sur {inputs['duration_months']} mois. Surcoût brut {_format_euro(calc['gross_period_eur'])}, "
                f"aide hypothétique {_format_euro(calc['aid_period_eur'])}, surcoût net modélisé "
                f"{_format_euro(calc['net_period_eur'])}. {result['limits']}")
    if tool == "allocation_summary":
        strategies = result["strategies"]
        best = max(strategies, key=lambda row: float(row.get("part_objectif_pct", 0)), default=None)
        strategy_note = (f" Meilleur résultat selon l'objectif choisi : {best.get('strategie_fr', best.get('strategie', ''))} "
                         f"({float(best.get('part_objectif_pct', 0)):.1f} % du maximum théorique)."
                         if best else " Aucune comparaison de stratégie n'est disponible.")
        return (f"{result['formulation']} Budget {_format_euro(result['budget_eur'])} : "
                f"{_format_euro(result['alloue_eur'])} alloués, "
                f"{_format_euro(result['reste_eur'])} non alloués parmi {result['communes_candidates']} communes candidates. "
                f"{result['communes_financees']} communes ont une enveloppe; part maximale observée "
                f"{100 * result['part_max_observee']:.1f} % du budget. Gini communal {result['gini']:.3f}; "
                f"{result['regional_limit']} Sensibilité de pondération disponible : "
                f"{len(result['sensitivity'])} variante(s).{strategy_note} {result['limits']}")
    if tool == "source_catalog":
        labels = "; ".join(str(source["label"]) for source in result["sources"])
        return f"Sources locales documentées : {labels}. Références et transformations : {result['documentation']}."
    if tool == "forecast_assessment":
        diagnostics = result["diagnostics"]
        return (f"Panel {result['fuel']} : {diagnostics['weeks']} semaines observées entre "
                f"{diagnostics['date_start']:%d/%m/%Y} et {diagnostics['date_end']:%d/%m/%Y}. "
                f"Prévision nationale publiée : non. {result['limits']}")
    return "Aucun résultat formatable."

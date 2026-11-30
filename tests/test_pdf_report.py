from src.pdf_report import generer_rapport_decision
from src.simulation import FuelShockScenario


def test_report_contains_a_valid_pdf_from_scenario_and_allocation_context():
    scenario = FuelShockScenario(
        name="Choc national", fuel="Gazole", baseline_price_eur_litre=1.5,
        change_mode="percent", change_value=30, annual_distance_km=12_000,
        consumption_l_100km=6.5, duration_months=12, annual_aid_eur=100,
        annual_income_eur=24_000, geographic_scope="France entière",
        geographic_code=None, public_budget_eur=100_000_000,
    )
    context = {
        "active_scenario": scenario.to_dict(),
        "selected_commune": {
            "code_insee": "01001", "nom_commune": "Alpha", "score_vulnerabilite": 75.0,
            "classement": "Q4 · scores les plus élevés", "rang": 3, "communes_reference": 100,
            "indicateurs": {
                "revenu_median_uc": {"valeur": 12000, "poids_pct": 33.333, "contribution_points": 27.1},
                "part_voiture_travail": {"valeur": 80, "poids_pct": 33.333, "contribution_points": 25.0},
                "taux_motorisation": {"valeur": 90, "poids_pct": 33.333, "contribution_points": 22.9},
            },
        },
        "allocation_result": {
            "budget_eur": 100_000_000, "alloue_eur": 95_000_000, "reste_eur": 5_000_000,
            "communes_candidates": 100, "communes_financees": 100, "part_max_observee": 0.05,
            "gini": 0.38, "capacite_totale_eur": 150_000_000,
            "strategies": [{
                "strategie": "optimisee", "strategie_fr": "Objectif pondéré",
                "allocation_eur": 95_000_000, "reste_budget_eur": 5_000_000,
                "part_objectif_pct": 98.2,
            }],
            "sensitivity": [{
                "indicateur": "Mobilité", "variation_poids": "+20 %",
                "part_budget_redistribuee_pct": 12.5,
                "communes_allocation_modifiee_pct": 18.0,
                "part_top10_conservee": 0.8,
            }],
        },
    }
    pdf = generer_rapport_decision(context)
    assert pdf.startswith(b"%PDF-")
    assert pdf.rstrip().endswith(b"%%EOF")
    assert len(pdf) > 4_000


def test_report_rejects_empty_or_inconsistent_context():
    try:
        generer_rapport_decision({})
    except ValueError as exc:
        assert "Transmettez" in str(exc)
    else:
        raise AssertionError("An empty report must be rejected")

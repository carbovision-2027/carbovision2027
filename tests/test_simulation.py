import pytest

from src import simulation as sim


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

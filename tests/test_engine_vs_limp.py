"""Face à un limp en BB : le tapis à tapis profond n'est recommandé qu'avec des données (R4, 3.3) ; prior de fold borné
par Nash selon la profondeur ; à tapis court le tapis reste la ligne de référence."""
from pathlib import Path

import pytest

from core.decision.engine import Engine
from core.parser.spots import extract_spots
from core.parser.winamax import parse_history_text
from core.population.store import PopulationLookup
from db import connect

HAND = """Winamax Poker - Tournament "Expresso" buyIn: 0.92€ + 0.08€ level: {level} - HandId: #9000000000000000001-1-1790000000 - Holdem no limit ({sb}/{bb}) - 2026/09/21 20:26:56 UTC
Table: 'Expresso(1188818722)#0' 3-max (real money) Seat #1 is the button
Seat 1: VillainX ({stack})
Seat 2: Hero ({stack})
*** ANTE/BLINDS ***
VillainX posts small blind {sb}
Hero posts big blind {bb}
Dealt to Hero [{c1} {c2}]
*** PRE-FLOP *** 
VillainX calls {sb}
Hero checks
*** FLOP *** [3c 9s 4h]
Hero checks
VillainX checks
*** TURN *** [3c 9s 4h][7d]
Hero bets {bb}
VillainX folds
Hero collected {pot} from pot
*** SUMMARY ***
Total pot {pot} | No rake
Board: [3c 9s 4h 7d]
Seat 2: Hero (big blind) won {pot}
"""


def _eval(tmp_path, cards=("Kd", "Kh"), sb=10, bb=20, stack=500, level=1, pop=None):
    text = HAND.format(level=level, sb=sb, bb=bb, stack=stack, c1=cards[0], c2=cards[1], pot=3 * bb)
    t = parse_history_text(text, hero="Hero", source="test")
    hand = t.hands[0]
    spots = extract_spots(hand)
    spot = next(s for s in spots if s.street == "preflop")
    conn = connect(tmp_path / "pop.db")
    if pop:
        for node_key, depth, metric, succ, trials in pop:
            conn.execute("""INSERT INTO population_stats (stake, node_key, depth_band, villain_type, metric, successes, trials, window, updated_at)
                            VALUES (?, ?, ?, 'rec', ?, ?, ?, 'cumul', '2026-10-24T00:00:00+00:00')""", (1.0, node_key, depth, metric, succ, trials))
        conn.commit()
    eng = Engine(PopulationLookup(conn, 1.0), 1.0)
    return eng.evaluate(spot, hand, "rec"), spot


def test_kk_vs_limp_25bb_without_data_isos_not_shove(tmp_path):
    ev, spot = _eval(tmp_path)
    assert spot.eff_stack_bb == pytest.approx(25.0) and spot.facing == "limp"
    by = {o.name: o for o in ev.options}
    assert ev.verdict.best_option == "iso", ev.verdict
    assert ev.verdict.verdict in ("missed_value", "mistake")           # checker KK à 25 BB reste un manque
    # le tapis reste évalué, affiché, mais écarté de la recommandation (n < 30) avec la raison
    assert by["shove"].detail.get("excluded"), by["shove"].detail
    # prior de fold borné par Nash à cette profondeur : ≈ 1 − 0,85 × call Nash (≈ 82 % à 20 BB, plus à 25)
    assert by["shove"].fold_equity_observed >= 0.78
    assert "R4" in " ".join(ev.verdict.notes) or any("R4" in str(v) for v in ev.slots.values())


def test_kk_vs_limp_8bb_shove_is_reference(tmp_path):
    ev, spot = _eval(tmp_path, sb=50, bb=100, stack=800, level=4)
    assert spot.eff_stack_bb == pytest.approx(8.0)
    assert ev.verdict.best_option == "shove"
    by = {o.name: o for o in ev.options}
    assert not by["shove"].detail.get("excluded")


def test_kk_vs_limp_25bb_with_data_can_shove(tmp_path):
    # le limpeur paie les tapis très large à cette profondeur (n = 120, 35 % de folds, rétréci ≈ 53 %) : les données priment
    _, spot = _eval(tmp_path)
    ev, _ = _eval(tmp_path, pop=[(spot.node_key, spot.depth_band, "fold_to_shove_over_limp", 42, 120)])
    by = {o.name: o for o in ev.options}
    assert not by["shove"].detail.get("excluded")
    assert ev.verdict.best_option == "shove"


def test_weak_hand_vs_limp_25bb_check(tmp_path):
    ev, _ = _eval(tmp_path, cards=("7d", "2c"))
    assert ev.verdict.best_option == "check"
    assert ev.verdict.verdict in ("good", "strong", "borderline", "neutral")

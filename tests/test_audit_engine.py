"""Audit indépendant (docs/AUDIT_INDEPENDANT.md) : causes racines corrigées, une classe de test par cause.

1. Face à un tapis plus gros que le tapis du héros, seul le pot payable compte (équité requise, EV de payer).
2. La range du pousseur se lit à la profondeur héros / pousseur, pas au plus petit tapis de la table.
3. Quand un garde-fou (R1, R2, R3…) s'applique sans données contraires, la « bonne réponse » enseignée est l'action de la
   règle ; les actions bloquées sont écartées (jamais « meilleure option »).
4. Zone d'ouverture du bouton à ≥ 16 BB : la liste publiée (GTO Gecko 25 BB) tranche, pas un classement par équité.
5. Une relance libre (3 BB) premier à parler est jugée comme une relance, pas comme un tapis.
6. Comptabilité du pot préflop (relance 2 BB payée = 4 BB tête-à-tête ; tapis payé = 2 × tapis effectif).
7. Face à une relance à 20–25 BB, une main forte 3-bet (≈ 3× la relance) : le tapis n'est pas la référence (3.2).
8. SB tête-à-tête à 8–10 BB : le min-raise n'est pas la référence sans données (3.3 : limp / tapis).
"""
import pytest

from core.decision.engine import Engine
from core.parser.spots import extract_spots
from core.parser.winamax import parse_history_text
from core.population.store import PopulationLookup
from db import connect
from tests.test_engine_defaults import _hand


def _evaluate(tmp_path, text, street, action=None, villain="rec", pop=None):
    t = parse_history_text(text, hero="Hero", source="test")
    hand = t.hands[0]
    spots = extract_spots(hand)
    cands = [s for s in spots if s.street == street and (action is None or s.action_taken == action)]
    assert cands, [(s.street, s.action_taken) for s in spots]
    conn = connect(tmp_path / "pop.db")
    for node_key, depth, metric, succ, trials in pop or []:
        conn.execute("""INSERT INTO population_stats (stake, node_key, depth_band, villain_type, metric, successes, trials, window, updated_at)
                        VALUES (?, ?, ?, 'rec', ?, ?, ?, 'cumul', '2026-10-25T00:00:00+00:00')""", (1.0, node_key, depth, metric, succ, trials))
    conn.commit()
    eng = Engine(PopulationLookup(conn, 1.0), 1.0)
    return eng.evaluate(cands[0], hand, villain), cands[0]


def _by(ev):
    return {o.name: o for o in ev.options}


# ------------------------------------------------------------------------------------------------ 1. pot payable

def test_call_vs_shove_bigger_than_hero_stack_uses_playable_pot(tmp_path):
    # SB à 30 BB fait tapis, le héros (BB) n'a que 10 BB : il joue pour 2 × 10 BB, pas pour 31 BB
    text = _hand([(1, "VillainX"), (2, "Hero")], 1, 50, 100, "Kd 4d",
                 [("BLINDS", None, ["VillainX posts small blind 50", "Hero posts big blind 100"]),
                  ("PRE-FLOP", None, ["VillainX raises 2950 to 3000 and is all-in", "Hero folds"])], 3100, "VillainX",
                 stacks={"VillainX": 3000, "Hero": 1000})
    ev, spot = _evaluate(tmp_path, text, "preflop", action="fold")
    assert spot.facing == "shove" and spot.to_call_bb == pytest.approx(9.0)
    assert ev.slots["required_equity"] == pytest.approx(9 / 20, abs=0.01)
    call = _by(ev)["call"]
    assert call.ev == pytest.approx(call.equity * 20 - 9, abs=0.05)
    assert ev.verdict.best_option == "fold"


def test_call_vs_shove_short_hero_very_short_still_calls(tmp_path):
    # héros à 2 BB face à un tapis de 26 BB : il joue pour 4 BB, à payer 1 BB → 25 % requis : J6o paie
    text = _hand([(1, "VillainX"), (2, "Hero")], 1, 50, 100, "Jd 6c",
                 [("BLINDS", None, ["VillainX posts small blind 50", "Hero posts big blind 100"]),
                  ("PRE-FLOP", None, ["VillainX raises 2600 to 2650 and is all-in", "Hero folds"])], 2750, "VillainX",
                 stacks={"VillainX": 2650, "Hero": 200})
    ev, spot = _evaluate(tmp_path, text, "preflop", action="fold")
    assert ev.slots["required_equity"] == pytest.approx(1 / 4, abs=0.01)
    assert ev.verdict.best_option == "call"


# ------------------------------------------------------------------------------------------------ 2. profondeur de la range

def test_shove_range_depth_is_hero_vs_villain_not_table_minimum(tmp_path):
    # un troisième joueur à 1 BB est encore dans le coup (à tapis) : la range du pousseur (52 BB vs 22 BB) se lit à 22 BB
    text = _hand([(1, "VillainB"), (2, "VillainA"), (3, "Hero")], 1, 50, 100, "Kd 4d",
                 [("BLINDS", None, ["VillainA posts small blind 50", "Hero posts big blind 100"]),
                  ("PRE-FLOP", None, ["VillainB calls 100 and is all-in", "VillainA raises 5150 to 5200 and is all-in", "Hero folds"])],
                 5400, "VillainA", stacks={"VillainB": 100, "VillainA": 5200, "Hero": 2200})
    ev, spot = _evaluate(tmp_path, text, "preflop", action="fold")
    assert spot.facing == "shove" and spot.eff_stack_bb == pytest.approx(1.0)
    assert ev.slots["shove_range_pct"] < 0.45, ev.slots["shove_range_source"]
    # pot payable : 22 (pousseur plafonné) + 1 (joueur à tapis) + 1 (blinde du héros) = 24 avant le call de 21
    assert ev.slots["required_equity"] == pytest.approx(21 / 45, abs=0.02)
    assert ev.verdict.best_option == "fold"


# ------------------------------------------------------------------------------------------------ 3. garde-fous

def _showdown_call_shove(hero_cards):
    return _hand([(1, "VillainX"), (2, "Hero")], 1, 50, 100, hero_cards,
                 [("BLINDS", None, ["VillainX posts small blind 50", "Hero posts big blind 100"]),
                  ("PRE-FLOP", None, ["VillainX raises 1200 to 1250 and is all-in", "Hero calls 1150"]),
                  ("FLOP", "2c 7d 9h", []), ("TURN", "Ts", []), ("RIVER", "3d", [])], 2500, "VillainX", stacks={"VillainX": 1250, "Hero": 1250})


def test_r3_violation_teaches_fold_and_excludes_call(tmp_path):
    ev, spot = _evaluate(tmp_path, _showdown_call_shove("Kd 8c"), "preflop", action="call")
    assert ev.verdict.guardrail_violated == "R3" and ev.verdict.verdict == "mistake"
    assert ev.verdict.best_option == "fold"
    assert _by(ev)["call"].detail.get("excluded") and "R3" in str(_by(ev)["call"].detail["excluded"])
    assert ev.verdict.delta_ev >= 0.5


def test_r3_in_grid_hand_is_not_blocked(tmp_path):
    ev, spot = _evaluate(tmp_path, _showdown_call_shove("Ad Kc"), "preflop", action="call")
    assert ev.verdict.guardrail_violated is None
    assert ev.verdict.best_option == "call"


def test_r1_violation_teaches_fold(tmp_path):
    # top paire au flop, relance > pot d'un joueur à 25 BB, le héros fait tapis : R1 → jeter est la réponse enseignée
    text = _hand([(1, "VillainX"), (2, "Hero")], 1, 10, 20, "Kh Js",
                 [("BLINDS", None, ["VillainX posts small blind 10", "Hero posts big blind 20"]),
                  ("PRE-FLOP", None, ["VillainX raises 20 to 40", "Hero calls 20"]),
                  ("FLOP", "Kd 7s 2c", ["Hero bets 40", "VillainX raises 160 to 200", "Hero raises 300 to 500 and is all-in", "VillainX calls 300"]),
                  ("TURN", "9h", []), ("RIVER", "3d", [])], 1080, "VillainX")
    ev, spot = _evaluate(tmp_path, text, "flop", action="shove")
    assert spot.facing == "raise_postflop" and spot.hero_hand_class == "top_pair"
    assert ev.verdict.guardrail_violated == "R1" and ev.verdict.verdict == "mistake"
    assert ev.verdict.best_option == "fold", ev.verdict
    for name in ("call", "shove", "raise"):
        if name in _by(ev):
            assert _by(ev)[name].detail.get("excluded"), name


def test_r2_weak_pair_river_bet_teaches_check(tmp_path):
    text = _hand([(1, "VillainX"), (2, "Hero")], 1, 10, 20, "8c 5d",
                 [("BLINDS", None, ["VillainX posts small blind 10", "Hero posts big blind 20"]),
                  ("PRE-FLOP", None, ["VillainX calls 10", "Hero checks"]),
                  ("FLOP", "Kd 8s 2c", ["Hero checks", "VillainX checks"]), ("TURN", "9h", ["Hero checks", "VillainX checks"]),
                  ("RIVER", "Ad", ["Hero bets 20", "VillainX folds"])], 60, "Hero")
    ev, spot = _evaluate(tmp_path, text, "river")
    assert spot.hero_hand_class in ("weak_pair", "mid_pair")
    assert ev.verdict.guardrail_violated == "R2"
    assert ev.verdict.best_option == "check", ev.verdict


# ------------------------------------------------------------------------------------------------ 4. liste du bouton

def _btn_open(cards, line):
    return _hand([(1, "Hero"), (2, "VillainA"), (3, "VillainB")], 1, 10, 20, cards,
                 [("BLINDS", None, ["VillainA posts small blind 10", "VillainB posts big blind 20"]),
                  ("PRE-FLOP", None, line)], 30 if line[0].endswith("folds") else 60, "VillainB" if line[0].endswith("folds") else "Hero")


def test_btn_open_published_list_small_pair_and_suited_connector_are_opens(tmp_path):
    ev, spot = _evaluate(tmp_path, _btn_open("2d 2h", ["Hero raises 20 to 40", "VillainA folds", "VillainB folds"]), "preflop")
    assert spot.eff_stack_bb == pytest.approx(25) and spot.hero_position == "BTN"
    assert ev.verdict.verdict in ("good", "strong", "borderline"), ev.verdict
    assert ev.slots.get("zone_fr") == "dans la zone à jouer"
    ev2, _ = _evaluate(tmp_path, _btn_open("6s 5s", ["Hero folds", "VillainA folds"]), "preflop")
    assert ev2.verdict.verdict == "missed_value" and ev2.verdict.best_option == "minraise"
    # jouée dans la zone : la ligne standard jouée est la bonne réponse, pas « jeter » (EV brute approchée)
    ev3, _ = _evaluate(tmp_path, _btn_open("6s 5s", ["Hero raises 20 to 40", "VillainA folds", "VillainB folds"]), "preflop")
    assert ev3.verdict.best_option == "minraise" and ev3.verdict.verdict in ("good", "strong")


def test_btn_open_published_list_offsuit_junk_is_a_fold(tmp_path):
    ev, _ = _evaluate(tmp_path, _btn_open("Jd 4c", ["Hero raises 20 to 40", "VillainA folds", "VillainB folds"]), "preflop")
    assert ev.verdict.verdict == "mistake" and ev.verdict.leak_family == "preflop_too_wide"
    ev2, _ = _evaluate(tmp_path, _btn_open("9d 3c", ["Hero folds", "VillainA folds"]), "preflop")
    assert ev2.verdict.verdict == "good"


# ------------------------------------------------------------------------------------------------ 5. relance libre

def test_free_raise_first_in_is_judged_as_a_raise_not_a_shove(tmp_path):
    text = _hand([(1, "Hero"), (2, "VillainX")], 1, 10, 20, "Ad Qh",
                 [("BLINDS", None, ["Hero posts small blind 10", "VillainX posts big blind 20"]),
                  ("PRE-FLOP", None, ["Hero raises 50 to 60", "VillainX folds"])], 80, "Hero", stacks={"Hero": 400, "VillainX": 400})
    ev, spot = _evaluate(tmp_path, text, "preflop")
    assert spot.action_taken == "raise"
    assert ev.verdict.taken in ("minraise", "raise")
    assert ev.verdict.verdict in ("good", "strong", "borderline")


# ------------------------------------------------------------------------------------------------ 6. comptabilité du pot

def test_preflop_open_pot_accounting_hu(tmp_path):
    text = _hand([(1, "Hero"), (2, "VillainX")], 1, 50, 100, "Ad 5h",
                 [("BLINDS", None, ["Hero posts small blind 50", "VillainX posts big blind 100"]),
                  ("PRE-FLOP", None, ["Hero raises 900 to 1000 and is all-in", "VillainX folds"])], 1100, "Hero", stacks={"Hero": 1000, "VillainX": 1000})
    ev, spot = _evaluate(tmp_path, text, "preflop")
    by = _by(ev)
    assert by["shove"].detail["pot_if_called"] == pytest.approx(20.0)
    assert by["shove"].detail["cost"] == pytest.approx(9.5)
    assert by["minraise"].detail["pot_if_called"] == pytest.approx(4.0)
    assert by["minraise"].detail["cost"] == pytest.approx(1.5)
    assert by["limp"].detail["cost"] == pytest.approx(0.5)


# ------------------------------------------------------------------------------------------------ 7. 3-bet à 20–25 BB

def _bb_vs_btn_minraise(cards, stacks_bb, line):
    s = int(stacks_bb * 20)
    return _hand([(1, "VillainA"), (2, "VillainB"), (3, "Hero")], 1, 10, 20, cards,
                 [("BLINDS", None, ["VillainB posts small blind 10", "Hero posts big blind 20"]),
                  ("PRE-FLOP", None, ["VillainA raises 20 to 40", "VillainB folds"] + line)], 70, "VillainA",
                 stacks={"VillainA": s, "VillainB": s, "Hero": s})


def test_facing_minraise_25bb_strong_hand_3bets_not_shove(tmp_path):
    ev, spot = _evaluate(tmp_path, _bb_vs_btn_minraise("9d 9h", 25, ["Hero folds"]), "preflop")
    by = _by(ev)
    assert "3bet" in by and by["3bet"].size_bb == pytest.approx(6.0)
    assert by["shove"].detail.get("excluded")
    assert ev.verdict.best_option == "3bet", ev.verdict


def test_facing_minraise_16bb_strong_hand_shoves(tmp_path):
    ev, spot = _evaluate(tmp_path, _bb_vs_btn_minraise("9d 9h", 16, ["Hero folds"]), "preflop")
    assert ev.verdict.best_option == "shove", ev.verdict


def test_facing_minraise_25bb_trash_folds(tmp_path):
    ev, spot = _evaluate(tmp_path, _bb_vs_btn_minraise("7d 2h", 25, ["Hero folds"]), "preflop")
    assert ev.verdict.best_option == "fold"


# ------------------------------------------------------------------------------------------------ 8. SB HU 8–10 BB

def test_sb_hu_9bb_minraise_not_reference_without_data(tmp_path):
    text = _hand([(1, "Hero"), (2, "VillainX")], 1, 50, 100, "Kd 7h",
                 [("BLINDS", None, ["Hero posts small blind 50", "VillainX posts big blind 100"]),
                  ("PRE-FLOP", None, ["Hero raises 100 to 200", "VillainX folds"])], 300, "Hero", stacks={"Hero": 900, "VillainX": 900})
    ev, spot = _evaluate(tmp_path, text, "preflop")
    assert spot.eff_stack_bb == pytest.approx(9.0)
    assert _by(ev)["minraise"].detail.get("excluded")
    assert ev.verdict.best_option in ("limp", "shove", "fold")

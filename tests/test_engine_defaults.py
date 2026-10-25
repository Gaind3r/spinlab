"""Garde-fous par défaut (sans données, n < 30) : tapis d'ouverture à tapis profond, main forte à 11–15 BB, re-tapis bluff,
range de re-tapis sur relance, bluffs postflop (premier à parler, relance-bluff, bluff-catch river), taille de value."""
import pytest

from core.decision.engine import Engine
from core.parser.spots import extract_spots
from core.parser.winamax import parse_history_text
from core.population.store import PopulationLookup
from db import connect

HEAD = """Winamax Poker - Tournament "Expresso" buyIn: 0.92€ + 0.08€ level: {level} - HandId: #9000000000000000002-1-1790000001 - Holdem no limit ({sb}/{bb}) - 2026/09/21 20:26:56 UTC
Table: 'Expresso(1188818722)#0' 3-max (real money) Seat #{button} is the button
"""


def _hand(seats, button, sb, bb, hero_cards, streets, pot, winner, level=1, stacks=None):
    """`seats` : [(seat, name)] ; `streets` : [(titre, board|None, [lignes d'action])] ; `pot` : total ; `winner` : nom."""
    txt = HEAD.format(level=level, sb=sb, bb=bb, button=button)
    for i, (seat, name) in enumerate(seats):
        txt += f"Seat {seat}: {name} ({(stacks or {}).get(name, 500)})\n"
    txt += "*** ANTE/BLINDS ***\n"
    for line in streets[0][2]:
        txt += line + "\n"
    txt += f"Dealt to Hero [{hero_cards}]\n"
    boards = []
    for title, board, lines in streets[1:]:
        if board:
            boards.append(board)
            txt += f"*** {title} *** [{board}]\n" if title == "FLOP" else f"*** {title} *** [{' '.join(boards[:-1])}][{board}]\n"
        else:
            txt += f"*** {title} *** \n"
        for line in lines:
            txt += line + "\n"
    txt += f"{winner} collected {pot} from pot\n*** SUMMARY ***\nTotal pot {pot} | No rake\n"
    if boards:
        txt += f"Board: [{' '.join(boards)}]\n"
    txt += f"Seat {[s for s, n in seats if n == winner][0]}: {winner} won {pot}\n"
    return txt


def _evaluate(tmp_path, text, street, action=None):
    t = parse_history_text(text, hero="Hero", source="test")
    hand = t.hands[0]
    spots = extract_spots(hand)
    cands = [s for s in spots if s.street == street and (action is None or s.action_taken == action)]
    assert cands, [(s.street, s.action_taken) for s in spots]
    conn = connect(tmp_path / "pop.db")
    eng = Engine(PopulationLookup(conn, 1.0), 1.0)
    return eng.evaluate(cands[0], hand, "rec"), cands[0]


def _by(ev):
    return {o.name: o for o in ev.options}


# ------------------------------------------------------------------------------------------------------ préflop

def test_open_aa_25bb_minraise_not_shove(tmp_path):
    text = _hand([(1, "Hero"), (2, "VillainX")], 1, 10, 20, "Ad Ah",
                 [("BLINDS", None, ["Hero posts small blind 10", "VillainX posts big blind 20"]),
                  ("PRE-FLOP", None, ["Hero raises 20 to 40", "VillainX folds"])], 60, "Hero")
    ev, spot = _evaluate(tmp_path, text, "preflop")
    assert spot.facing == "nothing" and spot.eff_stack_bb == pytest.approx(25)
    by = _by(ev)
    assert by["shove"].detail.get("excluded")
    assert ev.verdict.best_option in ("minraise", "limp")
    assert ev.verdict.verdict in ("good", "strong", "borderline")


def test_open_13bb_strong_hand_minraise_but_medium_hand_may_shove(tmp_path):
    def hand(cards):
        return _hand([(1, "Hero"), (2, "VillainX")], 1, 50, 100, cards,
                     [("BLINDS", None, ["Hero posts small blind 50", "VillainX posts big blind 100"]),
                      ("PRE-FLOP", None, ["Hero raises 100 to 200", "VillainX folds"])], 300, "Hero", level=4, stacks={"Hero": 1300, "VillainX": 1300})
    ev, spot = _evaluate(tmp_path, hand("Ad Ah"), "preflop")
    assert spot.eff_stack_bb == pytest.approx(13)
    assert _by(ev)["shove"].detail.get("excluded")
    ev2, _ = _evaluate(tmp_path, hand("Ah 5h"), "preflop")
    assert not _by(ev2)["shove"].detail.get("excluded")


def test_bb_vs_raise_12bb_trash_no_bluff_reshove(tmp_path):
    text = _hand([(1, "VillainX"), (2, "Hero")], 1, 10, 20, "7d 2c",
                 [("BLINDS", None, ["VillainX posts small blind 10", "Hero posts big blind 20"]),
                  ("PRE-FLOP", None, ["VillainX raises 50 to 60", "Hero folds"])], 80, "VillainX", stacks={"Hero": 240, "VillainX": 240})
    ev, spot = _evaluate(tmp_path, text, "preflop")
    assert spot.facing in ("raise", "minraise") and spot.eff_stack_bb == pytest.approx(12)
    assert _by(ev)["shove"].detail.get("excluded")
    assert ev.verdict.best_option == "fold" and ev.verdict.verdict in ("good", "strong", "borderline")


def test_btn_opened_facing_3bet_jam_25bb_a9o_folds(tmp_path):
    text = _hand([(1, "Hero"), (2, "VillainA"), (3, "VillainB")], 1, 10, 20, "Ad 9c",
                 [("BLINDS", None, ["VillainA posts small blind 10", "VillainB posts big blind 20"]),
                  ("PRE-FLOP", None, ["Hero raises 20 to 40", "VillainA raises 490 to 500 and is all-in", "VillainB folds", "Hero folds"])],
                 560, "VillainA")
    ev, spot = _evaluate(tmp_path, text, "preflop", action="fold")
    assert spot.facing == "shove"
    assert ev.verdict.best_option == "fold", ev.verdict
    assert "re-tapis" in str(ev.slots.get("shove_range_source"))


# ------------------------------------------------------------------------------------------------------ postflop

def _limped_hu(hero_cards, flop_lines, turn=None, river=None, pot=60, winner="VillainX", hero_seat=2):
    seats = [(1, "VillainX"), (2, "Hero")] if hero_seat == 2 else [(1, "Hero"), (2, "VillainX")]
    sb_name = "VillainX" if hero_seat == 2 else "Hero"
    bb_name = "Hero" if hero_seat == 2 else "VillainX"
    streets = [("BLINDS", None, [f"{sb_name} posts small blind 10", f"{bb_name} posts big blind 20"]),
               ("PRE-FLOP", None, [f"{sb_name} calls 10", f"{bb_name} checks"]),
               ("FLOP", "Kd 7s 2c", flop_lines)]
    if turn:
        streets.append(("TURN", "9h", turn))
    if river:
        streets.append(("RIVER", "3d", river))
    return _hand(seats, 1, 10, 20, hero_cards, streets, pot, winner)


def test_flop_air_facing_bet_no_bluff_raise(tmp_path):
    text = _limped_hu("5h 4d", ["Hero checks", "VillainX bets 20", "Hero folds"], pot=60)
    ev, spot = _evaluate(tmp_path, text, "flop", action="fold")
    assert spot.hero_hand_class in ("nothing", "draw")
    by = _by(ev)
    for name in ("raise", "shove"):
        if name in by:
            assert by[name].detail.get("excluded"), name
    assert ev.verdict.best_option == "fold"


def test_flop_cbet_air_hu_aggressor_allowed_but_not_multiway(tmp_path):
    # tête-à-tête, héros agresseur préflop en position : la petite mise de continuation reste une ligne de référence
    text = _hand([(1, "Hero"), (2, "VillainX")], 1, 10, 20, "5h 4d",
                 [("BLINDS", None, ["Hero posts small blind 10", "VillainX posts big blind 20"]),
                  ("PRE-FLOP", None, ["Hero raises 20 to 40", "VillainX calls 20"]),
                  ("FLOP", "Kd 7s 2c", ["VillainX checks", "Hero bets 27", "VillainX folds"])], 107, "Hero")
    ev, spot = _evaluate(tmp_path, text, "flop")
    by = _by(ev)
    assert not by["bet_small"].detail.get("excluded")
    assert by["bet_big"].detail.get("excluded")
    # à trois joueurs, pas de bluff pur : toutes les mises sont écartées, la référence est le check
    text3 = _hand([(1, "Hero"), (2, "VillainA"), (3, "VillainB")], 1, 10, 20, "5h 4d",
                  [("BLINDS", None, ["VillainA posts small blind 10", "VillainB posts big blind 20"]),
                   ("PRE-FLOP", None, ["Hero calls 20", "VillainA calls 10", "VillainB checks"]),
                   ("FLOP", "Kd 7s 2c", ["VillainA checks", "VillainB checks", "Hero bets 30", "VillainA folds", "VillainB folds"])], 90, "Hero")
    ev3, spot3 = _evaluate(tmp_path, text3, "flop")
    by3 = _by(ev3)
    assert all(by3[n].detail.get("excluded") for n in by3 if n.startswith("bet"))
    assert ev3.verdict.best_option == "check"


def test_river_ace_high_facing_bet_folds_without_data(tmp_path):
    text = _limped_hu("Ah 5s", ["Hero checks", "VillainX checks"], turn=["Hero checks", "VillainX checks"],
                      river=["Hero checks", "VillainX bets 20", "Hero folds"], pot=60)
    ev, spot = _evaluate(tmp_path, text, "river", action="fold")
    assert spot.hero_hand_class == "nothing"
    assert _by(ev)["call"].detail.get("excluded")
    assert ev.verdict.best_option == "fold"


def test_top_pair_first_to_act_bets_medium_not_pot(tmp_path):
    text = _hand([(1, "Hero"), (2, "VillainX")], 1, 10, 20, "Kh Js",
                 [("BLINDS", None, ["Hero posts small blind 10", "VillainX posts big blind 20"]),
                  ("PRE-FLOP", None, ["Hero raises 20 to 40", "VillainX calls 20"]),
                  ("FLOP", "Kd 7s 2c", ["VillainX checks", "Hero bets 80", "VillainX folds"])], 160, "Hero")
    ev, spot = _evaluate(tmp_path, text, "flop")
    assert spot.hero_hand_class == "top_pair"
    by = _by(ev)
    assert by["bet_big"].detail.get("excluded")
    assert ev.verdict.best_option in ("bet_medium", "bet_small")
    assert ev.slots["evidence"]["level"] in ("regle", "modele", "tendance", "mesure", "calcule")


# ------------------------------------------------------------------------------------------------------ sur-call

def _overcall_hand(hero_cards):
    # 15/30 : le bouton pousse 80 (2,67 BB), la SB paie avec 13 BB derrière, la BB (héros) décide pour 50 de plus
    return _hand([(1, "Jorgee"), (2, "Gary"), (3, "Hero")], 1, 15, 30, hero_cards,
                 [("BLINDS", None, ["Gary posts small blind 15", "Hero posts big blind 30"]),
                  ("PRE-FLOP", None, ["Jorgee raises 80 to 80 and is all-in", "Gary calls 65", "Hero folds"]),
                  ("FLOP", "Kd 7s 2c", ["Gary checks"]), ("TURN", "9h", ["Gary checks"]), ("RIVER", "3d", ["Gary checks"])],
                 190, "Gary", stacks={"Jorgee": 80, "Gary": 396, "Hero": 960})


def test_overcall_short_shove_with_trash_folds(tmp_path):
    ev, spot = _evaluate(tmp_path, _overcall_hand("2c 6d"), "preflop", action="fold")
    assert spot.facing == "shove" and spot.to_call_bb == pytest.approx(1.67, abs=0.01)
    assert ev.slots["overcall"] and ev.slots["overcall"]["caller"] == "Gary"
    assert ev.verdict.best_option == "fold", (ev.verdict, ev.slots["overcall"])
    assert ev.slots["evidence"]["level"] == "regle"


def test_overcall_short_shove_with_strong_hand_calls(tmp_path):
    ev, _ = _evaluate(tmp_path, _overcall_hand("Ad Kd"), "preflop", action="fold")
    assert ev.verdict.best_option == "call"

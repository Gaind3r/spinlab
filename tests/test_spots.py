"""Spots (section 5.3) : une ligne par décision du héros, état reconstitué, classes de main, textures, rang 169,
invariants sur les historiques complets (`fulldata`)."""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from core.equity.engine import HAND_CLASSES
from core.models import Action
from core.parser import load_source
from core.parser.handclass import (HAND_CLASS_ORDER, PREFLOP_RANK_PATH, board_texture, classify_hand, preflop_rank,
                                   preflop_ranking)
from core.parser.spots import (ACTIONS_TAKEN, DEPTH_BANDS, FACINGS, FACINGS_POSTFLOP_AGGRESSIVE, SIZE_BANDS, Spot,
                               action_taken_label, acting_order, after_midnight_paris, depth_band, extract_spots,
                               facing_from_actions, is_deep, size_band)

ROOT = Path(__file__).resolve().parent.parent
NODE_KEY_RE = re.compile(
    r"^(preflop|flop|turn|river)\|\d\|(BTN|SB|BB)\|(" + "|".join(FACINGS) + r")\|(" + "|".join(DEPTH_BANDS) + r")\|("
    + "|".join(re.escape(b) for b in SIZE_BANDS) + r"|-)$"
)


# ----------------------------------------------------------------------------------------------------------------
# fixtures
# ----------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def spots_by_hand(fixtures_dir: Path) -> dict:
    out = {}
    for t in load_source(fixtures_dir):
        for h in t.hands:
            out[(t.id, h.idx)] = (h, extract_spots(h))
    return out


def _spot(spots_by_hand, tid, idx, street, nth=0) -> Spot:
    _, spots = spots_by_hand[(tid, idx)]
    return [s for s in spots if s.street == street][nth]


def _act(street, ord_, player, type_, amount, to_amount, pot_before, to_call, stack_before, allin=False) -> Action:
    return Action(street=street, ord=ord_, player=player, type=type_, amount=amount, to_amount=to_amount,
                  pot_before=pot_before, to_call=to_call, stack_before=stack_before, is_allin=allin)


def _spots_table_columns() -> list[str]:
    sql = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    body = re.search(r"CREATE TABLE IF NOT EXISTS spots \((.*?)\n\);", sql, re.S).group(1)
    cols = []
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith(("UNIQUE", "PRIMARY", "--")):
            continue
        cols.append(line.split()[0])
    return cols


# ----------------------------------------------------------------------------------------------------------------
# extraction sur les fixtures
# ----------------------------------------------------------------------------------------------------------------
def test_one_spot_per_hero_voluntary_action(spots_by_hand):
    total = 0
    for (tid, idx), (h, spots) in spots_by_hand.items():
        vol = [a for a in h.actions if a.player == h.hero and a.voluntary]
        assert len(spots) == len(vol), (tid, idx)
        assert [s.action_ord for s in spots] == [a.ord for a in vol]
        for s in spots:
            assert s.hand_id == h.id and s.tournament_id == tid
            assert s.facing in FACINGS and s.action_taken in ACTIONS_TAKEN and s.depth_band in DEPTH_BANDS
            assert s.features["action_type"] in ("fold", "check", "call", "bet", "raise")
        total += len(spots)
    assert total > 60


def test_preflop_spots_have_class_169(spots_by_hand):
    for (tid, idx), (h, spots) in spots_by_hand.items():
        for s in spots:
            if s.street == "preflop":
                assert s.hero_hand_class in HAND_CLASSES, (tid, idx)
                assert 1 <= s.hero_hand_detail["rank169"] <= 169
                assert s.hero_hand_detail["cls"] == s.hero_hand_class
                assert s.board_texture == {} and s.spr is None
    s = _spot(spots_by_hand, 1188818722, 1, "preflop")
    assert s.hero_hand_class == "AA" and s.hero_hand_detail["rank169"] == 1
    assert _spot(spots_by_hand, 1197475549, 5, "preflop").hero_hand_class == "QQ"
    assert _spot(spots_by_hand, 1188818722, 4, "preflop").hero_hand_class == "K7o"


def test_eff_stack_matches_stacks(spots_by_hand):
    for (tid, idx), (h, spots) in spots_by_hand.items():
        for s in spots:
            folded = {a.player for a in h.actions if a.type == "fold" and a.ord < s.action_ord}
            live = [p for p in h.players if p.name not in folded]
            assert s.eff_stack_bb == round(min(p.stack_start for p in live) / h.bb, 2), (tid, idx, s.action_ord)
            assert s.eff_stack_bb <= s.features["hero_stack_bb"]
            assert s.players_in_hand == len(live)
    assert _spot(spots_by_hand, 1188818722, 7, "preflop").eff_stack_bb == 8.57       # 343 / 40 (le héros)
    assert _spot(spots_by_hand, 1188818722, 8, "preflop").eff_stack_bb == 2.92       # 117 / 40 (la SB à tapis)
    assert _spot(spots_by_hand, 1188818722, 1, "preflop").eff_stack_bb == 25.0


def test_facing_limp_in_big_blind(spots_by_hand):
    s = _spot(spots_by_hand, 1188818722, 2, "preflop")          # BTN limpe, SB complète, héros BB
    assert s.facing == "limp" and s.facing_size_band is None
    assert s.hero_position == "BB" and s.to_call_bb == 0 and s.pot_odds is None
    assert s.villain == "Villain3B" and s.features["limpers"] == ["Villain3B", "Villain3A"]
    assert s.action_taken == "check" and s.players_in_hand == 3
    assert s.node_key == "preflop|3|BB|limp|18–25|-"
    s2 = _spot(spots_by_hand, 1206610705, 9, "preflop")         # vrai tête-à-tête : SB limpe, héros BB pousse
    assert s2.heads_up and s2.facing == "limp" and s2.villain == "Villain1A"
    assert s2.action_taken == "shove" and s2.features["is_allin_decision"]
    s3 = _spot(spots_by_hand, 1188818722, 3, "preflop")         # héros SB face au limp du bouton
    assert s3.facing == "limp" and s3.hero_position == "SB" and s3.to_call_bb == 0.5 and s3.action_taken == "fold"


def test_facing_shove_when_villain_all_in(spots_by_hand):
    s = _spot(spots_by_hand, 1188818722, 5, "turn")             # SB mise 430 à tapis au turn, héros couvert
    assert s.facing == "shove" and s.facing_size_band == "all-in"
    assert s.features["is_allin_decision"] and s.action_taken == "fold"
    assert s.features["facing_raw"] == "bet"
    s2 = _spot(spots_by_hand, 1188818722, 8, "preflop")         # SB pousse 117, héros BB 706 paie
    assert s2.facing == "shove" and s2.villain == "Villain3A" and s2.villain_stack_bb == 2.92
    assert s2.villain_deep is False and s2.action_taken == "call" and not s2.features["is_allin_decision"]
    assert s2.pot_odds == round(77 / (157 + 77), 4) and s2.villain_shown == "Tc Js"
    s3 = _spot(spots_by_hand, 1206610705, 8, "flop")            # donk à tapis de la SB → shove (raw = donk)
    assert s3.facing == "shove" and s3.features["facing_raw"] == "donk" and s3.action_taken == "call"
    s4 = _spot(spots_by_hand, 1197475549, 4, "preflop", nth=1)  # héros a min-relancé, la SB pousse par-dessus
    assert s4.facing == "shove" and s4.features["facing_raw"] == "3bet" and s4.action_taken == "fold"


def test_pot_odds_and_spr_plausible(spots_by_hand):
    h, spots = spots_by_hand[(1197475549, 2)]                   # BB paie un min-raise, check/call flop et turn, fold river
    flop_call = [s for s in spots if s.street == "flop"][1]
    assert flop_call.facing == "bet" and flop_call.facing_size_band == "<45"
    assert flop_call.pot_odds == round(32 / (122 + 32), 4) and flop_call.spr == round(460 / 90, 2)
    river = [s for s in spots if s.street == "river"][1]
    assert river.facing == "bet" and river.facing_size_band == "45–80"
    assert river.pot_odds == round(170 / (432 + 170), 4) and river.action_taken == "fold"   # le pot inclut la mise
    sprs = [s.spr for s in spots if s.street != "preflop"]
    assert sprs == sorted(sprs, reverse=True) and all(x > 0 for x in sprs)
    for (_, _), (h, sp) in spots_by_hand.items():
        for s in sp:
            if s.to_call_bb > 0:
                assert s.pot_odds is not None and 0 < s.pot_odds < 1
            else:
                assert s.pot_odds is None
            if s.street == "preflop":
                assert s.spr is None
            else:
                assert s.spr is not None and s.spr >= 0 and s.features["spr_at_decision"] is not None
    assert _spot(spots_by_hand, 1188818722, 1, "flop").spr == 5.11  # 460 / 90 après min-raise payé, SB couchée


def test_depth_bands():
    assert depth_band(3) == "≤7" and depth_band(7.4) == "≤7" and depth_band(7.6) == "8–12"
    assert depth_band(12.4) == "8–12" and depth_band(12.6) == "13–17" and depth_band(17.4) == "13–17"
    assert depth_band(17.6) == "18–25" and depth_band(25) == "18–25" and depth_band(40) == "18–25"
    assert not is_deep(25.0) and is_deep(26) and is_deep(25.5)


def test_depth_band_on_fixtures(spots_by_hand):
    assert _spot(spots_by_hand, 1188818722, 1, "preflop").depth_band == "18–25"
    assert _spot(spots_by_hand, 1188818722, 1, "preflop").features["deep"] is False
    assert _spot(spots_by_hand, 1188818722, 4, "preflop").depth_band == "13–17"     # 14,33 BB
    assert _spot(spots_by_hand, 1188818722, 7, "preflop").depth_band == "8–12"      # 8,57 BB
    assert _spot(spots_by_hand, 1188818722, 8, "preflop").depth_band == "≤7"        # 2,92 BB
    for (_, _), (h, sp) in spots_by_hand.items():
        for s in sp:
            assert s.depth_band == depth_band(s.eff_stack_bb)


def test_node_key_format(spots_by_hand):
    for (_, _), (h, sp) in spots_by_hand.items():
        for s in sp:
            assert NODE_KEY_RE.match(s.node_key), s.node_key
            parts = s.node_key.split("|")
            assert parts == [s.street, str(s.players_in_hand), s.hero_position, s.facing, s.depth_band,
                             s.facing_size_band or "-"]
    assert _spot(spots_by_hand, 1197475549, 2, "preflop").node_key == "preflop|2|BB|minraise|18–25|>120"


def test_to_row_serializable_and_matches_schema(spots_by_hand):
    cols = _spots_table_columns()
    assert "id" in cols and "features_json" in cols
    expected = set(cols) - {"id"}
    for (_, _), (h, sp) in spots_by_hand.items():
        for s in sp:
            row = s.to_row()
            assert set(row) == expected, set(row) ^ expected
            json.dumps(row)
            assert isinstance(row["heads_up"], int) and row["villain_deep"] in (0, 1, None)
            assert json.loads(row["features_json"])["bb"] == h.bb
            assert isinstance(json.loads(row["hero_hand_detail_json"]), dict)


def test_action_taken_labels(spots_by_hand):
    h, spots = spots_by_hand[(1188818722, 1)]
    assert [s.action_taken for s in spots] == ["minraise", "bet"]
    assert spots[0].features["size_bb"] == 2.0 and spots[1].size_taken_pct_pot == 50.0
    assert _spot(spots_by_hand, 1188818722, 4, "preflop").action_taken == "limp"        # bouton
    assert _spot(spots_by_hand, 1188818722, 17, "preflop").action_taken == "limp"       # SB en tête-à-tête
    assert _spot(spots_by_hand, 1206610705, 7, "preflop").action_taken == "minraise"    # SB à 3, 2 BB exactement
    assert _spot(spots_by_hand, 1206610705, 7, "flop").size_taken_pct_pot == 25.0
    s = _spot(spots_by_hand, 1197475549, 5, "preflop")
    assert s.facing == "minraise" and s.action_taken == "shove" and s.features["is_allin_decision"]
    assert _spot(spots_by_hand, 1188818722, 7, "preflop").action_taken == "shove"       # open-jam du bouton
    assert _spot(spots_by_hand, 1206610705, 3, "preflop").facing == "raise"             # SB relance à 2,5 BB
    assert _spot(spots_by_hand, 1206610705, 3, "preflop").action_taken == "call"


def test_facing_donk_bet_and_villain(spots_by_hand):
    h, spots = spots_by_hand[(1188818722, 4)]                   # héros BTN limpe, mise flop ; la SB mène turn et river
    turn = [s for s in spots if s.street == "turn"][0]
    assert turn.facing == "donk" and turn.facing_size_band == "<45" and turn.villain == "Villain3B"
    assert turn.features["aggressor_prev_street"] == h.hero and turn.features["hero_was_aggressor_prev_street"]
    river = [s for s in spots if s.street == "river"][0]
    assert river.facing == "bet" and river.villain_shown == "Jc Kc"
    flop = [s for s in spots if s.street == "flop"][0]
    assert flop.facing == "nothing" and flop.villain == "Villain3B" and flop.players_in_hand == 3


def test_postflop_classes_and_textures_on_fixtures(spots_by_hand):
    assert _spot(spots_by_hand, 1188818722, 1, "flop").hero_hand_class == "overpair"        # AA sur 3-K-4
    assert _spot(spots_by_hand, 1206610705, 7, "flop").hero_hand_class == "set_plus"        # 22 sur 5-2-4
    assert _spot(spots_by_hand, 1188818722, 5, "turn").hero_hand_class == "top_pair"        # T2 sur 7-5-9-T
    assert _spot(spots_by_hand, 1206610705, 6, "river").hero_hand_class == "two_pair"       # 93 sur 9-8-4-T-3
    s = _spot(spots_by_hand, 1206610705, 3, "flop")                                         # A4 sur J-J-2
    assert s.hero_hand_class == "nothing" and s.board_texture["paired"] and s.hero_hand_detail["kicker_rank"] == 14
    assert s.facing == "bet" and s.action_taken == "fold"
    s2 = _spot(spots_by_hand, 1206610705, 8, "flop")                                        # A2s sur Ad 3d 7s
    assert s2.hero_hand_class == "top_pair" and s2.hero_hand_detail["kicker_rank"] == 2
    assert s2.board_texture["villain_capped"] and s2.board_texture["suits"] == "two_tone"
    for (_, _), (h, sp) in spots_by_hand.items():
        for s in sp:
            if s.street != "preflop":
                assert s.hero_hand_class in HAND_CLASS_ORDER
                assert s.board_texture["n_cards"] == len(s.features["board"])


def test_heads_up_flag_and_positions(spots_by_hand):
    for (tid, idx), (h, sp) in spots_by_hand.items():
        for s in sp:
            assert s.hero_position in ("BTN", "SB", "BB")
            if s.heads_up:
                assert s.players_in_hand == 2 and s.hero_position in ("SB", "BB") and s.features["players_dealt"] == 2
    s = _spot(spots_by_hand, 1197475549, 2, "preflop")           # 3 servis, SB couchée → 2 en jeu, pas un HU
    assert s.players_in_hand == 2 and not s.heads_up and s.features["players_live"] == 2


def test_after_midnight_and_context(spots_by_hand):
    h, _ = spots_by_hand[(1188818722, 1)]
    late = replace(h, played_at=datetime(2026, 10, 21, 23, 30, tzinfo=timezone.utc))      # 01h30 à Paris
    assert after_midnight_paris(late.played_at) is True
    assert extract_spots(late)[0].after_midnight is True
    assert extract_spots(h)[0].after_midnight is False                                      # 22h26 à Paris
    ctx = {"tables_open": 2, "session_minute": 37, "after_midnight": False, "post_loss_window": True}
    s = extract_spots(late, ctx)[0]
    assert (s.tables_open, s.session_minute, s.after_midnight, s.post_loss_window) == (2, 37, False, True)
    assert s.villain_type is None


# ----------------------------------------------------------------------------------------------------------------
# helpers purs
# ----------------------------------------------------------------------------------------------------------------
def test_acting_order(spots_by_hand):
    h, _ = spots_by_hand[(1188818722, 1)]                       # BTN Hero (siège 2), SB Villain3B (3), BB Villain3A (1)
    assert acting_order(h, "preflop") == ["Hero", "Villain3B", "Villain3A"]
    assert acting_order(h, "flop") == ["Villain3B", "Villain3A", "Hero"]
    hu, _ = spots_by_hand[(1188818722, 12)]                     # HU : SB (bouton) parle d'abord préflop, BB postflop
    assert acting_order(hu, "preflop")[0] == "Villain3B" and acting_order(hu, "flop")[0] == "Hero"


def test_facing_from_actions_preflop_pure():
    posts = [_act("preflop", 0, "V", "post_sb", 10, 10, 0, 0, 500), _act("preflop", 1, "H", "post_bb", 20, 20, 10, 10, 500)]
    live, order = {"H", "V"}, ["V", "H"]
    f = facing_from_actions("preflop", "H", posts + [_act("preflop", 2, "V", "raise", 30, 40, 30, 10, 490)], 20, 20, 480,
                            {"V": 460, "H": 480}, live, order)
    assert (f.facing, f.villain, f.size_band, f.n_raises) == ("minraise", "V", "80–120", 1)   # +30 sur 30
    f = facing_from_actions("preflop", "H", posts + [_act("preflop", 2, "V", "raise", 50, 60, 30, 10, 490)], 20, 40, 480,
                            {"V": 440, "H": 480}, live, order)
    assert f.facing == "raise" and f.facing_raw == "raise"
    f = facing_from_actions("preflop", "H", posts + [_act("preflop", 2, "V", "raise", 490, 500, 30, 10, 490, True)], 20,
                            480, 480, {"V": 0, "H": 480}, live, order)
    assert f.facing == "shove" and f.size_band == "all-in" and f.facing_raw == "raise"
    # relance à 12 BB avec 25 BB : à payer 11 BB ≥ 50 % du tapis effectif restant (13 BB) → shove de fait
    f = facing_from_actions("preflop", "H", posts + [_act("preflop", 2, "V", "raise", 230, 240, 30, 10, 490)], 20, 220, 480,
                            {"V": 260, "H": 480}, live, order)
    assert f.facing == "shove" and f.facing_raw == "raise" and f.size_band == "all-in"
    # relance à 8 BB : à payer 7 BB < 50 % de 17 BB → simple relance
    f = facing_from_actions("preflop", "H", posts + [_act("preflop", 2, "V", "raise", 150, 160, 30, 10, 490)], 20, 140, 480,
                            {"V": 340, "H": 480}, live, order)
    assert f.facing == "raise"
    f = facing_from_actions("preflop", "H", posts + [_act("preflop", 2, "V", "call", 10, 20, 30, 10, 490)], 20, 0, 480,
                            {"V": 480, "H": 480}, live, order)
    assert f.facing == "limp" and f.villain == "V" and f.limpers == ["V"] and f.size_band is None
    f = facing_from_actions("preflop", "V", posts, 20, 10, 490, {"V": 490, "H": 480}, live, order)
    assert f.facing == "nothing" and f.villain == "H"
    # 3-bet : héros relance, adversaire sur-relance
    seq = posts + [_act("preflop", 2, "H", "raise", 20, 40, 30, 0, 480), _act("preflop", 3, "V", "raise", 90, 100, 70, 30, 490)]
    f = facing_from_actions("preflop", "H", seq, 20, 60, 460, {"V": 400, "H": 460}, live, order)
    assert f.facing == "3bet" and f.n_raises == 2


def test_facing_from_actions_postflop_pure():
    live, order = {"H", "V"}, ["V", "H"]                        # V hors position
    seq = [_act("flop", 4, "V", "check", 0, 0, 80, 0, 460), _act("flop", 5, "H", "bet", 40, 40, 80, 0, 460),
           _act("flop", 6, "V", "raise", 120, 120, 120, 40, 460)]
    f = facing_from_actions("flop", "H", seq, 20, 80, 420, {"V": 340, "H": 420}, live, order, prev_aggressor="H")
    assert f.facing == "checkraise" and f.size_band == "80–120" and f.hero_checked is False
    seq = [_act("flop", 4, "V", "bet", 40, 40, 80, 0, 460)]
    f = facing_from_actions("flop", "H", seq, 20, 40, 460, {"V": 420, "H": 460}, live, order, prev_aggressor="H")
    assert f.facing == "donk" and f.size_band == "45–80"
    f = facing_from_actions("flop", "H", seq, 20, 40, 460, {"V": 420, "H": 460}, live, order, prev_aggressor="V")
    assert f.facing == "bet"
    f = facing_from_actions("flop", "H", seq, 20, 40, 460, {"V": 420, "H": 460}, live, order, prev_aggressor=None)
    assert f.facing == "bet"                                    # pot limpé : pas de donk
    # grosse mise postflop non all-in : reste « bet » (la bande dit la taille)
    seq = [_act("flop", 4, "V", "bet", 120, 120, 80, 0, 460)]
    f = facing_from_actions("flop", "H", seq, 20, 120, 460, {"V": 340, "H": 460}, live, order, prev_aggressor="V")
    assert f.facing == "bet" and f.size_band == ">120"
    f = facing_from_actions("flop", "H", [], 20, 0, 460, {"V": 460, "H": 460}, live, order, prev_aggressor="V")
    assert f.facing == "nothing" and f.villain == "V"


def test_action_taken_label_pure():
    live, order = {"H", "V"}, ["V", "H"]
    call = _act("preflop", 2, "H", "call", 10, 20, 30, 10, 490)
    assert action_taken_label(call, "preflop", "SB", 2, 20, 0, [], False, None, live, order) == "limp"
    assert action_taken_label(call, "preflop", "SB", 3, 20, 0, ["V"], False, None, live, order) == "complete"
    assert action_taken_label(call, "preflop", "BTN", 3, 20, 0, [], False, None, live, order) == "limp"
    assert action_taken_label(call, "preflop", "BB", 3, 20, 1, [], False, None, live, order) == "call"
    raise_ = _act("preflop", 2, "H", "raise", 30, 40, 30, 10, 490)
    assert action_taken_label(raise_, "preflop", "SB", 2, 20, 0, [], False, None, live, order) == "minraise"
    assert action_taken_label(raise_, "preflop", "BB", 3, 20, 0, ["V"], False, None, live, order) == "iso"
    assert action_taken_label(raise_, "preflop", "BB", 3, 20, 1, [], False, None, live, order) == "3bet"
    big = _act("preflop", 2, "H", "raise", 50, 60, 30, 10, 490)
    assert action_taken_label(big, "preflop", "BTN", 3, 20, 0, [], False, None, live, order) == "raise"
    jam = _act("preflop", 2, "H", "raise", 490, 500, 30, 10, 490, True)
    assert action_taken_label(jam, "preflop", "BTN", 3, 20, 0, [], False, None, live, order) == "shove"
    bet = _act("flop", 5, "H", "bet", 40, 40, 80, 0, 460)
    assert action_taken_label(bet, "flop", "BB", 2, 20, 1, [], False, "H", live, ["H", "V"]) == "bet"
    assert action_taken_label(bet, "flop", "BB", 2, 20, 1, [], False, "V", live, ["H", "V"]) == "donk"
    cr = _act("flop", 6, "H", "raise", 120, 120, 120, 40, 460)
    assert action_taken_label(cr, "flop", "BB", 2, 20, 1, [], True, "V", live, ["H", "V"]) == "checkraise"
    assert action_taken_label(cr, "flop", "BB", 2, 20, 1, [], False, "V", live, ["H", "V"]) == "raise"


def test_size_band():
    assert size_band(20) == "<45" and size_band(44.9) == "<45" and size_band(45) == "45–80"
    assert size_band(79.9) == "45–80" and size_band(80) == "80–120" and size_band(120) == "80–120"
    assert size_band(120.1) == ">120" and size_band(None) is None and size_band(10, allin=True) == "all-in"


# ----------------------------------------------------------------------------------------------------------------
# classify_hand / board_texture / preflop_rank
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("hero, board, cls, pair_rank, kicker, draw", [
    ("Kc 5c", "Kd 7c 8d", "top_pair", 13, 5, None),
    ("7s 8c", "Qc 5h Js", "nothing", None, 8, None),
    ("Ah Th", "2h 7h Kd", "draw", None, 14, "flush_draw"),
    ("Qd Qc", "Td 6c 9s", "overpair", 12, None, None),
    ("5c Kc", "Kd 7c 8d 5s", "two_pair", 13, None, None),
    ("Jd Js", "Jh 6c 2d", "set_plus", 11, None, None),
    ("9d 8c", "7h 6s 5d", "straight_plus", None, None, None),
    ("Ac 4h", "Jd Js 2c", "nothing", None, 14, None),              # paire du tableau seulement
    ("As 5s", "5d Kc Kh", "weak_pair", 5, 14, None),               # « deux paires » eval7 = petite paire du héros
    ("9h 9d", "Kc Kd 4s", "weak_pair", 9, None, None),
    ("Jh Jd", "Kc 7d 4s", "mid_pair", 11, None, None),
    ("Ks 5h", "Kd Kc 7s", "set_plus", 13, None, None),
    ("Ah 2d", "Kc Kd 7s 7h 3c", "nothing", None, 14, None),
    ("Ah 2d", "5c 6d 7s 8h 9c", "nothing", None, 14, None),        # quinte sur le tableau : le héros joue le tableau
    ("Tc 2d", "5c 6d 7s 8h 9c", "straight_plus", None, None, None),
    ("9c 8d", "7h 6s 2d", "draw", None, 9, "oesd"),
    ("Jc 9d", "Th 8s 2d", "draw", None, 11, "oesd"),               # double ventral = 8 outs
    ("Ah 3h", "2h 4c Kd", "draw", None, 14, "gutshot"),
    ("Qh Jh", "Th 9h 2c", "draw", None, 12, "combo"),
    ("7d 7c", "7h 7s 2c", "straight_plus", None, None, None),      # carré → meilleure catégorie
    ("Ad Kd", "Kc 7d 2d 9s", "top_pair", 13, 14, "flush_draw"),
    ("Qs Jd", "Qc Th 9d 2c 4s", "top_pair", 12, 11, None),         # river : plus de tirage
])
def test_classify_hand(hero, board, cls, pair_rank, kicker, draw):
    info = classify_hand(hero, board.split())
    assert info.cls == cls, info
    assert info.pair_rank == pair_rank and info.kicker_rank == kicker and info.draw_type == draw, info


def test_classify_hand_details():
    info = classify_hand("Kc 5c", ["Kd", "7c", "8d"])
    assert not info.is_top_pair_good_kicker and not info.redraw and info.outs == 0 and info.handtype == "Pair"
    assert classify_hand("Kc Tc", ["Kd", "7c", "8d"]).is_top_pair_good_kicker
    info = classify_hand("Ad Kd", ["Kc", "7d", "2d", "9s"])
    assert info.redraw and info.outs == 9 and info.is_top_pair_good_kicker
    assert classify_hand("Ah Th", ["2h", "7h", "Kd"]).outs == 9
    assert classify_hand("9c 8d", ["7h", "6s", "2d"]).outs == 8
    assert classify_hand("Qh Jh", ["Th", "9h", "2c"]).outs == 15
    assert classify_hand("Ah Kh", ["Qh", "Jh", "2c"]).outs == 12                   # couleur + ventral
    assert classify_hand("Ah 3h", ["2h", "4c", "Kd"]).redraw is False
    assert classify_hand("5c 5d", ["Kd", "7c", "8d", "5s"]).cls == "set_plus"
    assert classify_hand("Tc 9c", ["8c", "7c", "2d"]).cls == "draw"
    assert classify_hand("Tc 9c", ["8c", "7c", "2d"]).draw_type == "combo"
    d = classify_hand("Kc 5c", ["Kd", "7c", "8d"]).to_dict()
    assert set(d) >= {"cls", "pair_rank", "kicker_rank", "redraw", "draw_type", "is_top_pair_good_kicker", "outs"}
    with pytest.raises(ValueError):
        classify_hand("Kc 5c", ["Kd", "7c"])
    with pytest.raises(ValueError):
        classify_hand("Kc", ["Kd", "7c", "8d"])


def test_board_texture():
    t = board_texture(["Kd", "7c", "8d"], 20)
    assert t["suits"] == "two_tone" and not t["paired"] and t["height"] == "high_card" and t["connected"]
    assert (t["top_rank"], t["second_rank"]) == (13, 8) and not t["villain_capped"] and not t["flush_possible"]
    assert board_texture(["Kd", "7c", "8d"], 8)["villain_capped"]                    # Roi-x sous 10 BB
    t = board_texture(["Js", "Jd", "9c"])
    assert t["paired"] and t["suits"] == "rainbow" and t["height"] == "mid" and not t["straight_four"]
    t = board_texture(["9h", "7h", "3h"])
    assert t["suits"] == "monotone" and t["height"] == "mid" and t["flush_possible"] and not t["connected"]
    t = board_texture(["7h", "5h", "3h"])
    assert t["height"] == "low" and t["suits"] == "monotone"
    assert board_texture(["Ah", "7c", "2d"], 20)["villain_capped"]                   # As-x : toujours cappé
    assert board_texture(["Ah", "7c", "2d"])["villain_capped"]
    t = board_texture(["5h", "6h", "7h", "8c"])
    assert t["straight_four"] and t["connected"] and t["suits"] == "monotone" and t["n_cards"] == 4
    t = board_texture(["Qd", "Tc", "2s", "9d", "Jd"])
    assert t["straight_four"] and t["flush_possible"] and t["suits"] == "rainbow"
    assert not board_texture(["9c", "7d", "3s"])["connected"]
    assert not board_texture(["Qd", "Tc", "2s"])["connected"]
    assert board_texture(["Tc", "8d", "6s"])["connected"]
    assert board_texture(["Ac", "2d", "9h"])["connected"]                             # A-2 adjacents (As bas)
    assert board_texture(["Kd", "7c"]) == {}


def test_preflop_rank_and_cache():
    ranking = preflop_ranking()
    assert set(ranking) == set(HAND_CLASSES) and sorted(ranking.values()) == list(range(1, 170))
    assert preflop_rank("AA") == 1 and preflop_rank("KK") == 2 and preflop_rank("32o") == 169
    assert preflop_rank("AKs") < preflop_rank("AKo") < preflop_rank("22")
    assert preflop_rank("T9s") < preflop_rank("T9o") and preflop_rank("A2o") < preflop_rank("72o")
    data = json.loads(Path(PREFLOP_RANK_PATH).read_text(encoding="utf-8"))
    assert data["label"] == "[CALCUL]" and data["version"] and data["date"] and len(data["ranking"]) == 169
    eq = {r["cls"]: r["equity"] for r in data["ranking"]}
    assert eq["AA"] > 0.84 and eq["32o"] < 0.34


# ----------------------------------------------------------------------------------------------------------------
# historiques complets
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.fulldata
def test_fulldata_spots_invariants(raw_dir: Path):
    ts = load_source(raw_dir)
    cols = set(_spots_table_columns()) - {"id"}
    n_spots = n_vol = 0
    facings, bands, actions, by_street = Counter(), Counter(), Counter(), Counter()
    for t in ts:
        for h in t.hands:
            spots = extract_spots(h, {"tables_open": 2})          # jamais d'exception, même sur le freeroll 6-max
            n_spots += len(spots)
            n_vol += len([a for a in h.actions if a.player == h.hero and a.voluntary])
            if t.ignored:
                continue
            for s in spots:
                ctx = (h.id, s.action_ord, s.street, s.facing, s.action_taken, s.to_call_bb, s.hero_position)
                facings[s.facing] += 1
                bands[s.depth_band] += 1
                actions[s.action_taken] += 1
                by_street[(s.street, s.facing)] += 1
                assert s.eff_stack_bb > 0 and s.pot_bb > 0 and s.to_call_bb >= 0, ctx
                assert s.depth_band == depth_band(s.eff_stack_bb) and s.players_in_hand in (2, 3), ctx
                assert s.facing in FACINGS and s.action_taken in ACTIONS_TAKEN and NODE_KEY_RE.match(s.node_key), ctx
                assert (s.facing_size_band is None) == (s.facing in ("nothing", "limp")), ctx
                assert (s.facing_size_band == "all-in") == (s.facing == "shove"), ctx
                if s.to_call_bb > 0:
                    assert s.pot_odds is not None and 0 < s.pot_odds < 1, ctx
                    assert s.action_taken != "check", ctx
                else:
                    assert s.pot_odds is None and s.action_taken not in ("fold", "call"), ctx
                if s.street == "preflop":
                    assert s.hero_hand_class in HAND_CLASSES and s.spr is None and s.board_texture == {}, ctx
                    if s.facing == "nothing":
                        # seuls le bouton et la SB parlent sans rien devant ; il reste au plus la BB à payer
                        assert s.hero_position != "BB" and s.to_call_bb <= 1.0, ctx
                    elif s.facing == "limp":
                        # en BB il n'y a rien à payer, en SB le complément de blinde
                        assert s.hero_position in ("SB", "BB") and s.to_call_bb <= 0.5, ctx
                        assert (s.to_call_bb == 0) == (s.hero_position == "BB") or s.features["hero_stack_bb"] < 1, ctx
                    else:
                        assert s.to_call_bb > 0, ctx
                    assert s.action_taken not in ("bet", "donk", "checkraise"), ctx
                else:
                    assert s.hero_hand_class in HAND_CLASS_ORDER and s.spr is not None and s.spr >= 0, ctx
                    assert s.board_texture and s.board_texture["n_cards"] == len(s.features["board"]), ctx
                    assert (s.to_call_bb > 0) == (s.facing in FACINGS_POSTFLOP_AGGRESSIVE), ctx
                    assert (s.to_call_bb == 0) == (s.facing == "nothing"), ctx
                    assert s.action_taken not in ("limp", "complete", "minraise", "3bet", "iso"), ctx
                    if s.action_taken in ("bet", "donk", "raise", "checkraise", "shove"):
                        assert s.size_taken_pct_pot is not None and s.size_taken_pct_pot > 0, ctx
                if s.villain is not None:
                    assert s.villain != h.hero and s.villain_stack_bb > 0 and s.villain_deep is not None, ctx
                row = s.to_row()
                assert set(row) == cols, ctx
                json.dumps(row)
    assert n_spots == n_vol and n_spots > 20_000
    print(f"\nspots : {n_spots} (= {n_vol} actions volontaires du héros) sur {len(ts)} tournois")
    print("facing :", dict(facings.most_common()))
    print("depth_band :", dict(bands.most_common()))
    print("action_taken :", dict(actions.most_common()))
    print("street × facing :", dict(sorted(by_street.items())))
    assert set(facings) == set(FACINGS)                            # chaque facing est observé au moins une fois
    assert set(bands) == set(DEPTH_BANDS)

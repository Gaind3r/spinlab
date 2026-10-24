"""Menu d'options complet de l'entraîneur + correspondance d'une action libre (façon Winamax) vers l'option évaluée."""
from core.trainer.menu import build_menu, match_action, score_choice


def _state(to_call=0.0, pot=3.0, stack=20.0, committed=0.0, street="flop"):
    return {"to_call_bb": to_call, "pot_bb": pot, "street": street,
            "seats": [{"is_hero": True, "stack_bb": stack, "committed_bb": committed, "name": "Toi"},
                      {"is_hero": False, "stack_bb": 20.0, "committed_bb": to_call, "name": "Adv"}]}


def _rows(**ev):
    return [{"option": o, "ev_bb": v} for o, v in ev.items()]


# --------------------------------------------------------------------------------------------------- build_menu

def test_menu_raw_when_answer_is_argmax():
    m = build_menu(answer="bet_small", taken="check", delta=0.8, rows=_rows(check=1.2, bet_small=2.0, bet_medium=1.5, bet_big=1.0), state=_state(pot=3.0))
    assert m["mode"] == "raw"
    by = {o["option"]: o for o in m["options"]}
    assert by["bet_small"]["ev_bb"] == 2.0 and by["check"]["ev_bb"] == 1.2
    assert by["bet_small"]["amount_bb"] == 1.0 and by["bet_big"]["amount_bb"] == 3.0


def test_menu_zone_when_answer_is_not_argmax():
    # zone préflop : la grille tranche pour « jeter » alors que l'EV brute de la relance est positive
    m = build_menu(answer="fold", taken="limp", delta=0.79, rows=_rows(fold=0.0, limp=-0.25, minraise=0.24, shove=-0.53), state=_state(to_call=0.5, pot=1.5, street="preflop"))
    assert m["mode"] == "zone"
    by = {o["option"]: o for o in m["options"]}
    assert by["fold"]["ev_bb"] == 0.79 and by["limp"]["ev_bb"] == 0.0
    assert by["minraise"]["ev_bb"] is None and by["shove"]["ev_bb"] is None
    assert m["note"]


def test_menu_adds_fold_when_facing_a_bet():
    m = build_menu(answer="call", taken="call", delta=0.0, rows=_rows(call=0.5, shove=-1.0), state=_state(to_call=4.0, pot=10.0))
    assert "fold" in {o["option"] for o in m["options"]}
    assert next(o for o in m["options"] if o["option"] == "fold")["ev_bb"] == 0.0


# --------------------------------------------------------------------------------------------------- match_action

def test_match_passive_and_fold():
    opts = build_menu("check", "bet_small", 0.3, _rows(check=1.0, bet_small=0.7, bet_medium=0.5, bet_big=0.1, shove=-2.0), _state(pot=4.0))["options"]
    assert match_action("fold", None, opts, _state(pot=4.0))[0] == "fold"
    assert match_action("check", None, opts, _state(pot=4.0))[0] == "check"
    opts2 = build_menu("limp", "fold", 0.1, _rows(fold=0.0, limp=0.1, minraise=-0.1, shove=-0.5), _state(to_call=0.5, pot=1.5, street="preflop"))["options"]
    assert match_action("call", None, opts2, _state(to_call=0.5, pot=1.5, street="preflop"))[0] == "limp"


def test_match_bets_by_pot_fraction_band():
    st = _state(pot=6.0, stack=20.0)
    opts = build_menu("bet_small", "check", 0.3, _rows(check=1.0, bet_small=1.3, bet_medium=1.1, bet_big=0.8, shove=-1.0), st)["options"]
    assert match_action("bet", 2.0, opts, st)[0] == "bet_small"       # 33 %
    assert match_action("bet", 3.0, opts, st)[0] == "bet_medium"      # 50 % → bande 45–80
    assert match_action("bet", 4.0, opts, st)[0] == "bet_medium"      # 67 %
    assert match_action("bet", 6.0, opts, st)[0] == "bet_big"         # pot
    assert match_action("bet", 9.0, opts, st)[0] == "bet_big"         # sur-mise → grosse
    assert match_action("bet", 20.0, opts, st)[0] == "shove"          # tout le tapis
    assert match_action("allin", None, opts, st)[0] == "shove"


def test_match_bet_band_absent_falls_back_to_nearest_with_note():
    st = _state(pot=6.0)
    opts = build_menu("bet_small", "check", 0.3, _rows(check=1.0, bet_small=1.3), st)["options"]
    oid, note = match_action("bet", 6.0, opts, st)
    assert oid == "bet_small" and "proche" in note


def test_match_preflop_raise_sizes():
    st = _state(to_call=0.5, pot=1.5, stack=20.0, committed=0.5, street="preflop")
    opts = build_menu("minraise", "limp", 0.4, _rows(fold=0.0, limp=-0.1, minraise=0.3, shove=-0.2), st)["options"]
    assert match_action("raise", 2.0, opts, st)[0] == "minraise"
    oid, note = match_action("raise", 2.5, opts, st)
    assert oid == "minraise" and note                                 # proche : classée comme 2 BB, avec note
    assert match_action("raise", 6.0, opts, st)[0] == "hors_menu"     # ni 2 BB ni tapis
    assert match_action("raise", 20.5, opts, st)[0] == "shove"        # tout le tapis (0,5 déjà engagé)


def test_match_raise_when_only_shove_is_aggressive():
    st = _state(to_call=0.0, pot=2.0, stack=9.0, committed=1.0, street="preflop")
    opts = build_menu("shove", "check", 0.5, _rows(check=0.0, shove=0.5), st)["options"]
    assert match_action("raise", 9.0, opts, st)[0] == "shove"
    assert match_action("raise", 3.0, opts, st)[0] == "hors_menu"


# --------------------------------------------------------------------------------------------------- score_choice

def test_score_raw_mode():
    st = _state(pot=6.0)
    m = build_menu("bet_small", "check", 0.3, _rows(check=1.0, bet_small=1.3, bet_medium=1.1, bet_big=0.8), st)
    assert score_choice(m, "bet_small") == (True, 0.0)
    assert score_choice(m, "check") == (False, 0.3)                   # option jouée : coût retenu par le moteur
    assert score_choice(m, "bet_big") == (False, 0.5)                 # autre option : écart d'EV brute
    assert score_choice(m, "fold") == (False, 1.3)                    # jeter = 0 par convention
    assert score_choice(m, "hors_menu")[1] == 1.3 - 0.8               # pire option du menu


def test_score_zone_mode_applies_graded_cost_to_any_deviation():
    m = build_menu("fold", "limp", 0.79, _rows(fold=0.0, limp=-0.25, minraise=0.24, shove=-0.53), _state(to_call=0.5, pot=1.5, street="preflop"))
    assert score_choice(m, "fold") == (True, 0.0)
    assert score_choice(m, "limp") == (False, 0.79)
    assert score_choice(m, "minraise") == (False, 0.79)
    assert score_choice(m, "hors_menu") == (False, 0.79)


# --------------------------------------------------------------------------------------------------- options écartées

def test_excluded_option_is_shown_but_never_best_and_costs_at_least_symbolic():
    rows = _rows(check=1.77, iso=2.48, shove=4.0)
    rows[2]["excluded"] = "R4 : tapis sur limp au-delà de 15 BB non retenu sans données"
    m = build_menu(answer="iso", taken="check", delta=0.71, rows=rows, state=_state(to_call=0.0, pot=2.0, stack=24.0, committed=1.0, street="preflop"))
    assert m["mode"] == "raw"                                        # l'option écartée ne force pas le mode zone
    by = {o["option"]: o for o in m["options"]}
    assert by["shove"]["ev_bb"] == 4.0 and by["shove"]["excluded"]
    assert score_choice(m, "iso") == (True, 0.0)
    assert score_choice(m, "check") == (False, 0.71)
    assert score_choice(m, "shove") == (False, 0.1)                   # coût symbolique : le modèle ne chiffre pas cette ligne

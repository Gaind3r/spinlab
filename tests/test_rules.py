from types import SimpleNamespace

from core.decision.rules import evaluate_rules, guardrail_for, in_range, r3_range_for


def spot(**kw):
    base = dict(street="preflop", heads_up=False, players_in_hand=3, hero_position="BB", facing="nothing", facing_size_band=None,
                eff_stack_bb=20.0, villain_stack_bb=20.0, villain_deep=True, hero_hand_class="AKo", hero_hand_detail={},
                board_texture={}, pot_bb=1.5, to_call_bb=0.0, spr=None, features={})
    base.update(kw)
    return SimpleNamespace(**base)


def test_r3_ranges_and_combos():
    assert in_range("AKo", r3_range_for(12)) and not in_range("K8o", r3_range_for(12))
    assert in_range("K5o", r3_range_for(8)) and not in_range("72o", r3_range_for(8))
    assert r3_range_for(5) is None
    hits = evaluate_rules(spot(facing="shove", hero_hand_class="K8o", villain_stack_bb=12.5, eff_stack_bb=25))
    g = guardrail_for("call", hits)
    assert g and g.rule_id == "R3"


def test_r1_pair_vs_deep_raise():
    s = spot(street="turn", facing="raise_postflop", facing_size_band=">120", hero_hand_class="mid_pair", villain_stack_bb=47)
    g = guardrail_for("call", evaluate_rules(s))
    assert g and g.rule_id == "R1"
    s2 = spot(street="turn", facing="raise_postflop", facing_size_band=">120", hero_hand_class="two_pair", villain_stack_bb=47)
    assert guardrail_for("call", evaluate_rules(s2)) is None
    s3 = spot(street="flop", facing="raise_postflop", facing_size_band="all-in", hero_hand_class="top_pair", villain_stack_bb=12.8)
    assert guardrail_for("call", evaluate_rules(s3)) is None       # < 15 BB : hors R1


def test_r2_r7_r9_r6():
    s = spot(street="river", facing="nothing", hero_hand_class="weak_pair", villain_stack_bb=5.5, pot_bb=8)
    assert guardrail_for("bet_medium", evaluate_rules(s)).rule_id == "R2"
    s = spot(street="flop", facing="bet", facing_size_band="<45", hero_hand_class="nothing", villain_stack_bb=20)
    assert guardrail_for("shove", evaluate_rules(s)).rule_id == "R7"
    s = spot(street="preflop", facing="nothing", hero_hand_class="K5o", eff_stack_bb=22, hero_position="BTN")
    assert guardrail_for("shove", evaluate_rules(s)).rule_id == "R9"
    s = spot(street="preflop", facing="nothing", hero_hand_class="AJo", eff_stack_bb=22, hero_position="BTN")
    assert guardrail_for("shove", evaluate_rules(s)) is None
    s = spot(street="preflop", facing="minraise", hero_hand_class="K9o", eff_stack_bb=12, hero_position="BB")
    assert guardrail_for("call", evaluate_rules(s)).rule_id == "R6"

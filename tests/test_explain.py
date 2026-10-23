"""Gabarits : aucun champ vide ; bloc « Hypothèse » présent ; exemple J8o conforme (6.7)."""
import re

from core.explain import render_explanation, list_templates


J8O = dict(villain_name="le limpeur", villain_bb=47, facing="raise_postflop", facing_size_bb=15, street_fr="turn", board="K♠ K♣ J♠ 5♠",
           hero_hand_class="mid_pair", hero_cards="J♥ 8♦", required_equity=0.39, to_call_bb=11, pot_bb=17, shown_n=32, shown_strong=14,
           shown_top_pair=7, shown_weak_pair=5, shown_nothing=6, equity=0.25, ev_call=-8.0, guardrail="R1",
           guardrail_text="une paire ou moins face à la relance d'un joueur ≥ 15 BB → jeter", ev_table=[{"option": "fold", "ev_bb": 0.0}, {"option": "call", "ev_bb": -8.0}],
           verdict="mistake", delta_ev=8.0, cost_vs_actual=-3.2, n_pop=32, reliability="tendance", prior_weight=0.65,
           villain_type="rec", evidence_fr="limpeur récurrent : 4 limps SB sur 4", alt_best="fold", alt_ev=0.0)


def test_j8o_template():
    t = render_explanation("postflop_vs_raise", J8O)
    assert "47" in t and "39 %" in t and "n = 32" in t and "14 fort" in t and "25 %" in t and "-8,0 BB" in t
    assert "Garde-fou R1" in t
    assert "Hypothèse : adversaire récréatif (limpeur récurrent : 4 limps SB sur 4)." in t
    assert "Sous l'équilibre, la meilleure option serait jeter" in t
    assert "{{" not in t and "}}" not in t and "None" not in t and "  " not in t


def test_missing_fields_are_omitted():
    t = render_explanation("postflop_vs_raise", dict(hero_hand_class="top_pair", villain_type="reg", verdict="good"))
    assert "Il te faut" not in t and "Range montrée" not in t and "SPR" not in t
    assert "Hypothèse : adversaire régulier." in t
    assert "None" not in t and "nan" not in t


def test_all_templates_render_without_empty_fields():
    base = dict(hero_hand_class="top_pair", hero_cards="A♠ K♦", villain_type="rec", verdict="good", pot_bb=6.0, eff_bb=12.0,
                position_fr="SB tête-à-tête", street_fr="flop", board="K♣ 7♦ 2♠", ev_table=[{"option": "check", "ev_bb": 1.2}, {"option": "bet_medium", "ev_bb": 2.0}],
                n_pop=45, reliability="tendance", size_pct=0.5, folds_observed=0.4, folds_n=120, folds_needed=0.33, alt_best="bet_medium", alt_ev=1.8)
    for name in list_templates():
        t = render_explanation(name, base)
        assert t, name
        assert "{{" not in t and "None" not in t and not re.search(r"\(\s*\)", t), (name, t)
        assert "Hypothèse" in t, name

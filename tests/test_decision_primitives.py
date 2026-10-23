from core.decision.ev import required_equity, folds_needed, ev_call, ev_bet, ev_shove, ev_check, Option
from core.decision.verdict import decide


def test_formulas():
    assert abs(required_equity(10, 5) - 1 / 3) < 1e-9
    assert abs(folds_needed(0.75) - 0.4286) < 1e-3 and abs(folds_needed(0.5) - 1 / 3) < 1e-9
    assert ev_call(0.5, 10, 5) == 2.5
    assert ev_bet(5, 10, 0.0, 0.5) == 5.0                     # toujours payé, 50 % d'équité : on gagne la moitié du pot
    assert abs(ev_bet(5, 10, 0.4, 0.3) - (4 + 0.6 * (0.3 * 20 - 5))) < 1e-9
    assert ev_shove(20, 5, 0.5, 0.4, villain_stack=10) == ev_bet(10, 5, 0.5, 0.4)
    assert ev_check(0.5, 10, True) == 5.0 and ev_check(0.5, 10, False) == 4.25


def _opts(**ev):
    return [Option(name=k, ev=v) for k, v in ev.items()]


def test_verdicts():
    v = decide(_opts(fold=0.0, call=-8.0, shove=-9.0), taken="call", n_pop=32)
    assert v.verdict == "mistake" and v.best_option == "fold" and v.delta_ev == 8.0
    v = decide(_opts(fold=0.0, call=-8.0), taken="call", n_pop=5, guardrail="R1", guardrail_blocks=["call", "shove"])
    assert v.verdict == "mistake" and v.guardrail_violated == "R1"
    v = decide(_opts(fold=0.0, call=-8.0), taken="call", n_pop=50, guardrail="R1", guardrail_blocks=["call"], has_contrary_data=True)
    assert v.guardrail_violated is None and v.verdict == "mistake"       # par EV cette fois
    v = decide(_opts(check=1.0, bet_medium=2.1), taken="check", n_pop=40)
    assert v.verdict == "missed_value"
    v = decide(_opts(fold=0.0, call=0.2, shove=0.1), taken="call", n_pop=40)
    assert v.verdict == "borderline"
    v = decide(_opts(fold=0.0, shove=1.5), taken="shove", n_pop=40)
    assert v.verdict == "strong"
    v = decide(_opts(fold=0.0, call=0.6), taken="call", n_pop=40)
    assert v.verdict == "good"
    v = decide(_opts(fold=0.0, call=-3.0), taken="call", n_pop=4)
    assert v.verdict == "neutral"
    v = decide(_opts(fold=0.0, call=-3.0, shove=-4.0), taken="bet", n_pop=40)
    assert v.taken in ("shove", "call")

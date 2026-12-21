"""V7 — Nash préflop : HU calculé 10 BB push 58 ± 2 / call 37 ± 2 ; RangeMyHand BTN 40,3 / 34,7 / 33,0 / 30,3 / 26,0 %
à 5 / 8 / 10 / 12 / 15 BB (±0,1) ; R3 228 et 502 combos ; cohérence des calls à 3 ; tapis sur limp ; tables YAML.
Tout lit les caches JSON versionnés de knowledge/ (générés une fois) : la suite reste rapide."""
import json

import pytest

from core import KNOWLEDGE_DIR
from core.equity import HAND_CLASSES
from core.nash import (
    ATTRIBUTION,
    btn_push_fallback,
    btn_push_fallback_pct,
    btn_push_freq,
    btn_push_pct,
    btn_push_range,
    calls3_table,
    count_combos,
    depth_band,
    ev_call,
    ev_push,
    hrc_reference,
    hrc_tolerance_points,
    hu_call_freq,
    hu_call_pct,
    hu_push_freq,
    hu_push_pct,
    hu_push_range,
    nash_hu,
    nash_hu_table,
    r3_call_range,
    r9_deep_shove_range,
    sb_call_pct,
    sb_call_vs_btn_shove,
    sb_hu_push_freq_rmh,
    sb_hu_push_pct_rmh,
    shove_over_limp_ev,
    shove_over_limp_range,
    source_used,
    target_frequencies,
    bb_call_pct,
    bb_call_vs_btn_shove,
    bb_overcall,
    bb_overcall_pct,
    rmh_reference,
    solve_hu,
)


# ----------------------------------------------------------------------------------------------------------------
# 1. Nash HU calculé
# ----------------------------------------------------------------------------------------------------------------
def test_v7_nash_hu_10bb_push_58_call_37():
    r = nash_hu(10)
    assert r["push_pct"] == pytest.approx(58, abs=2)
    assert r["call_pct"] == pytest.approx(37, abs=2)
    assert r["push"]["AA"] == 1.0 and r["call"]["AA"] == 1.0
    assert r["push"]["72o"] == 0.0 and r["call"]["72o"] == 0.0


def test_nash_hu_cache_is_labelled_and_versioned():
    data = json.loads((KNOWLEDGE_DIR / "nash_hu.json").read_text(encoding="utf-8"))
    assert data["label"].startswith("[NASH + CALCUL]")
    for key in ("version", "date", "method", "stacks", "results"):
        assert key in data
    assert data["stacks"][0] == 3.0 and data["stacks"][-1] == 25.0 and len(data["stacks"]) == 45
    assert data["classes"] == HAND_CLASSES
    # équilibre : exploitabilité négligeable à chaque profondeur (BB par main distribuée)
    assert max(r["exploitability_bb"] for r in data["results"].values()) < 2.5e-3


@pytest.mark.parametrize("S", [5, 8, 15, 20])
def test_nash_hu_trend_vs_hrc(S):
    """Tendance contre la table HRC (§3.3), tolérance ±3 points sur le push. Le call à ≤ 8 BB est plus serré que HRC
    (−3 à −6 points) : écart documenté dans NOTES_M2.md, testé avec une tolérance élargie."""
    ref = hrc_reference()[S]
    tol = hrc_tolerance_points()
    assert hu_push_pct(S) == pytest.approx(ref["push"], abs=tol)
    call_tol = tol if S >= 10 else 7.0
    assert hu_call_pct(S) == pytest.approx(ref["call"], abs=call_tol)


def test_nash_hu_monotone_in_stack():
    pushes = [hu_push_pct(S) for S in (3, 5, 8, 10, 12, 15, 20, 25)]
    calls = [hu_call_pct(S) for S in (3, 5, 8, 10, 12, 15, 20, 25)]
    assert all(a >= b - 0.6 for a, b in zip(pushes, pushes[1:]))     # tolérance aux mains mixées
    assert all(a >= b - 0.6 for a, b in zip(calls, calls[1:]))


def test_nash_hu_interpolation_between_steps():
    a, b = hu_push_freq("K5s", 10), hu_push_freq("K5s", 10.5)
    mid = hu_push_freq("K5s", 10.25)
    assert mid == pytest.approx((a + b) / 2, abs=1e-9)
    assert hu_call_freq("AA", 7.3) == 1.0
    assert hu_push_freq("AA", 2) == hu_push_freq("AA", 3) == 1.0          # bornage sous 3 BB
    assert "AA" in hu_push_range(25) and "72o" not in hu_push_range(3)


def test_ev_push_and_ev_call_conventions():
    r = nash_hu(10)
    # relative au jet : AA > 0 des deux côtés, 72o < 0 ; EV de pousser AA à 10 BB de l'ordre de +2 BB
    assert ev_push("AA", 10, r["call"]) > 1.5
    assert ev_push("72o", 10, r["call"]) < 0
    assert ev_call("AA", 10, r["push"]) > 3
    assert ev_call("72o", 10, r["push"]) < 0
    # mains frontière : EV ≈ 0 (indifférence)
    frontier = [c for c, f in r["push"].items() if 0 < f < 1]
    for c in frontier:
        assert abs(ev_push(c, 10, r["call"])) < 0.05


def test_solve_hu_reproduces_cache_at_10bb():
    r = solve_hu(10)
    cached = nash_hu_table()["results"]["10.0"]
    assert r["push_pct"] == pytest.approx(cached["push_pct"], abs=0.3)
    assert r["call_pct"] == pytest.approx(cached["call_pct"], abs=0.3)


# ----------------------------------------------------------------------------------------------------------------
# 2. RangeMyHand bouton à 3
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("S, expected", [(5, 40.3), (8, 34.7), (10, 33.0), (12, 30.3), (15, 26.0)])
def test_v7_rangemyhand_btn_push_pct(S, expected):
    assert btn_push_pct(S) == pytest.approx(expected, abs=0.1)


def test_rangemyhand_reference_rows_match_csv():
    for S, row in rmh_reference().items():
        assert btn_push_pct(S) == pytest.approx(row["btn3_push"], abs=0.1)
        assert sb_hu_push_pct_rmh(S) == pytest.approx(row["sb_hu_push"], abs=0.1)


def test_rangemyhand_examples_from_spec_10bb():
    assert btn_push_freq("A2o", 10) == pytest.approx(0.56, abs=0.01)
    assert btn_push_freq("K6s", 10) == pytest.approx(0.85, abs=0.01)
    assert btn_push_freq("T9o", 10) == pytest.approx(0.77, abs=0.01)
    assert btn_push_freq("96s", 10) == pytest.approx(0.46, abs=0.01)
    assert btn_push_freq("54s", 10) == pytest.approx(0.66, abs=0.01)
    assert btn_push_freq("AA", 10) == 1.0 and btn_push_freq("72o", 10) == 0.0
    rng = btn_push_range(10)
    assert "22" in rng and "KTo" in rng and "K9o" not in rng


def test_rangemyhand_interpolation_and_attribution():
    assert btn_push_freq("A2o", 10.5) == pytest.approx((btn_push_freq("A2o", 10) + btn_push_freq("A2o", 11)) / 2, abs=1e-9)
    assert btn_push_pct(30) == btn_push_pct(25)                            # bornage
    assert ATTRIBUTION == "RangeMyHand Nash push/fold ranges (www.rangemyhand.com), CC BY 4.0"
    assert (KNOWLEDGE_DIR / "nash_btn_rangemyhand.LICENSE.txt").exists()
    assert sb_hu_push_freq_rmh("AA", 10) == 1.0


def test_btn_fallback_is_057_times_hu():
    for S in (5, 10, 15):
        assert btn_push_fallback_pct(S) == pytest.approx(0.57 * hu_push_pct(S), abs=0.05)
        assert btn_push_fallback("AA", S) == 1.0 and btn_push_fallback("72o", S) == 0.0
    # le secours retombe à ±1 point de la grille RangeMyHand entre 5 et 15 BB (le ratio 0,57 vient de là, §3.3)
    for S in (5, 8, 10, 12, 15):
        assert btn_push_fallback_pct(S) == pytest.approx(btn_push_pct(S), abs=1.0)


# ----------------------------------------------------------------------------------------------------------------
# 3. Calls à 3 (cohérence)
# ----------------------------------------------------------------------------------------------------------------
def test_calls3_cache_and_source():
    data = calls3_table()
    assert data["label"].startswith("[NASH + CALCUL]") and data["version"] >= 1
    assert data["stacks"] == list(range(3, 26))
    assert "point fixe à 3 joueurs" in source_used()
    assert data["attribution"] == ATTRIBUTION


@pytest.mark.parametrize("S", [3, 5, 8, 10, 12, 15, 20, 25])
def test_calls3_coherence(S):
    # la SB (BB derrière) paie toujours plus serré que le bouton ne pousse ; la BB aussi dès 8 BB — sous 8 BB la cote
    # du pot (2S + 0,5 pour S − 1) l'autorise à payer plus large que la range de tapis (45,7 % vs 40,3 % à 5 BB)
    assert sb_call_pct(S) < btn_push_pct(S)
    if S >= 8:
        assert bb_call_pct(S) < btn_push_pct(S)
        assert bb_overcall_pct(S) < btn_push_pct(S)
    # la BB paie plus large face au tapis seul que face au tapis + call de la SB
    assert bb_call_pct(S) > bb_overcall_pct(S)
    # la SB (BB derrière) paie moins large que la BB seule
    assert sb_call_pct(S) <= bb_call_pct(S) + 0.5
    # AA toujours payé, 72o jamais
    assert sb_call_vs_btn_shove("AA", S) == 1.0 and bb_call_vs_btn_shove("AA", S) == 1.0 and bb_overcall("AA", S) == 1.0
    assert sb_call_vs_btn_shove("72o", S) == 0.0 and bb_overcall("72o", S) == 0.0


def test_calls3_tighten_with_depth():
    assert sb_call_pct(5) > sb_call_pct(10) > sb_call_pct(20)
    assert bb_overcall_pct(5) > bb_overcall_pct(10) > bb_overcall_pct(20)
    assert bb_call_vs_btn_shove("AA", 7.5) == 1.0                         # interpolation entre tapis entiers


# ----------------------------------------------------------------------------------------------------------------
# 4. Tapis sur limp
# ----------------------------------------------------------------------------------------------------------------
def test_shove_over_limp_8bb():
    assert shove_over_limp_ev("AA", 8) > 0
    assert shove_over_limp_ev("KK", 8) > 0
    assert shove_over_limp_ev("72o", 8, fold_to_shove=0.3) < 0
    assert shove_over_limp_ev("72o", 8) < shove_over_limp_ev("AA", 8)
    # plus le limpeur couche, plus le tapis vaut
    assert shove_over_limp_ev("K7o", 8, fold_to_shove=0.8) > shove_over_limp_ev("K7o", 8, fold_to_shove=0.2)
    assert "AA" in shove_over_limp_range(8)


# ----------------------------------------------------------------------------------------------------------------
# 5. Tables YAML, R3, R9
# ----------------------------------------------------------------------------------------------------------------
def test_v7_r3_ranges_have_228_and_502_combos():
    assert r3_call_range(12) == "33+, A5s+, A7o+, KTs+, KJo+"
    assert count_combos(r3_call_range(12)) == 228
    assert r3_call_range(8) == "22+, A2s+, A2o+, K2s+, K5o+, Q7s+, Q8o+, J9s+, JTo, T9s"
    assert count_combos(r3_call_range(8)) == 502
    assert count_combos(r3_call_range(10)) == 502 and count_combos(r3_call_range(10.01)) == 228
    assert count_combos(r3_call_range(6)) == 502 and r3_call_range(5.9) is None


def test_r9_deep_shove_range():
    assert r9_deep_shove_range() == "77+, AJs+, AJo+, KQs, KQo"
    assert count_combos(r9_deep_shove_range()) == 112


def test_target_frequencies_btn_open_22bb():
    block = target_frequencies("btn_open", 22)
    assert block["actions"]["raise"] == [38, 40] and block["actions"]["limp"] == 0
    assert block["label"] == "[SOLVEUR]" and block["raise_size_bb"] == 2
    assert count_combos(block["range_raise"]) == 518                       # liste GTO Gecko 25 BB
    assert target_frequencies("btn_open", 5)["actions"]["shove"] == [38, 40]
    assert target_frequencies("btn_open", 9)["actions"]["shove"] == [33.0, 34.7]


def test_target_frequencies_sb_and_hu_points():
    assert target_frequencies("sb_vs_btn_fold", 15)["actions"] == {"shove": 19.6, "raise": 23.3, "limp": 19.5, "fold": 37.7}
    assert target_frequencies("sb_vs_btn_fold", 13)["actions"]["fold"] == 45.6
    assert target_frequencies("sb_vs_btn_fold", 14)["actions"] == {}      # bande 11–15 générique
    hu = target_frequencies("sb_hu_first_in", 8.5)["actions"]
    assert hu == {"limp": 44.3, "shove": 36.2, "fold": 19.5, "raise": 0}
    assert target_frequencies("sb_hu_first_in", 9)["actions"]["limp"] == [45, 60]
    assert target_frequencies("bb_hu_vs_shove", 10)["label"] == "[NASH]"
    assert target_frequencies("bb_hu_vs_minraise", 5) is None
    with pytest.raises(KeyError):
        target_frequencies("spot_inconnu", 10)


def test_yaml_headers_and_labels():
    import yaml

    for name in ("preflop_hu.yaml", "preflop_3max.yaml"):
        data = yaml.safe_load((KNOWLEDGE_DIR / name).read_text(encoding="utf-8"))
        import re
        assert int(data["version"]) >= 1 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(data["date"]))   # en-tête versionné et daté
        assert data["label"].startswith("[")
        for spot in data["spots"].values():
            for block in spot["blocks"]:
                assert block["label"].startswith("[") and "source" in block and "actions" in block
                assert block["stack_min"] < block["stack_max"]


def test_depth_bands():
    assert depth_band(5) == "<=7" and depth_band(7.9) == "<=7"
    assert depth_band(8) == "8-12" and depth_band(12.5) == "8-12"
    assert depth_band(13) == "13-17" and depth_band(18) == "18-25" and depth_band(30) == "18-25"

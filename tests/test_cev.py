"""CEV et chance par main sur les fixtures : cohérence des couches, bornes, constantes V7."""
from pathlib import Path

from core.luck import hand_luck, tournament_results, summarize, load_stakes, breakeven
from core.luck.aggregate import bootstrap_ci, zone_of_hand, position_of_hero, hand_decile
from core.parser import load_source


def test_hand_luck_bounds_and_layers(fixtures_dir: Path):
    n_allin = 0
    for t in load_source(fixtures_dir):
        for h in t.hands:
            for m in ("last_action", "hero_called"):
                hl = hand_luck(h, m)
                if hl.allin:
                    n_allin += 1
                    assert 0.0 <= hl.equity <= 1.0
                    assert hl.street in ("preflop", "flop", "turn")
                    assert hl.won in (0.0, 0.5, 1.0)
                    assert abs(hl.luck) <= h.total_pot
                else:
                    assert hl.luck == 0.0
    assert n_allin >= 6


def test_tournament_cev_consistency(fixtures_dir: Path):
    ts = load_source(fixtures_dir)
    rs = tournament_results(ts)
    for r in rs:
        assert r.chips_real in (1000, -500)
        for m in ("last_action", "hero_called"):
            assert abs(sum(r.zones[m].values()) - r.cev(m)) < 1e-6
            assert abs(sum(r.positions[m].values()) - r.cev(m)) < 1e-6
    s = summarize(rs, n_boot=100)
    assert s["games"] == 3 and s["wins"] == 2
    assert s["real_eur"] == 6.0 - 1.0 + (1.0 - 0.5)   # x4 à 2 €, 3e à 1 €, x2 (1 €) à 0,50 €
    assert 0 < s["expected_wins"] < 3
    assert set(s["zones"]) <= {"HU préflop", "3J préflop", "HU postflop", "3J postflop", "limpé"}


def test_zone_and_position_labels(fixtures_dir: Path):
    for t in load_source(fixtures_dir):
        for h in t.hands:
            assert zone_of_hand(h) in {"HU préflop", "3J préflop", "HU postflop", "3J postflop", "limpé"}
            assert position_of_hero(h) in {"BTN", "SB HU", "BB HU", "SB 3J", "BB 3J"}


def test_deciles():
    assert hand_decile("AA") == 1
    assert hand_decile("72o") == 10
    assert hand_decile("AKs") <= 2
    assert 4 <= hand_decile("T9s") <= 7


def test_bootstrap_ci():
    vals = [10.0] * 50 + [-10.0] * 50
    mean, lo, hi = bootstrap_ci(vals, n_boot=500)
    assert mean == 0.0 and lo < 0 < hi and hi - lo < 10


def test_v7_constants():
    t = load_stakes()
    assert abs(breakeven("pool", 2.0, t) - 37.6) <= 0.1
    assert abs(breakeven("places", 2.0, t) - 38.0) <= 0.1
    assert abs(breakeven("winner", 2.0, t) - 40.7) <= 0.1
    assert abs(t.mean_multiplier(2.0) - 2.790) <= 0.001
    w1, w2, w3 = t.W("places", 2.0)
    assert abs(w1 - 2.774) <= 0.001 and abs(w2 - 0.0096) <= 0.0001 and abs(w3 - 0.0064) <= 0.0001
    assert (12 - 2) / 4 == 2.5

from core.decision.preflop_targets import hand_percentile, play_target, zone_for


def test_percentiles_monotone():
    assert hand_percentile("AA") < hand_percentile("AKs") < hand_percentile("T9s") < hand_percentile("72o") <= 1.0
    assert abs(hand_percentile("32o") - 1.0) < 1e-9


def test_targets_cover_main_spots():
    assert play_target("preflop", "nothing", True, "SB", 2, 5)["lines"] == ["shove"]
    assert 0.6 <= play_target("preflop", "nothing", True, "SB", 2, 5)["target"] <= 0.8
    assert play_target("preflop", "nothing", True, "SB", 2, 22)["target"] == 0.95
    assert 0.36 <= play_target("preflop", "nothing", False, "BTN", 3, 22)["target"] <= 0.42
    assert play_target("preflop", "nothing", False, "BTN", 3, 5)["target"] > 0.35
    assert play_target("preflop", "minraise", True, "BB", 2, 15)["target"] == 0.75
    assert play_target("preflop", "limp", True, "BB", 2, 20)["lines"] == ["iso"]
    assert play_target("flop", "nothing", True, "BB", 2, 20) is None
    assert play_target("preflop", "shove", True, "BB", 2, 20) is None


def test_zones():
    assert zone_for(0.20, 0.40) == "play" and zone_for(0.60, 0.40) == "fold" and zone_for(0.42, 0.40) == "edge"
    # 72o au bouton à 22 BB : hors zone ; AKo : dedans
    assert zone_for(hand_percentile("72o"), 0.39) == "fold" and zone_for(hand_percentile("AKo"), 0.39) == "play"

from core.population import wilson, shrink, reliability, depth_band, size_band, Freq
from core.population.stats import differ_beyond_intervals


def test_wilson_4_of_10():
    p, lo, hi = wilson(4, 10)
    assert p == 0.4
    assert abs(lo - 0.168) < 0.01 and abs(hi - 0.687) < 0.01


def test_shrink_4_of_10_prior_0259_force_60():
    assert abs(shrink(4, 10, 0.259, 60) - 0.28) < 0.005


def test_reliability_labels():
    assert reliability(10) == "peu fiable" and reliability(30) == "tendance" and reliability(100) == "fiable"


def test_bands():
    assert depth_band(5) == "≤7" and depth_band(8) == "8–12" and depth_band(12.4) == "8–12"
    assert depth_band(13) == "13–17" and depth_band(17.4) == "13–17" and depth_band(22) == "18–25"
    assert size_band(0.3) == "<45" and size_band(0.5) == "45–80" and size_band(1.0) == "80–120" and size_band(1.5) == ">120"
    assert size_band(None, allin=True) == "all-in"


def test_freq_label_and_drift():
    f = Freq("fold_to_bet", 11, 18, prior=0.4)
    assert "n = 18" in f.label_fr() and "peu fiable" in f.label_fr()
    a = Freq("fold_to_bet", 124, 310)
    b = Freq("fold_to_bet", 35, 120)
    assert differ_beyond_intervals(a, b)
    c = Freq("fold_to_bet", 45, 120)
    assert not differ_beyond_intervals(a, c)

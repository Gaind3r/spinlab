"""V10 (simulateur de bankroll) + helpers de variance (annexe A) + planificateur Overdrive + paliers (7.5, V11)."""
import math
import time
from datetime import date

import numpy as np
import pytest

from core.ladder import (
    cashback_rate, ci_half_width, current_step, eur_per_cev_point, evroi, example, games_per_unlock,
    games_to_distinguish, load_ladder, load_overdrive, miles_for, p_win, plan, progress_report, simulate, status_for,
    step_for, summary_lines, tables_warnings, v10_checks, boost_factor,
)
from core.ladder.simulator import ev_eur_per_game
from core.luck.stakes import load_stakes


# ----------------------------------------------------------------------------------------------------------------
# V10 — simulateur (départ 150 € à 2 €, retour à 1 € sous 100 € jusqu'à 150 €, objectif 375 €)
# ----------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def sim81():
    return simulate(81)


@pytest.fixture(scope="module")
def sim62():
    return simulate(62)


def test_v10_cev_81(sim81):
    gt = sim81["games_to_target"]
    assert abs(sim81["p_target"] - 0.99) <= 0.03
    assert abs(gt["median"] - 1820) <= 0.15 * 1820
    assert abs(gt["q25"] - 1160) <= 0.15 * 1160
    assert abs(gt["q75"] - 2830) <= 0.15 * 2830
    assert abs(sim81["p_move_down"] - 0.31) <= 0.03
    assert sim81["p_bust"] < 0.03


def test_v10_cev_62(sim62):
    gt = sim62["games_to_target"]
    assert abs(sim62["p_target"] - 0.72) <= 0.03
    assert abs(gt["median"] - 2880) <= 0.15 * 2880
    assert abs(sim62["p_bust"] - 0.095) <= 0.03
    assert sim62["p_move_down"] > sim62["p_bust"]


def test_v10_checks_from_config():
    """Mêmes cibles lues dans config/ladder.yaml (pour `spinlab validate`) ; effectif réduit pour aller vite."""
    checks = v10_checks(runs=1000)
    assert len(checks) == 8
    assert all(c["ok"] for c in checks), [c for c in checks if not c["ok"]]


def test_simulator_speed_and_determinism(sim81, sim62):
    t0 = time.time()
    a = simulate(81)
    dt = time.time() - t0
    assert dt < 10, f"{dt:.1f} s pour 4 000 × 8 000"
    assert a["p_target"] == sim81["p_target"] and a["games_to_target"] == sim81["games_to_target"]   # graine fixée
    for s in (sim81, sim62):
        assert s["p_target"] + s["p_bust"] + s["p_unfinished"] == pytest.approx(1.0)
        assert s["games_to_target"]["q25"] <= s["games_to_target"]["median"] <= s["games_to_target"]["q75"]
        assert s["p_target_by_games"][1000] <= s["p_target_by_games"][3000] <= s["p_target_by_games"][8000] == s["p_target"]
        assert 0 < s["share_games_at_down_stake"] < 0.5
    assert sim62["move_downs_mean"] > sim81["move_downs_mean"]
    lines = summary_lines(sim81)
    assert lines[1].startswith("P(objectif avant 8000 parties) = ") and all(ln for ln in lines)


def test_simulator_model_pieces():
    t = load_stakes()
    assert p_win(81) == pytest.approx(581 / 1500)
    assert p_win(2000) == 1.0 and p_win(-900) == 0.0 and p_win(2000, clip=False) == pytest.approx(2500 / 1500)
    # E[€/partie] = cave × (p W1 + (1−p)/2 (W2 + W3) − 1) : +38 ≈ 0 (point mort places)
    assert abs(ev_eur_per_game(38.0, 2.0, t)) < 0.002
    assert ev_eur_per_game(81, 2.0, t) == pytest.approx(0.1587, abs=1e-3)
    assert ev_eur_per_game(81, 1.0, t) == pytest.approx(ev_eur_per_game(81, 2.0, t) / 2)
    # table officielle datée
    s = simulate(60, runs=200, max_games=200)
    assert "[OFFICIEL]" in s["params"]["table"] and "2026-10-01" in s["params"]["table"]
    assert s["params"]["down_stake"] == 1.0 and s["params"]["bust_below_eur"] == 1.0
    assert s["params"]["p_win_by_stake"] == {2.0: pytest.approx(560 / 1500), 1.0: pytest.approx(560 / 1500)}
    # modes de paiement de 6.2 : point mort pool 37,6 / winner 40,7 / places 38,0
    assert abs(ev_eur_per_game(37.6, 2.0, t, mode="pool")) < 0.002
    assert abs(ev_eur_per_game(40.7, 2.0, t, mode="winner")) < 0.002
    pool = simulate(81, runs=300, max_games=300, payout_mode="pool")
    assert pool["params"]["payout_mode"].startswith("pool")
    with pytest.raises(ValueError):
        simulate(81, runs=10, max_games=10, payout_mode="icm")


def test_simulator_extremes_and_cev_by_stake():
    sure = simulate(1000, runs=300, max_games=2000)                 # P(win) = 1 : objectif sûr, aucune descente
    assert sure["p_target"] == 1.0 and sure["p_move_down"] == 0.0 and sure["p_bust"] == 0.0
    assert sure["games_to_target"]["median"] <= 150                  # ≥ +2 € par partie
    dead = simulate(-500, runs=300, max_games=2000)                  # P(win) = 0 : faillite certaine
    assert dead["p_bust"] == 1.0 and dead["p_move_down"] == 1.0
    assert dead["games_to_bust"]["median"] == 25 + 99                # 25 défaites à 2 € puis 99 à 1 €
    base = simulate(70, runs=2000, max_games=4000, seed=5)
    worse_low = simulate(70, runs=2000, max_games=4000, seed=5, cev_by_stake={1: 20})
    assert worse_low["params"]["cev_by_stake"] == {2.0: 70.0, 1.0: 20.0}
    assert worse_low["p_target"] < base["p_target"] and worse_low["p_bust"] > base["p_bust"]
    with pytest.raises(ValueError):
        simulate(70, runs=0)


def test_simulator_bootstrap_variant():
    # résultats réels constants : +0,5 € par partie → objectif en exactement (375 − 150)/0,5 = 450 parties
    s = simulate(0, results_eur=[0.5] * 50, runs=100, max_games=1000)
    assert s["model"] == "bootstrap" and s["p_target"] == 1.0
    assert s["games_to_target"]["median"] == 450 and s["params"]["results_n"] == 50
    # mise à l'échelle de la cave : résultats à 2 € de −2 € → −1 € à 1 € : 25 + 99 défaites avant faillite
    s = simulate(0, results_eur=[-2.0] * 10, results_stake=2, runs=50, max_games=500)
    assert s["p_bust"] == 1.0 and s["games_to_bust"]["median"] == 124
    # un échantillon tiré du modèle paramétrique redonne le paramétrique à quelques points près
    rng = np.random.default_rng(1)
    t = load_stakes()
    dist = t.distribution(2.0)
    mults = np.array(sorted(dist))
    probs = np.array([dist[m] for m in mults])
    n = 100_000                                    # assez grand pour que la dérive de l'échantillon soit ≈ celle du modèle
    win = rng.random(n) < p_win(81)
    m = rng.choice(mults, size=n, p=probs)
    prize = np.where(win, np.where(m >= 100, 0.8 * m, m), 0.0)
    res = (prize - 1.0) * 2.0
    boot = simulate(0, results_eur=res, results_stake=2, runs=1500, max_games=6000, seed=2)
    para = simulate(81, runs=1500, max_games=6000, seed=2)
    assert abs(boot["p_target"] - para["p_target"]) <= 0.03
    assert abs(boot["games_to_target"]["median"] - para["games_to_target"]["median"]) <= 0.2 * para["games_to_target"]["median"]
    lines = summary_lines(boot)
    assert any("Bootstrap" in ln for ln in lines) and all(ln for ln in lines)


# ----------------------------------------------------------------------------------------------------------------
# Variance (annexe A, 1.3)
# ----------------------------------------------------------------------------------------------------------------
def test_variance_helpers():
    assert round(ci_half_width(1000, 430)) == 27
    assert round(ci_half_width(2000, 430)) == 19
    assert round(ci_half_width(3000, 430)) == 15
    assert abs(ci_half_width(10000, 430) - 9) <= 1           # 8,4 avec σ = 430 ; 9 à partir de σ ≈ 445 (voir NOTES_LADDER)
    assert ci_half_width(1000) == pytest.approx(ci_half_width(1000, load_ladder()["cev_sigma_default"]))
    assert math.isinf(ci_half_width(0))
    assert abs(games_to_distinguish(10, 430) - 7000) <= 0.05 * 7000
    assert games_to_distinguish(5, 430) == pytest.approx(4 * games_to_distinguish(10, 430), rel=0.01)
    assert evroi(40) == pytest.approx(0.004, abs=0.001)
    assert evroi(50) == pytest.approx(0.023, abs=0.001)
    assert evroi(60) == pytest.approx(0.042, abs=0.001)
    assert evroi(80) == pytest.approx(0.079, abs=0.001)
    assert eur_per_cev_point(2) == pytest.approx(0.0037, abs=0.0001)
    assert eur_per_cev_point(5) == pytest.approx(0.0093, abs=0.0001)
    assert eur_per_cev_point(10) == pytest.approx(0.0186, abs=0.0001)
    assert eur_per_cev_point(0.5) == pytest.approx(3 * 0.5 * 0.92 / 1500)    # rake 8 % à 0,50 €


# ----------------------------------------------------------------------------------------------------------------
# Overdrive (annexe A)
# ----------------------------------------------------------------------------------------------------------------
def test_overdrive_constants_from_yaml():
    cfg = load_overdrive()
    assert cfg["version"] and str(cfg["date"]) == "2026-10-01" and "Overdrive" in cfg["source"]
    names = [s["name"] for s in cfg["statuses"]]
    assert names == ["Chrome", "Aluminium", "Bronze", "Silver", "Gold", "Platinum"]
    assert miles_for(140) == 280 and miles_for(-3) == 0
    for miles, name in ((0, "Chrome"), (24.9, "Chrome"), (25, "Aluminium"), (124, "Aluminium"), (125, "Bronze"),
                        (499, "Bronze"), (500, "Silver"), (1500, "Gold"), (3000, "Platinum"), (40000, "Platinum")):
        assert status_for(miles)["name"] == name, (miles, name)
    assert [status_for(m)["miles_multiplier"] for m in (0, 25, 125, 500, 1500, 3000)] == [1, 1, 1.25, 1.5, 2, 2.5]
    assert [(s["bonus_eur"], s["bonus_cost_miles"]) for s in cfg["statuses"]] == [
        (0.10, 12), (0.50, 40), (1.00, 75), (2.00, 140), (5.00, 360), (10.00, 750)]
    assert [boost_factor(k) for k in (0, 1, 2, 3, 4, 9)] == [1.0, 1.25, 1.5, 1.75, 2.0, 2.0]


def test_overdrive_cashback_rates():
    expected = load_overdrive()["expected_cashback_pct"]       # ≈ 1,7 Chrome, 3,3 Bronze, 4,3 Silver, 5,6 Gold
    for name, pct in expected.items():
        assert abs(100 * cashback_rate(name) - pct) <= 0.3, name
        assert 100 * cashback_rate(name, boost=True) == pytest.approx(2 * 100 * cashback_rate(name))
    assert cashback_rate("Chrome") < cashback_rate("Aluminium") < cashback_rate("Bronze") < cashback_rate("Platinum")


def test_overdrive_example_and_plan():
    ex = example()
    assert ex["rake_eur_month"] == pytest.approx(140)
    assert ex["status"] == "Bronze"
    assert abs(ex["bonus_eur_month"] - 4.7) <= 0.1
    assert abs(ex["bonus_eur_month_boosted"] - 9.3) <= 0.1
    assert ex["boost_sustainable"] is False and ex["bonus_eur_month_expected"] == ex["bonus_eur_month"]
    # parties par déblocage de 24 h à 2 € : ≈ 43 (Chrome) … 215 (Bronze)
    assert abs(games_per_unlock("Chrome", 2) - 43) <= 1
    assert abs(games_per_unlock("Bronze", 2) - 215) <= 1
    assert ex["games_per_unlock_by_status"]["Chrome"] == pytest.approx(42.9, abs=0.1)
    # plan : 100 parties/jour à 2 € = 420 € de rake = 840 Miles → Silver ; 9 déblocages/mois : Boost non tenable
    p = plan(games_per_day=100, stake=2, days=30)
    assert p["status"] == "Silver" and p["rake_eur_month"] == pytest.approx(420) and p["miles_month"] == pytest.approx(1260)
    assert p["unlocks_per_month"] == pytest.approx(9.0) and p["boost_sustainable"] is False
    assert p["cashback_pct"] == pytest.approx(100 * cashback_rate("Silver"), abs=0.01)
    assert p["next_status"]["status"] == "Gold" and p["next_status"]["rake_eur_needed"] == 750
    assert p["source"]["date"] == "2026-10-01"
    # un déblocage par 24 h n'est tenable qu'à très gros volume (ici Platinum, 42 déblocages/mois)
    big = plan(games_per_day=1500, stake=2, days=30)
    assert big["status"] == "Platinum" and big["boost_sustainable"] is True
    assert big["bonus_eur_month_expected"] == big["bonus_eur_month_boosted"] == pytest.approx(2 * big["bonus_eur_month"])
    p0 = plan(games_per_day=1500, stake=2, days=30, boost_unlocks_per_day=0)
    assert p0["bonus_eur_month_expected"] == p0["bonus_eur_month"]


# ----------------------------------------------------------------------------------------------------------------
# Paliers (7.5, V11)
# ----------------------------------------------------------------------------------------------------------------
TIM = {2: {"games": 292, "cev_corrected": 10, "r1_violations": 1}, 1: {"games": 229, "cev_corrected": 62, "r1_violations": 2}}
BILAN9 = {2: {"games": 26, "cev": 35}, "3-4": {"games": 7, "cev": -92}}


def test_ladder_config_matches_spec():
    cfg = load_ladder()
    sts = cfg["steps"]
    assert [(s["stake"], s["tables"]) for s in sts] == [(2, 2), (2, 3), (5, 2), (5, 4), (10, 4)]
    assert sts[0]["criterion"] == {"games": 1000, "cev_corrected_min": 55, "r1_violations_max": 0}
    assert sts[0]["move_down"] == {"stake": 1, "below_eur": 100, "until_eur": 150}
    assert sts[2]["bankroll_required_eur"] == 375 and sts[2]["move_down"] == {"stake": 2, "below_eur": 250}
    assert sts[3]["criterion"] == {"games": 3000, "cev_corrected_min": 55}
    assert sts[4]["bankroll_required_eur"] == 1000 and sts[4]["move_down"] == {"stake": 5, "below_eur": 700}
    assert cfg["simulator"]["target_eur"] == 375 and cfg["cev_sigma_default"] == 430


def test_step_for_positions():
    assert step_for(2, 2)[0]["id"] == 1 and step_for(2, 3)[0]["id"] == 2 and step_for(2, 4)[0]["id"] == 2
    assert step_for(5, 2)[0]["id"] == 3 and step_for(5, 3)[0]["id"] == 4 and step_for(5, 4)[0]["id"] == 4
    assert step_for(10, 4)[0]["id"] == 5
    assert step_for(1, 2) == (step_for(2, 2)[0], "descente")
    assert step_for(0.5) == (None, "hors")


def test_current_step_tim_21_10():
    r = current_step(168, 2, TIM, tables_played=2, stats_by_tables=BILAN9, today=date(2026, 10, 23))
    assert r["mode"] == "palier" and r["current"]["id"] == 1 and r["next"]["id"] == 2
    by_id = {k["id"]: k for k in r["criteria"]}
    assert by_id["games"]["value"] == 292 and by_id["games"]["remaining"] == 708 and not by_id["games"]["done"]
    assert by_id["cev_corrected"]["value"] == 10 and by_id["cev_corrected"]["remaining"] == 45
    assert by_id["cev_corrected"]["ci_half_width"] == pytest.approx(1.96 * 430 / math.sqrt(292), abs=0.1)
    assert by_id["r1_violations"]["value"] == 1 and not by_id["r1_violations"]["done"]
    assert "bankroll" not in by_id                       # le palier 2 n'exige pas de bankroll
    assert r["ready_for_next"] is False
    assert r["move_down"]["action"] is None and r["move_down"]["text"] == "retour à 1 € sous 100 € jusqu'à 150 €"
    assert [w["text"] for w in r["warnings"]] == ["CEV à 3–4 tables inférieur de 127 à 2 tables (n = 7)"]


def test_current_step_move_down_and_up():
    r = current_step(95, 2, TIM, tables_played=2)
    assert r["move_down"]["action"] == "descendre à 1 €"
    r = current_step(120, 1, TIM, tables_played=2)
    assert r["mode"] == "descente" and r["current"]["id"] == 1
    assert r["move_down"]["action"] == "rester à 1 € jusqu'à 150 €"
    assert r["stats_used"]["games"] == 292                # les parties comptées restent celles de 2 €
    r = current_step(151, 1, TIM, tables_played=2)
    assert r["move_down"]["action"] == "remonter à 2 €"
    done = {2: {"games": 1000, "cev_corrected": 60, "r1_violations": 0}}
    assert current_step(120, 1, done, tables_played=2)["ready_for_next"] is False     # en descente : pas de passage
    assert current_step(160, 2, done, tables_played=2)["ready_for_next"] is True


def test_current_step_bankroll_gate_and_5eur():
    done = {2: {"games": 1200, "cev_corrected": 58, "r1_violations": 0}}
    r = current_step(300, 2, done, tables_played=3)
    assert r["current"]["id"] == 2 and r["next"]["id"] == 3
    gate = [k for k in r["criteria"] if k["id"] == "bankroll"][0]
    assert gate["required"] == 375 and gate["remaining"] == 75 and r["ready_for_next"] is False
    r = current_step(400, 2, done, tables_played=3)
    assert r["ready_for_next"] is True
    r = current_step(380, 5, {5: {"games": 100, "cev_corrected": 70, "r1_violations": 0}}, tables_played=2, today=date(2026, 10, 23))
    assert r["current"]["id"] == 3 and r["move_down"]["text"] == "retour à 2 € sous 250 €"
    td = [k for k in r["criteria"] if k["id"] == "target_date"][0]
    assert td["remaining"] == (date(2027, 1, 31) - date(2026, 10, 23)).days and td["informative"]
    r = current_step(240, 5, {}, tables_played=2)
    assert r["move_down"]["action"] == "descendre à 2 €"
    r = current_step(900, 5, {5: {"games": 3000, "cev_corrected": 56}}, tables_played=4)
    ids = {k["id"]: k for k in r["criteria"]}
    assert r["current"]["id"] == 4 and ids["bankroll"]["remaining"] == 100 and ids["cev_corrected"]["done"]
    r = current_step(1100, 5, {5: {"games": 3000, "cev_corrected": 56}}, tables_played=4)
    assert r["ready_for_next"] and r["next"]["id"] == 5
    r = current_step(1200, 10, {10: {"games": 10}}, tables_played=4)
    assert r["current"]["id"] == 5 and r["next"] is None and r["ready_for_next"] is False


def test_tables_warning_rules():
    assert tables_warnings(None) == []
    assert tables_warnings({3: {"games": 50, "cev": 20}}) == []                                  # pas de référence
    assert tables_warnings({2: {"games": 100, "cev": 20}, 3: {"games": 50, "cev": 40}}) == []    # pas inférieur
    assert tables_warnings({2: {"games": 100, "cev": 20}, 3: {"games": 3, "cev": -40}}) == []    # n < 5
    w = tables_warnings({2: {"games": 100, "cev": 20}, 3: {"games": 50, "cev": -40}, 4: {"games": 20, "cev": 5}})
    assert [x["text"] for x in w] == ["CEV à 3 tables inférieur de 60 à 2 tables (n = 50)",
                                      "CEV à 4 tables inférieur de 15 à 2 tables (n = 20)"]


def test_progress_report_shape_and_texts():
    r = progress_report(168, 2, TIM, tables_played=2, stats_by_tables=BILAN9, today=date(2026, 10, 23))
    assert r["config"]["version"] == 1 and r["config"]["date"] == "2026-10-23"
    assert [s["status"] for s in r["ladder"]] == ["courant", "suivant", "à venir", "à venir", "à venir"]
    assert r["variance"]["ci_half_width"] == pytest.approx(49.3, abs=0.1)
    assert r["simulator_defaults"]["target_eur"] == 375
    assert r["texts"][0] == "Palier 1 : 2 € à 2 tables (bankroll 150 €)."
    assert "Parties : 292 / 1000 — reste 708." in r["texts"]
    assert any(t.startswith("CEV corrigé +10 (fourchette 95 % ±49.3, n = 292)") for t in r["texts"])
    assert "CEV à 3–4 tables inférieur de 127 à 2 tables (n = 7)." in r["texts"]
    assert all(t and "None" not in t for t in r["texts"])
    r2 = progress_report(120, 1, TIM, tables_played=2)
    assert r2["ladder"][0]["status"] == "descente" and "en descente" in r2["texts"][0]
    r3 = progress_report(50, 0.5, {}, tables_played=1)
    assert r3["current"] is None and r3["next"]["id"] == 1 and "hors de l'échelle" in r3["texts"][0]
    # CEV brut à défaut de corrigé : signalé
    r4 = progress_report(168, 2, {2: {"games": 100, "cev": 30}}, tables_played=2)
    k = [c for c in r4["criteria"] if c["id"] == "cev_corrected"][0]
    assert k["corrected"] is False and "brut" in k["note"]

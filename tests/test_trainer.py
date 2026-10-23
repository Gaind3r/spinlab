"""Entraîneur (§7.4) — V11 : SM-2 (1 → 3 → 7 → 14 → 30 ; échec → 1), entrelacement (aucune série > 3 items du même
nœud), déblocage (≥ 90 % et < 0,2 BB), EV perdue, génération des drills préflop (stub de core.nash), persistance."""
from __future__ import annotations

import json
import random

import pytest

from core.trainer import items as it
from core.trainer import scheduler as sc
from core.trainer import score as scr
from core.trainer import sm2
from core.trainer import store as st
from core.trainer.items import TrainingItem


# ----------------------------------------------------------------------------------------------------------------
# outils
# ----------------------------------------------------------------------------------------------------------------
STUB_PUSH = {"AA", "KK", "QQ", "JJ", "TT", "99", "88", "AKs", "AKo", "AQs", "AQo", "AJs", "ATs", "KQs", "A5o", "K9s"}
STUB_CALL = {"AA", "KK", "QQ", "JJ", "TT", "AKs", "AKo", "AQs", "AQo"}
STUB_MIXED = {"T9o": 0.6, "84s": 0.4}


def stub_freq(cls: str, S: float, kind: str) -> float:
    """Fréquence simple pour les tests : grille fixe, deux mains mixtes."""
    if cls in STUB_MIXED:
        return STUB_MIXED[cls]
    if kind in ("hu_call", "sb_call", "bb_call"):
        return 1.0 if cls in STUB_CALL else 0.0
    return 1.0 if cls in STUB_PUSH else 0.0


@pytest.fixture()
def stub():
    return it.RankBackend(freq_fn=stub_freq)


def make_item(node: str, category: str = "preflop_auto", answer: str = "shove", evs=((("shove", 1.0), ("fold", 0.0))),
              mode: str = "normal", **q) -> TrainingItem:
    table = [{"option": o, "ev_bb": e} for o, e in evs]
    question = {"text": "test", "mode": mode, "options": [o for o, _ in evs], **q}
    return TrainingItem(source="preflop", category=category, node_key=node, question=question, answer=answer, ev_table=table)


def real_nash_available() -> bool:
    try:
        import core.nash  # noqa: F401
        return isinstance(it.default_backend(), it.NashBackend)
    except Exception:
        return False


# ----------------------------------------------------------------------------------------------------------------
# V11 — SM-2
# ----------------------------------------------------------------------------------------------------------------
def test_sm2_ladder_then_failure_resets():
    interval, ease, reps = 1.0, 2.5, 0
    seen = []
    for _ in range(5):
        interval, ease, reps, due = sm2.next_schedule(interval, ease, reps, sm2.Q_GOOD, now="2026-10-23T10:00:00+00:00")
        seen.append(int(interval))
    assert seen == [1, 3, 7, 14, 30]
    assert reps == 5 and due.startswith("2026-11-22")
    interval, ease, reps, due = sm2.next_schedule(interval, ease, reps, sm2.Q_WRONG, now="2026-11-22T10:00:00+00:00")
    assert interval == 1 and reps == 0 and due.startswith("2026-11-23")
    # au-delà de 30 jours : intervalle × facilité, plafonné
    i, e, r = 30.0, 2.5, 5
    i, e, r, _ = sm2.next_schedule(i, e, r, sm2.Q_GOOD_FAST)
    assert 30 < i <= sm2.MAX_INTERVAL_DAYS


def test_sm2_ease_bounds_and_quality():
    ease = 2.5
    for _ in range(20):
        _, ease, _, _ = sm2.next_schedule(1, ease, 0, sm2.Q_WRONG)
    assert ease == pytest.approx(1.3)
    for _ in range(20):
        _, ease, _, _ = sm2.next_schedule(1, ease, 0, sm2.Q_GOOD_FAST)
    assert ease <= 2.5
    # cas limite : réussite (progression) mais facilité en baisse
    i, e, r, _ = sm2.next_schedule(1, 2.5, 1, sm2.Q_BORDERLINE)
    assert i == 3 and r == 2 and e < 2.5
    assert sm2.quality_from_attempt(True, 2000) == 5
    assert sm2.quality_from_attempt(True, 9000) == 4
    assert sm2.quality_from_attempt(True, 1000, borderline=True) == 3
    assert sm2.quality_from_attempt(False, 1000) == 1
    assert sm2.quality_from_attempt(False, 1000, ev_lost_bb=2.0) == 0


# ----------------------------------------------------------------------------------------------------------------
# V11 — entrelacement
# ----------------------------------------------------------------------------------------------------------------
def test_interleave_200_items_5_nodes_no_run_over_3():
    nodes = [f"preflop|2|SB|nothing|{b}|-" for b in ("≤7", "8–12", "13–17", "18–25")] + ["preflop|3|BTN|nothing|8–12|-"]
    cats = ["preflop_auto", "hu_preflop"]
    items = [make_item(nodes[k % 5], cats[(k // 5) % 2]) for k in range(200)]
    # ordre d'entrée volontairement groupé par nœud
    items.sort(key=lambda x: x.node_key)
    out = sc.interleave(items, max_run=3, seed=7)
    assert len(out) == 200 and sc.max_run(out, sc.node_of) <= 3 and sc.max_run(out, sc.category_of) <= 3
    assert sorted(id(x) for x in out) == sorted(id(x) for x in items)


def test_interleave_relaxes_when_impossible_and_keeps_series():
    same = [make_item("n|1") for _ in range(10)]
    assert len(sc.interleave(same, max_run=3, seed=1)) == 10
    series = [make_item(f"n|{k}", series={"id": "abc", "step": k + 1, "of": 3}) for k in range(3)]
    random.Random(3).shuffle(series)
    others = [make_item(f"m|{k % 4}") for k in range(20)]
    out = sc.interleave(series + others, max_run=3, seed=5)
    pos = [out.index(s) for s in sorted(series, key=lambda s: s.question["series"]["step"])]
    assert pos == [pos[0], pos[0] + 1, pos[0] + 2]


def test_build_session_theme_share_mix_and_interleaving():
    due, new = [], []
    for k in range(60):
        pos = ["SB", "BB", "BTN"][k % 3]
        band = ["≤7", "8–12", "13–17", "18–25"][k % 4]
        cat = "preflop_auto" if k % 2 == 0 else "hu_preflop"
        node = f"preflop|{2 if pos != 'BTN' else 3}|{pos}|nothing|{band}|-"
        d = make_item(node, cat, position=pos)
        d.id, d.due_at = k + 1, f"2026-10-{10 + k % 10:02d}T00:00:00+00:00"
        due.append(d)
        n = make_item(node, cat, position=pos)
        n.id = 1000 + k
        new.append(n)
    sess = sc.build_session(due, new, n=30, theme="BTN", seed=11)
    assert len(sess) == 30 and len({x.id for x in sess}) == 30
    assert sc.max_run(sess, sc.node_of) <= 3 and sc.max_run(sess, sc.category_of) <= 3
    theme = [x for x in sess if sc.matches_theme(x, "BTN")]
    assert 10 <= len(theme) <= 14                         # ≈ 40 % de 30 (12)
    assert any(x.id >= 1000 for x in sess) and any(x.id < 1000 for x in sess)   # mélange nouveaux / dus
    # révisions dues : les plus anciennes d'abord
    due_ids = [x.id for x in sess if x.id < 1000 and not sc.matches_theme(x, "BTN")]
    assert due_ids and min(due_ids) <= 10


def test_build_session_short_pools_and_no_theme():
    due = [make_item(f"n|{k}") for k in range(5)]
    new = [make_item(f"m|{k}") for k in range(3)]
    assert len(sc.build_session(due, new, n=30, seed=1)) == 8
    assert sc.build_session([], [], n=30) == []


def test_pressure_batches():
    items = [make_item(f"n|{k % 3}", evs=(("shove", 1.0 + k), ("fold", 0.0))) for k in range(10)]
    batches = sc.pressure_batches(items, size=3)
    assert sum(len(b["items"]) for b in batches) == 10
    assert all(2 <= len(b["items"]) <= 4 for b in batches)
    assert all(b["seconds_each"] == 8 and b["streak_at_risk"] and b["stake_bb"] > 0 for b in batches)
    assert batches[0]["stake_bb"] == pytest.approx(1 + 2 + 3)
    assert all(len(b["items"]) <= 4 for b in sc.pressure_batches(items, size=9))
    assert all(len(b["items"]) >= 2 for b in sc.pressure_batches(items, size=1))


# ----------------------------------------------------------------------------------------------------------------
# déblocage du cursus
# ----------------------------------------------------------------------------------------------------------------
def att(correct: bool, ev: float) -> dict:
    return {"correct": correct, "ev_lost_bb": ev}


def test_unlock_requires_90pct_and_under_0_2bb_on_200():
    ok = [att(True, 0.05)] * 190 + [att(False, 0.5)] * 10          # 95 %, EV moyenne 0,0725
    status = sc.unlock_status({"preflop_auto": ok})
    assert status["preflop_auto"]["passed"] and status["hu_preflop"]["unlocked"]
    assert not status["hu_postflop"]["unlocked"] and "verrouillé" in status["hu_postflop"]["status_fr"]
    assert sc.current_level(status) == "hu_preflop"
    too_many_errors = [att(True, 0.0)] * 178 + [att(False, 0.3)] * 22   # 89 %
    assert not sc.unlock_status({"preflop_auto": too_many_errors})["preflop_auto"]["passed"]
    too_costly = [att(True, 0.0)] * 190 + [att(False, 5.0)] * 10        # 95 % mais 0,25 BB
    s = sc.unlock_status({"preflop_auto": too_costly})["preflop_auto"]
    assert not s["passed"] and any("EV perdue" in m for m in s["missing"])
    not_enough = [att(True, 0.0)] * 150
    s = sc.unlock_status({"preflop_auto": not_enough})["preflop_auto"]
    assert not s["passed"] and "50 questions manquantes" in s["missing"][0]
    # seule la fenêtre des 200 dernières compte
    old_bad = [att(False, 1.0)] * 100 + [att(True, 0.0)] * 200
    assert sc.unlock_status({"preflop_auto": old_bad})["preflop_auto"]["passed"]
    assert sc.unlock_status({})["preflop_auto"]["unlocked"]


def test_curriculum_yaml_is_labelled():
    cur = sc.load_curriculum()
    assert cur["version"] and cur["date"] and cur["source"]
    keys = [lvl["key"] for lvl in cur["levels"]]
    assert keys == list(it.CATEGORIES)
    assert cur["unlock"] == {"min_accuracy": 0.9, "max_ev_lost_bb": 0.2, "window_questions": 200, "interleaved": True}
    for lvl in cur["levels"][1:]:
        assert lvl["prerequisites"]


# ----------------------------------------------------------------------------------------------------------------
# score
# ----------------------------------------------------------------------------------------------------------------
def test_ev_lost_normal_rng_population():
    x = make_item("n|1", evs=(("shove", 1.2), ("fold", 0.0)))
    assert scr.ev_lost(x, "shove") == 0.0 and scr.ev_lost(x, "fold") == pytest.approx(1.2)
    assert scr.ev_lost(x, "call") == pytest.approx(1.2)                   # option hors table = pire cas
    assert scr.is_correct(x, "shove") and not scr.is_correct(x, "fold")
    # nœud mixte : tirage 30 < seuil 39 → tapis ; tirage 60 → jeter
    m = make_item("n|2", answer="shove@0.39", evs=(("shove", 0.05), ("fold", 0.0)), mode="rng", rng=30, threshold_pct=39)
    assert m.correct_option() == "shove" and scr.ev_lost(m, "shove") == 0.0 and scr.ev_lost(m, "fold") == pytest.approx(0.05)
    assert m.correct_option(60) == "fold" and scr.ev_lost(m, "fold", rng_draw=60) == 0.0
    assert scr.ev_lost(m, "shove", rng_draw=60) == pytest.approx(0.05)
    # population : 0 ou 0,1 BB symbolique
    p = TrainingItem(source="population", category="exploit", node_key="flop|2|BTN|nothing|8–12|-",
                     question={"text": "t", "mode": "population", "options": ["25", "40", "55"]}, answer="40")
    assert scr.ev_lost(p, "40") == 0.0 and scr.ev_lost(p, "25") == pytest.approx(0.1)
    # item sans table d'EV
    man = it.manual_item("question ?", ["check", "bet"], "bet")
    assert scr.ev_lost(man, "bet") == 0.0 and scr.ev_lost(man, "check") == pytest.approx(0.1)


def test_grade_is_ev_lost_based():
    g = scr.grade([{"correct": 1, "ev_lost_bb": 0.0, "response_ms": 3000}, {"correct": 1, "ev_lost_bb": 0.0, "response_ms": 2000},
                   {"correct": 0, "ev_lost_bb": 0.9, "response_ms": 7000}, {"correct": 1, "ev_lost_bb": 0.0, "response_ms": 4000}])
    assert g["ev_lost_mean"] == pytest.approx(0.225) and g["grade"] == "C"
    assert g["best_streak"] == 2 and g["current_streak"] == 1 and g["mean_response_ms"] == 4000
    assert "EV perdue moyenne 0,23 BB" in g["label_fr"]
    assert scr.grade([])["n"] == 0
    assert scr.grade([{"correct": 1, "ev_lost_bb": 0.0}] * 10)["grade"] == "A"


def test_transfer_table_and_after_drill_question(stub):
    rows = scr.transfer_table({"a": [att(True, 0.0)] * 20, "b": [att(False, 0.5)] * 5},
                              {"a": [{"delta_ev_bb": 0.8}] * 30, "c": [{"delta_ev_bb": 0.1}] * 3})
    by = {r["node_key"]: r for r in rows}
    assert by["a"]["drill_n"] == 20 and by["a"]["real_n"] == 30 and "pas (encore) de transfert" in by["a"]["verdict_fr"]
    assert by["b"]["real_n"] == 0 and by["b"]["verdict_fr"] == "données insuffisantes"
    assert rows[0]["node_key"] == "a"
    d = it.drill_hu_push("A5o", 8, backend=stub, rng=random.Random(1))
    q = scr.after_drill_question(d)
    assert q and "Comment un récréatif jouerait-il" in q["text"] and q["hint_fr"]
    assert scr.after_drill_question(it.manual_item("q ?", ["a", "b"], "a")) is None


# ----------------------------------------------------------------------------------------------------------------
# génération des drills préflop (stub de core.nash)
# ----------------------------------------------------------------------------------------------------------------
def test_hu_push_and_call_with_stub(stub):
    rng = random.Random(1)
    a = it.drill_hu_push("AA", 10, backend=stub, rng=rng)
    assert a.answer == "shove" and a.mode == "normal" and a.category == "preflop_auto"
    assert a.node_key == "preflop|2|SB|nothing|8–12|-" and a.question["eff_stack_bb"] == 10
    assert "petite blinde" in a.question["text"] and "Tapis ou jeter" in a.question["text"]
    assert a.question["source"] and a.question["hypothesis"] and a.question["stacks_bb"] == {"SB": 10.0, "BB": 10.0}
    assert a.ev_of("shove") > 0 and a.ev_of("fold") == 0.0
    b = it.drill_hu_push("72o", 5, backend=stub, rng=rng)
    assert b.answer == "fold" and b.ev_of("shove") < 0 and b.question["depth_band"] == "≤7"
    c = it.drill_hu_call("AKs", 8, backend=stub, rng=rng)
    assert c.answer == "call" and c.node_key == "preflop|2|BB|shove|8–12|all-in" and "Payer ou jeter" in c.question["text"]
    assert c.question["options"] == ["call", "fold"]


def test_mixed_node_uses_rng_mode(stub):
    m = it.drill_hu_push("T9o", 8, backend=stub, rng=random.Random(4))
    assert m.mode == "rng" and m.is_mixed and m.answer == "shove@0.60"
    assert 0 <= m.question["rng"] <= 99 and m.question["threshold_pct"] == 60
    assert "Tirage RNG" in m.question["text"] and "60 %" in m.question["text"]
    assert m.correct_option(10) == "shove" and m.correct_option(60) == "fold" and m.correct_option(59) == "shove"
    assert m.correct_option() == ("shove" if m.question["rng"] < 60 else "fold")


def test_btn_push_call_vs_shove_and_r3(stub):
    rng = random.Random(2)
    b = it.drill_btn_push("A5o", 10, backend=stub, rng=rng)
    assert b.answer == "shove" and b.question["players"] == 3 and b.node_key.startswith("preflop|3|BTN|nothing|")
    assert len(b.question["stacks_bb"]) == 3 and "toi 10 BB, SB 10 BB, BB 10 BB" in b.question["text"]
    assert b.question["attribution"].startswith("RangeMyHand")
    s3 = it.drill_call_vs_shove("AA", 10, "SB", 3, backend=stub, rng=rng)
    assert s3.answer == "call" and s3.question["position"] == "SB" and "grosse blinde parle après toi" in s3.question["text"]
    bb3 = it.drill_call_vs_shove("72o", 10, "BB", 3, backend=stub, rng=rng)
    assert bb3.answer == "fold" and bb3.node_key == "preflop|3|BB|shove|8–12|all-in"
    # garde-fou R3 : > 10 BB → 228 combos ; A9o dedans, K9o dehors ; sous 6 BB → Nash
    r1 = it.drill_call_vs_shove("A9o", 12, "BB", 2, "r3", backend=stub, rng=rng)
    r2 = it.drill_call_vs_shove("K9o", 12, "BB", 2, "r3", backend=stub, rng=rng)
    assert r1.answer == "call" and r2.answer == "fold" and r2.question["guardrail"] == "R3"
    assert "R3" in r1.question["source"] and "inconnu" in r1.question["hypothesis"]
    r3 = it.drill_call_vs_shove("K5o", 8, "BB", 2, "r3", backend=stub, rng=rng)
    assert r3.answer == "call"                                   # 6–10 BB : grille 502 combos (K5o+)
    r4 = it.drill_call_vs_shove("AKs", 5, "BB", 2, "r3", backend=stub, rng=rng)
    assert r4.answer == "call" and "sans grille" in r4.question["source"]


def test_iso_vs_limp_depths(stub):
    rng = random.Random(3)
    short = it.drill_iso_vs_limp("AA", 8, backend=stub, rng=rng)
    assert short.question["options"] == ["shove", "check"] and short.answer == "shove" and short.category == "hu_preflop"
    assert short.node_key == "preflop|2|BB|limp|8–12|-" and "limpé" in short.question["text"]
    trash = it.drill_iso_vs_limp("72o", 8, backend=stub, rng=rng)
    assert trash.answer == "check"
    deep = it.drill_iso_vs_limp("AKs", 18, backend=stub, rng=rng)
    assert deep.question["options"] == ["iso3", "check"] and deep.answer == "iso3" and deep.question["guardrail"] == "R4"
    weak = it.drill_iso_vs_limp("72o", 18, backend=stub, rng=rng)
    assert weak.answer == "check" and weak.question["r4_says"] == "check"


def test_transition_and_unequal_stacks(stub):
    series = it.drill_transition("A8s", (20, 15, 10), "BTN", backend=stub, rng=random.Random(5))
    assert [x.question["eff_stack_bb"] for x in series] == [20, 15, 10]
    assert len({x.question["hero_cards"] for x in series}) == 1                    # la même main
    assert len({x.question["series"]["id"] for x in series}) == 1 and [x.question["series"]["step"] for x in series] == [1, 2, 3]
    assert series[0].question["options"] == ["minraise", "fold"] and series[1].question["options"] == ["shove", "fold"]
    assert series[0].answer == "minraise" and series[2].answer == "fold"           # A8s : ouvre à 20, hors grille stub à 10
    assert all("Transition de niveau" in x.question["text"] for x in series)
    u = it.drill_unequal_stacks("K9s", {"BTN": 18, "SB": 6, "BB": 25}, "BTN", backend=stub, rng=random.Random(1))
    assert u.question["eff_stack_bb"] == 6 and u.question["depth_band"] == "≤7" and u.question["stacks_bb"] == {"BTN": 18, "SB": 6, "BB": 25}
    assert "toi 18 BB, SB 6 BB, BB 25 BB" in u.question["text"] and "tapis effectif 6 BB" in u.question["text"]
    hu = it.drill_unequal_stacks("AA", {"SB": 12, "BB": 4}, "SB", backend=stub, rng=random.Random(1))
    assert hu.question["eff_stack_bb"] == 4 and hu.question["players"] == 2


def test_generate_preflop_drills_all_carry_source_and_hypothesis(stub):
    drills = it.generate_preflop_drills(60, seed=42, backend=stub)
    assert len(drills) >= 60
    kinds = {d.question["kind"] for d in drills}
    assert {"hu_push", "hu_call", "btn_push", "transition", "unequal_stacks", "iso_vs_limp"} <= kinds
    for d in drills:
        q = d.question
        assert d.source == "preflop" and d.category in it.CATEGORIES and d.node_key.count("|") == 5
        assert q["source"] and q["hypothesis"] and len(q["options"]) >= 2 and q["mode"] in it.MODES
        assert q["text"] and ("Tapis" in q["text"] or "blinde" in q["text"]) and "{" not in q["text"]
        assert d.correct_option() in q["options"] and len(d.ev_table) == len(q["options"])
        assert q["stacks_bb"] and q["eff_stack_bb"] == min(q["stacks_bb"].values())
        assert "options_fr" in q and all(o in q["options_fr"] for o in q["options"])
    # reproductible
    again = it.generate_preflop_drills(60, seed=42, backend=stub)
    assert [a.question["text"] for a in again] == [d.question["text"] for d in drills]


def test_item_row_round_trip(stub):
    d = it.drill_hu_push("T9o", 8, backend=stub, rng=random.Random(4))
    d.history = [{"at": "2026-10-23T10:00:00+00:00", "correct": True}]
    row = d.to_row()
    assert set(row) == {"id", "source", "spot_id", "category", "node_key", "question_json", "answer", "ev_table_json",
                        "sm2_interval", "sm2_ease", "sm2_reps", "due_at", "history_json", "active", "created_at", "updated_at"}
    back = TrainingItem.from_row(row)
    assert back == d
    json.loads(row["question_json"])


def test_range_classes():
    r = it.range_classes("22+, A2s+, K4s+, Q6s+, J7s+, T7s+, 97s+, 86s+, 75s+, 65s, A2o+, K8o+, Q9o+, J9o+, T9o")
    assert {"22", "AA", "A2s", "AKs", "K4s", "K8o", "KQo", "T9o", "65s", "A2o"} <= r
    assert not {"K3s", "K7o", "T8o", "64s", "72o"} & r
    assert len(it.range_classes("33+, A5s+, A7o+, KTs+, KJo+")) == 33
    assert it.range_classes("A2s-A5s") == {"A2s", "A3s", "A4s", "A5s"}
    assert it.range_classes("") == set()


@pytest.mark.skipif(not real_nash_available(), reason="core.nash indisponible : drills testés avec le stub")
def test_preflop_drills_with_real_nash():
    be = it.default_backend()
    rng = random.Random(9)
    assert it.drill_hu_push("AA", 10, backend=be, rng=rng).answer == "shove"
    assert it.drill_hu_push("72o", 10, backend=be, rng=rng).answer == "fold"
    assert it.drill_hu_call("AA", 10, backend=be, rng=rng).ev_of("call") > 2
    t9 = it.drill_btn_push("T9o", 10, backend=be, rng=rng)                  # RangeMyHand : 77 % → nœud mixte
    assert t9.mode == "rng" and t9.question["threshold_pct"] == 77 and "RangeMyHand" in t9.question["source"]
    assert it.drill_call_vs_shove("AA", 10, "SB", 3, backend=be, rng=rng).answer == "call"
    assert it.drill_call_vs_shove("72o", 10, "BB", 3, backend=be, rng=rng).answer == "fold"
    iso = it.drill_iso_vs_limp("AA", 8, backend=be, rng=rng)
    assert iso.answer == "shove" and iso.ev_of("shove") > 2 and "tapis sur limp" in iso.question["source"]
    a5 = it.drill_hu_push("A5o", 10, backend=be, rng=rng)
    assert a5.question["source"].startswith("Nash HU") and a5.ev_of("shove") == pytest.approx(1.0, abs=0.1)


# ----------------------------------------------------------------------------------------------------------------
# mes erreurs, population, manuel
# ----------------------------------------------------------------------------------------------------------------
SPOT = {"id": 7, "hand_id": "#1-2-3", "street": "turn", "players_in_hand": 2, "hero_position": "BB", "heads_up": 1,
        "eff_stack_bb": 15.0, "depth_band": "13–17", "facing": "raise_postflop", "facing_size_band": ">120",
        "villain_stack_bb": 47.0, "villain_type": "rec", "pot_bb": 17.0, "to_call_bb": 11.0, "hero_hand_class": "mid_pair",
        "action_taken": "call", "node_key": "turn|2|BB|raise_postflop|13–17|>120",
        "features_json": json.dumps({"board": "Ks Kc Js 5s", "hero_cards": "Jh 8d"}), "played_at": "2026-10-21T16:22:00+00:00"}
VERDICT = {"spot_id": 7, "verdict": "mistake", "best_option": "fold", "delta_ev_bb": 8.0, "leak_family": "R1_pair_vs_deep_raise",
           "explanation_text": "Une paire face à la relance d'un joueur à 47 BB : jeter (R1).",
           "slots_json": json.dumps({"ev_table": [{"option": "fold", "ev_bb": 0.0}, {"option": "call", "ev_bb": -8.0}],
                                     "evidence_fr": "4 limps SB sur 4"})}


def test_from_verdict_builds_predecision_item():
    m = it.from_verdict(SPOT, VERDICT)
    assert m.source == "mistake" and m.category == "hu_postflop" and m.spot_id == 7 and m.answer == "fold"
    assert m.mode == "predecision" and m.question["source"] == "ta main du 21/10"
    assert set(m.question["options"]) == {"fold", "call"} and m.ev_table[1]["ev_bb"] == -8.0
    t = m.question["text"]
    assert t.startswith("Ta main du 21/10") and "J♥ 8♦" in t and "K♠ K♣ J♠ 5♠" in t and "47 BB" in t and "récréatif" in t
    assert "4 limps SB sur 4" in m.question["hypothesis"] and m.question["explanation"].startswith("Une paire")
    assert scr.ev_lost(m, "call") == pytest.approx(8.0) and scr.ev_lost(m, "fold") == 0.0
    # table d'EV directe, catégories
    v2 = {**VERDICT, "slots_json": None, "ev_table_json": json.dumps([{"option": "fold", "ev_bb": 0.0}, {"option": "call", "ev_bb": -3.0}])}
    assert it.from_verdict(SPOT, v2).ev_of("call") == -3.0
    pre = {**SPOT, "street": "preflop", "facing": "shove", "node_key": "preflop|2|BB|shove|13–17|all-in", "hero_hand_class": "K8o"}
    assert it.from_verdict(pre, {**VERDICT, "leak_family": "call_shove_out_of_range"}).category == "preflop_auto"
    assert it.from_verdict({**SPOT, "villain_type": "reg"}, VERDICT).category == "exploit"
    assert it.from_verdict({**SPOT, "heads_up": 0, "players_in_hand": 3}, VERDICT).category == "bvb_3way"
    no_date = it.from_verdict({k: v for k, v in SPOT.items() if k != "played_at"}, VERDICT)
    assert no_date.question["source"] == "ta main (spot 7)"


def test_population_item_from_freq():
    from core.population.stats import Freq
    f = Freq("fold_to_bet@<45", 48, 120)
    p = it.from_population_freq(f, "flop|2|BTN|nothing|8–12|-", "8–12", "rec", 1.0)
    assert p.source == "population" and p.answer == "40" and p.question["options"] == ["25", "40", "55"]
    assert "n = 120" in p.question["source"] and "IC95" in p.question["source"]
    assert "face à ta mise ⅓ pot au flop" in p.question["text"] and "25 / 40 / 55 %" in p.question["text"]
    assert p.mode == "population" and p.question["hypothesis"].startswith("population mesurée")
    assert it.from_population_freq(Freq("fold_to_bet", 4, 10), "n", "8–12", "rec", 1.0) is None
    edge = it.from_population_freq(Freq("call_shove_rate", 3, 60), "preflop|2|SB|nothing|≤7|-", "≤7", "all", 2.0)
    assert edge.answer == "5" and edge.question["options"] == ["0", "5", "20"]


def test_manual_item():
    m = it.manual_item("Flop K♣ 7♦ 2♠, pot 6 BB : check ou mise ⅓ ?", ["check", "bet_small"], "bet_small",
                       category="hu_postflop", node_key="flop|2|SB|nothing|13–17|-", hypothesis="adversaire récréatif")
    assert m.source == "manual" and m.question["options_fr"]["bet_small"].startswith("miser petit")
    with pytest.raises(ValueError):
        it.manual_item("q", ["a"], "b")


# ----------------------------------------------------------------------------------------------------------------
# persistance (base temporaire)
# ----------------------------------------------------------------------------------------------------------------
def test_store_save_due_attempt_regenerate_stats(tmp_path, stub):
    from db import connect

    conn = connect(tmp_path / "t.db")
    drills = it.generate_preflop_drills(8, seed=1, backend=stub, kinds=("hu_push", "hu_call", "btn_push"))
    ids = st.save_items(conn, drills)
    assert len(ids) == len(drills) and all(d.id for d in drills)
    assert len(st.new_items(conn, 50)) == len(drills) and st.due_items(conn, now="2026-10-23T10:00:00+00:00") == []
    # tentative réussie → intervalle 1 j, due le lendemain, ligne training_attempts
    x = next(d for d in drills if not d.is_borderline())
    good = x.correct_option()
    upd = st.record_attempt(conn, x.id, good, True, 0.0, 2500, "normal", now="2026-10-23T10:00:00+00:00")
    assert upd.sm2_reps == 1 and upd.sm2_interval == 1 and upd.due_at.startswith("2026-10-24") and upd.history[-1]["quality"] == 5
    # cas limite (deux options à < 0,3 BB) : qualité 3, l'item progresse quand même
    edge = next((d for d in drills if d.is_borderline()), None)
    if edge is not None:
        e = st.record_attempt(conn, edge.id, edge.correct_option(), True, 0.0, 1000, "normal", now="2026-10-23T10:05:00+00:00")
        assert e.history[-1]["quality"] == 3 and e.sm2_reps == 1
        conn.execute("DELETE FROM training_attempts WHERE item_id = ?", (edge.id,))
        conn.execute("UPDATE training_items SET sm2_reps = 0, sm2_interval = 1, sm2_ease = 2.5, history_json = '[]', due_at = created_at WHERE id = ?", (edge.id,))
        conn.commit()
    row = conn.execute("SELECT * FROM training_attempts WHERE item_id = ?", (x.id,)).fetchone()
    assert row["correct"] == 1 and row["ev_lost_bb"] == 0.0 and row["mode"] == "normal"
    assert st.due_items(conn, now="2026-10-23T12:00:00+00:00") == []
    due = st.due_items(conn, now="2026-10-24T12:00:00+00:00")
    assert [d.id for d in due] == [x.id] and len(st.new_items(conn, 50)) == len(drills) - 1
    # deuxième succès → 3 j ; échec → 1 j, historique conservé
    st.record_attempt(conn, x.id, good, True, 0.0, 6000, "normal", now="2026-10-24T12:00:00+00:00")
    upd = st.record_attempt(conn, x.id, "zzz", False, 0.7, 3000, "pressure", now="2026-10-27T12:00:00+00:00")
    assert upd.sm2_reps == 0 and upd.sm2_interval == 1 and len(upd.history) == 3 and upd.sm2_ease < 2.5
    # régénération depuis les verdicts
    assert st.regenerate_from_verdicts(conn, [(SPOT, VERDICT)]) ["created"] == 1
    m = st.new_items(conn, 50, source="mistake")[0]
    assert m.answer == "fold" and m.spot_id == 7
    st.record_attempt(conn, m.id, "fold", True, 0.0, 5000, "predecision", now="2026-10-27T13:00:00+00:00")
    changed = {**VERDICT, "best_option": "call", "slots_json": json.dumps({"ev_table": [{"option": "fold", "ev_bb": 0.0}, {"option": "call", "ev_bb": 1.0}]})}
    counts = st.regenerate_from_verdicts(conn, [(SPOT, changed), (SPOT, changed)])
    assert counts["relabelled"] == 1 and counts["unchanged"] == 1
    m2 = st.load_item(conn, m.id)
    assert m2.answer == "call" and m2.sm2_reps == 1 and m2.history[0]["answer"] == "fold" and m2.history[-1]["event"] == "relabelled"
    assert m2.question["previous_answer"] == "fold"
    assert conn.execute("SELECT COUNT(*) FROM training_items WHERE source = 'mistake'").fetchone()[0] == 1
    fixed = st.regenerate_from_verdicts(conn, [(SPOT, {**changed, "verdict": "good"})])
    assert fixed["deactivated"] == 1 and st.load_item(conn, m.id).active is False
    assert st.regenerate_from_verdicts(conn, [(SPOT, changed)])["reactivated"] == 1
    # statistiques quotidiennes (heure de Paris) et agrégats pour le déblocage / transfert
    stats = st.daily_stats(conn, days=30, now="2026-10-27T15:00:00+00:00")
    assert stats["total_items"] == 4 and stats["today_items"] == 2 and "il en manque 48" in stats["advice_fr"]
    assert [d["date"] for d in stats["days"]] == ["2026-10-23", "2026-10-24", "2026-10-27"]
    by_cat = st.attempts_by_category(conn)
    assert sum(len(v) for v in by_cat.values()) == 4 and "preflop_auto" in by_cat
    by_node = st.drill_attempts_by_node(conn)
    assert x.node_key in by_node and len(by_node[x.node_key]) == 3
    assert st.count_items(conn)["by_source"]["mistake"] == 1
    assert st.real_verdicts_by_node(conn) == {}

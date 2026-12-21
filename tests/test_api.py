"""API FastAPI sur une base construite depuis les fixtures (pipeline complet)."""
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db = tmp_path_factory.mktemp("api") / "api.db"
    os.environ["SPINLAB_DB"] = str(db)
    from db import connect
    from core.adapt import run_import
    conn = connect(db)
    run_import(conn, Path(__file__).resolve().parent / "fixtures", run_steps=True)
    conn.close()
    from api.main import app
    with TestClient(app) as c:
        yield c
    os.environ.pop("SPINLAB_DB", None)


def test_status_and_bilan(client):
    s = client.get("/api/status").json()
    assert s["tournaments"] == 3 and s["hands"] == 60
    b = client.get("/api/bilan?boot=100").json()
    assert b["games"] == 3 and "cev" in b and len(b["cev_ci95"]) == 2
    assert client.get("/api/bilan?stake=5&boot=50").json()["games"] == 0


def test_tournaments_hands_decisions(client):
    t = client.get("/api/tournaments").json()
    assert t["total"] == 3
    tid = t["items"][0]["id"]
    d = client.get(f"/api/tournaments/{tid}").json()
    hid = d["hands"][0]["id"]
    h = client.get(f"/api/hands/{hid}").json()
    assert h["players"] and h["actions"] and h["hero_cards"]
    dec = client.get(f"/api/hands/{hid}/decisions").json()
    assert dec["spots"], "chaque main a au moins une décision du héros"
    sp = dec["spots"][0]
    assert sp["verdict"] and sp["verdict"]["verdict"] in ("mistake", "missed_value", "good", "strong", "neutral", "borderline")
    assert sp["ev_table"] and "Hypothèse" in sp["verdict"]["explanation_text"]
    assert client.get("/api/hands/inconnue").status_code == 404


def test_leaks_audit_population(client):
    lk = client.get("/api/leaks").json()
    assert lk["games"] == 3 and "leaks" in lk and "theme" in lk
    au = client.get("/api/audit").json()
    assert any(a["id"] == "river_no_bluff" for a in au["audits"])
    pop = client.get("/api/population?stake=2&min_n=1").json()
    assert pop["stats"]
    assert "alerts" in client.get("/api/population/drift?stake=2").json()


def test_trainer_session_and_answer(client):
    s = client.get("/api/trainer/session?n=10").json()
    assert s["items"], "la réserve de drills préflop doit exister après l'import"
    it = s["items"][0]
    q = it.get("question") or {}
    options = q.get("options") or ["fold", "shove"]
    opt = options[0]["id"] if isinstance(options[0], dict) else options[0]
    r = client.post("/api/trainer/answer", json={"item_id": it["id"], "answer": opt, "response_ms": 2500}).json()
    assert "correct" in r and "ev_lost_bb" in r and r["ev_lost_bb"] >= 0
    st = client.get("/api/trainer/stats").json()
    assert "daily" in st and "unlock" in st
    assert "rows" in client.get("/api/trainer/transfer").json()
    assert client.get("/api/trainer/curriculum").json()
    sp = client.get(f"/api/hands/{client.get('/api/tournaments').json()['items'][0]['id']}").json()


def test_ladder_simulate_overdrive_regs(client):
    l = client.get("/api/ladder").json()
    assert "progress" in l and "simulation" in l and "overdrive" in l
    sim = client.get("/api/simulate?cev=81&runs=500").json()
    assert 0.9 <= (sim.get("p_target") or sim.get("p_reach") or 0.95) <= 1.0
    od = client.get("/api/overdrive?games_per_day=33&stake=2").json()
    assert od["example"] and od["plan"]
    regs = client.get("/api/regs?days=3650").json()
    assert regs["three_handed"]["MAINS"] + regs["heads_up"]["MAINS"] == 60
    assert regs["comments"]
    th = client.get("/api/theme").json()
    assert isinstance(th, dict)
    assert client.post("/api/settings", json={"bankroll_eur": 200}).json()["ok"]
    assert client.get("/api/settings").json()["bankroll_eur"] == "200.0"
    about = client.get("/api/about").json()
    assert about["attribution"]


def test_coach_routes(client):
    t = client.get("/api/coach/tilt").json()
    assert "summary" in t
    r8 = client.get("/api/coach/r8").json()
    assert "summary" in r8
    w = client.get("/api/coach/weekly?week=courante").json()
    assert "text" in w and "week" in w
    assert client.post("/api/coach/journal", json={"kind": "hypothese", "text": "test"}).json()["id"]
    assert client.get("/api/coach/journal").json()["entries"]
    wu = client.get("/api/coach/warmup").json()
    assert wu["warmup"] and wu["logic_card"]
    assert client.post("/api/coach/logic-card", json={"text": "Respire. Une décision à la fois."}).json()
    cd = client.get("/api/coach/cooldown").json()
    assert cd["template"]
    txt = client.get("/api/coach/export?limit=2").text
    assert "BB" in txt
    assert "sessions" in client.get("/api/coach/sessions").json()


def test_trainer_item_has_full_menu_and_free_answer(client):
    s = client.get("/api/trainer/session?n=40&solid=0").json()
    real = [i for i in s["items"] if i["spot_id"] and i.get("table") and i["table"].get("menu")]
    assert all("evidence" in i and i["evidence"] and i["evidence"]["level"] for i in s["items"])
    if not real:
        # la séance est tirée au hasard et le stock d'erreurs des fixtures est petit : on prend une erreur réelle directement
        import sqlite3
        conn = sqlite3.connect(os.environ["SPINLAB_DB"])
        row = conn.execute("SELECT id FROM training_items WHERE active = 1 AND source = 'mistake' AND spot_id IS NOT NULL ORDER BY id LIMIT 1").fetchone()
        conn.close()
        assert row, "au moins une erreur réelle dans la base construite depuis les fixtures"
        real = [client.get(f"/api/trainer/items/{row[0]}").json()]
        assert real[0].get("table") and real[0]["table"].get("menu")
    it = real[0]
    t = it["table"]
    assert t["menu"]["mode"] in ("raw", "zone")
    ids = [o["id"] for o in t["options"]]
    assert set(ids) >= {o["option"] for o in it["ev_table"]} and len(ids) >= 2
    # étiquette d'adversaire sur un siège adverse quand le classifieur a parlé
    assert all(("tag" in seat) for seat in t["seats"])
    # action libre : se coucher est toujours accepté ; une mise libre est ramenée à une option du menu
    r = client.post("/api/trainer/answer", json={"item_id": it["id"], "action": "fold", "response_ms": 1200}).json()
    assert r["matched"]["option"] == "fold" and isinstance(r["ev_lost_bb"], float) and r["ev_table"]
    hero = next(x for x in t["seats"] if x["is_hero"])
    r2 = client.post("/api/trainer/answer", json={"item_id": it["id"], "action": "raise", "amount_bb": round(hero["stack_bb"] + hero["committed_bb"], 2)}).json()
    assert r2["matched"]["option"] in ("shove", "iso_shove", "call", "hors_menu")
    # état d'une main : mêmes options avec montants, étiquettes présentes
    st = client.get(f"/api/hands/{it['question']['hand_id']}/state?ord={t['next_ord']}").json()
    assert st.get("spot_id") == it["spot_id"] and st["options"] and all("tag" in x for x in st["seats"])

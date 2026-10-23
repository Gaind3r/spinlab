"""Coach (M6, §6.6 / §7.6 / §7.7) : V11 R9 (2,0 et 0,45), détecteurs de tilt [SCIENCE] sur une base synthétique,
infractions R8 et notes A/B/C, rapport hebdomadaire (clés, aucun « None » affiché, « ce qui a changé »), journal,
scripts mentaux, export d'un pack de mains sur les fixtures réelles, et un test `fulldata` sur `data/spinlab.db`."""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from core.coach import journal, mental
from core.coach.export import export_pack
from core.coach.tilt import r8_report, r9_rate, store_sessions, tilt_report
from core.coach.weekly import iso_week_bounds, last_weekly, resolve_week, save_weekly, transfer_report, weekly_report
from db import connect

ROOT = Path(__file__).resolve().parent.parent
REAL_DB = ROOT / "data" / "spinlab.db"
STAKE = 2.0
BB = 20
ALLOWED_OUT = "72o"          # hors liste R9
ALLOWED_IN = "AKs"           # dans la liste R9


# ----------------------------------------------------------------------------------------------------------------
# base synthétique
# ----------------------------------------------------------------------------------------------------------------
def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class Synth:
    """Insère tournois / mains / spots / verdicts directement (≈ 330 mains, ≈ 350 spots)."""

    def __init__(self, conn: sqlite3.Connection, week: str):
        self.conn = conn
        self.week = week
        self.since, self.until = iso_week_bounds(week)      # lundi 00:00 Paris → dimanche 23:59:59, en UTC
        self.rng = random.Random(7)
        self.next_id = 900000
        self.next_spot_ord = 3
        self.r9_out_shoves = 0
        self.window_spots = 0
        self.games = []

    def tournament(self, start: datetime, minutes: float, result_eur: float, place: int, hands: list[dict]) -> int:
        tid = self.next_id
        self.next_id += 1
        end = start + timedelta(minutes=minutes)
        won = 4.0 if place == 1 else 0.0
        chips = sum(h["result"] for h in hands)
        self.conn.execute("""INSERT INTO tournaments(id, name, stake, buyin, fee, started_at, ended_at, multiplier, prize_pool, hero_place,
                             hero_won_eur, hero_result_eur, hero_result_chips, hand_count, has_summary, imported_at)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (tid, f"Expresso({tid})", STAKE, 1.86, 0.14, _iso(start), _iso(end), 2.0, 4.0, place, won, result_eur, chips,
                           len(hands), 1, _iso(datetime.now(timezone.utc))))
        step = minutes / max(1, len(hands))
        prev_result = None
        for i, h in enumerate(hands, 1):
            hid = f"{tid}-{i}"
            at = start + timedelta(minutes=step * (i - 1))
            if i == len(hands):
                at = end
            self.conn.execute("""INSERT INTO hands(id, tournament_id, idx, played_at, level, level_sb, level_bb, ante, button_seat, players_count,
                                 board, hero_cards, hero_position, hero_stack_start, hero_result_chips, pot_final, went_to_showdown, allin,
                                 hero_decile, zone, position_zone, luck_last_action, luck_hero_called, allin_street, allin_equity, allin_won)
                                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                              (hid, tid, i, _iso(at), 1, BB // 2, BB, 0, 1, 3, None, "Ah Kd", "BTN", 500, h["result"], abs(h["result"]) * 2, 0,
                               int(h.get("allin", 0)), None, "3J préflop", "BTN", h.get("luck", 0.0), h.get("luck", 0.0),
                               "preflop" if h.get("allin") else None, h.get("equity"), h.get("won")))
            for s in h.get("spots", []):
                self._spot(hid, tid, s, prev_result)
            prev_result = h["result"]
        self.games.append(tid)
        return tid

    def _spot(self, hid: str, tid: int, s: dict, prev_result) -> None:
        ord_ = s.get("ord", 3)
        cur = self.conn.execute("""INSERT INTO spots(hand_id, tournament_id, action_ord, street, players_in_hand, hero_position, heads_up, eff_stack_bb,
                                   depth_band, facing, villain, villain_stack_bb, villain_deep, pot_bb, to_call_bb, hero_hand_class, action_taken,
                                   tables_open, session_minute, after_midnight, post_loss_window, node_key, features_json, hero_hand_detail_json,
                                   board_texture_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                (hid, tid, ord_, s.get("street", "preflop"), 3, s.get("pos", "BTN"), 0, s.get("eff", 25.0), "18–25",
                                 s.get("facing", "nothing"), "V1", 25.0, 1, 1.5, 1.0, s.get("cls", "A3o"), s["action"], s.get("tables", 1),
                                 s.get("minute", 0), int(s.get("after_midnight", 0)), int(s.get("window", 0)),
                                 f"{s.get('street', 'preflop')}|3|{s.get('pos', 'BTN')}|{s.get('facing', 'nothing')}|18–25|-", "{}", "{}", "{}"))
        if s.get("window"):
            self.window_spots += 1
        v = s.get("verdict")
        if v:
            fam = s.get("family")
            dev = s.get("delta", 0.0)
            self.conn.execute("""INSERT INTO verdicts(spot_id, verdict, best_option, delta_ev_bb, delta_ev_chips, cost_vs_actual_chips, leak_family,
                                 rule_ids, confidence, villain_type_used, explanation_text, slots_json, computed_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                              (cur.lastrowid, v, "fold", dev, dev * BB, dev * BB, fam, "R9" if fam == "deep_open_shove" else "", "moyenne", "rec",
                               f"gabarit : {v}", json.dumps({"ev_taken_bb": 0.5 if v in ("good", "strong") else -dev}), _iso(datetime.now(timezone.utc))))

    # --- gabarits de mains -------------------------------------------------------------------------------------
    def plain_hands(self, n: int = 10, tables: int = 1, minute0: int = 0, after_midnight: bool = False, big_loss_at=None,
                    cooler_bust: bool = False) -> list[dict]:
        hands = []
        in_window = 0
        prev = None
        for i in range(1, n + 1):
            result = -500 if i == big_loss_at else self.rng.choice([-60, -40, -20, 0, 20, 40, 60])
            window = in_window > 0
            after_loss = prev is not None and prev < -BB
            spot = {"ord": 3, "street": "preflop", "pos": ["BTN", "SB", "BB"][i % 3], "facing": "nothing", "eff": 25.0, "tables": tables,
                    "minute": minute0 + i, "after_midnight": after_midnight, "window": window}
            if window:
                spot["action"] = self.rng.choice(["minraise", "minraise", "limp", "call", "fold"])          # VPIP ≈ 80 %
                if in_window == 8 and self.r9_out_shoves < 4:                                              # 4 tapis hors liste
                    spot.update(action="shove", cls=ALLOWED_OUT, verdict="mistake", family="deep_open_shove", delta=1.5)
                    self.r9_out_shoves += 1
            else:
                spot["action"] = self.rng.choice(["fold", "fold", "fold", "minraise", "minraise"])          # VPIP ≈ 40 %
            if "verdict" not in spot:
                p_mistake = 0.45 if after_loss else 0.08
                if self.rng.random() < p_mistake:
                    spot.update(verdict="mistake", family=self.rng.choice(["call_shove_out_of_range", "river_bet_weak_pair", "preflop_other"]),
                                delta=round(self.rng.uniform(0.6, 3.0), 2))
                else:
                    spot.update(verdict=self.rng.choice(["good", "borderline", "neutral"]), delta=round(self.rng.uniform(0, 0.3), 2))
            h = {"result": result, "spots": [spot]}
            if cooler_bust and i == n:
                h.update(result=-500, allin=1, equity=0.7, won=0.0, luck=-350.0)
            hands.append(h)
            in_window = 8 if i == big_loss_at else max(0, in_window - 1)
            prev = result
        return hands


@pytest.fixture()
def synth(tmp_path):
    conn = connect(tmp_path / "t.db")
    week = resolve_week(None)
    s = Synth(conn, week)
    paris_day = lambda d, h, m=0: s.since + timedelta(days=d, hours=h, minutes=m)   # s.since = lundi 00:00 Paris
    with conn:
        # S1 lundi 16 h : 3 tables en parallèle (2 vagues de 3), 6 parties → infraction tables
        t0 = paris_day(0, 16)
        for wave in (0, 14):
            for k in range(3):
                s.tournament(t0 + timedelta(minutes=wave + k * 0.5), 12, 2.0 if k == 0 else -2.0, 1 if k == 0 else 2,
                             s.plain_hands(tables=3, minute0=wave))
        # S2 mardi 15 h : 14 parties de 9 min toutes les 10 min (139 min), toutes perdues (−28 €), grosse perte à la main 2 → fenêtre post-perte
        t0 = paris_day(1, 15)
        for k in range(14):
            s.tournament(t0 + timedelta(minutes=10 * k), 9, -2.0, 3, s.plain_hands(minute0=10 * k, big_loss_at=2))
        # S3 mercredi 00 h 30 : 4 parties après minuit
        t0 = paris_day(2, 0, 30)
        for k in range(4):
            s.tournament(t0 + timedelta(minutes=9 * k), 8, 2.0 if k % 2 == 0 else -2.0, 1 if k % 2 == 0 else 2,
                         s.plain_hands(minute0=9 * k, after_midnight=True))
        # S4 jeudi 14 h : 4 parties propres (deux tapis AKs > 15 BB : dans la liste, ne comptent pas pour R9)
        t0 = paris_day(3, 14)
        for k in range(4):
            hands = s.plain_hands(minute0=9 * k)
            if k < 2:
                hands[0]["spots"][0].update(action="shove", cls=ALLOWED_IN)
            s.tournament(t0 + timedelta(minutes=9 * k), 8, 2.0 if k % 2 == 0 else -2.0, 1 if k % 2 == 0 else 2, hands)
        # S5 vendredi 20 h : deux éliminations sur coolers en < 10 min, reprise 1 min après → infraction pause
        t0 = paris_day(4, 20)
        s.tournament(t0, 6, -2.0, 3, s.plain_hands(minute0=0, cooler_bust=True))
        s.tournament(t0 + timedelta(minutes=6.5), 5.5, -2.0, 3, s.plain_hands(minute0=6, cooler_bust=True))
        s.tournament(t0 + timedelta(minutes=13), 8, 2.0, 1, s.plain_hands(minute0=13))
        s.tournament(t0 + timedelta(minutes=22), 8, -2.0, 2, s.plain_hands(minute0=22))
        s.tournament(t0 + timedelta(minutes=31), 8, 2.0, 1, s.plain_hands(minute0=31))
    return s


def _walk_strings(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_strings(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        yield path, obj


# ----------------------------------------------------------------------------------------------------------------
# V11 — R9
# ----------------------------------------------------------------------------------------------------------------
def test_v11_r9_rates():
    assert r9_rate(11, 563) == pytest.approx(2.0, abs=0.05)
    assert r9_rate(17, 3749) == pytest.approx(0.45, abs=0.05)
    assert r9_rate(0, 0) == 0.0


# ----------------------------------------------------------------------------------------------------------------
# détecteurs de tilt sur la base synthétique
# ----------------------------------------------------------------------------------------------------------------
def test_tilt_report_synthetic(synth):
    rep = tilt_report(synth.conn)
    assert rep["scope"]["games"] == 33 and rep["scope"]["sessions"] == 5
    plw = rep["post_loss_window"]
    assert plw["n_window_spots"] == synth.window_spots >= 100
    vpip = plw["metrics"]["vpip"]
    assert vpip["window"]["n"] >= 100 and vpip["base"]["n"] > 100
    assert vpip["diff_points"] > 20 and vpip["significant"] and vpip["verdict"]["status"] == "réel"
    assert "n = " in vpip["verdict"]["text"] and "z = " in vpip["verdict"]["text"]
    # tapis d'ouverture : les 4 tapis 72o sont dans la fenêtre
    assert plw["metrics"]["open_shove"]["window"]["k"] >= 4
    # (b) décision après une main perdue > 1 BB : plus d'erreurs, effectif ≥ 100 des deux côtés
    pld = rep["post_loss_decision"]
    assert pld["after_loss"]["n"] >= 100 and pld["other"]["n"] >= 100
    assert pld["mistake_diff_points"] > 10 and pld["verdict"]["status"] == "réel"
    # (c) état de séance : groupes présents, verdict rendu ou refusé avec son effectif
    st = rep["session_state"]
    assert set(st["cev_by_state"]) == {"en perte", "à zéro", "en gain"}
    assert st["stop"]["sessions"] == 5 and "n = 5 séances" in st["stop"]["verdict"]["text"]
    assert st["stop"]["verdict"]["status"] == "pas de verdict"
    # (d) R9 : 4 tapis hors liste, les AKs ne comptent pas ; 330 mains → 1,21 / 100
    r9 = rep["r9"]
    assert r9["overall"]["n_shoves"] == 4 and r9["overall"]["n_hands"] == 330
    assert r9["overall"]["rate_per_100"] == pytest.approx(r9_rate(4, 330))
    assert r9["base"]["n_shoves"] == 4
    s2 = max(r9["per_session"], key=lambda p: p["shoves"])
    assert s2["shoves"] == 4 and s2["hands"] == 140 and s2["signal"] is True    # 4/140 = 2,86 / 100 ≥ 2,0 sur ≥ 100 mains
    # (e) proxies : 3 tranches de tables, 5 de minute, 4 d'heure, chacune avec n ; « réel » seulement hors intervalle
    px = rep["proxies"]
    assert [b["bucket"] for b in px["tables"]] == ["1 table(s)", "2 table(s)", "3–4 table(s)"]
    assert px["tables"][2]["n"] == 6 and px["tables"][0]["n"] == 27
    assert len(px["session_minute"]) == 5 and len(px["hour"]) == 4
    for b in px["tables"] + px["session_minute"] + px["hour"]:
        if b["n"] >= 10:
            lo, hi = b["ci95"]
            assert b["real"] == (not (lo <= px["overall"]["mean"] <= hi))
    assert "σ ≈ 430" in rep["sigma_note"]
    assert rep["label"].startswith("[SCIENCE]")
    for path, s in _walk_strings(rep["texts"]):
        assert "None" not in s, (path, s)


def test_tilt_report_no_verdict_under_100(synth):
    # on ne garde qu'une partie de S2 : la fenêtre post-perte tombe sous 100 occasions → pas de verdict
    since = synth.until - timedelta(days=3)
    rep = tilt_report(synth.conn, since_iso=_iso(since))
    plw = rep["post_loss_window"]
    assert plw["n_window_spots"] < 100
    assert all(m["verdict"]["status"] == "pas de verdict" for m in plw["metrics"].values())
    assert all("< 100" in m["verdict"]["text"] for m in plw["metrics"].values())


# ----------------------------------------------------------------------------------------------------------------
# R8 — règles personnelles
# ----------------------------------------------------------------------------------------------------------------
def test_r8_infractions_and_grades(synth):
    rep = r8_report(synth.conn)
    assert "règles personnelles, pas de la science" in rep["label"]
    sessions = sorted(rep["sessions"], key=lambda s: s["start_at"])
    assert len(sessions) == 5
    s1, s2, s3, s4, s5 = sessions
    assert s1["tables_max"] == 3 and "tables" in s1["rules_hit"] and s1["grade"] == "B"
    assert s2["duration_min"] > 120 and {"duration", "daily_loss"} <= set(s2["rules_hit"]) and s2["grade"] == "C"
    assert s2["result_eur"] == -28.0 and s2["day_result_eur"] == -28.0
    assert s3["after_midnight_games"] == 4 and s3["rules_hit"] == ["after_midnight"] and s3["grade"] == "B"
    assert s4["rules_hit"] == [] and s4["grade"] == "A" and "aucune infraction" in s4["text"]
    assert s5["rules_hit"] == ["cooler_pause"] and s5["grade"] == "B" and s5["tilt_signals"]["cooler_bustouts"] == 2
    assert rep["summary"]["grades"] == {"A": 1, "B": 3, "C": 1}
    assert s2["tilt_signals"]["r9_shoves"] == 4 and s2["tilt_signals"]["post_loss_window_spots"] == 112
    # stockage dans `sessions`
    assert store_sessions(synth.conn, rep) == 5
    rows = synth.conn.execute("SELECT date, grade, rules_json, tilt_signals_json FROM sessions ORDER BY start_at").fetchall()
    assert [r["grade"] for r in rows] == ["B", "C", "B", "A", "B"]
    assert json.loads(rows[1]["rules_json"])["rules_hit"] == ["daily_loss", "duration"]
    assert json.loads(rows[1]["tilt_signals_json"])["r9_shoves"] == 4
    # idempotent : un second store met à jour sans dupliquer
    assert store_sessions(synth.conn, rep) == 5
    assert synth.conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 5


# ----------------------------------------------------------------------------------------------------------------
# rapport hebdomadaire
# ----------------------------------------------------------------------------------------------------------------
WEEKLY_KEYS = {"week", "since", "until", "bilan", "leaks", "theme", "transfer", "audit", "drift", "ladder", "tilt", "r8", "changes",
               "inchworm", "questions", "texts", "population_labels", "cev_cumul", "cev_window", "created_at"}


def test_weekly_report_keys_texts_and_changes(synth):
    conn = synth.conn
    rep = weekly_report(conn, week=synth.week)
    assert WEEKLY_KEYS <= set(rep)
    assert rep["week"] == synth.week and rep["bilan"]["games"] == 33
    assert rep["leaks"]["games"] == 33 and rep["leaks"]["leaks"], "des fuites classées"
    assert rep["theme"]["family"] in {d["family"] for d in rep["leaks"]["leaks"]}
    assert rep["transfer"]["family"] is None and "rien à mesurer" in rep["transfer"]["text"]
    assert rep["r8"]["grades"] == {"A": 1, "B": 3, "C": 1} and len(rep["r8"]["sessions"]) == 5
    assert rep["inchworm"]["worst"] and rep["inchworm"]["best"] and rep["inchworm"]["sessions"] == 5
    assert len(rep["questions"]) == 3 and all("n = " in q for q in rep["questions"])
    assert rep["changes"]["previous_week"] is None and rep["changes"]["texts"] == []
    for path, s in _walk_strings(rep):
        assert "None" not in s, (path, s)
    json.dumps(rep, ensure_ascii=False, default=str)
    # semaine « courante » et semaine par défaut
    assert resolve_week("courante") == resolve_week("current")
    assert resolve_week(None) == synth.week
    # sauvegarde puis second rapport : « ce qui a changé » rempli
    save_weekly(conn, rep)
    assert last_weekly(conn)["week"] == synth.week
    with conn:
        tid = synth.games[0]
        for i in range(1, 4):
            hid = f"{tid}-{i}"
            cur = conn.execute("""INSERT INTO spots(hand_id, tournament_id, action_ord, street, players_in_hand, hero_position, heads_up, eff_stack_bb,
                                  depth_band, facing, pot_bb, to_call_bb, hero_hand_class, action_taken, tables_open, session_minute, after_midnight,
                                  post_loss_window, node_key, features_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                               (hid, tid, 9, "preflop", 3, "BTN", 0, 25.0, "18–25", "nothing", 1.5, 1.0, "T8o", "limp", 1, 1, 0, 0,
                                "preflop|3|BTN|nothing|18–25|-", "{}"))
            conn.execute("""INSERT INTO verdicts(spot_id, verdict, best_option, delta_ev_bb, delta_ev_chips, leak_family, confidence, villain_type_used,
                            explanation_text, slots_json, computed_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                         (cur.lastrowid, "mistake", "minraise", 2.0, 40.0, "limp_btn", "moyenne", "rec", "gabarit", "{}", _iso(datetime.now(timezone.utc))))
    rep2 = weekly_report(conn, week=synth.week)
    ch = rep2["changes"]
    assert ch["previous_week"] == synth.week and ch["texts"]
    assert any(d["family"] == "limp_btn" for d in ch["leaks"]["appeared"])
    assert any("fuite apparue" in t and "limp au bouton" in t for t in ch["texts"])
    assert "cev_cumul" in ch["cev"]
    for path, s in _walk_strings(rep2):
        assert "None" not in s, (path, s)
    save_weekly(conn, rep2)
    assert conn.execute("SELECT COUNT(*) FROM weekly_reports").fetchone()[0] == 1   # clé = semaine


def test_transfer_report_measures_before_after(synth):
    since = _iso(synth.since + timedelta(days=2))
    tr = transfer_report(synth.conn, "preflop_other", since)
    assert tr["family"] == "preflop_other" and tr["before"]["occasions"] > 0 and tr["after"]["occasions"] > 0
    assert "erreur(s)/100 parties" in tr["text"] and "n = " in tr["text"]
    assert tr["before"]["games"] + tr["after"]["games"] == 33


# ----------------------------------------------------------------------------------------------------------------
# journal
# ----------------------------------------------------------------------------------------------------------------
def test_journal_cycle(synth):
    conn = synth.conn
    i1 = journal.add_entry(conn, "hypothese", "je paie trop de tapis avec A7o", theme="call_shove_out_of_range")
    i2 = journal.add_entry(conn, "drill", "30 items call vs tapis 8–12 BB", theme="call_shove_out_of_range", data={"items": 30})
    i3 = journal.add_entry(conn, "relance", "filtre relancé sur la semaine", theme="call_shove_out_of_range")
    journal.add_entry(conn, "note", "note libre sans thème")
    assert i1 < i2 < i3
    with pytest.raises(ValueError):
        journal.add_entry(conn, "bidule", "x")
    with pytest.raises(ValueError):
        journal.add_entry(conn, "note", "   ")
    assert len(journal.list_entries(conn)) == 4
    assert [e["kind"] for e in journal.list_entries(conn, kind="drill")] == ["drill"]
    assert journal.list_entries(conn, kind="drill")[0]["data"] == {"items": 30}
    assert len(journal.list_entries(conn, theme="call_shove_out_of_range")) == 3
    tl = journal.theme_timeline(conn, "call_shove_out_of_range")
    assert tl["counts"] == {"hypothese": 1, "drill": 1, "relance": 1, "mental": 0, "note": 0}
    assert tl["transfer"]["family"] == "call_shove_out_of_range" and tl["missing_steps"] == []
    assert any("hypothèse : je paie trop" in t for t in tl["texts"])
    assert journal.delete_entry(conn, i1) and len(journal.list_entries(conn)) == 3
    tl2 = journal.theme_timeline(conn, "river_bet_weak_pair")
    assert "hypothèse" in tl2["missing_steps"]


# ----------------------------------------------------------------------------------------------------------------
# mental
# ----------------------------------------------------------------------------------------------------------------
def test_mental_scripts(synth):
    conn = synth.conn
    meta = mental.scripts()
    assert meta["version"] and meta["date"] and meta["label"] == "[COACH]" and len(meta["sources"]) >= 3
    card = mental.logic_card(conn)
    assert card["custom"] is False and "population" in card["text"] and len(card["lines"]) >= 3
    card2 = mental.set_logic_card(conn, "Je joue la décision, pas le résultat.\nDeux tables, deux heures.")
    assert card2["custom"] is True and card2["lines"] == ["Je joue la décision, pas le résultat.", "Deux tables, deux heures."]
    assert mental.logic_card(conn)["custom"] is True
    assert mental.set_logic_card(conn, "")["custom"] is False
    w = mental.warmup(conn)
    keys = [s["key"] for s in w["steps"]]
    assert {"breathing", "phone", "theme", "fixed_leaks", "recall", "logic_card", "rules"} <= set(keys)
    assert w["duration_min"] == "2–3" and 120 <= w["total_seconds"] <= 200
    assert any("Thème de la semaine" in t for t in w["texts"]) and any("2 tables max" in t for t in w["texts"])
    assert w["theme"]["family"] and all("items" not in r or isinstance(r["items"], int) for r in w["recall"])
    assert len(w["recall"]) <= 10 and all("question" not in r for r in w["recall"])   # familles/nœuds, pas les items
    for _, s in _walk_strings(w["texts"]):
        assert "None" not in s
    tpl = mental.cooldown_template()
    assert [f["key"] for f in tpl["fields"]] == ["trigger", "thought", "emotion", "action", "next_time"]
    assert set(tpl["grades"]) == {"A", "B", "C"}
    # cool-down : séance créée si absente, puis mise à jour avec historique
    day = synth.since.astimezone(timezone.utc).date().isoformat()
    with pytest.raises(ValueError):
        mental.save_cooldown(conn, day, {}, "D")
    r = mental.save_cooldown(conn, "2099-01-01", {"trigger": "bad beat AA", "emotion": "colère 7"}, "b")
    assert r["created"] is True and r["grade"] == "B"
    assert conn.execute("SELECT grade, games FROM sessions WHERE date = '2099-01-01'").fetchone()[0] == "B"
    r2 = mental.save_cooldown(conn, "2099-01-01", {"trigger": "rien"}, "A", note="bonne séance")
    assert r2["created"] is False and len(r2["history"]) == 1 and r2["history"][0]["grade"] == "B"
    back = mental.load_cooldown(conn, "2099-01-01")
    assert back["grade"] == "A" and back["answers"]["trigger"] == "rien"
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
    assert mental.recent_cooldowns(conn)[0]["session_date"] == "2099-01-01"


# ----------------------------------------------------------------------------------------------------------------
# export d'un pack de mains (fixtures réelles)
# ----------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def fixtures_db(tmp_path_factory, fixtures_dir):
    from core.adapt import run_import
    conn = connect(tmp_path_factory.mktemp("export") / "f.db")
    run_import(conn, fixtures_dir, run_steps=True)
    return conn


def test_export_pack_fixtures(fixtures_db):
    conn = fixtures_db
    assert conn.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0] > 0
    villains = [r[0] for r in conn.execute("SELECT DISTINCT name FROM hand_players WHERE is_hero = 0")]
    hero = conn.execute("SELECT name FROM hand_players WHERE is_hero = 1 LIMIT 1").fetchone()[0]
    txt = export_pack(conn, limit=3)
    assert txt.count("=== Main ") == 3
    assert "--- Préflop" in txt and " BB (" in txt and "Décision du joueur" in txt and "Verdict :" in txt and "Question :" in txt
    assert "EV de chaque option" in txt and "Hypothèse d'adversaire" in txt
    assert "Joueur 1" in txt and "Héros" in txt
    for name in villains + [hero]:
        assert name not in txt, name
    # famille + pseudos réels
    fam = conn.execute("SELECT leak_family FROM verdicts WHERE verdict = 'mistake' AND leak_family IS NOT NULL LIMIT 1").fetchone()[0]
    txt2 = export_pack(conn, family=fam, limit=1, anonymize=False)
    assert txt2.count("=== Main ") == 1 and any(v in txt2 for v in villains)
    # identifiants explicites et cartes en lettres
    hid = conn.execute("SELECT id FROM hands WHERE board IS NOT NULL LIMIT 1").fetchone()[0]
    txt3 = export_pack(conn, hand_ids=[hid])
    assert "--- Flop : " in txt3 and "cartes " in txt3


# ----------------------------------------------------------------------------------------------------------------
# base réelle (lecture seule)
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.fulldata
def test_fulldata_coach_on_real_db():
    if not REAL_DB.exists():
        pytest.skip("data/spinlab.db absente")
    conn = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rep = tilt_report(conn)
    plw = rep["post_loss_window"]
    assert plw["n_window_spots"] >= 100, plw["n_window_spots"]
    assert rep["scope"]["games"] >= 800
    print("\n".join(rep["texts"]))
    r8 = r8_report(conn)
    assert r8["summary"]["sessions"] >= 50
    print(r8["texts"])
    wk = weekly_report(conn)
    assert WEEKLY_KEYS <= set(wk) and len(wk["questions"]) == 3
    for path, s in _walk_strings(wk):
        assert "None" not in s, (path, s)
    print("\n".join(wk["texts"][:40]))
    print("R9", rep["r9"]["overall"], "tables", [(b["bucket"], b["n"], b["mean"]) for b in rep["proxies"]["tables"]],
          "notes", r8["summary"]["grades"])

"""Persistance de l'entraîneur : tables `training_items` et `training_attempts` (db/schema.sql). Tout passe par une
connexion SQLite fournie (`db.connect(path)`) ; aucun accès réseau, aucune IA."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional, Sequence

from core.trainer import sm2
from core.trainer.items import TrainingItem, from_verdict, now_iso

HISTORY_MAX = 50                     # entrées d'historique conservées par item (les plus récentes)
HANDS_PER_DAY = (50, 100)            # §7.4 : 50–100 mains par jour conseillées

ITEM_COLUMNS = ("source", "spot_id", "category", "node_key", "question_json", "answer", "ev_table_json", "sm2_interval",
                "sm2_ease", "sm2_reps", "due_at", "history_json", "active", "created_at", "updated_at")


def _row_factory(conn: sqlite3.Connection) -> None:
    if conn.row_factory is None:
        conn.row_factory = sqlite3.Row


# ----------------------------------------------------------------------------------------------------------------
# items
# ----------------------------------------------------------------------------------------------------------------
def save_items(conn: sqlite3.Connection, items: Iterable[TrainingItem], now: Optional[str] = None) -> list[int]:
    """Insère (id None) ou met à jour (id connu) chaque item ; renseigne `item.id` ; rend la liste des ids."""
    _row_factory(conn)
    ids = []
    stamp = now_iso(now)
    with conn:
        for it in items:
            it.updated_at = stamp
            row = it.to_row()
            if it.id is None:
                cur = conn.execute(
                    f"INSERT INTO training_items({', '.join(ITEM_COLUMNS)}) VALUES ({', '.join('?' * len(ITEM_COLUMNS))})",
                    [row[c] for c in ITEM_COLUMNS])
                it.id = int(cur.lastrowid)
            else:
                conn.execute(
                    "UPDATE training_items SET " + ", ".join(f"{c} = ?" for c in ITEM_COLUMNS) + " WHERE id = ?",
                    [row[c] for c in ITEM_COLUMNS] + [it.id])
            ids.append(it.id)
    return ids


def load_item(conn: sqlite3.Connection, item_id: int) -> Optional[TrainingItem]:
    _row_factory(conn)
    row = conn.execute("SELECT * FROM training_items WHERE id = ?", (item_id,)).fetchone()
    return TrainingItem.from_row(row) if row else None


def due_items(conn: sqlite3.Connection, now: Optional[str | datetime] = None, limit: int = 30,
              category: Optional[str] = None) -> list[TrainingItem]:
    """Révisions dues : items actifs déjà tentés au moins une fois dont l'échéance est passée, par échéance croissante."""
    _row_factory(conn)
    stamp = now_iso(now)
    sql = ("SELECT * FROM training_items WHERE active = 1 AND due_at <= ? "
           "AND id IN (SELECT DISTINCT item_id FROM training_attempts)")
    args: list = [stamp]
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY due_at, id LIMIT ?"
    args.append(int(limit))
    return [TrainingItem.from_row(r) for r in conn.execute(sql, args).fetchall()]


def new_items(conn: sqlite3.Connection, limit: int = 30, category: Optional[str] = None,
              source: Optional[str] = None) -> list[TrainingItem]:
    """Items actifs jamais tentés, les plus anciens d'abord (les erreurs réelles avant les drills générés)."""
    _row_factory(conn)
    sql = "SELECT * FROM training_items WHERE active = 1 AND id NOT IN (SELECT DISTINCT item_id FROM training_attempts)"
    args: list = []
    if category:
        sql += " AND category = ?"
        args.append(category)
    if source:
        sql += " AND source = ?"
        args.append(source)
    sql += " ORDER BY CASE source WHEN 'mistake' THEN 0 WHEN 'manual' THEN 1 ELSE 2 END, created_at, id LIMIT ?"
    args.append(int(limit))
    return [TrainingItem.from_row(r) for r in conn.execute(sql, args).fetchall()]


def count_items(conn: sqlite3.Connection) -> dict:
    _row_factory(conn)
    out = {"active": 0, "by_source": {}, "by_category": {}}
    for r in conn.execute("SELECT source, category, COUNT(*) AS n FROM training_items WHERE active = 1 GROUP BY source, category"):
        out["active"] += r["n"]
        out["by_source"][r["source"]] = out["by_source"].get(r["source"], 0) + r["n"]
        out["by_category"][r["category"]] = out["by_category"].get(r["category"], 0) + r["n"]
    return out


# ----------------------------------------------------------------------------------------------------------------
# tentatives
# ----------------------------------------------------------------------------------------------------------------
def record_attempt(conn: sqlite3.Connection, item_id: int, answer: str, correct: bool, ev_lost_bb: float,
                   response_ms: Optional[int] = None, mode: str = "normal", now: Optional[str | datetime] = None,
                   borderline: Optional[bool] = None) -> TrainingItem:
    """Enregistre une tentative, met à jour SM-2 (qualité dérivée : bonne et rapide / bonne / cas limite / mauvaise),
    l'échéance et l'historique de l'item. `borderline` : cas limite ; déduit de la table d'EV (deux options à < 0,3 BB)
    quand il n'est pas fourni."""
    _row_factory(conn)
    it = load_item(conn, item_id)
    if it is None:
        raise KeyError(f"item {item_id} inconnu")
    stamp = now_iso(now)
    if borderline is None:
        borderline = bool(correct) and it.is_borderline()
    quality = sm2.quality_from_attempt(bool(correct), response_ms, borderline=bool(borderline), ev_lost_bb=float(ev_lost_bb))
    interval, ease, reps, due = sm2.next_schedule(it.sm2_interval, it.sm2_ease, it.sm2_reps, quality, now=stamp)
    it.sm2_interval, it.sm2_ease, it.sm2_reps, it.due_at = interval, ease, reps, due
    it.history = (it.history or []) + [{"at": stamp, "answer": str(answer), "correct": bool(correct),
                                        "ev_lost_bb": round(float(ev_lost_bb), 4), "response_ms": response_ms,
                                        "mode": mode, "quality": quality, "interval": interval}]
    it.history = it.history[-HISTORY_MAX:]
    with conn:
        conn.execute(
            "INSERT INTO training_attempts(item_id, answered_at, answer, correct, ev_lost_bb, response_ms, mode) VALUES (?,?,?,?,?,?,?)",
            (item_id, stamp, str(answer), 1 if correct else 0, float(ev_lost_bb), response_ms, mode))
    save_items(conn, [it], now=stamp)
    return it


def attempts(conn: sqlite3.Connection, item_id: Optional[int] = None, since: Optional[str] = None,
             limit: Optional[int] = None) -> list[dict]:
    _row_factory(conn)
    sql = ("SELECT a.*, i.category, i.node_key, i.source FROM training_attempts a JOIN training_items i ON i.id = a.item_id WHERE 1 = 1")
    args: list = []
    if item_id is not None:
        sql += " AND a.item_id = ?"
        args.append(item_id)
    if since:
        sql += " AND a.answered_at >= ?"
        args.append(since)
    sql += " ORDER BY a.answered_at, a.id"
    if limit:
        sql += " LIMIT ?"
        args.append(int(limit))
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def attempts_by_category(conn: sqlite3.Connection, window: int = 200) -> dict[str, list[dict]]:
    """{catégorie: les `window` dernières tentatives} pour `scheduler.unlock_status`."""
    out: dict[str, list[dict]] = {}
    for a in attempts(conn):
        out.setdefault(a["category"], []).append(a)
    return {k: v[-window:] for k, v in out.items()}


def drill_attempts_by_node(conn: sqlite3.Connection, since: Optional[str] = None) -> dict[str, list[dict]]:
    """{nœud: tentatives de drill} (items `preflop`, `population`, `manual` et erreurs réelles rejouées) pour le tableau
    de transfert."""
    out: dict[str, list[dict]] = {}
    for a in attempts(conn, since=since):
        if a.get("node_key"):
            out.setdefault(a["node_key"], []).append(a)
    return out


def real_verdicts_by_node(conn: sqlite3.Connection, since: Optional[str] = None) -> dict[str, list[dict]]:
    """{nœud: verdicts des vraies mains} depuis `spots` ⋈ `verdicts` (delta_ev_bb ≥ 0 ; une bonne décision compte 0)."""
    _row_factory(conn)
    sql = "SELECT s.node_key, v.verdict, v.delta_ev_bb, v.computed_at FROM verdicts v JOIN spots s ON s.id = v.spot_id"
    args: list = []
    if since:
        sql += " JOIN hands h ON h.id = s.hand_id WHERE h.played_at >= ?"
        args.append(since)
    out: dict[str, list[dict]] = {}
    for r in conn.execute(sql, args).fetchall():
        out.setdefault(r["node_key"], []).append({"verdict": r["verdict"], "delta_ev_bb": float(r["delta_ev_bb"] or 0.0)})
    return out


# ----------------------------------------------------------------------------------------------------------------
# régénération depuis les verdicts (V12 : « les items d'entraînement se régénèrent »)
# ----------------------------------------------------------------------------------------------------------------
LEAK_VERDICTS = ("mistake", "missed_value")
FIXED_VERDICTS = ("good", "strong")


def _split(row) -> tuple[dict, dict]:
    """Accepte (spot_row, verdict_row) ou un dict joint `spots ⋈ verdicts` (le `id` est celui du spot)."""
    if isinstance(row, (tuple, list)) and len(row) == 2:
        return dict(row[0]), dict(row[1])
    d = dict(row)
    spot = {k: v for k, v in d.items()}
    spot.setdefault("id", d.get("spot_id"))
    return spot, d


def regenerate_from_verdicts(conn: sqlite3.Connection, verdict_rows: Iterable, now: Optional[str] = None,
                             deactivate_fixed: bool = True) -> dict:
    """Nouvelles erreurs (`mistake` / `missed_value`) → nouveaux items ; item existant dont le spot a changé de meilleure
    option → ré-étiqueté (question, réponse, table d'EV, catégorie), **historique et état SM-2 conservés** ; spot
    devenu `good` / `strong` → item désactivé (`deactivate_fixed`). Rend les effectifs."""
    _row_factory(conn)
    stamp = now_iso(now)
    existing: dict[int, TrainingItem] = {}
    for r in conn.execute("SELECT * FROM training_items WHERE source = 'mistake' AND spot_id IS NOT NULL").fetchall():
        it = TrainingItem.from_row(r)
        if it.active or it.spot_id not in existing:
            existing[int(it.spot_id)] = it
    # items ajoutés à la main depuis le replayer : jamais désactivés, mais leur réponse suit le verdict courant du spot
    manual: dict[int, list[TrainingItem]] = {}
    for r in conn.execute("SELECT * FROM training_items WHERE source = 'manual' AND spot_id IS NOT NULL AND active = 1").fetchall():
        it = TrainingItem.from_row(r)
        manual.setdefault(int(it.spot_id), []).append(it)
    counts = {"created": 0, "relabelled": 0, "deactivated": 0, "reactivated": 0, "unchanged": 0, "skipped": 0, "manual_relabelled": 0}
    to_save: list[TrainingItem] = []
    for row in verdict_rows:
        spot, verdict = _split(row)
        sid = spot.get("id") or verdict.get("spot_id")
        if sid is None:
            counts["skipped"] += 1
            continue
        sid = int(sid)
        is_leak = verdict.get("verdict") in LEAK_VERDICTS
        for m in manual.get(sid, []):
            best = verdict.get("best_option")
            if best and m.answer != best:
                fresh = from_verdict(spot, verdict, now=stamp)
                kind = (m.question or {}).get("kind")
                m.question = {**fresh.question, "kind": kind or fresh.question.get("kind"), "relabelled_at": stamp, "previous_answer": m.answer}
                m.history = (m.history or []) + [{"at": stamp, "event": "relabelled", "from": m.answer, "to": fresh.answer}]
                m.answer = fresh.answer
                m.ev_table = fresh.ev_table
                m.category = fresh.category
                m.node_key = fresh.node_key or m.node_key
                to_save.append(m)
                counts["manual_relabelled"] += 1
        cur = existing.get(sid)
        if cur is None:
            if is_leak:
                it = from_verdict(spot, verdict, now=stamp)
                to_save.append(it)
                existing[sid] = it
                counts["created"] += 1
            else:
                counts["skipped"] += 1
            continue
        if not is_leak:
            if cur.active and deactivate_fixed and verdict.get("verdict") in FIXED_VERDICTS:
                cur.active = False
                cur.history = (cur.history or []) + [{"at": stamp, "event": "deactivated", "verdict": verdict.get("verdict")}]
                to_save.append(cur)
                counts["deactivated"] += 1
            else:
                counts["unchanged"] += 1
            continue
        fresh = from_verdict(spot, verdict, now=stamp)
        changed = (fresh.answer != cur.answer) or (fresh.ev_table != cur.ev_table)
        if changed or not cur.active:
            old_answer = cur.answer
            cur.question = {**fresh.question, "relabelled_at": stamp, "previous_answer": old_answer}
            cur.answer = fresh.answer
            cur.ev_table = fresh.ev_table
            cur.category = fresh.category
            cur.node_key = fresh.node_key or cur.node_key
            if not cur.active:
                cur.active = True
                counts["reactivated"] += 1
            if changed:
                cur.history = (cur.history or []) + [{"at": stamp, "event": "relabelled", "from": old_answer, "to": fresh.answer}]
                counts["relabelled"] += 1
            to_save.append(cur)
        else:
            counts["unchanged"] += 1
    if to_save:
        save_items(conn, to_save, now=stamp)
    return counts


# ----------------------------------------------------------------------------------------------------------------
# statistiques quotidiennes
# ----------------------------------------------------------------------------------------------------------------
def _paris_day(iso: str) -> str:
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        d = d.astimezone(ZoneInfo("Europe/Paris"))
    except Exception:  # pragma: no cover
        pass
    return d.strftime("%Y-%m-%d")


def daily_stats(conn: sqlite3.Connection, days: int = 30, now: Optional[str | datetime] = None) -> dict:
    """Items faits par jour (heure de Paris), EV perdue par jour, conseil 50–100 mains/jour."""
    _row_factory(conn)
    ref = datetime.fromisoformat(now_iso(now).replace("Z", "+00:00"))
    since = (ref - timedelta(days=days)).isoformat(timespec="seconds")
    per: dict[str, dict] = {}
    for a in attempts(conn, since=since):
        day = _paris_day(a["answered_at"])
        d = per.setdefault(day, {"date": day, "items": 0, "correct": 0, "ev_lost_total": 0.0, "response_ms": []})
        d["items"] += 1
        d["correct"] += int(bool(a["correct"]))
        d["ev_lost_total"] += float(a["ev_lost_bb"] or 0.0)
        if a.get("response_ms") is not None:
            d["response_ms"].append(int(a["response_ms"]))
    rows = []
    for day in sorted(per):
        d = per[day]
        ms = d.pop("response_ms")
        d["ev_lost_total"] = round(d["ev_lost_total"], 3)
        d["ev_lost_mean"] = round(d["ev_lost_total"] / d["items"], 4) if d["items"] else None
        d["accuracy"] = round(d["correct"] / d["items"], 4) if d["items"] else None
        d["mean_response_ms"] = int(sum(ms) / len(ms)) if ms else None
        d["target_reached"] = d["items"] >= HANDS_PER_DAY[0]
        rows.append(d)
    today = _paris_day(ref.isoformat())
    today_n = per.get(today, {}).get("items", 0)
    lo, hi = HANDS_PER_DAY
    if today_n >= hi:
        advice = f"{today_n} mains aujourd'hui : objectif 50–100 atteint, tu peux t'arrêter là."
    elif today_n >= lo:
        advice = f"{today_n} mains aujourd'hui : dans la fourchette conseillée (50–100)."
    else:
        advice = f"{today_n} mains aujourd'hui : il en manque {lo - today_n} pour le minimum conseillé (50–100 par jour, séances de 15 min ≈ 30 décisions)."
    total = sum(d["items"] for d in rows)
    ev_total = sum(d["ev_lost_total"] for d in rows)
    return {"days": rows, "period_days": days, "total_items": total,
            "ev_lost_mean": round(ev_total / total, 4) if total else None,
            "days_active": len(rows), "days_on_target": sum(1 for d in rows if d["target_reached"]),
            "target_min": lo, "target_max": hi, "today": today, "today_items": today_n, "advice_fr": advice}

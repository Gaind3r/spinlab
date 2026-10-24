"""Routes de l'entraîneur (7.4) : séance (entrelacée, thème), réponse (EV perdue, SM-2), pression, items depuis un spot,
statistiques, déblocage du cursus, tableau de transfert."""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.main import db
from db import get_setting

router = APIRouter(prefix="/api/trainer")


def _theme(conn) -> Optional[str]:
    t = json.loads(get_setting(conn, "theme_current", "null") or "null")
    return t.get("family") if t else None


def _new_by_source(conn, source: str, limit: int = 120, category: Optional[str] = None) -> list:
    """Items jamais tentés d'une source donnée (le tri général sert les erreurs d'abord)."""
    from core.trainer.items import TrainingItem
    sql = "SELECT * FROM training_items WHERE active = 1 AND source = ? AND id NOT IN (SELECT DISTINCT item_id FROM training_attempts)"
    args: list = [source]
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY RANDOM() LIMIT ?"
    args.append(limit)
    return [TrainingItem.from_row(r) for r in conn.execute(sql, args).fetchall()]


def _mix_sources(items, limit: int) -> list:
    """Alterne les sources (erreurs réelles, drills préflop, population, manuels) pour qu'un stock d'erreurs n'étouffe
    pas les grilles préflop : tour de rôle par source, erreurs en tête."""
    by: dict = {}
    for it in items:
        by.setdefault(getattr(it, "source", "mistake"), []).append(it)
    order = [s for s in ("mistake", "preflop", "population", "manual") if s in by] + [s for s in by if s not in ("mistake", "preflop", "population", "manual")]
    out: list = []
    i = 0
    while len(out) < limit and any(by[s] for s in order):
        src = order[i % len(order)]
        if by[src]:
            out.append(by[src].pop(0))
        i += 1
    return out


def _ensure_mix(items: list, pool: list, n: int) -> list:
    """Garantit au moins un quart de grilles préflop et deux drills population par séance (quand ils existent) : le
    stock d'erreurs réelles ne doit pas masquer l'entraînement des automatismes (3.9 : le préflop vaut ≈ 70 % de l'EV)."""
    have_ids = {getattr(i, "id", None) for i in items}
    want = {"preflop": max(1, n // 4), "population": 2}
    for src, k in want.items():
        present = sum(1 for i in items if getattr(i, "source", "") == src)
        extra = [i for i in pool if getattr(i, "source", "") == src and getattr(i, "id", None) not in have_ids][: max(0, k - present)]
        if not extra:
            continue
        # remplace des erreurs en fin de séance, puis répartit (un item sur quatre) pour garder l'entrelacement
        replaceable = [idx for idx, i in enumerate(items) if getattr(i, "source", "") == "mistake"][::-1]
        for e in extra:
            if not replaceable:
                break
            items[replaceable.pop(0)] = e
        step = max(2, len(items) // max(1, len(extra)))
        spread = [i for i in items if getattr(i, "source", "") != src]
        inserts = [i for i in items if getattr(i, "source", "") == src]
        out: list = []
        for idx, it in enumerate(spread):
            out.append(it)
            if inserts and (idx + 1) % (step - 1 or 1) == 0:
                out.append(inserts.pop(0))
        out += inserts
        items = out[:n]
    return items


def _item_public(it, conn=None) -> dict:
    d = it.to_row() if hasattr(it, "to_row") else dict(it)
    for k in ("question_json", "ev_table_json", "history_json"):
        if k in d and isinstance(d[k], str):
            try:
                d[k[:-5]] = json.loads(d.pop(k))
            except Exception:
                d[k[:-5]] = None
    d["id"] = getattr(it, "id", d.get("id"))
    d["table"] = _table_for(d, conn)
    return d


def _table_for(d: dict, conn) -> Optional[dict]:
    """État de table « comme en partie » : depuis la vraie main pour les erreurs, synthétique pour les drills."""
    from core.trainer.table_state import table_state_from_hand, table_state_from_question, options_with_amounts
    q = d.get("question") or {}
    ev = d.get("ev_table") or []
    state = None
    try:
        if d.get("spot_id") and conn is not None:
            row = conn.execute("SELECT hand_id, action_ord FROM spots WHERE id = ?", (d["spot_id"],)).fetchone()
            if row:
                from db.repository import load_hand
                h = load_hand(conn, row["hand_id"])
                if h:
                    state = table_state_from_hand(h, upto_ord=row["action_ord"], anonymize=True)
        if state is None:
            state = table_state_from_question(q, ev, d.get("answer"))
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc)[:120]}
    if state is None:
        return None
    opts = q.get("options") or [o.get("option") for o in ev] or []
    opts = [o if isinstance(o, str) else o.get("id") for o in opts]
    state["options"] = options_with_amounts(opts, state, ev)
    return state


@router.get("/session")
def session(n: int = 30, mode: str = "normal", category: Optional[str] = None, seed: Optional[int] = None):
    from core.trainer.store import due_items, new_items
    from core.trainer.scheduler import build_session, pressure_batches
    with db() as conn:
        due = due_items(conn, limit=200, category=category)
        new_all = new_items(conn, limit=200, category=category)
        for src in ("preflop", "population", "manual"):
            new_all += _new_by_source(conn, src, limit=120, category=category)
        new = _mix_sources(new_all, n * 3)
        items = build_session(due, new, n=n, theme=_theme(conn), seed=seed)
        items = _ensure_mix(items, new_all, n)
        out = {"items": [_item_public(i, conn) for i in items], "theme": _theme(conn), "due": len(due), "new": len(new), "mode": mode}
        if mode == "pressure":
            out["batches"] = pressure_batches(items, size=3)
            for b in out["batches"]:
                if "items" in b:
                    b["items"] = [_item_public(i, conn) if not isinstance(i, dict) else i for i in b["items"]]
        return out


@router.get("/items/{item_id}")
def item(item_id: int):
    from core.trainer.store import load_item
    with db() as conn:
        it = load_item(conn, item_id)
        if not it:
            raise HTTPException(404, "item inconnu")
        return _item_public(it, conn)


class Answer(BaseModel):
    item_id: int
    answer: str
    response_ms: Optional[int] = None
    mode: str = "normal"
    rng_draw: Optional[int] = None


@router.post("/answer")
def answer(body: Answer):
    from core.trainer.store import load_item, record_attempt
    from core.trainer.score import ev_lost, is_correct, after_drill_question, correct_option
    with db() as conn:
        it = load_item(conn, body.item_id)
        if not it:
            raise HTTPException(404, "item inconnu")
        lost = ev_lost(it, body.answer, rng_draw=body.rng_draw)
        ok = is_correct(it, body.answer, rng_draw=body.rng_draw)
        updated = record_attempt(conn, body.item_id, body.answer, ok, lost, response_ms=body.response_ms, mode=body.mode)
        return {"correct": ok, "ev_lost_bb": round(lost, 3), "correct_option": correct_option(it, body.rng_draw),
                "ev_table": _item_public(it).get("ev_table"), "next_due": getattr(updated, "due_at", None),
                "interval_days": getattr(updated, "sm2_interval", None),
                "after_question": after_drill_question(it)}


class FromSpot(BaseModel):
    spot_id: int
    kind: str = "manual"


@router.post("/items/from-spot")
def from_spot(body: FromSpot):
    from core.trainer.items import from_verdict
    from core.trainer.store import save_items
    with db() as conn:
        row = conn.execute("""SELECT s.*, v.verdict, v.best_option, v.delta_ev_bb, v.leak_family, v.explanation_text, v.slots_json, v.spot_id,
                                     h.played_at FROM spots s LEFT JOIN verdicts v ON v.spot_id = s.id JOIN hands h ON h.id = s.hand_id
                              WHERE s.id = ?""", (body.spot_id,)).fetchone()
        if not row:
            raise HTTPException(404, "spot inconnu")
        d = dict(row)
        it = from_verdict(d, d)
        it.source = "manual"
        q = it.question if isinstance(it.question, dict) else {}
        q["kind"] = body.kind
        it.question = q
        ids = save_items(conn, [it])
        return {"item_id": ids[0] if ids else None}


@router.get("/stats")
def stats(days: int = 30):
    from core.trainer.store import daily_stats, attempts_by_category, count_items, attempts
    from core.trainer.scheduler import unlock_status, current_level
    from core.trainer.score import grade
    with db() as conn:
        st = unlock_status(attempts_by_category(conn))
        recent = attempts(conn, limit=200) if "limit" in attempts.__code__.co_varnames else []
        return {"daily": daily_stats(conn, days=days), "counts": count_items(conn), "unlock": st, "level": current_level(st),
                "theme": _theme(conn), "recent_grade": grade(recent) if recent else None}


@router.get("/transfer")
def transfer():
    from core.trainer.store import drill_attempts_by_node, real_verdicts_by_node
    from core.trainer.score import transfer_table
    with db() as conn:
        return {"rows": transfer_table(drill_attempts_by_node(conn), real_verdicts_by_node(conn))}


@router.get("/curriculum")
def curriculum():
    from core.trainer.scheduler import load_curriculum
    return load_curriculum()

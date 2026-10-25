"""Routes de l'entraîneur (7.4) : séance (entrelacée, thème), réponse (EV perdue, SM-2), pression, items depuis un spot,
statistiques, déblocage du cursus, tableau de transfert."""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.main import db
from db import get_setting

# Imports faits une fois au chargement : deux requêtes simultanées (séance + statistiques) importaient `core.trainer`
# en parallèle dans deux threads, d'où un « module partiellement initialisé » au premier appel.
import core.trainer.items  # noqa: E402,F401
import core.trainer.store  # noqa: E402,F401
import core.trainer.score  # noqa: E402,F401
import core.trainer.scheduler  # noqa: E402,F401
import core.trainer.menu  # noqa: E402,F401
import core.trainer.table_state  # noqa: E402,F401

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
    # au plus deux quiz population par séance : ils ne se jouent pas à la table et coupent le rythme
    pops = [i for i in items if getattr(i, "source", "") == "population"]
    if len(pops) > 2:
        drop = {id(i) for i in pops[2:]}
        kept = [i for i in items if id(i) not in drop]
        fill = [i for i in pool if getattr(i, "source", "") != "population" and getattr(i, "id", None) not in {getattr(k, "id", None) for k in kept}]
        items = (kept + fill)[:n]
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


def _verdict_evidence(conn, spot_id) -> Optional[dict]:
    if conn is None or not spot_id:
        return None
    try:
        row = conn.execute("SELECT json_extract(slots_json, '$.evidence') FROM verdicts WHERE spot_id = ?", (spot_id,)).fetchone()
        return json.loads(row[0]) if row and row[0] else None
    except Exception:  # noqa: BLE001
        return None


def _item_public(it, conn=None) -> dict:
    from core.trainer.items import evidence_for_item
    d = it.to_row() if hasattr(it, "to_row") else dict(it)
    for k in ("question_json", "ev_table_json", "history_json"):
        if k in d and isinstance(d[k], str):
            try:
                d[k[:-5]] = json.loads(d.pop(k))
            except Exception:
                d[k[:-5]] = None
    d["id"] = getattr(it, "id", d.get("id"))
    d["table"] = _table_for(d, conn)
    d["evidence"] = evidence_for_item(d.get("source", ""), d.get("question") or {}, _verdict_evidence(conn, d.get("spot_id")))
    return d


SOLID_LEVELS = ("calcule", "mesure", "tendance", "regle")


def _filter_solid(conn, items: list) -> list:
    """Garde les items dont la recommandation repose sur du calcul, des données (n ≥ 30) ou une règle de la spec ;
    écarte les « modélisé » (EV approchée avec prior) — ce qui s'apprend doit être sûr."""
    from core.trainer.items import evidence_for_item
    out = []
    for it in items:
        q = it.question if isinstance(getattr(it, "question", None), dict) else {}
        ev = evidence_for_item(getattr(it, "source", ""), q, _verdict_evidence(conn, getattr(it, "spot_id", None)))
        if ev.get("level") in SOLID_LEVELS:
            out.append(it)
    return out


def _tags_for(conn, tournament_id: int, hero: str) -> dict:
    """Étiquettes des adversaires de la partie (classifieur événementiel) : pseudo réel → {label, sub}."""
    from core.trainer.table_state import villain_tag
    out = {}
    try:
        for r in conn.execute("SELECT player, label, sublabels FROM villain_labels WHERE tournament_id = ?", (tournament_id,)).fetchall():
            if r["player"] == hero:
                continue
            subs = json.loads(r["sublabels"] or "[]") if isinstance(r["sublabels"], str) else (r["sublabels"] or [])
            out[r["player"]] = villain_tag(r["label"], subs)
    except Exception:  # noqa: BLE001
        pass
    return out


def _spot_menu(conn, spot_id: int, state: dict, stored_ev=None, answer: Optional[str] = None) -> Optional[dict]:
    """Menu complet d'un spot réel : toutes les options évaluées (hypothèse population) avec leur taille, cadrées par le
    verdict (bonne option, action jouée, coût gradué)."""
    from core.trainer.menu import build_menu
    v = conn.execute("SELECT v.best_option, v.delta_ev_bb, s.action_taken FROM spots s LEFT JOIN verdicts v ON v.spot_id = s.id WHERE s.id = ?", (spot_id,)).fetchone()
    rows = conn.execute("SELECT option, ev_bb, equity, fold_equity_observed, n_pop, detail_json FROM evaluations WHERE spot_id = ? AND hypothesis = 'population' ORDER BY ev_bb DESC", (spot_id,)).fetchall()
    if not rows:
        return None
    evs = []
    for r in rows:
        det = json.loads(r["detail_json"] or "{}") if r["detail_json"] else {}
        evs.append({"option": r["option"], "ev_bb": r["ev_bb"], "equity": r["equity"], "fold_equity_observed": r["fold_equity_observed"], "n_pop": r["n_pop"],
                    "size_bb": det.get("size_bb"), "size_pct_pot": det.get("size_pct_pot"), "excluded": det.get("excluded")})
    best = answer or (v["best_option"] if v and v["best_option"] else None) or max(evs, key=lambda e: e["ev_bb"] if e["ev_bb"] is not None else -1e9)["option"]
    return build_menu(best, v["action_taken"] if v else None, v["delta_ev_bb"] if v else None, evs, state, stored=stored_ev)


def _drill_menu(d: dict, state: dict) -> dict:
    """Menu d'un drill synthétique : les options de la question avec leur taille (grille : deux options, par construction)."""
    from core.trainer.menu import build_menu
    ev = d.get("ev_table") or []
    q = d.get("question") or {}
    rows = [{"option": r.get("option"), "ev_bb": r.get("ev_bb")} for r in ev] or [{"option": o if isinstance(o, str) else o.get("id"), "ev_bb": None} for o in (q.get("options") or [])]
    answer = str(d.get("answer") or "").split("@", 1)[0]
    evs = {r["option"]: r["ev_bb"] for r in rows if r["ev_bb"] is not None}
    delta = (evs.get(answer, 0.0) - min(evs.values())) if evs else None
    # drill : la réponse vient de la grille ; l'EV approchée reste affichée telle quelle (pas de « zone »)
    return build_menu(answer, None, delta, rows, state, force_raw=True)


def _table_for(d: dict, conn) -> Optional[dict]:
    """État de table « comme en partie » : depuis la vraie main pour les erreurs, synthétique pour les drills ; options =
    menu complet (toutes les actions évaluées, avec leur taille) et étiquettes d'adversaire sur les sièges."""
    from core.trainer.table_state import table_state_from_hand, table_state_from_question, OPTION_LABEL, OPTION_KEY
    q = d.get("question") or {}
    ev = d.get("ev_table") or []
    state = None
    menu = None
    try:
        if d.get("spot_id") and conn is not None:
            row = conn.execute("SELECT hand_id, action_ord FROM spots WHERE id = ?", (d["spot_id"],)).fetchone()
            if row:
                from db.repository import load_hand
                h = load_hand(conn, row["hand_id"])
                if h:
                    state = table_state_from_hand(h, upto_ord=row["action_ord"], anonymize=True, tags=_tags_for(conn, h.tournament_id, h.hero))
                    menu = _spot_menu(conn, d["spot_id"], state, stored_ev=ev, answer=str(d.get("answer") or "") or None)
        if state is None:
            state = table_state_from_question(q, ev, d.get("answer"))
            if state is not None:
                menu = _drill_menu(d, state)
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc)[:120]}
    if state is None:
        return None
    if menu:
        state["menu"] = {k: menu[k] for k in ("mode", "note", "cost_bb", "taken")}
        state["options"] = [{"id": o["option"], "label": OPTION_LABEL.get(o["option"], o["option"]), "key": OPTION_KEY.get(o["option"], ""),
                             "amount_bb": o["amount_bb"], "ev_bb": o["ev_bb"]} for o in menu["options"]]
        d["ev_table"] = [{"option": o["option"], "ev_bb": o["ev_bb"], "amount_bb": o["amount_bb"], "equity": o.get("equity"),
                          "fold_equity_observed": o.get("fold_equity_observed"), "n_pop": o.get("n_pop"), "convention": o.get("convention"),
                          "excluded": o.get("excluded")} for o in menu["options"]]
    return state


@router.get("/session")
def session(n: int = 30, mode: str = "normal", category: Optional[str] = None, seed: Optional[int] = None, solid: int = 1):
    """Séance ; `solid=1` (défaut) : seulement les décisions au niveau de preuve calculé / mesuré / tendance / règle."""
    from core.trainer.store import due_items, new_items
    from core.trainer.scheduler import build_session, pressure_batches
    with db() as conn:
        due = due_items(conn, limit=200, category=category)
        new_all = new_items(conn, limit=400 if solid else 200, category=category)
        for src in ("preflop", "population", "manual"):
            new_all += _new_by_source(conn, src, limit=120, category=category)
        if solid:
            due = _filter_solid(conn, due)
            new_all = _filter_solid(conn, new_all)
        new = _mix_sources(new_all, n * 3)
        items = build_session(due, new, n=n, theme=_theme(conn), seed=seed)
        items = _ensure_mix(items, new_all, n)
        out = {"items": [_item_public(i, conn) for i in items], "theme": _theme(conn), "due": len(due), "new": len(new), "mode": mode, "solid": bool(solid)}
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
    answer: Optional[str] = None
    response_ms: Optional[int] = None
    mode: str = "normal"
    rng_draw: Optional[int] = None
    # action libre façon Winamax : fold / check / call / bet / raise / allin (+ montant en BB : mise, ou total « à » de la relance)
    action: Optional[str] = None
    amount_bb: Optional[float] = None


@router.post("/answer")
def answer(body: Answer):
    """Réponse à un item : soit une option du menu (`answer`), soit une action libre (`action` + `amount_bb`) ramenée à
    l'option évaluée la plus proche (note affichée). Score en EV perdue (menu complet pour les mains réelles)."""
    from core.trainer.store import load_item, record_attempt
    from core.trainer.score import ev_lost, is_correct, after_drill_question, correct_option
    from core.trainer.menu import match_action, score_choice
    with db() as conn:
        it = load_item(conn, body.item_id)
        if not it:
            raise HTTPException(404, "item inconnu")
        pub = _item_public(it, conn)
        table = pub.get("table") if isinstance(pub.get("table"), dict) and "seats" in (pub.get("table") or {}) else None
        menu = None
        if table and table.get("menu"):
            menu = {"mode": table["menu"]["mode"], "answer": correct_option(it, body.rng_draw), "taken": table["menu"].get("taken"),
                    "cost_bb": table["menu"].get("cost_bb"),
                    "options": [{"option": r["option"], "ev_bb": r["ev_bb"], "excluded": r.get("excluded")} for r in pub.get("ev_table") or []]}
        matched = None
        chosen = body.answer
        if body.action:
            if not table:
                raise HTTPException(400, "cet item n'a pas de table : réponds par une option")
            opts = [{"option": o["id"], "amount_bb": o.get("amount_bb")} for o in table.get("options") or []]
            oid, note = match_action(body.action, body.amount_bb, opts, table)
            matched = {"option": oid, "note": note, "action": body.action, "amount_bb": body.amount_bb}
            chosen = oid
        if chosen is None:
            raise HTTPException(400, "réponse manquante")
        legacy = it.mode in ("rng", "population") or menu is None or chosen == "timeout"
        if legacy:
            lost = ev_lost(it, chosen, rng_draw=body.rng_draw)
            ok = is_correct(it, chosen, rng_draw=body.rng_draw)
        else:
            ok, lost = score_choice(menu, chosen)
        stored_answer = chosen if chosen != "hors_menu" else f"hors_menu:{body.action}@{body.amount_bb}"
        updated = record_attempt(conn, body.item_id, stored_answer, ok, lost, response_ms=body.response_ms, mode=body.mode)
        return {"correct": ok, "ev_lost_bb": round(lost, 3), "correct_option": correct_option(it, body.rng_draw),
                "answer": chosen, "matched": matched, "menu": table.get("menu") if table else None,
                "ev_table": pub.get("ev_table"), "next_due": getattr(updated, "due_at", None),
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
        ev_counts = {}
        for r in conn.execute("""SELECT COALESCE(json_extract(v.slots_json, '$.evidence.level'), CASE ti.source WHEN 'population' THEN 'mesure' ELSE 'drill' END) lvl, COUNT(*)
                                 FROM training_items ti LEFT JOIN verdicts v ON v.spot_id = ti.spot_id WHERE ti.active = 1 GROUP BY lvl""").fetchall():
            ev_counts[str(r[0])] = int(r[1])
        return {"daily": daily_stats(conn, days=days), "counts": count_items(conn), "unlock": st, "level": current_level(st),
                "theme": _theme(conn), "recent_grade": grade(recent) if recent else None, "evidence_counts": ev_counts}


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

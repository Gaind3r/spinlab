"""API FastAPI de SpinLab (locale, 127.0.0.1). Aucune IA, aucun appel réseau sortant. Elle ne fait qu'appeler `core/`
et `db/`. Les routes s'ajoutent au fil des jalons (modules `api/routes_*.py`)."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from db import connect, default_db_path
from db.repository import counts, load_hand, parse_iso

app = FastAPI(title="SpinLab", version="0.1.0", description="Analyse et entraînement Expresso — hors ligne, sans IA.")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"], allow_methods=["*"],
                   allow_headers=["*"])


@contextmanager
def db():
    conn = connect(os.environ.get("SPINLAB_DB") or default_db_path())
    try:
        yield conn
    finally:
        conn.close()


def _dt(text: Optional[str], end: bool = False) -> Optional[datetime]:
    if not text:
        return None
    from cli.main import parse_date
    try:
        return parse_date(text, end=end)
    except Exception:
        raise HTTPException(400, f"date invalide : {text}")


# ----------------------------------------------------------------------------------------------------------------
@app.get("/api/status")
def status():
    with db() as conn:
        c = counts(conn)
        last = conn.execute("SELECT run_at, source, tournaments_new, hands_new FROM imports ORDER BY id DESC LIMIT 1").fetchone()
        span = conn.execute("SELECT MIN(started_at) AS a, MAX(started_at) AS b FROM tournaments WHERE ignored = 0").fetchone()
        stakes = [r[0] for r in conn.execute("SELECT DISTINCT stake FROM tournaments WHERE ignored = 0 ORDER BY stake")]
        return {"db": str(default_db_path()), **c, "last_import": dict(last) if last else None,
                "first": span["a"], "last": span["b"], "stakes": stakes,
                "warnings": ["Ne jamais utiliser pendant une séance : l'application sert avant et après le jeu."]}


class ImportBody(BaseModel):
    source: str


@app.post("/api/import")
def do_import(body: ImportBody):
    p = Path(body.source).expanduser()
    if not p.exists():
        raise HTTPException(404, f"introuvable : {p}")
    from core.adapt import run_import, recent_activity
    if p.is_dir():
        msg = recent_activity(p, 10)
        if msg:
            raise HTTPException(423, msg)
    lines: list[str] = []
    with db() as conn:
        rep = run_import(conn, p, log=lines.append)
    return {"report": rep.as_dict(), "log": lines}


@app.get("/api/bilan")
def bilan(since: Optional[str] = None, until: Optional[str] = None, stake: Optional[float] = None,
          method: str = "hero_called", w_mode: str = "places", boot: int = Query(1000, le=20000)):
    with db() as conn:
        from core.luck.report import period_report
        return period_report(conn, since=_dt(since), until=_dt(until, end=True), stake=stake, method=method,
                             w_mode=w_mode, n_boot=boot)


@app.get("/api/tournaments")
def tournaments(since: Optional[str] = None, until: Optional[str] = None, stake: Optional[float] = None,
                limit: int = Query(200, le=5000), offset: int = 0):
    conds = ["ignored = 0"]
    params: list = []
    s, u = _dt(since), _dt(until, end=True)
    if s:
        conds.append("started_at >= ?")
        params.append(s.isoformat().replace("+00:00", "Z"))
    if u:
        conds.append("started_at <= ?")
        params.append(u.isoformat().replace("+00:00", "Z"))
    if stake is not None:
        conds.append("ABS(stake - ?) < 0.001")
        params.append(stake)
    with db() as conn:
        rows = conn.execute(
            f"""SELECT t.*, (SELECT SUM(luck_hero_called) FROM hands h WHERE h.tournament_id = t.id) AS luck_hero_called,
                       (SELECT SUM(luck_last_action) FROM hands h WHERE h.tournament_id = t.id) AS luck_last_action
                FROM tournaments t WHERE {' AND '.join(conds)} ORDER BY started_at DESC LIMIT ? OFFSET ?""",
            params + [limit, offset]).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["cev_hero_called"] = (r["hero_result_chips"] or 0) - (r["luck_hero_called"] or 0)
            d["cev_last_action"] = (r["hero_result_chips"] or 0) - (r["luck_last_action"] or 0)
            out.append(d)
        total = conn.execute(f"SELECT COUNT(*) FROM tournaments WHERE {' AND '.join(conds)}", params).fetchone()[0]
        return {"total": total, "items": out}


@app.get("/api/tournaments/{tid}")
def tournament(tid: int):
    with db() as conn:
        t = conn.execute("SELECT * FROM tournaments WHERE id = ?", (tid,)).fetchone()
        if not t:
            raise HTTPException(404, "tournoi inconnu")
        hands = conn.execute(
            """SELECT id, idx, played_at, level, level_sb, level_bb, players_count, board, hero_cards, hero_position,
                      hero_stack_start, hero_result_chips, pot_final, went_to_showdown, allin, zone, position_zone,
                      luck_hero_called, luck_last_action, allin_street, allin_equity, allin_won
               FROM hands WHERE tournament_id = ? ORDER BY idx""", (tid,)).fetchall()
        return {"tournament": dict(t), "hands": [dict(h) for h in hands]}


@app.get("/api/hands/{hand_id}")
def hand(hand_id: str):
    with db() as conn:
        h = load_hand(conn, hand_id)
        if not h:
            raise HTTPException(404, "main inconnue")
        row = conn.execute("SELECT * FROM hands WHERE id = ?", (hand_id,)).fetchone()
        import json
        return {
            "id": h.id, "tournament_id": h.tournament_id, "idx": h.idx, "played_at": h.played_at.isoformat(),
            "level": h.level, "sb": h.sb, "bb": h.bb, "ante": h.ante, "button_seat": h.button_seat, "hero": h.hero,
            "hero_cards": h.hero_cards, "board": h.board, "total_pot": h.total_pot, "went_to_showdown": h.went_to_showdown,
            "players": [{"name": p.name, "seat": p.seat, "stack_start": p.stack_start, "stack_start_bb": round(p.stack_start / h.bb, 1),
                         "position": p.position, "cards": p.cards, "result": p.result, "is_hero": p.is_hero,
                         "folded_street": p.folded_street, "is_allin": p.is_allin} for p in h.players],
            "actions": [{"street": a.street, "ord": a.ord, "player": a.player, "type": a.type, "amount": a.amount,
                         "amount_bb": round(a.amount / h.bb, 2), "to_amount": a.to_amount, "pot_before": a.pot_before,
                         "to_call": a.to_call, "is_allin": a.is_allin, "stack_before": a.stack_before} for a in h.actions],
            "luck": json.loads(row["luck_json"]) if row and row["luck_json"] else None,
            "zone": row["zone"] if row else None, "position_zone": row["position_zone"] if row else None,
            "spots": [], "verdicts": [],
        }


@app.get("/api/about")
def about():
    return {
        "limits": [
            "Prouver un niveau plus vite que la variance : σ(CEV) ≈ 400–460 jetons/partie → ±27 à 1 000 parties, ±19 à 2 000, ±15 à 3 000 ; distinguer +40 de +50 demande ≈ 7 000 parties.",
            "Remplacer le volume, un humain qui voit les angles morts, le staking, la cause racine du tilt.",
            "Mesurer le temps de réflexion : un seul horodatage par main dans les historiques Winamax.",
            "Garantir un résultat à 25–50 € : la v2 vise 1 € → 10 €.",
        ],
        "not_replaced": [
            "Un humain qui relit tes mains au début, des amis meilleurs que toi, la réflexion à deux.",
            "Le volume. Le staking.",
            "La cause racine du tilt, le sommeil, le sport.",
            "La patience : rien ne distingue +40 de +50 sous ≈ 7 000 parties.",
        ],
        "never_during_play": "Winamax traite l'aide en temps réel comme une fraude (fermeture du compte, saisie du solde). SpinLab sert avant et après la séance, jamais pendant.",
        "attribution": ["RangeMyHand Nash push/fold ranges (www.rangemyhand.com), CC BY 4.0"],
    }


# ----------------------------------------------------------------------------------------------------------------
# routes des jalons suivants (importées en fin de module pour partager `db` et `_dt`)
from api import routes_analysis, routes_trainer, routes_ladder, routes_coach  # noqa: E402

app.include_router(routes_analysis.router)
app.include_router(routes_trainer.router)
app.include_router(routes_ladder.router)
app.include_router(routes_coach.router)


# ----------------------------------------------------------------------------------------------------------------
# interface construite (web/dist) servie par l'API : un seul processus pour lancer.command
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(WEB_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        candidate = WEB_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(WEB_DIST / "index.html"))

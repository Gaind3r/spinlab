"""Routes coach (7.6, 7.7) : tilt, règles de séance R8, rapport hebdomadaire, journal, scripts mentaux, export pack."""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from api.main import _dt, db
from db import get_setting

router = APIRouter(prefix="/api/coach")


def _iso(dt):
    return dt.isoformat().replace("+00:00", "Z") if dt else None


@router.get("/tilt")
def tilt(stake: Optional[float] = None, since: Optional[str] = None):
    from core.coach.tilt import tilt_report, tilt_summary
    with db() as conn:
        rep = tilt_report(conn, stake=stake, since_iso=_iso(_dt(since)))
        rep["summary"] = tilt_summary(rep)
        return rep


@router.get("/r8")
def r8(since: Optional[str] = None, stake: Optional[float] = None):
    from core.coach.tilt import r8_report, r8_summary
    with db() as conn:
        rep = r8_report(conn, since_iso=_iso(_dt(since)), stake=stake)
        rep["summary"] = r8_summary(rep)
        return rep


@router.get("/weekly")
def weekly(week: Optional[str] = None, stake: Optional[float] = None, save: bool = False):
    from core.coach.weekly import weekly_report, save_weekly, format_weekly
    with db() as conn:
        rep = weekly_report(conn, week=week, stake=stake)
        if save:
            save_weekly(conn, rep)
        rep["text"] = format_weekly(rep)
        return rep


@router.get("/weekly/list")
def weekly_list():
    from core.coach.weekly import list_weekly
    with db() as conn:
        return {"weeks": list_weekly(conn)}


class JournalEntry(BaseModel):
    kind: str
    text: str
    theme: Optional[str] = None
    data: Optional[dict] = None


@router.get("/journal")
def journal(limit: int = 100, kind: Optional[str] = None, theme: Optional[str] = None):
    from core.coach.journal import list_entries
    with db() as conn:
        return {"entries": list_entries(conn, limit=limit, kind=kind, theme=theme)}


@router.post("/journal")
def journal_add(body: JournalEntry):
    from core.coach.journal import add_entry
    with db() as conn:
        return {"id": add_entry(conn, body.kind, body.text, theme=body.theme, data=body.data)}


@router.delete("/journal/{entry_id}")
def journal_delete(entry_id: int):
    from core.coach.journal import delete_entry
    with db() as conn:
        delete_entry(conn, entry_id)
        return {"ok": True}


@router.get("/journal/timeline")
def journal_timeline(family: str):
    from core.coach.journal import theme_timeline
    with db() as conn:
        return theme_timeline(conn, family)


@router.get("/warmup")
def warmup():
    from core.coach.mental import warmup as wu, logic_card
    with db() as conn:
        return {"warmup": wu(conn), "logic_card": logic_card(conn)}


class LogicCard(BaseModel):
    text: str


@router.post("/logic-card")
def set_card(body: LogicCard):
    from core.coach.mental import set_logic_card, logic_card
    with db() as conn:
        set_logic_card(conn, body.text)
        return logic_card(conn)


@router.get("/cooldown")
def cooldown_template():
    from core.coach.mental import cooldown_template as ct, recent_cooldowns
    with db() as conn:
        return {"template": ct(), "recent": recent_cooldowns(conn)}


class Cooldown(BaseModel):
    session_date: str
    answers: dict
    grade: str


@router.post("/cooldown")
def cooldown_save(body: Cooldown):
    from core.coach.mental import save_cooldown
    with db() as conn:
        return {"ok": True, "saved": save_cooldown(conn, body.session_date, body.answers, body.grade)}


@router.get("/export", response_class=PlainTextResponse)
def export(family: Optional[str] = None, hand_ids: Optional[str] = None, limit: int = Query(10, le=50), since: Optional[str] = None,
           anonymize: bool = True, stake: Optional[float] = None):
    from core.coach.export import export_pack
    with db() as conn:
        ids = [h for h in hand_ids.split(",") if h] if hand_ids else None
        return export_pack(conn, hand_ids=ids, family=family, limit=limit, since_iso=_iso(_dt(since)), anonymize=anonymize, stake=stake)


@router.get("/sessions")
def sessions(limit: int = 60):
    with db() as conn:
        rows = conn.execute("SELECT * FROM sessions ORDER BY start_at DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for k in ("rules_json", "tilt_signals_json", "mental_json"):
                try:
                    d[k[:-5]] = json.loads(d.pop(k) or "null")
                except Exception:
                    d[k[:-5]] = None
            out.append(d)
        return {"sessions": out, "rules": "règles personnelles (R8), pas de la science"}

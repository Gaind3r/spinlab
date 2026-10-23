"""Routes paliers / simulateur / Overdrive / thème / réglages (7.5, 7.6)."""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.main import db
from db import get_setting, set_setting

router = APIRouter(prefix="/api")


def _clean(x):
    """Remplace NaN / inf par None (JSON) récursivement."""
    import math
    if isinstance(x, float):
        return None if (math.isnan(x) or math.isinf(x)) else x
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


@router.get("/ladder")
def ladder():
    with db() as conn:
        payload = json.loads(get_setting(conn, "ladder_progress", "null") or "null")
        if not payload:
            from core.adapt.steps import step_ladder
            from core.adapt.pipeline import ImportReport
            step_ladder(conn, ImportReport(source="api"))
            payload = json.loads(get_setting(conn, "ladder_progress", "null") or "null")
        return _clean(payload or {})


class Settings(BaseModel):
    bankroll_eur: Optional[float] = None
    theme_override: Optional[str] = None
    logic_card: Optional[str] = None
    rakeback_eur_month: Optional[float] = None


@router.post("/settings")
def settings(body: Settings):
    with db() as conn:
        for k, v in body.model_dump().items():
            if v is not None:
                set_setting(conn, k, str(v))
        if body.theme_override == "":
            conn.execute("DELETE FROM settings WHERE key = 'theme_override'")
            conn.commit()
        if body.bankroll_eur is not None:
            from core.adapt.steps import step_ladder
            from core.adapt.pipeline import ImportReport
            step_ladder(conn, ImportReport(source="api"))
        return {"ok": True}


@router.get("/settings")
def get_settings():
    with db() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        out = {r["key"]: r["value"] for r in rows}
        for k in ("theme_current", "ladder_progress"):
            if k in out:
                try:
                    out[k] = _clean(json.loads(out[k]))
                except Exception:
                    pass
        return out


@router.get("/simulate")
def simulate(cev: float, start_eur: float = 150, start_stake: float = 2, target: float = 375, max_games: int = 8000, runs: int = 2000):
    from core.ladder.simulator import simulate as sim, summary_lines
    res = sim(cev, start_eur=start_eur, start_stake=start_stake, target=target, max_games=max_games, runs=min(runs, 10000))
    res = {k: v for k, v in res.items() if k != "trajectories"}
    res["lines"] = summary_lines(res)
    return _clean(res)


@router.get("/overdrive")
def overdrive(games_per_day: float = 30, stake: float = 2.0, days: int = 30):
    from core.ladder.overdrive import plan, example
    return {"plan": plan(games_per_day, stake, days=days), "example": example()}


@router.get("/theme")
def theme():
    with db() as conn:
        return json.loads(get_setting(conn, "theme_current", "null") or "null") or {}


@router.get("/regs")
def regs(days: int = 60, stake: Optional[float] = None):
    from core.coach.hud import hud_stats
    with db() as conn:
        return hud_stats(conn, days=days, stake=stake)

"""Routes d'analyse (M3/M4) : spots et verdicts d'une main, fuites/forces/manques, audit de range, population, typage."""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from api.main import _dt, db

router = APIRouter(prefix="/api")


def _iso(dt):
    return dt.isoformat().replace("+00:00", "Z") if dt else None


def _evidence(raw):
    """`evidence_json` peut être une liste d'événements ou un dict (marqueur → occurrences) : on rend au plus 6 éléments."""
    try:
        ev = json.loads(raw or "[]")
    except Exception:
        return []
    if isinstance(ev, dict):
        inner = ev.get("evidence")
        if isinstance(inner, list):
            return inner[:8]
        return []
    return list(ev)[:8]


def _sublabels(raw) -> list:
    if not raw:
        return []
    if isinstance(raw, str) and raw.strip().startswith("["):
        try:
            return [str(x) for x in json.loads(raw)]
        except Exception:
            pass
    return [x.strip().strip('"') for x in str(raw).split(",") if x.strip()]


@router.get("/hands/{hand_id}/decisions")
def hand_decisions(hand_id: str):
    with db() as conn:
        spots = conn.execute("SELECT * FROM spots WHERE hand_id = ? ORDER BY action_ord", (hand_id,)).fetchall()
        out = []
        for s in spots:
            v = conn.execute("SELECT * FROM verdicts WHERE spot_id = ?", (s["id"],)).fetchone()
            evs = conn.execute("SELECT * FROM evaluations WHERE spot_id = ? ORDER BY hypothesis, ev_bb DESC", (s["id"],)).fetchall()
            d = dict(s)
            for k in ("hero_hand_detail_json", "board_texture_json", "features_json"):
                try:
                    d[k[:-5]] = json.loads(d.pop(k) or "{}")
                except Exception:
                    d[k[:-5]] = {}
            d["verdict"] = dict(v) if v else None
            if v:
                from core.decision.families import family_label
                d["verdict"]["leak_family_label"] = family_label(v["leak_family"]) if v["leak_family"] else None
            if v and v["slots_json"]:
                try:
                    d["verdict"]["slots"] = json.loads(v["slots_json"])
                except Exception:
                    d["verdict"]["slots"] = {}
            d["ev_table"] = [dict(e) | {"detail": json.loads(e["detail_json"] or "{}")} for e in evs if e["hypothesis"] == "population"]
            d["ev_table_equilibrium"] = [dict(e) | {"detail": json.loads(e["detail_json"] or "{}")} for e in evs if e["hypothesis"] == "equilibrium"]
            out.append(d)
        labels = {}
        if spots:
            tid = spots[0]["tournament_id"]
            for r in conn.execute("SELECT player, label, sublabels, confidence, evidence_json FROM villain_labels WHERE tournament_id = ?", (tid,)):
                labels[r["player"]] = {"label": r["label"], "sublabels": _sublabels(r["sublabels"]),
                                       "confidence": r["confidence"], "evidence": _evidence(r["evidence_json"])}
        return {"hand_id": hand_id, "spots": out, "villain_labels": labels}


@router.get("/leaks")
def leaks(since: Optional[str] = None, until: Optional[str] = None, stake: Optional[float] = None):
    from core.coach.leaks import leak_table, choose_theme
    with db() as conn:
        table = leak_table(conn, stake=stake, since_iso=_iso(_dt(since)), until_iso=_iso(_dt(until, end=True)))
        table["theme"] = choose_theme(conn, stake=stake)
        return table


@router.get("/audit")
def audit(stake: Optional[float] = None, since: Optional[str] = None):
    from core.decision.audit import range_audit
    with db() as conn:
        return {"audits": range_audit(conn, stake=stake, since_iso=_iso(_dt(since)))}


@router.get("/population")
def population(stake: float = 1.0, node: Optional[str] = None, metric: Optional[str] = None, window: str = "cumul", min_n: int = 30,
               limit: int = Query(200, le=2000)):
    conds = ["ABS(stake - ?) < 0.001", "window = ?", "trials >= ?"]
    params: list = [stake, window, min_n]
    if node:
        conds.append("node_key LIKE ?")
        params.append(f"%{node}%")
    if metric:
        conds.append("metric LIKE ?")
        params.append(f"%{metric}%")
    with db() as conn:
        rows = conn.execute(f"SELECT * FROM population_stats WHERE {' AND '.join(conds)} ORDER BY trials DESC LIMIT ?", params + [limit]).fetchall()
        from core.population.stats import Freq
        out = []
        for r in rows:
            f = Freq(r["metric"], r["successes"], r["trials"], window=r["window"])
            d = f.as_dict()
            d.update({"node_key": r["node_key"], "depth_band": r["depth_band"], "villain_type": r["villain_type"], "stake": r["stake"]})
            if r["extra_json"]:
                d["extra"] = json.loads(r["extra_json"])
            out.append(d)
        return {"stats": out}


@router.get("/population/drift")
def population_drift(stake: float = 1.0):
    from core.population.store import PopulationLookup
    with db() as conn:
        lk = PopulationLookup(conn, stake)
        return {"alerts": lk.drift_alerts()}


@router.get("/villains/{tournament_id}")
def villains(tournament_id: int):
    with db() as conn:
        rows = conn.execute("SELECT * FROM villain_labels WHERE tournament_id = ?", (tournament_id,)).fetchall()
        return {"labels": [dict(r) | {"evidence": json.loads(r["evidence_json"] or "[]")} for r in rows]}


@router.get("/villain_memory")
def villain_memory(limit: int = 100):
    with db() as conn:
        rows = conn.execute("SELECT * FROM villain_memory ORDER BY hands DESC LIMIT ?", (limit,)).fetchall()
        return {"players": [dict(r) for r in rows]}

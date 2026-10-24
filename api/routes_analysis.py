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
def leaks(since: Optional[str] = None, until: Optional[str] = None, stake: Optional[float] = None,
          limit: int = Query(8, ge=1, le=200)):
    """Fuites classées : les `limit` plus coûteuses en détail, le reste agrégé dans `others` (nombre, jetons/100)."""
    from core.coach.leaks import leak_table, choose_theme
    with db() as conn:
        table = leak_table(conn, stake=stake, since_iso=_iso(_dt(since)), until_iso=_iso(_dt(until, end=True)))
        table["theme"] = choose_theme(conn, stake=stake)
        all_leaks = table["leaks"]
        table["leaks"] = all_leaks[:limit]
        rest = all_leaks[limit:]
        table["others"] = {"families": len(rest), "n": sum(d["n"] for d in rest), "chips_per_100": round(sum(d["chips_per_100"] for d in rest), 1),
                           "labels": [d["label"] for d in rest[:12]]}
        table["total_families"] = len(all_leaks)
        table["strengths"] = table["strengths"][:limit]
        table["missed"] = table["missed"][:limit]
        return table


@router.get("/hands/{hand_id}/state")
def hand_state(hand_id: str, ord: Optional[int] = None):
    """État de table juste avant l'action `ord` (toutes les actions si absent) + options évaluées si c'est une décision du héros."""
    from core.trainer.table_state import table_state_from_hand, options_with_amounts
    from db.repository import load_hand
    with db() as conn:
        h = load_hand(conn, hand_id)
        if not h:
            raise HTTPException(404, "main inconnue")
        from api.routes_trainer import _tags_for as _tags
        state = table_state_from_hand(h, upto_ord=ord, tags=_tags(conn, h.tournament_id, h.hero))
        spot = conn.execute("SELECT id FROM spots WHERE hand_id = ? AND action_ord = ?", (hand_id, ord if ord is not None else -1)).fetchone()
        if spot:
            from api.routes_trainer import _spot_menu
            from core.trainer.table_state import OPTION_LABEL, OPTION_KEY
            state["spot_id"] = spot["id"]
            menu = _spot_menu(conn, spot["id"], state)
            if menu:
                state["menu"] = {k: menu[k] for k in ("mode", "note", "cost_bb", "taken")}
                state["options"] = [{"id": o["option"], "label": OPTION_LABEL.get(o["option"], o["option"]), "key": OPTION_KEY.get(o["option"], ""),
                                     "amount_bb": o["amount_bb"], "ev_bb": o["ev_bb"]} for o in menu["options"]]
            else:
                evs = conn.execute("SELECT option, ev_bb FROM evaluations WHERE spot_id = ? AND hypothesis = 'population' ORDER BY ev_bb DESC", (spot["id"],)).fetchall()
                state["options"] = options_with_amounts([e["option"] for e in evs], state, [{"option": e["option"], "ev_bb": e["ev_bb"]} for e in evs])
        return state


@router.get("/bilan/series")
def bilan_series(since: Optional[str] = None, until: Optional[str] = None, stake: Optional[float] = None, window: int = Query(100, ge=10, le=1000),
                 method: str = "hero_called"):
    """Séries pour les graphiques du bilan : par partie (CEV cumulé moyen, CEV glissant, euros cumulés), par jour, par semaine."""
    from core.luck.report import period_results
    from collections import OrderedDict
    from zoneinfo import ZoneInfo
    paris = ZoneInfo("Europe/Paris")
    with db() as conn:
        rs = period_results(conn, since=_dt(since), until=_dt(until, end=True), stake=stake)
    rs = [r for r in rs if r.tournament.counted]
    rs.sort(key=lambda r: r.started_at)
    games = []
    cum_cev = cum_eur = cum_chips = 0.0
    buf = []
    for i, r in enumerate(rs, 1):
        c = r.cev(method)
        cum_cev += c
        cum_eur += r.result_eur
        cum_chips += r.chips_real
        buf.append(c)
        if len(buf) > window:
            buf.pop(0)
        games.append({"i": i, "date": r.started_at.isoformat(), "stake": r.stake, "cev": round(c, 1), "cev_cum_mean": round(cum_cev / i, 1),
                      "cev_rolling": round(sum(buf) / len(buf), 1) if len(buf) >= min(window, 30) else None,
                      "eur_cum": round(cum_eur, 2), "chips_cum": int(cum_chips), "place": r.tournament.hero_place,
                      "multiplier": r.tournament.multiplier, "won": r.won})
    days: "OrderedDict[str, dict]" = OrderedDict()
    weeks: "OrderedDict[str, dict]" = OrderedDict()
    for r in rs:
        d = r.started_at.astimezone(paris)
        for key, bucket in ((d.strftime("%Y-%m-%d"), days), (d.strftime("%G-W%V"), weeks)):
            b = bucket.setdefault(key, {"key": key, "games": 0, "eur": 0.0, "cev_sum": 0.0, "wins": 0})
            b["games"] += 1
            b["eur"] += r.result_eur
            b["cev_sum"] += r.cev(method)
            b["wins"] += 1 if r.won else 0
    for bucket in (days, weeks):
        for b in bucket.values():
            b["cev"] = round(b["cev_sum"] / b["games"], 1)
            b["eur"] = round(b["eur"], 2)
            del b["cev_sum"]
    # distribution des multiplicateurs tirés
    mult: dict = {}
    for r in rs:
        m = r.tournament.multiplier
        if m:
            k = f"x{int(m)}" if float(m).is_integer() else f"x{m}"
            mult[k] = mult.get(k, 0) + 1
    return {"games": games, "days": list(days.values()), "weeks": list(weeks.values()), "multipliers": mult, "window": window, "method": method,
            "n": len(rs)}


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

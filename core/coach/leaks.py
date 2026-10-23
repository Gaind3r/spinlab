"""Fuites, forces, manques (7.3 / 6.10 point 6) : classement des familles par `delta_ev × fréquence`, en jetons par
100 parties, avec effectif, tendance 4 semaines et exemples ; choix du thème de la semaine (une correction à la fois)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.decision.families import FAMILIES_FR, family_label


def _games(conn, stake, since_iso, until_iso) -> int:
    conds = ["ignored = 0", "excluded = 0"]
    params: list = []
    if stake is not None:
        conds.append("ABS(stake - ?) < 0.001")
        params.append(stake)
    if since_iso:
        conds.append("started_at >= ?")
        params.append(since_iso)
    if until_iso:
        conds.append("started_at <= ?")
        params.append(until_iso)
    return conn.execute(f"SELECT COUNT(*) FROM tournaments WHERE {' AND '.join(conds)}", params).fetchone()[0]


def leak_table(conn: sqlite3.Connection, stake: Optional[float] = None, since_iso: Optional[str] = None,
               until_iso: Optional[str] = None, examples: int = 3) -> dict:
    """Deux colonnes : coûts (mistake + missed_value par famille) et gains (good/strong par nœud)."""
    conds = ["t.ignored = 0"]
    params: list = []
    if stake is not None:
        conds.append("ABS(t.stake - ?) < 0.001")
        params.append(stake)
    if since_iso:
        conds.append("t.started_at >= ?")
        params.append(since_iso)
    if until_iso:
        conds.append("t.started_at <= ?")
        params.append(until_iso)
    where = " AND ".join(conds)
    games = max(1, _games(conn, stake, since_iso, until_iso))
    rows = conn.execute(f"""
        SELECT v.leak_family, v.verdict, v.delta_ev_chips, v.delta_ev_bb, v.cost_vs_actual_chips, s.node_key, s.street, s.hand_id, s.id AS spot_id,
               t.started_at, h.level_bb
        FROM verdicts v JOIN spots s ON s.id = v.spot_id JOIN tournaments t ON t.id = s.tournament_id JOIN hands h ON h.id = s.hand_id
        WHERE {where} AND v.verdict IN ('mistake', 'missed_value')""", params).fetchall()
    fam: dict[str, dict] = {}
    now = datetime.now(timezone.utc)
    recent_cut = (now - timedelta(days=28)).isoformat().replace("+00:00", "Z")
    prev_cut = (now - timedelta(days=56)).isoformat().replace("+00:00", "Z")
    for r in rows:
        f = r["leak_family"] or "autre"
        d = fam.setdefault(f, {"family": f, "label": family_label(f), "n": 0, "chips": 0.0, "bb": 0.0, "cost_actual_chips": 0.0,
                               "recent_n": 0, "recent_chips": 0.0, "prev_n": 0, "prev_chips": 0.0, "examples": [], "kinds": {}})
        d["n"] += 1
        d["chips"] += r["delta_ev_chips"] or 0.0
        d["bb"] += r["delta_ev_bb"] or 0.0
        d["cost_actual_chips"] += (r["cost_vs_actual_chips"] or 0.0) * (r["level_bb"] or 1)
        d["kinds"][r["verdict"]] = d["kinds"].get(r["verdict"], 0) + 1
        if r["started_at"] >= recent_cut:
            d["recent_n"] += 1
            d["recent_chips"] += r["delta_ev_chips"] or 0.0
        elif r["started_at"] >= prev_cut:
            d["prev_n"] += 1
            d["prev_chips"] += r["delta_ev_chips"] or 0.0
        if len(d["examples"]) < examples * 4:
            d["examples"].append({"hand_id": r["hand_id"], "spot_id": r["spot_id"], "delta_ev_bb": round(r["delta_ev_bb"] or 0, 2),
                                  "street": r["street"], "date": r["started_at"]})
    out = []
    for d in fam.values():
        d["chips_per_100"] = round(-100 * d["chips"] / games, 1)
        d["freq_per_100"] = round(100 * d["n"] / games, 1)
        d["examples"] = sorted(d["examples"], key=lambda e: -e["delta_ev_bb"])[:examples]
        d["trend_4w"] = round(-100 * (d["recent_chips"] - d["prev_chips"]) / games, 1) if d["prev_n"] > 0 else None
        d["chips"] = round(d["chips"], 1)
        d["bb"] = round(d["bb"], 1)
        d["cost_actual_chips"] = round(d["cost_actual_chips"], 1)
        out.append(d)
    out.sort(key=lambda d: d["chips_per_100"])   # plus négatif d'abord
    # gains : nœuds où les bonnes décisions rapportent (good/strong)
    gains = conn.execute(f"""
        SELECT s.node_key, COUNT(*) AS n, SUM(json_extract(v.slots_json, '$.ev_taken_bb') * h.level_bb) AS chips
        FROM verdicts v JOIN spots s ON s.id = v.spot_id JOIN tournaments t ON t.id = s.tournament_id JOIN hands h ON h.id = s.hand_id
        WHERE {where} AND v.verdict IN ('good', 'strong') GROUP BY s.node_key HAVING n >= 10 ORDER BY chips DESC LIMIT 12""", params).fetchall()
    strengths = [{"node_key": g["node_key"], "n": g["n"], "chips_per_100": round(100 * (g["chips"] or 0) / games, 1)} for g in gains]
    # manques : missed_value par famille (déjà dans out via kinds) → vue séparée
    missed = [d for d in out if d["kinds"].get("missed_value", 0) >= max(3, d["n"] // 2)]
    return {"games": games, "leaks": out, "strengths": strengths, "missed": missed,
            "note": "jetons par 100 parties = Σ delta_ev (contre la population) ; coût réel = contre la vraie main adverse"}


def choose_theme(conn: sqlite3.Connection, stake: Optional[float] = None, previous: Optional[str] = None) -> dict:
    """Thème de la semaine : la fuite la plus coûteuse (delta_ev × fréquence) avec n ≥ 10 sur les 60 derniers jours,
    hors thème précédent si son transfert n'est pas encore mesuré."""
    since = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat().replace("+00:00", "Z")
    table = leak_table(conn, stake=stake, since_iso=since)
    cands = [d for d in table["leaks"] if d["n"] >= 10 and d["family"] not in ("preflop_other", "postflop_other", "autre")]
    # un thème doit être travaillable : les familles fines (rue:action) restent éligibles, les plus coûteuses d'abord
    if not cands:
        cands = [d for d in table["leaks"] if d["n"] >= 5]
    if previous:
        alt = [d for d in cands if d["family"] != previous]
        cands = alt or cands
    if not cands:
        return {"family": None, "label": "pas assez de données", "reason": "aucune famille avec n ≥ 5 sur 60 jours"}
    best = cands[0]
    return {"family": best["family"], "label": best["label"], "chips_per_100": best["chips_per_100"], "n": best["n"],
            "freq_per_100": best["freq_per_100"], "reason": f"fuite la plus coûteuse sur 60 jours : {best['chips_per_100']} jetons/100 parties (n = {best['n']})",
            "examples": best["examples"]}

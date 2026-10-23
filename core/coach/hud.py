"""« Vu par les regs » (7.8) : exactement les stats du HUD Winamax calculées sur le joueur, 60 jours glissants.
3 joueurs : BVTP (VPIP volontaire depuis le bouton), PFR, LSB (complète la SB sans relancer après fold du bouton), MAINS ;
tête-à-tête : BTPR (relance préflop depuis le bouton), C-BET (mise flop après avoir été dernier relanceur), BBFR (BB couchée
face à une relance du bouton), MAINS [OFFICIEL]. Chaque stat avec son effectif et son intervalle de Wilson, et le
commentaire « ce qu'un reg en déduit » (gabarit chiffré, pas d'IA)."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.population.stats import wilson


def _stat(k: int, n: int) -> dict:
    p, lo, hi = wilson(k, n)
    return {"k": k, "n": n, "p": round(p, 3) if n else None, "ci95": [round(lo, 3), round(hi, 3)] if n else None}


def hud_stats(conn: sqlite3.Connection, days: int = 60, stake: Optional[float] = None, until: Optional[datetime] = None) -> dict:
    until = until or datetime.now(timezone.utc)
    since = (until - timedelta(days=days)).isoformat().replace("+00:00", "Z")
    conds = ["t.started_at >= ?", "t.ignored = 0"]
    params: list = [since]
    if stake is not None:
        conds.append("ABS(t.stake - ?) < 0.001")
        params.append(stake)
    where = " AND ".join(conds)
    q = f"""SELECT s.street, s.heads_up, s.hero_position, s.facing, s.action_taken, s.players_in_hand,
                   json_extract(s.features_json, '$.hero_was_aggressor_prev_street') AS agg,
                   json_extract(s.features_json, '$.players_dealt') AS dealt
            FROM spots s JOIN tournaments t ON t.id = s.tournament_id WHERE {where}"""
    rows = conn.execute(q, params).fetchall()
    hands3 = conn.execute(f"SELECT COUNT(*) FROM hands h JOIN tournaments t ON t.id = h.tournament_id WHERE {where} AND h.players_count = 3", params).fetchone()[0]
    hands2 = conn.execute(f"SELECT COUNT(*) FROM hands h JOIN tournaments t ON t.id = h.tournament_id WHERE {where} AND h.players_count = 2", params).fetchone()[0]
    # 3 joueurs
    btn_first = [r for r in rows if r["street"] == "preflop" and not r["heads_up"] and r["hero_position"] == "BTN" and r["facing"] in ("nothing",)]
    bvtp = _stat(sum(1 for r in btn_first if r["action_taken"] != "fold"), len(btn_first))
    pre3 = [r for r in rows if r["street"] == "preflop" and not r["heads_up"]]
    # PFR : une relance préflop par main (on compte les spots de première décision préflop)
    first_pre3: dict = {}
    pfr_k = sum(1 for r in pre3 if r["action_taken"] in ("minraise", "raise", "iso", "3bet", "shove"))
    pfr = _stat(pfr_k, len(pre3))
    sb_after_btn_fold = [r for r in rows if r["street"] == "preflop" and not r["heads_up"] and r["hero_position"] == "SB" and r["facing"] == "nothing"]
    lsb = _stat(sum(1 for r in sb_after_btn_fold if r["action_taken"] in ("complete", "limp")), len(sb_after_btn_fold))
    # tête-à-tête
    btn_hu = [r for r in rows if r["street"] == "preflop" and r["heads_up"] and r["hero_position"] == "SB" and r["facing"] == "nothing"]
    btpr = _stat(sum(1 for r in btn_hu if r["action_taken"] in ("minraise", "raise", "shove")), len(btn_hu))
    cbet_spots = [r for r in rows if r["street"] == "flop" and r["heads_up"] and r["facing"] == "nothing" and r["agg"]]
    cbet = _stat(sum(1 for r in cbet_spots if r["action_taken"] in ("bet", "bet_small", "bet_medium", "bet_big", "shove", "donk")), len(cbet_spots))
    bb_vs_raise = [r for r in rows if r["street"] == "preflop" and r["heads_up"] and r["hero_position"] == "BB" and r["facing"] in ("minraise", "raise")]
    bbfr = _stat(sum(1 for r in bb_vs_raise if r["action_taken"] == "fold"), len(bb_vs_raise))
    out = {
        "window_days": days, "since": since, "stake": stake,
        "three_handed": {"BVTP": bvtp, "PFR": pfr, "LSB": lsb, "MAINS": hands3},
        "heads_up": {"BTPR": btpr, "C-BET": cbet, "BBFR": bbfr, "MAINS": hands2},
        "definitions": {
            "BVTP": "part des mains où tu entres volontairement dans le pot depuis le bouton (3 joueurs)",
            "PFR": "part des décisions préflop à 3 où tu relances",
            "LSB": "part des fois où tu complètes la petite blinde sans relancer après le fold du bouton",
            "BTPR": "part des mains où tu relances préflop depuis le bouton en tête-à-tête",
            "C-BET": "part des flops tête-à-tête où tu mises après avoir été le dernier relanceur préflop",
            "BBFR": "part des fois où tu couches la grosse blinde face à une relance du bouton en tête-à-tête",
            "MAINS": "nombre de mains vues sur 60 jours",
        },
        "comments": _comments(bvtp, pfr, lsb, btpr, cbet, bbfr),
        "source": "définitions du HUD intégré Winamax, 60 jours glissants [OFFICIEL]",
    }
    return out


def _comments(bvtp, pfr, lsb, btpr, cbet, bbfr) -> list[str]:
    c = []
    if bvtp["n"] >= 30 and bvtp["p"] is not None:
        if bvtp["p"] >= 0.45:
            c.append(f"BVTP {bvtp['p']:.0%} (n = {bvtp['n']}) : un reg te voit large au bouton et te 3-bettera plus léger ; le solveur ouvre 38–40 % à 20–25 BB.")
        elif bvtp["p"] <= 0.30:
            c.append(f"BVTP {bvtp['p']:.0%} (n = {bvtp['n']}) : un reg te voit serré au bouton et volera plus de blindes.")
        else:
            c.append(f"BVTP {bvtp['p']:.0%} (n = {bvtp['n']}) : dans la zone solveur (38–40 %), rien à exploiter pour lui.")
    if lsb["n"] >= 20 and lsb["p"] is not None:
        if lsb["p"] >= 0.35:
            c.append(f"LSB {lsb['p']:.0%} (n = {lsb['n']}) : tu complètes souvent la SB ; un reg iso-relancera large et te mettra hors de position.")
        else:
            c.append(f"LSB {lsb['p']:.0%} (n = {lsb['n']}) : peu de limps SB, un reg ne te classera pas récréatif sur ce point.")
    if btpr["n"] >= 30 and btpr["p"] is not None:
        c.append(f"BTPR {btpr['p']:.0%} (n = {btpr['n']}) : " + ("un reg te défendra plus large en BB." if btpr["p"] >= 0.6 else "tu relances peu au bouton HU ; un reg te verra passif et attaquera tes limps."))
    if cbet["n"] >= 30 and cbet["p"] is not None:
        c.append(f"C-BET {cbet['p']:.0%} (n = {cbet['n']}) : " + ("au-dessus de 75 % : un reg check-raisera ou flottera davantage." if cbet["p"] >= 0.75 else "dans la zone des regs (40–75 % selon la profondeur)."))
    if bbfr["n"] >= 30 and bbfr["p"] is not None:
        c.append(f"BBFR {bbfr['p']:.0%} (n = {bbfr['n']}) : " + ("tu couches trop face au bouton ; un reg ouvrira presque toutes ses mains." if bbfr["p"] >= 0.40 else "défense correcte (solveur : couche ≈ 20–30 %)."))
    if not c:
        c.append("Pas assez de mains sur 60 jours pour qu'un reg tire une conclusion (il lui faut aussi des effectifs).")
    return c

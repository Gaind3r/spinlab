"""Audit de range (6.6, Galfond) : par nœud fréquent, fréquences agrégées du joueur par classe de main (ex. BB vs limp HU
12–20 BB : iso % par tranche de main) comparées à la cible, et signalement des « tas de non-erreurs » (ex. 0 % de
bluff river sur 74 occasions → `river_no_bluff`)."""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from typing import Optional

from core.population.stats import wilson

AUDITS = [
    # id, description, filtre SQL sur spots, action « agressive » comptée, cible (fréquence), source
    ("river_no_bluff", "River, rien en main, personne n'a misé : bluff pris ?", "street = 'river' AND facing = 'nothing' AND hero_hand_class IN ('nothing')",
     ("bet", "bet_small", "bet_medium", "bet_big", "shove", "donk"), 0.25, "[SOLVEUR] bluffs ≤ ⅓ des value à 50 % ; population jette 57–61 % (n = 74) [JOUEUR]"),
    ("bb_hu_iso_vs_limp", "BB tête-à-tête face à un limp (12–25 BB) : iso ou tapis ?", "street = 'preflop' AND heads_up = 1 AND hero_position = 'BB' AND facing = 'limp' AND eff_stack_bb >= 12",
     ("iso", "raise", "shove", "minraise"), 0.55, "[SOLVEUR] iso 3 BB / 6 BB / tapis ; check de l'option = fuite (3.2)"),
    ("btn_open", "Bouton à 3, premier à parler (18–25 BB) : ouverture ?", "street = 'preflop' AND heads_up = 0 AND hero_position = 'BTN' AND facing = 'nothing' AND eff_stack_bb >= 18",
     ("minraise", "raise", "shove"), 0.39, "[SOLVEUR] 38–40 % à 20–25 BB (GTO Gecko)"),
    ("btn_limp", "Bouton à 3 : limp (doit rester 0)", "street = 'preflop' AND heads_up = 0 AND hero_position = 'BTN' AND facing = 'nothing'",
     ("limp",), 0.0, "règle fixe : le bouton ne limpe jamais (3.2)"),
    ("sb_hu_push_6_10", "SB tête-à-tête 6–10 BB : tapis ?", "street = 'preflop' AND heads_up = 1 AND hero_position = 'SB' AND facing = 'nothing' AND eff_stack_bb BETWEEN 6 AND 10",
     ("shove",), 0.62, "[NASH] 56,6–70 % selon la profondeur (3.3)"),
    ("flop_cbet_hu", "Flop tête-à-tête, agresseur préflop, premier à miser : c-bet ?", "street = 'flop' AND heads_up = 1 AND facing = 'nothing' AND json_extract(features_json, '$.hero_was_aggressor_prev_street') = 1",
     ("bet", "bet_small", "bet_medium", "bet_big", "shove"), 0.60, "[SOLVEUR] quasi-range sur A-K-Q / J-T-5, ≈ moitié sur K-8-7 (3.4)"),
    ("river_value_top_pair_plus", "River, top paire ou mieux, personne n'a misé : mise de value ?", "street = 'river' AND facing = 'nothing' AND hero_hand_class IN ('top_pair','overpair','two_pair','set_plus','straight_plus')",
     ("bet", "bet_small", "bet_medium", "bet_big", "shove", "donk"), 0.70, "[SOLVEUR] miser en value si la main bat > 50 % des mains qui paient"),
    ("river_weak_pair_bet", "River, petite ou moyenne paire, personne n'a misé : mise (devrait être rare)", "street = 'river' AND facing = 'nothing' AND hero_hand_class IN ('weak_pair','mid_pair')",
     ("bet", "bet_small", "bet_medium", "bet_big", "shove", "donk"), 0.10, "[JOUEUR] fuite mesurée : −11/partie (bilan 8) ; R2"),
]


def range_audit(conn: sqlite3.Connection, stake: Optional[float] = None, since_iso: Optional[str] = None) -> list[dict]:
    out = []
    for aid, desc, where, actions, target, source in AUDITS:
        conds = [where]
        params: list = []
        if stake is not None:
            conds.append("tournament_id IN (SELECT id FROM tournaments WHERE ABS(stake - ?) < 0.001)")
            params.append(stake)
        if since_iso:
            conds.append("tournament_id IN (SELECT id FROM tournaments WHERE started_at >= ?)")
            params.append(since_iso)
        rows = conn.execute(f"SELECT action_taken, hero_hand_class, depth_band FROM spots WHERE {' AND '.join(conds)}", params).fetchall()
        n = len(rows)
        k = sum(1 for r in rows if r["action_taken"] in actions)
        p, lo, hi = wilson(k, n)
        by_class: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for r in rows:
            key = r["hero_hand_class"] or "?"
            by_class[key][1] += 1
            by_class[key][0] += 1 if r["action_taken"] in actions else 0
        gap = (p - target) if n else None
        flag = None
        if n >= 30 and gap is not None:
            if hi < target:
                flag = "trop rare (tas de non-erreurs)"
            elif lo > target:
                flag = "trop fréquent"
        out.append({"id": aid, "description": desc, "n": n, "k": k, "freq": round(p, 3) if n else None,
                    "ci95": [round(lo, 3), round(hi, 3)] if n else None, "target": target, "source": source, "flag": flag,
                    "reliability": "peu fiable" if n < 30 else ("tendance" if n < 100 else "fiable"),
                    "by_class": {c: {"k": v[0], "n": v[1], "freq": round(v[0] / v[1], 3)} for c, v in sorted(by_class.items(), key=lambda kv: -kv[1][1])}})
    return out

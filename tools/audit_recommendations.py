#!/usr/bin/env python
"""Audit des recommandations du moteur (lecture seule) — docs/PROMPT_AUDIT_INDEPENDANT.md §3.3.

Pour chaque famille de situations (rue × action adverse × position × tête-à-tête ou 3 joueurs) × profondeur × force de
main (centile préflop par tranche ; classe postflop), la distribution de la « meilleure option » du moteur sur tous les
spots de la base, la distribution des verdicts, le niveau de preuve, et le nombre d'items d'entraînement actifs
concernés. Sortie : tableau Markdown (défaut) ou JSON.

Usage :
    .venv/bin/python tools/audit_recommendations.py [--db data/spinlab.db] [--stake 2] [--json out.json] [--min-n 10]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.decision.preflop_targets import hand_percentile  # noqa: E402

STREET_FR = {"preflop": "préflop", "flop": "flop", "turn": "turn", "river": "river"}
FACING_FR = {"nothing": "premier à parler", "limp": "face à un limp", "minraise": "face à 2 BB", "raise": "face à une relance",
             "3bet": "face à un 3-bet", "shove": "face à un tapis", "bet": "face à une mise", "raise_postflop": "face à une relance",
             "checkraise": "face à un check-raise", "donk": "face à un donk"}


def position_fr(hu: int, pos: str) -> str:
    if hu:
        return "SB HU" if pos == "SB" else "BB HU"
    return {"BTN": "BTN 3", "SB": "SB 3", "BB": "BB 3"}.get(pos, pos)


def strength_bucket(street: str, cls: str | None) -> str:
    """Préflop : tranche de centile (part des combos meilleurs) ; postflop : classe de main."""
    if street == "preflop":
        if not cls:
            return "?"
        p = hand_percentile(cls)
        for lo, hi, name in ((0, 0.10, "top 10 %"), (0.10, 0.25, "10–25 %"), (0.25, 0.45, "25–45 %"), (0.45, 0.65, "45–65 %"),
                             (0.65, 1.01, "65–100 %")):
            if lo <= p < hi:
                return name
        return "?"
    return cls or "?"


def family_key(r) -> str:
    return f"{STREET_FR[r['street']]} · {FACING_FR.get(r['facing'], r['facing'])} · {position_fr(r['heads_up'], r['hero_position'])}"


def run(db_path: Path, stake: float | None, min_n: int) -> dict:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conds = ["v.verdict != 'error'"]
    params: list = []
    if stake is not None:
        conds.append("s.tournament_id IN (SELECT id FROM tournaments WHERE ABS(stake - ?) < 0.001)")
        params.append(stake)
    rows = conn.execute(f"""
        SELECT s.id, s.street, s.facing, s.hero_position, s.heads_up, s.depth_band, s.hero_hand_class, s.action_taken,
               v.verdict, v.best_option, v.delta_ev_bb, json_extract(v.slots_json, '$.evidence.level') AS evidence
        FROM spots s JOIN verdicts v ON v.spot_id = s.id WHERE {' AND '.join(conds)}""", params).fetchall()
    items = Counter()
    for r in conn.execute("SELECT spot_id FROM training_items WHERE active = 1 AND source = 'mistake' AND spot_id IS NOT NULL"):
        items[r["spot_id"]] += 1
    cells: dict[tuple, dict] = defaultdict(lambda: {"n": 0, "best": Counter(), "verdict": Counter(), "evidence": Counter(), "items": 0,
                                                     "taken": Counter()})
    for r in rows:
        key = (family_key(r), r["depth_band"], strength_bucket(r["street"], r["hero_hand_class"]))
        c = cells[key]
        c["n"] += 1
        c["best"][r["best_option"] or "?"] += 1
        c["verdict"][r["verdict"]] += 1
        c["evidence"][r["evidence"] or "?"] += 1
        c["taken"][r["action_taken"]] += 1
        c["items"] += items.get(r["id"], 0)
    out = []
    for (fam, depth, strength), c in sorted(cells.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])):
        if c["n"] < min_n:
            continue
        best_total = sum(c["best"].values())
        out.append({"family": fam, "depth": depth, "strength": strength, "n": c["n"], "items_active": c["items"],
                    "best": {k: round(v / best_total, 3) for k, v in c["best"].most_common()},
                    "taken": {k: round(v / c["n"], 3) for k, v in c["taken"].most_common()},
                    "verdict": {k: round(v / c["n"], 3) for k, v in c["verdict"].most_common()},
                    "evidence": {k: round(v / c["n"], 3) for k, v in c["evidence"].most_common()}})
    return {"db": str(db_path), "stake": stake, "spots": len(rows), "cells": out}


def to_markdown(res: dict) -> str:
    lines = [f"# Audit des recommandations — {res['spots']} spots ({'toutes caves' if res['stake'] is None else str(res['stake']) + ' €'})", "",
             "| Famille | Tapis | Force | n | items | meilleure option (part) | verdicts | preuve |", "|---|---|---|---|---|---|---|---|"]
    for c in res["cells"]:
        best = ", ".join(f"{k} {v:.0%}" for k, v in list(c["best"].items())[:4])
        verd = ", ".join(f"{k} {v:.0%}" for k, v in list(c["verdict"].items())[:4])
        evid = ", ".join(f"{k} {v:.0%}" for k, v in list(c["evidence"].items())[:3])
        lines.append(f"| {c['family']} | {c['depth']} | {c['strength']} | {c['n']} | {c['items_active']} | {best} | {verd} | {evid} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(ROOT / "data" / "spinlab.db"))
    ap.add_argument("--stake", type=float, default=None)
    ap.add_argument("--min-n", type=int, default=10)
    ap.add_argument("--json", default=None, help="écrire le résultat en JSON dans ce fichier")
    a = ap.parse_args(argv)
    res = run(Path(a.db), a.stake, a.min_n)
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(to_markdown(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

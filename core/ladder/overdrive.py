"""Planificateur Overdrive / Challenge (annexe A, coach de séance 7.6). Toutes les constantes viennent de
`knowledge/overdrive.yaml` (version, date, source) : Miles par € de rake, statuts mensuels, multiplicateurs, prix et coût
des bonus, Boost. Le code ne fait que les combiner."""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

from core import KNOWLEDGE_DIR
from core.luck.stakes import StakeTables, load_stakes


@lru_cache(maxsize=2)
def load_overdrive(path: Optional[str] = None) -> dict:
    p = Path(path) if path else KNOWLEDGE_DIR / "overdrive.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _statuses(cfg: Optional[dict] = None) -> list[dict]:
    return list((cfg or load_overdrive())["statuses"])


def miles_per_eur(cfg: Optional[dict] = None) -> float:
    return float((cfg or load_overdrive())["miles_per_eur_rake"]["expresso"])


def miles_for(rake_eur: float, cfg: Optional[dict] = None) -> float:
    """Miles de base (avant multiplicateur de statut) : 2 Miles par € de rake Expresso."""
    return max(0.0, float(rake_eur)) * miles_per_eur(cfg)


def status_for(monthly_miles: float, cfg: Optional[dict] = None) -> dict:
    """Statut mensuel pour un total de Miles de base : Chrome 0–25, Aluminium 25–125, Bronze 125–500, Silver 500–1 500,
    Gold 1 500–3 000, Platinum 3 000–25 000 (bornes [min, max[, le dernier statut absorbe au-delà)."""
    sts = _statuses(cfg)
    m = max(0.0, float(monthly_miles))
    chosen = sts[0]
    for st in sts:
        if m >= float(st["miles_min"]):
            chosen = st
    return dict(chosen)


def status_by_name(name: str, cfg: Optional[dict] = None) -> dict:
    for st in _statuses(cfg):
        if st["name"].lower() == name.lower():
            return dict(st)
    raise KeyError(name)


def boost_factor(consecutive_unlocks: int, cfg: Optional[dict] = None) -> float:
    """Facteur du Boost après `consecutive_unlocks` déblocages consécutifs (toutes les 24 h) : 1 + 25 % × k, plafonné à
    +100 % → 1,0 / 1,25 / 1,5 / 1,75 / 2,0."""
    b = (cfg or load_overdrive())["boost"]
    pct = min(float(b["max_pct"]), float(b["step_pct"]) * max(0, int(consecutive_unlocks)))
    return 1.0 + pct / 100.0


def boost_max_factor(cfg: Optional[dict] = None) -> float:
    return 1.0 + float((cfg or load_overdrive())["boost"]["max_pct"]) / 100.0


def cashback_rate(status, boost: bool = False, cfg: Optional[dict] = None) -> float:
    """Part du rake rendue (0–1) = Miles/€ × multiplicateur × prix du bonus / coût du bonus ; doublée avec Boost permanent.
    ≈ 1,7 % Chrome, 2,5 % Aluminium, 3,3 % Bronze, 4,3 % Silver, 5,6 % Gold, 6,7 % Platinum."""
    st = status_by_name(status, cfg) if isinstance(status, str) else dict(status)
    rate = miles_per_eur(cfg) * float(st["miles_multiplier"]) * float(st["bonus_eur"]) / float(st["bonus_cost_miles"])
    return rate * (boost_max_factor(cfg) if boost else 1.0)


def games_per_unlock(status, stake: float, tables: Optional[StakeTables] = None, cfg: Optional[dict] = None) -> float:
    """Parties nécessaires pour débloquer un bonus (coût en Miles ÷ Miles par partie) : ≈ 43 Chrome … 215 Bronze à 2 €."""
    st = status_by_name(status, cfg) if isinstance(status, str) else dict(status)
    t = tables or load_stakes()
    miles_per_game = miles_for(float(stake) * t.rake(float(stake)), cfg) * float(st["miles_multiplier"])
    if miles_per_game <= 0:
        return float("inf")
    return float(st["bonus_cost_miles"]) / miles_per_game


def plan(games_per_day: float, stake: float, days: int = 30, boost_unlocks_per_day: float = 1,
         tables: Optional[StakeTables] = None, cfg: Optional[dict] = None) -> dict:
    """Plan mensuel : rake, Miles, statut, € de bonus par mois (sans / avec Boost), parties par déblocage de 24 h.

    `boost_unlocks_per_day` : déblocages quotidiens visés pour entretenir le Boost (0 = sans Boost). Le Boost n'est tenable
    que si le volume permet au moins un déblocage par 24 h ; sinon le bonus « boosté » est donné à titre indicatif et
    `boost_sustainable` vaut False."""
    c = cfg or load_overdrive()
    t = tables or load_stakes()
    stake = float(stake)
    games = float(games_per_day) * int(days)
    rake_per_game = stake * t.rake(stake)
    rake = games * rake_per_game
    base_miles = miles_for(rake, c)
    st = status_for(base_miles, c)
    mult = float(st["miles_multiplier"])
    miles = base_miles * mult
    bonus_value_per_mile = float(st["bonus_eur"]) / float(st["bonus_cost_miles"])
    bonus = miles * bonus_value_per_mile
    bmax = boost_max_factor(c)
    gpu = games_per_unlock(st, stake, t, c)
    unlocks_month = miles / float(st["bonus_cost_miles"])
    unlocks_per_day_possible = unlocks_month / max(1, int(days))
    sustainable = boost_unlocks_per_day > 0 and unlocks_per_day_possible >= 1.0
    boost_applied = bmax if sustainable else 1.0
    # tableau par statut, à cette cave : parties par déblocage et cashback
    table = []
    for s in _statuses(c):
        table.append({
            "status": s["name"], "miles_min": s["miles_min"], "miles_max": s["miles_max"],
            "miles_multiplier": s["miles_multiplier"], "bonus_eur": s["bonus_eur"], "bonus_cost_miles": s["bonus_cost_miles"],
            "games_per_unlock": round(games_per_unlock(s, stake, t, c), 1),
            "rake_eur_for_status": round(float(s["miles_min"]) / miles_per_eur(c), 2),
            "games_for_status": math.ceil(float(s["miles_min"]) / miles_per_eur(c) / rake_per_game) if rake_per_game else None,
            "cashback_pct": round(100 * cashback_rate(s, False, c), 2),
            "cashback_pct_boosted": round(100 * cashback_rate(s, True, c), 2),
        })
    return {
        "source": {"version": c.get("version"), "date": str(c.get("date")), "source": c.get("source"), "label": c.get("label")},
        "inputs": {"games_per_day": float(games_per_day), "stake": stake, "days": int(days),
                   "boost_unlocks_per_day": float(boost_unlocks_per_day), "rake_rate": t.rake(stake)},
        "games_month": games,
        "rake_eur_month": round(rake, 2),
        "rake_eur_per_game": round(rake_per_game, 4),
        "miles_base_month": round(base_miles, 1),
        "miles_multiplier": mult,
        "miles_month": round(miles, 1),
        "status": st["name"],
        "status_bounds_miles": [st["miles_min"], st["miles_max"]],
        "next_status": _next_status(st, c),
        "bonus_eur_month": round(bonus, 2),
        "bonus_eur_month_boosted": round(bonus * bmax, 2),
        "bonus_eur_month_expected": round(bonus * boost_applied, 2),
        "boost_sustainable": bool(sustainable),
        "boost_factor_max": bmax,
        "unlocks_per_month": round(unlocks_month, 2),
        "days_per_unlock": round(int(days) / unlocks_month, 1) if unlocks_month > 0 else float("inf"),
        "games_per_unlock": round(gpu, 1),
        "games_per_unlock_by_status": {r["status"]: r["games_per_unlock"] for r in table},
        "cashback_pct": round(100 * cashback_rate(st, False, c), 2),
        "cashback_pct_boosted": round(100 * cashback_rate(st, True, c), 2),
        "statuses": table,
    }


def _next_status(st: dict, cfg: dict) -> Optional[dict]:
    sts = _statuses(cfg)
    names = [s["name"] for s in sts]
    i = names.index(st["name"])
    if i + 1 >= len(sts):
        return None
    nxt = sts[i + 1]
    return {"status": nxt["name"], "miles_min": nxt["miles_min"],
            "rake_eur_needed": round(float(nxt["miles_min"]) / miles_per_eur(cfg), 2)}


def example(cfg: Optional[dict] = None, tables: Optional[StakeTables] = None) -> dict:
    """Exemple de l'annexe A : 1 000 parties/mois à 2 € = 140 € de rake → Bronze → ≈ 4,7 € (≈ 9,3 € boosté)."""
    c = cfg or load_overdrive()
    ex = c.get("example", {"games_per_month": 1000, "stake": 2})
    days = int(c.get("period_days", 30))
    p = plan(float(ex["games_per_month"]) / days, float(ex["stake"]), days=days, boost_unlocks_per_day=1,
             tables=tables, cfg=c)
    p["expected"] = {k: ex.get(k) for k in ("rake_eur", "status", "bonus_eur", "bonus_eur_boosted")}
    return p

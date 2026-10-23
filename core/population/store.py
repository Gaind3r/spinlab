"""Stockage et consultation des stats de population (`population_stats`) : par (stake, node_key, depth_band,
villain_type, metric, window). Consultation avec repli : type → all ; taille → toutes ; profondeur → toutes ;
prior externe (knowledge/priors.yaml) ou Nash quand n est faible (rétrécissement α0 + β0 = 60)."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Optional

import yaml

from core import KNOWLEDGE_DIR
from core.population.stats import Freq, differ_beyond_intervals
from db import now_iso

WINDOWS = ("cumul", "60j", "ewma500")


@dataclass
class StatRow:
    stake: float
    node_key: str
    depth_band: str
    villain_type: str
    metric: str
    successes: float
    trials: float
    window: str = "cumul"
    extra: Optional[dict] = None


def write_stats(conn: sqlite3.Connection, rows: Iterable[StatRow], stake: Optional[float] = None, replace: bool = True) -> int:
    rows = list(rows)
    with conn:
        if replace and stake is not None:
            conn.execute("DELETE FROM population_stats WHERE ABS(stake - ?) < 0.001", (stake,))
        elif replace:
            conn.execute("DELETE FROM population_stats")
        conn.executemany(
            """INSERT OR REPLACE INTO population_stats(stake, node_key, depth_band, villain_type, metric, successes, trials,
                   window, extra_json, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            [(r.stake, r.node_key, r.depth_band, r.villain_type, r.metric, r.successes, r.trials, r.window,
              json.dumps(r.extra) if r.extra else None, now_iso()) for r in rows])
    return len(rows)


@lru_cache(maxsize=1)
def priors() -> dict:
    return yaml.safe_load((KNOWLEDGE_DIR / "priors.yaml").read_text(encoding="utf-8")).get("priors", {})


def prior_for(metric: str, villain_type: str) -> tuple[Optional[float], str]:
    """Prior externe pour une métrique (valeur, étiquette) ; None si aucun."""
    p = priors()
    base = metric.split("@")[0]
    vt = "reg" if villain_type == "reg" else "rec"
    table = {
        "fold_to_bet": ("fold_to_flop_bet", None),
        "fold_to_cbet": (f"fold_to_cbet_half_pot_{vt}", None),
        "fold_to_iso": ("fold_to_iso", None),
        "fold_to_shove_over_limp": ("fold_to_shove_over_limp", None),
        "fold_to_minraise": (f"bb_fold_vs_minraise_{vt}", None),
    }
    key = table.get(base, (None, None))[0]
    if key and key in p:
        return float(p[key]["value"]), p[key].get("label", "")
    return None, ""


class PopulationLookup:
    """Consultation avec repli hiérarchique et rétrécissement. `window` = fenêtre préférée (cumul par défaut)."""

    def __init__(self, conn: sqlite3.Connection, stake: float, window: str = "cumul"):
        self.conn = conn
        self.stake = stake
        self.window = window
        self._cache: dict = {}
        self._load()

    def _load(self) -> None:
        rows = self.conn.execute(
            "SELECT node_key, depth_band, villain_type, metric, successes, trials, window, extra_json FROM population_stats "
            "WHERE ABS(stake - ?) < 0.001", (self.stake,)).fetchall()
        for r in rows:
            self._cache[(r["node_key"], r["depth_band"], r["villain_type"], r["metric"], r["window"])] = (
                r["successes"], r["trials"], json.loads(r["extra_json"]) if r["extra_json"] else None)
        self.loaded = len(rows)

    def raw(self, node_key: str, depth_band: str, villain_type: str, metric: str, window: Optional[str] = None):
        return self._cache.get((node_key, depth_band, villain_type, metric, window or self.window))

    def freq(self, node_key: str, depth_band: str, villain_type: str, metric: str, prior: Optional[float] = None,
             prior_label: str = "", min_n: int = 30) -> Freq:
        """Fréquence avec repli : (type, taille) → (all, taille) → (type, toutes tailles) → (all, toutes tailles)
        → (all, toutes profondeurs). Le premier niveau avec n ≥ min_n est retenu ; sinon le plus fourni, rétréci."""
        base_metric = metric.split("@")[0]
        candidates = [
            (node_key, depth_band, villain_type, metric),
            (node_key, depth_band, "all", metric),
            (node_key, depth_band, villain_type, base_metric),
            (node_key, depth_band, "all", base_metric),
            (node_key, "all", "all", base_metric),
        ]
        best = None
        level_used = None
        for lvl, key in enumerate(candidates):
            got = self.raw(*key)
            if not got:
                continue
            s, t, extra = got
            if best is None or t > best[1]:
                best = (s, t, extra)
                level_used = lvl
            if t >= min_n:
                best = (s, t, extra)
                level_used = lvl
                break
        if prior is None:
            prior, prior_label = prior_for(metric, villain_type)
        if best is None:
            return Freq(metric, 0.0, 0.0, prior=prior, prior_label=prior_label, window=self.window,
                        extra={"node_key": node_key, "villain_type": villain_type, "fallback_level": None})
        s, t, extra = best
        return Freq(metric, s, t, prior=prior, prior_label=prior_label, window=self.window,
                    extra={"node_key": node_key, "villain_type": villain_type, "fallback_level": level_used, **(extra or {})})

    def shown_range(self, node_key: str, depth_band: str, villain_type: str, action: str, min_n: int = 10) -> Optional[dict]:
        """Distribution des mains montrées pour une action adverse (`shown:<action>`) : {classe: n}, n total."""
        metric = f"shown:{action}"
        for key in ((node_key, depth_band, villain_type, metric), (node_key, depth_band, "all", metric),
                    (node_key, "all", "all", metric)):
            got = self.raw(*key)
            if got and got[1] >= min_n and got[2]:
                return {"dist": got[2].get("dist", {}), "n": got[1], "combos": got[2].get("combos", {}), "fallback_key": key}
        for key in ((node_key, depth_band, villain_type, metric), (node_key, depth_band, "all", metric), (node_key, "all", "all", metric)):
            got = self.raw(*key)
            if got and got[2]:
                return {"dist": got[2].get("dist", {}), "n": got[1], "combos": got[2].get("combos", {}), "fallback_key": key}
        return None

    def drift_alerts(self, min_n: int = 30) -> list[dict]:
        """Compare la fenêtre 60 j au cumul pour chaque stat fréquentielle : alerte quand l'écart dépasse les intervalles."""
        out = []
        for (node_key, depth, vt, metric, window), (s, t, extra) in list(self._cache.items()):
            if window != "60j" or metric.startswith("shown:") or t < min_n:
                continue
            cum = self._cache.get((node_key, depth, vt, metric, "cumul"))
            if not cum or cum[1] < min_n:
                continue
            a = Freq(metric, cum[0], cum[1], window="cumul")
            b = Freq(metric, s, t, window="60j")
            if differ_beyond_intervals(a, b):
                out.append({"stake": self.stake, "node_key": node_key, "depth_band": depth, "villain_type": vt, "metric": metric,
                            "cumul": a.as_dict(), "window": b.as_dict(),
                            "text": f"à {self.stake:g} €, {metric} dans {node_key} ({vt}) est passé de {a.p * 100:.0f} % (n = {int(a.trials)}) "
                                    f"à {b.p * 100:.0f} % (n = {int(b.trials)}) sur 60 jours : écart hors intervalles"})
        return out

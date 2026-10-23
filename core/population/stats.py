"""Primitives de population : intervalle de Wilson, rétrécissement bayésien, étiquettes de fiabilité, bandes.

Règle 6 (section 2) : une stat se juge sur ses occasions ; ≈ 100 occasions pour ±10 points, 384 pour ±5, 1 067 pour ±3.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import yaml

from core import KNOWLEDGE_DIR

DEPTH_BANDS = ("≤7", "8–12", "13–17", "18–25")
SIZE_BANDS = ("<45", "45–80", "80–120", ">120", "all-in")


@lru_cache(maxsize=1)
def _priors_cfg() -> dict:
    return yaml.safe_load((KNOWLEDGE_DIR / "priors.yaml").read_text(encoding="utf-8"))


def shrink_strength() -> int:
    return int(_priors_cfg().get("shrink_strength", 60))


def wilson(successes: float, trials: float, z: float = 1.96) -> tuple[float, float, float]:
    """(p, borne basse, borne haute) — intervalle de Wilson à 95 %. 4/10 → ≈ [0,17 ; 0,69]."""
    if trials <= 0:
        return 0.0, 0.0, 1.0
    p = successes / trials
    denom = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denom
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denom
    return p, max(0.0, centre - half), min(1.0, centre + half)


def shrink(successes: float, trials: float, prior: float, strength: Optional[int] = None) -> float:
    """p = (succès + α0) / (essais + α0 + β0) avec α0 + β0 = force (60 par défaut) et α0/(α0+β0) = prior.
    4/10 avec prior 0,259 et force 60 → ≈ 0,28."""
    k = shrink_strength() if strength is None else strength
    a0 = prior * k
    b0 = k - a0
    return (successes + a0) / (trials + a0 + b0)


def reliability(trials: float) -> str:
    cfg = _priors_cfg().get("reliability", {})
    if trials < cfg.get("unreliable_below", 30):
        return "peu fiable"
    if trials < cfg.get("trend_below", 100):
        return "tendance"
    return "fiable"


def depth_band(eff_bb: float) -> str:
    if eff_bb <= 7.5:
        return "≤7"
    if eff_bb <= 12.5:
        return "8–12"
    if eff_bb <= 17.5:
        return "13–17"
    return "18–25"


def size_band(pct_pot: Optional[float], allin: bool = False) -> Optional[str]:
    if allin:
        return "all-in"
    if pct_pot is None:
        return None
    if pct_pot < 0.45:
        return "<45"
    if pct_pot <= 0.80:
        return "45–80"
    if pct_pot <= 1.20:
        return "80–120"
    return ">120"


@dataclass
class Freq:
    """Une fréquence de population avec son effectif, son intervalle et sa version rétrécie."""
    metric: str
    successes: float
    trials: float
    prior: Optional[float] = None
    prior_label: str = ""
    window: str = "cumul"
    extra: dict = field(default_factory=dict)

    @property
    def p(self) -> Optional[float]:
        return self.successes / self.trials if self.trials else None

    @property
    def ci(self) -> tuple[float, float]:
        _, lo, hi = wilson(self.successes, self.trials)
        return lo, hi

    @property
    def shrunk(self) -> Optional[float]:
        if self.prior is None:
            return self.p
        return shrink(self.successes, self.trials, self.prior)

    @property
    def reliability(self) -> str:
        return reliability(self.trials)

    @property
    def prior_weight(self) -> float:
        """Part du prior dans la valeur rétrécie (1 = tout prior, 0 = tout mesure)."""
        k = shrink_strength()
        return k / (k + self.trials) if self.prior is not None else 0.0

    def as_dict(self) -> dict:
        lo, hi = self.ci
        return {"metric": self.metric, "successes": round(self.successes, 2), "trials": round(self.trials, 2),
                "p": None if self.p is None else round(self.p, 4), "ci95": [round(lo, 4), round(hi, 4)],
                "shrunk": None if self.shrunk is None else round(self.shrunk, 4), "prior": self.prior,
                "prior_label": self.prior_label, "prior_weight": round(self.prior_weight, 3),
                "reliability": self.reliability, "window": self.window, **self.extra}

    def label_fr(self) -> str:
        """« fold 61 % (n = 18, [38 ; 80], peu fiable) »."""
        if self.p is None:
            return f"{self.metric} : aucune occasion"
        lo, hi = self.ci
        return f"{self.p:.0%} (n = {int(self.trials)}, IC95 [{lo:.0%} ; {hi:.0%}], {self.reliability})"


def differ_beyond_intervals(a: Freq, b: Freq, z: float = 1.96) -> bool:
    """Alerte de dérive : l'écart entre deux fenêtres dépasse leurs erreurs-types combinées (test z à deux
    proportions). Ex. 40 % (n = 310) → 29 % (n = 120) : écart 11 points > 9,8 → alerte."""
    if a.p is None or b.p is None or a.trials < 10 or b.trials < 10:
        return False
    se = math.sqrt(a.p * (1 - a.p) / a.trials + b.p * (1 - b.p) / b.trials)
    if se == 0:
        return a.p != b.p
    return abs(a.p - b.p) > z * se

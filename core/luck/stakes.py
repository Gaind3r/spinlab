"""Tables de multiplicateurs Winamax (knowledge/stakes.yaml) et constantes dérivées : W moyen, part du vainqueur,
point mort par mode de paiement. Tout vient du YAML (daté, versionné), rien n'est codé en dur ici."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

from core import KNOWLEDGE_DIR


def _mult_value(key: str) -> float:
    return float(key.lstrip("x").replace("_", ""))


@dataclass
class StakeTables:
    raw: dict
    table_version: str

    # ---------------------------------------------------------------- distribution
    def distribution(self, stake: float, version: Optional[str] = None) -> dict[float, float]:
        """{multiplicateur: probabilité} pour une cave donnée (table la plus proche si la cave n'existe pas)."""
        tables = self.raw["tables"][version or self.table_version]
        keys = [k for k in tables.keys() if k not in ("label", "date", "source")]
        best = min(keys, key=lambda k: abs(float(k) - stake))
        freq = tables[best]
        total = float(sum(freq.values()))
        return {_mult_value(k): v / total for k, v in freq.items()}

    def mean_multiplier(self, stake: float = 2.0) -> float:
        return sum(m * p for m, p in self.distribution(stake).items())

    def payout_shares(self, stake: float = 2.0) -> tuple[float, float, float]:
        """Part moyenne du prizepool (en caves) revenant au vainqueur, au 2e et au 3e : partage ICM 80/12/8 uniquement
        à partir du multiplicateur `icm_mode_from_multiplier` (x100), tout au vainqueur sinon."""
        thr = float(self.raw.get("icm_mode_from_multiplier", 100))
        split = self.raw.get("icm_split", [0.8, 0.12, 0.08])
        w1 = w2 = w3 = 0.0
        for m, p in self.distribution(stake).items():
            if m >= thr:
                w1 += p * m * split[0]
                w2 += p * m * split[1]
                w3 += p * m * split[2]
            else:
                w1 += p * m
        return w1, w2, w3

    def prize_split(self, multiplier: float) -> tuple[float, float, float]:
        """Répartition (en caves) d'un prizepool tiré : (1er, 2e, 3e)."""
        thr = float(self.raw.get("icm_mode_from_multiplier", 100))
        split = self.raw.get("icm_split", [0.8, 0.12, 0.08])
        if multiplier >= thr:
            return multiplier * split[0], multiplier * split[1], multiplier * split[2]
        return multiplier, 0.0, 0.0

    def rake(self, stake: float) -> float:
        rk = self.raw.get("rake", {})
        return float(rk.get(str(stake), rk.get(f"{stake:g}", rk.get("default", 0.07))))

    def W(self, mode: str, stake: float = 2.0) -> tuple[float, float, float]:
        """(W_win, W_2, W_3) en caves selon le mode : pool (moyenne, tout au vainqueur) ; winner (part du vainqueur) ;
        places (vainqueur / 2e / 3e)."""
        if mode == "pool":
            return self.mean_multiplier(stake), 0.0, 0.0
        w1, w2, w3 = self.payout_shares(stake)
        if mode == "winner":
            return w1, 0.0, 0.0
        if mode == "places":
            return w1, w2, w3
        raise ValueError(mode)

    @property
    def starting_chips(self) -> int:
        return int(self.raw.get("starting_chips", 500))

    @property
    def total_chips(self) -> int:
        return self.starting_chips * int(self.raw.get("players", 3))

    @property
    def label(self) -> str:
        t = self.raw["tables"][self.table_version]
        return f"{t.get('label', self.table_version)} ({t.get('date', '')})"


@lru_cache(maxsize=4)
def load_stakes(path: Optional[str] = None, version: Optional[str] = None) -> StakeTables:
    p = Path(path) if path else KNOWLEDGE_DIR / "stakes.yaml"
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    return StakeTables(raw=raw, table_version=version or "current")


def breakeven(mode: str, stake: float = 2.0, tables: Optional[StakeTables] = None) -> float:
    """CEV (jetons/partie) pour lequel le mérité est nul : pool 1500/2,79 − 500 = +37,6 ; winner 1500/2,774 − 500 = +40,7 ;
    places : p × W1 + (1 − p)/2 × (W2 + W3) = 1 → p → CEV = 1500 p − 500 = +38,0."""
    t = tables or load_stakes()
    w1, w2, w3 = t.W(mode, stake)
    total = t.total_chips
    start = t.starting_chips
    if mode in ("pool", "winner"):
        p = 1.0 / w1
    else:
        # p w1 + (1-p)/2 (w2+w3) = 1  →  p (w1 − (w2+w3)/2) = 1 − (w2+w3)/2
        half = (w2 + w3) / 2
        p = (1 - half) / (w1 - half)
    return total * p - start

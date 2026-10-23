"""Helpers de variance (annexe A, section 1.3) : fourchette du CEV, parties nécessaires pour distinguer deux niveaux,
EVROI, valeur d'un point de CEV en euros. σ par défaut = `cev_sigma_default` de `config/ladder.yaml` (430 jetons :
2+2 : 433, 414, 400, 440 ; mains du joueur : 390–455)."""
from __future__ import annotations

import math
from typing import Optional

from core.luck.stakes import StakeTables, load_stakes

Z95 = 1.96
START_CHIPS = 500
TOTAL_CHIPS = 1500


def default_sigma() -> float:
    """σ du CEV par partie lu dans `config/ladder.yaml` (430 par défaut)."""
    try:
        from core.ladder.ladder import load_ladder
        return float(load_ladder().get("cev_sigma_default", 430))
    except Exception:          # pragma: no cover
        return 430.0


def ci_half_width(n: int, sigma: Optional[float] = None, z: float = Z95) -> float:
    """Demi-largeur de la fourchette à 95 % du CEV : ±z σ/√n → ±27 à 1 000, ±19 à 2 000, ±15 à 3 000, ±9 à 10 000."""
    if n <= 0:
        return float("inf")
    s = default_sigma() if sigma is None else float(sigma)
    return z * s / math.sqrt(n)


def games_to_distinguish(delta: float = 10, sigma: Optional[float] = None, z: float = Z95) -> int:
    """Parties pour que la fourchette à 95 % ait une demi-largeur ≤ `delta` : (z σ/δ)² → ≈ 7 000 pour distinguer +40 de +50."""
    if delta <= 0:
        raise ValueError("delta doit être > 0")
    s = default_sigma() if sigma is None else float(sigma)
    return int(math.ceil((z * s / delta) ** 2))


def evroi(cev: float, rake: float = 0.07) -> float:
    """EVROI = ((CEV/500) + 1)(1 − rake) − 1 → +40 ≈ +0,4 %, +50 ≈ +2,3 %, +60 ≈ +4,2 %, +80 ≈ +7,9 %."""
    return (cev / START_CHIPS + 1.0) * (1.0 - rake) - 1.0


def eur_per_cev_point(stake: float, tables: Optional[StakeTables] = None) -> float:
    """1 point de CEV = 3 × cave × (1 − rake) / 1500 → 0,0037 € à 2 €, 0,0093 € à 5 €, 0,0186 € à 10 €."""
    t = tables or load_stakes()
    players = int(t.raw.get("players", 3))
    return players * float(stake) * (1.0 - t.rake(float(stake))) / TOTAL_CHIPS


def cev_to_eur_per_game(cev: float, stake: float, breakeven_cev: float = 38.0, tables: Optional[StakeTables] = None) -> float:
    """€ par partie au-dessus du point mort : (CEV − point mort) × valeur du point."""
    return (cev - breakeven_cev) * eur_per_cev_point(stake, tables)


def landmarks(sigma: Optional[float] = None) -> list[dict]:
    """Repères affichés avec chaque CEV (6.2) : 300 = rien … 7 000 = distingue +40 de +50, avec la fourchette recalculée."""
    s = default_sigma() if sigma is None else float(sigma)
    labels = [(300, "rien"), (500, "début"), (1000, "tendance"), (2000, "palier de stable"),
              (3000, "verdict provisoire"), (games_to_distinguish(10, s), "distingue +40 de +50")]
    return [{"games": n, "label": lab, "ci_half_width": round(ci_half_width(n, s), 1)} for n, lab in labels]

"""Grille Nash tapis/jeter du bouton à 3 joueurs : import du jeu de données RangeMyHand (CC BY 4.0).

Fichier `knowledge/nash_btn_rangemyhand.csv` (colonnes table, seat, players_behind, stack_bb, hand, push_freq, verdict ;
6max/9max × UTG/MP/CO/BTN/SB × tapis 1..25 BB × 169 mains). Convention : tapis total en BB avant de poster, dead money
1,5 BB, pas d'ante. Nœud « 6max, BTN, deux joueurs derrière » = bouton à 3 non ouvert ; nœud « 6max, SB, un joueur
derrière » = SB tête-à-tête. Attribution obligatoire : `ATTRIBUTION`. Secours si le CSV manque : 0,57 × HU (ratio lu dans
`knowledge/preflop_3max.yaml`), seuil appliqué sur le classement des mains par EV de tapis.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

import numpy as np

from core import KNOWLEDGE_DIR
from core.equity.engine import HAND_CLASSES, class_index
from core.nash.removal import COMBO_COUNTS, N_CLASSES, weighted_pct

ATTRIBUTION = "RangeMyHand Nash push/fold ranges (www.rangemyhand.com), CC BY 4.0"
LICENSE_PATH = KNOWLEDGE_DIR / "nash_btn_rangemyhand.LICENSE.txt"
CSV_PATH = KNOWLEDGE_DIR / "nash_btn_rangemyhand.csv"
SOURCE_LABEL = "[NASH] " + ATTRIBUTION
FALLBACK_LABEL = "[NASH + CALCUL] secours 0,57 × HU (CSV RangeMyHand absent)"

Node = tuple[str, str, int]


def _nodes() -> tuple[Node, Node]:
    from core.nash.tables import btn_pushfold_config

    cfg = btn_pushfold_config()
    b, s = cfg["node_btn3"], cfg["node_sb_hu"]
    return (b["table"], b["seat"], int(b["players_behind"])), (s["table"], s["seat"], int(s["players_behind"]))


def csv_available(path: Path = CSV_PATH) -> bool:
    return path.exists()


@lru_cache(maxsize=1)
def load_rmh(path: Path = CSV_PATH) -> dict[Node, dict[int, np.ndarray]]:
    """{(table, seat, players_behind): {stack: vecteur 169 de fréquences de tapis}}."""
    data: dict[Node, dict[int, np.ndarray]] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            node = (row["table"], row["seat"], int(row["players_behind"]))
            stack = int(row["stack_bb"])
            vec = data.setdefault(node, {}).setdefault(stack, np.zeros(N_CLASSES))
            vec[class_index(row["hand"])] = float(row["push_freq"])
    return data


def rmh_stacks(node: Node) -> list[int]:
    return sorted(load_rmh()[node])


def rmh_push_vector(node: Node, S: float) -> np.ndarray:
    """Fréquences de tapis des 169 classes au nœud donné, interpolées linéairement entre tapis entiers (bornées)."""
    table = load_rmh()[node]
    stacks = sorted(table)
    S = min(max(float(S), stacks[0]), stacks[-1])
    lo = max(s for s in stacks if s <= S + 1e-9)
    hi = min(s for s in stacks if s >= S - 1e-9)
    if hi == lo:
        return table[lo].copy()
    t = (S - lo) / (hi - lo)
    return (1 - t) * table[lo] + t * table[hi]


# ----------------------------------------------------------------------------------------------------------------
# bouton à 3
# ----------------------------------------------------------------------------------------------------------------
def btn_push_vector(S: float) -> np.ndarray:
    return rmh_push_vector(_nodes()[0], S)


def btn_push_freq(cls: str, S: float) -> float:
    """Fréquence de tapis Nash du bouton à 3 (non ouvert) pour `cls` à S BB (RangeMyHand, interpolation linéaire)."""
    return float(btn_push_vector(S)[class_index(cls)])


def btn_push_range(S: float, threshold: float = 0.5) -> list[str]:
    """Classes poussées au bouton à au moins `threshold` (ordre canonique)."""
    v = btn_push_vector(S)
    return [cls for i, cls in enumerate(HAND_CLASSES) if v[i] >= threshold]


def btn_push_pct(S: float) -> float:
    """Pourcentage de combos poussés au bouton à S BB (V7 : 40,3 / 34,7 / 33,0 / 30,3 / 26,0 à 5 / 8 / 10 / 12 / 15)."""
    return weighted_pct(btn_push_vector(S))


# ----------------------------------------------------------------------------------------------------------------
# SB tête-à-tête (même jeu de données, pour comparaison avec le calcul maison)
# ----------------------------------------------------------------------------------------------------------------
def sb_hu_push_vector_rmh(S: float) -> np.ndarray:
    return rmh_push_vector(_nodes()[1], S)


def sb_hu_push_freq_rmh(cls: str, S: float) -> float:
    """Fréquence de tapis SB tête-à-tête selon RangeMyHand (nœud 6max SB, un joueur derrière)."""
    return float(sb_hu_push_vector_rmh(S)[class_index(cls)])


def sb_hu_push_pct_rmh(S: float) -> float:
    return weighted_pct(sb_hu_push_vector_rmh(S))


# ----------------------------------------------------------------------------------------------------------------
# secours : 0,57 × HU
# ----------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=256)
def btn_push_fallback_vector(S: float) -> np.ndarray:
    """Range de secours du bouton : les meilleures mains par EV de tapis HU (face au call Nash HU à S BB) jusqu'à
    `ratio × push HU %` des combos ; la main frontière est mixée pour tomber exactement sur la cible."""
    from core.nash.hu_pushfold import hu_push_pct, push_ranking
    from core.nash.tables import btn_fallback_ratio

    target = btn_fallback_ratio() * hu_push_pct(S) / 100.0 * COMBO_COUNTS.sum()
    v = np.zeros(N_CLASSES)
    acc = 0.0
    for cls in push_ranking(S):
        i = class_index(cls)
        n = COMBO_COUNTS[i]
        if acc + n <= target:
            v[i] = 1.0
            acc += n
        else:
            v[i] = max(0.0, (target - acc) / n)
            break
    return v


def btn_push_fallback(cls: str, S: float) -> float:
    """Fréquence de tapis de secours (0,57 × HU) pour `cls` à S BB."""
    return float(btn_push_fallback_vector(round(float(S), 2))[class_index(cls)])


def btn_push_fallback_pct(S: float) -> float:
    return weighted_pct(btn_push_fallback_vector(round(float(S), 2)))


def btn_push_freq_any(cls: str, S: float) -> tuple[float, str]:
    """Fréquence de tapis du bouton et sa source : grille RangeMyHand si le CSV est là, sinon le secours."""
    if csv_available():
        return btn_push_freq(cls, S), SOURCE_LABEL
    return btn_push_fallback(cls, S), FALLBACK_LABEL


def describe(S: float) -> dict:
    """Résumé affichable d'une profondeur : pourcentage, range ≥ 50 %, mains mixées, attribution."""
    v = btn_push_vector(S)
    return {"S": float(S), "push_pct": round(weighted_pct(v), 1),
            "range_50": btn_push_range(S),
            "mixed": {HAND_CLASSES[i]: round(float(v[i]), 3) for i in range(N_CLASSES) if 0 < v[i] < 1},
            "source": SOURCE_LABEL, "attribution": ATTRIBUTION, "license": str(LICENSE_PATH.name)}


if __name__ == "__main__":  # pragma: no cover
    print(ATTRIBUTION)
    for S in (5, 8, 10, 12, 15, 20, 25):
        print(f"{S:>3} BB : BTN {btn_push_pct(S):5.1f} %   SB HU (RMH) {sb_hu_push_pct_rmh(S):5.1f} %   "
              f"secours 0,57×HU {btn_push_fallback_pct(S):5.1f} %")

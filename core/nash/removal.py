"""Poids de retrait de cartes entre classes de mains (card removal), partagés par les solveurs Nash.

Constantes de structure du jeu uniquement : 52 cartes, 1 326 combos, 169 classes (ordre de `core.equity.HAND_CLASSES`).
"""
from __future__ import annotations

import itertools
from functools import lru_cache

import eval7
import numpy as np

from core.equity.engine import HAND_CLASSES, class_combos, hand_class

N_CLASSES = 169
TOTAL_COMBOS = 1326

# tous les combos de 2 cartes, leur classe et un combo représentatif par classe
COMBOS: list[tuple[eval7.Card, eval7.Card]] = list(itertools.combinations(eval7.Deck().cards, 2))
COMBO_CLASS = np.array([HAND_CLASSES.index(hand_class(f"{a} {b}")) for a, b in COMBOS])
REP_COMBO: list[int] = [int(np.flatnonzero(COMBO_CLASS == i)[0]) for i in range(N_CLASSES)]
COMBO_COUNTS = np.array([class_combos(c) for c in HAND_CLASSES], dtype=float)   # 6 / 4 / 12
assert int(COMBO_COUNTS.sum()) == TOTAL_COMBOS


def class_weights() -> np.ndarray:
    """Fréquence de chaque classe dans une main aléatoire (combos / 1 326)."""
    return COMBO_COUNTS / TOTAL_COMBOS


def weighted_pct(freqs: np.ndarray) -> float:
    """Pourcentage de combos joués par une stratégie classe → fréquence."""
    return float((np.asarray(freqs, dtype=float) * COMBO_COUNTS).sum() / TOTAL_COMBOS * 100.0)


@lru_cache(maxsize=1)
def conflict_matrix() -> np.ndarray:
    """C[k][l] = True si les combos k et l partagent une carte."""
    cards = np.array([[c.__hash__() for c in cb] for cb in COMBOS])
    a = cards[:, 0][:, None]
    b = cards[:, 1][:, None]
    return (a == cards[:, 0][None, :]) | (a == cards[:, 1][None, :]) | (b == cards[:, 0][None, :]) | (
        b == cards[:, 1][None, :])


@lru_cache(maxsize=1)
def removal_weights_2() -> np.ndarray:
    """W2[i][j] = nombre de combos de la classe j compatibles avec un combo fixé de la classe i (Σ_j = 1 225)."""
    conf = conflict_matrix()
    w = np.zeros((N_CLASSES, N_CLASSES))
    for i in range(N_CLASSES):
        valid = ~conf[REP_COMBO[i]]
        w[i] = np.bincount(COMBO_CLASS[valid], minlength=N_CLASSES)
    return w


@lru_cache(maxsize=1)
def removal_weights_3() -> np.ndarray:
    """W3[i][j][k] = nombre de couples ordonnés (combo de j, combo de k) compatibles entre eux et avec un combo fixé
    de la classe i (Σ_{j,k} = 1 225 × 1 128). Tenseur 169³ en float32 (≈ 19 Mo), calculé en quelques secondes."""
    conf = conflict_matrix()
    onehot = np.zeros((TOTAL_COMBOS, N_CLASSES), dtype=np.float32)
    onehot[np.arange(TOTAL_COMBOS), COMBO_CLASS] = 1.0
    compat = (~conf).astype(np.float32)
    w3 = np.zeros((N_CLASSES, N_CLASSES, N_CLASSES), dtype=np.float32)
    for i in range(N_CLASSES):
        valid = ~conf[REP_COMBO[i]]
        sub = compat[np.ix_(valid, valid)]
        oh = onehot[valid]
        w3[i] = oh.T @ (sub @ oh)
    return w3

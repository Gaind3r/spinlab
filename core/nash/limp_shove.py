"""Repère prudent « tapis sur limp » : BB tête-à-tête face au limp de la SB (cahier des charges §6.3).

Hypothèse prudente : le limpeur paie le tapis avec la **range de call Nash complète** `hu_call(S)` ; on recommande le tapis
si EV > 0 avec le pot = 2 BB (limp + BB). Formule (spec §6.3, EV en BB) :
    EV = fold × 2 BB + (1 − fold) × (équité vs range de call × 2S − S)
où `fold` est la fréquence de fold du limpeur face au tapis : mesurée (`fold_to_shove`) si fournie, sinon déduite de la
range de call Nash (fold = 1 − P(call | notre main), retrait de cartes compris). Convention : le gain sur fold est le pot
entier (2 BB) ; le résultat sur call est compté depuis le tapis avant de poster (−S investi, dont la blinde) : c'est le
repère **prudent** de la spec, pas une EV de décision exacte (elle serait +1 BB sur la branche call).
"""
from __future__ import annotations

import numpy as np

from core.equity.engine import HAND_CLASSES, class_index, preflop_matrix
from core.nash.hu_pushfold import _vectors as _hu_vectors
from core.nash.removal import removal_weights_2
from core.nash.tables import load_preflop_tables


def _config() -> dict:
    return load_preflop_tables()["hu"]["shove_over_limp"]


def limper_call_range(S: float) -> np.ndarray:
    """Range de call supposée du limpeur : la range de call Nash HU à S BB (169 fréquences)."""
    return _hu_vectors(S)[1]


def equity_vs_call_range(cls: str, S: float, call_range: np.ndarray | None = None) -> tuple[float, float]:
    """(équité de `cls` contre la range de call quand elle paie, probabilité qu'elle paie) avec retrait de cartes."""
    call = limper_call_range(S) if call_range is None else np.asarray(call_range, dtype=float)
    i = class_index(cls)
    w = removal_weights_2()[i]
    w = w / w.sum()
    p_call = float((w * call).sum())
    if p_call <= 0:
        return 0.5, 0.0
    eq = float((w * call * preflop_matrix()[i]).sum() / p_call)
    return eq, p_call


def shove_over_limp_ev(cls: str, S: float, fold_to_shove: float | None = None) -> float:
    """EV (BB) du tapis de la BB sur le limp de la SB à S BB. `fold_to_shove` : fréquence de fold mesurée du limpeur
    (6.4) ; absente → repère prudent (le limpeur paie avec la range de call Nash complète)."""
    pot = float(_config()["pot_bb"])
    eq, p_call = equity_vs_call_range(cls, S)
    fold = (1.0 - p_call) if fold_to_shove is None else float(fold_to_shove)
    return fold * pot + (1.0 - fold) * (eq * 2.0 * S - S)


def shove_over_limp_range(S: float, fold_to_shove: float | None = None) -> list[str]:
    """Classes dont le tapis sur limp a une EV > 0 à S BB (ordre canonique)."""
    return [cls for cls in HAND_CLASSES if shove_over_limp_ev(cls, S, fold_to_shove) > 0]


def shove_over_limp_detail(cls: str, S: float, fold_to_shove: float | None = None) -> dict:
    """Détail traçable : équité, probabilité de call, fold retenu, EV, hypothèse."""
    eq, p_call = equity_vs_call_range(cls, S)
    fold = (1.0 - p_call) if fold_to_shove is None else float(fold_to_shove)
    return {"cls": cls, "S": float(S), "equity_vs_call_range": round(eq, 4), "fold": round(fold, 4),
            "ev_bb": round(shove_over_limp_ev(cls, S, fold_to_shove), 3),
            "hypothesis": "fold-to-shove mesuré" if fold_to_shove is not None else
            "repère prudent : le limpeur paie avec la range de call Nash complète (%s)" % _config()["label"]}

"""Équilibre Nash tapis/jeter tête-à-tête (SB pousse ou jette, BB paie ou jette), chip EV.

Modèle : blindes 0,5 / 1 BB, pas d'ante, tapis effectif S = plus petit tapis **avant** de poster, S de 3 à 25 BB par pas
de 0,5. Point fixe sur les 169 classes de mains : meilleures réponses itérées avec amortissement 0,5, puis moyenne de jeu
fictif (pas décroissant 1/k) jusqu'à exploitabilité < `EPS_EXPLOIT` BB par main ; les mains indifférentes ressortent mixées.
Les EV sont exprimées en BB **par rapport au jet** (jeter = 0 ; on pousse / on paie si EV > 0).

Résultats en cache dans `knowledge/nash_hu.json` (fichier dérivé, régénérable : `python -m core.nash.hu_pushfold`).
Repères : HRC 10 BB push 56,6 / call 38,5 ; RangeMyHand push 58,2 ; test V7 : push 58 ± 2, call 37 ± 2.
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from core import KNOWLEDGE_DIR
from core.equity.engine import HAND_CLASSES, class_index, preflop_matrix
from core.nash.removal import N_CLASSES, class_weights, removal_weights_2, weighted_pct

SMALL_BLIND = 0.5
BIG_BLIND = 1.0
STACK_MIN, STACK_MAX, STACK_STEP = 3.0, 25.0, 0.5
STACKS: list[float] = [round(STACK_MIN + k * STACK_STEP, 1) for k in range(int((STACK_MAX - STACK_MIN) / STACK_STEP) + 1)]

CACHE_PATH = KNOWLEDGE_DIR / "nash_hu.json"
CACHE_VERSION = 1
DAMPING = 0.5
WARMUP_ITERATIONS = 60        # phase amortie (0,5)
MAX_ITERATIONS = 3000         # phase jeu fictif (moyenne 1/k)
EPS_EXPLOIT = 1e-4            # BB par main : critère d'arrêt

Strategy = Mapping[str, float] | Sequence[float] | np.ndarray


def _as_vector(strategy: Strategy) -> np.ndarray:
    """Dictionnaire classe → fréquence (ou liste ordonnée) vers un vecteur 169 borné [0, 1]."""
    if isinstance(strategy, Mapping):
        v = np.zeros(N_CLASSES)
        for cls, f in strategy.items():
            v[class_index(cls)] = f
    else:
        v = np.asarray(strategy, dtype=float)
        if v.shape != (N_CLASSES,):
            raise ValueError("stratégie attendue : 169 fréquences")
    return np.clip(v, 0.0, 1.0)


def _as_dict(vector: np.ndarray, digits: int = 4) -> dict[str, float]:
    return {cls: round(float(vector[i]), digits) for i, cls in enumerate(HAND_CLASSES)}


# ----------------------------------------------------------------------------------------------------------------
# EV vectorielles (169 mains d'un coup)
# ----------------------------------------------------------------------------------------------------------------
def ev_push_vector(S: float, call: np.ndarray) -> np.ndarray:
    """EV (BB, relative au jet) du tapis de chaque classe en SB, face à une BB qui paie avec `call` (169 fréquences).
    BB couche : +1 BB ; BB paie : équité × 2S − S ; jeter coûte 0,5 BB, d'où le +0,5."""
    E = preflop_matrix()
    w = removal_weights_2()
    w = w / w.sum(axis=1, keepdims=True)
    gain_if_called = 2.0 * S * E - S
    return SMALL_BLIND + (w * ((1.0 - call)[None, :] * BIG_BLIND + call[None, :] * gain_if_called)).sum(axis=1)


def ev_call_vector(S: float, push: np.ndarray) -> np.ndarray:
    """EV (BB, relative au jet) du call de chaque classe en BB face à un tapis poussé avec `push` (169 fréquences),
    pondéré par le retrait de cartes ; coucher coûte 1 BB, d'où le +1."""
    E = preflop_matrix()
    wp = removal_weights_2() * push[None, :]
    wp = wp / np.maximum(wp.sum(axis=1, keepdims=True), 1e-12)
    return BIG_BLIND + (wp * (2.0 * S * E - S)).sum(axis=1)


def ev_push(cls: str, S: float, call_range: Strategy) -> float:
    """EV en BB (relative au jet) de pousser `cls` à S BB face à la range de call donnée (classe → fréquence)."""
    return float(ev_push_vector(S, _as_vector(call_range))[class_index(cls)])


def ev_call(cls: str, S: float, push_range: Strategy) -> float:
    """EV en BB (relative au jet) de payer `cls` à S BB face à la range de tapis donnée (classe → fréquence)."""
    return float(ev_call_vector(S, _as_vector(push_range))[class_index(cls)])


def exploitability(S: float, push: np.ndarray, call: np.ndarray) -> float:
    """Gain maximal (BB par main distribuée) qu'un des deux joueurs obtient en déviant : 0 à l'équilibre."""
    f = class_weights()
    evp = ev_push_vector(S, call)
    gain_sb = float((f * (np.maximum(evp, 0.0) - push * evp)).sum())
    evc = ev_call_vector(S, push)
    w = removal_weights_2()
    p_push_seen = (w / w.sum(axis=1, keepdims=True) * push[None, :]).sum(axis=1)
    gain_bb = float((f * p_push_seen * (np.maximum(evc, 0.0) - call * evc)).sum())
    return max(gain_sb, gain_bb)


# ----------------------------------------------------------------------------------------------------------------
# point fixe
# ----------------------------------------------------------------------------------------------------------------
def solve_hu(S: float, damping: float = DAMPING, warmup: int = WARMUP_ITERATIONS, max_iterations: int = MAX_ITERATIONS,
             eps: float = EPS_EXPLOIT) -> dict:
    """Résout l'équilibre tapis/jeter à S BB. Départ : tout le monde pousse / paie. Phase 1 : meilleures réponses
    amorties (`damping`). Phase 2 : moyenne de jeu fictif jusqu'à exploitabilité < `eps` (ou `max_iterations`)."""
    push = np.ones(N_CLASSES)
    call = np.ones(N_CLASSES)
    iterations = 0
    for _ in range(warmup):
        br_push = (ev_push_vector(S, call) > 0).astype(float)
        br_call = (ev_call_vector(S, push) > 0).astype(float)
        push = (1 - damping) * push + damping * br_push
        call = (1 - damping) * call + damping * br_call
        iterations += 1
    expl = exploitability(S, push, call)
    k = 1
    while expl > eps and iterations < warmup + max_iterations:
        br_push = (ev_push_vector(S, call) > 0).astype(float)
        br_call = (ev_call_vector(S, push) > 0).astype(float)
        step = 1.0 / (k + 1)
        push = (1 - step) * push + step * br_push
        call = (1 - step) * call + step * br_call
        k += 1
        iterations += 1
        if iterations % 10 == 0:
            expl = exploitability(S, push, call)
    # polissage : les mains nettement rentables / perdantes (|EV| > 0,003 BB) deviennent pures, seules les mains
    # indifférentes gardent une fréquence mixte issue de la moyenne
    push, call = _polish(S, push, call)
    expl = exploitability(S, push, call)
    return {"S": S, "push": push, "call": call, "push_pct": weighted_pct(push), "call_pct": weighted_pct(call),
            "exploitability_bb": expl, "iterations": iterations}


def _polish(S: float, push: np.ndarray, call: np.ndarray, tol: float = 0.003) -> tuple[np.ndarray, np.ndarray]:
    evp = ev_push_vector(S, call)
    evc = ev_call_vector(S, push)
    push = np.where(evp > tol, 1.0, np.where(evp < -tol, 0.0, push))
    call = np.where(evc > tol, 1.0, np.where(evc < -tol, 0.0, call))
    return np.round(push, 4), np.round(call, 4)


# ----------------------------------------------------------------------------------------------------------------
# cache JSON
# ----------------------------------------------------------------------------------------------------------------
def _method() -> dict:
    return {"game": "tête-à-tête tapis/jeter, chip EV, blindes 0,5/1 BB, sans ante",
            "stack_convention": "tapis effectif = plus petit tapis avant de poster (convention RangeMyHand)",
            "equity": "knowledge/equity_169.json (Monte Carlo déterministe 20 000 tirages par paire, retrait de cartes)",
            "algorithm": "meilleures réponses itérées sur 169 classes : amortissement 0,5 (%d itérations) puis moyenne de"
                         " jeu fictif (pas 1/k) jusqu'à exploitabilité < %g BB/main" % (WARMUP_ITERATIONS, EPS_EXPLOIT),
            "ev_convention": "EV en BB relative au jet (jeter = 0)",
            "reference": "HRC 10 BB : push 56,6 / call 38,5 ; RangeMyHand 10 BB : push 58,2 (cahier des charges §3.3)"}


def build_cache(path: Path = CACHE_PATH, stacks: Sequence[float] = STACKS, verbose: bool = False) -> dict:
    """Calcule l'équilibre pour chaque profondeur et écrit le JSON dérivé. Retourne le contenu écrit."""
    import time

    results = {}
    t0 = time.time()
    for S in stacks:
        r = solve_hu(S)
        results[f"{S:.1f}"] = {"push": [round(float(x), 4) for x in r["push"]],
                               "call": [round(float(x), 4) for x in r["call"]],
                               "push_pct": round(r["push_pct"], 2), "call_pct": round(r["call_pct"], 2),
                               "exploitability_bb": round(r["exploitability_bb"], 6), "iterations": r["iterations"]}
        if verbose:
            print(f"S={S:5.1f}  push {r['push_pct']:5.1f} %  call {r['call_pct']:5.1f} %  "
                  f"exploit {r['exploitability_bb']:.5f} BB  ({r['iterations']} it.)")
    data = {"label": "[NASH + CALCUL] équilibre tapis/jeter tête-à-tête, point fixe 169 mains, S = 3..25 BB pas 0,5",
            "version": CACHE_VERSION, "date": date.today().isoformat(), "method": _method(),
            "generation_seconds": round(time.time() - t0, 1), "classes": HAND_CLASSES,
            "stacks": [float(s) for s in stacks], "results": results}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    nash_hu_table.cache_clear()
    return data


@lru_cache(maxsize=1)
def nash_hu_table() -> dict:
    """Charge le cache (le construit s'il manque ou si sa version diffère)."""
    if CACHE_PATH.exists():
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        if data.get("version") == CACHE_VERSION and data.get("classes") == HAND_CLASSES:
            return data
    return build_cache()


def _bracket(S: float, stacks: Sequence[float]) -> tuple[float, float, float]:
    """Encadre S par deux profondeurs de la grille (bornage aux extrêmes) ; rend (bas, haut, poids du haut)."""
    S = min(max(float(S), stacks[0]), stacks[-1])
    lo = max(s for s in stacks if s <= S + 1e-9)
    hi = min(s for s in stacks if s >= S - 1e-9)
    t = 0.0 if hi == lo else (S - lo) / (hi - lo)
    return lo, hi, t


def _vectors(S: float) -> tuple[np.ndarray, np.ndarray]:
    """Vecteurs push / call à S BB, interpolés linéairement entre deux pas de la grille."""
    table = nash_hu_table()
    stacks = table["stacks"]
    lo, hi, t = _bracket(S, stacks)
    a, b = table["results"][f"{lo:.1f}"], table["results"][f"{hi:.1f}"]
    push = (1 - t) * np.array(a["push"]) + t * np.array(b["push"])
    call = (1 - t) * np.array(a["call"]) + t * np.array(b["call"])
    return push, call


def nash_hu(S: float) -> dict:
    """Équilibre à S BB : `push` et `call` (classe → fréquence 0..1), `push_pct`, `call_pct` (pondérés par combos),
    `S`, `source`. Interpolation linéaire entre les pas de 0,5 BB ; bornage à [3, 25]."""
    push, call = _vectors(S)
    return {"S": float(S), "push": _as_dict(push), "call": _as_dict(call), "push_pct": round(weighted_pct(push), 2),
            "call_pct": round(weighted_pct(call), 2), "source": nash_hu_table()["label"]}


def hu_push_freq(cls: str, S: float) -> float:
    """Fréquence Nash de tapis de `cls` en SB tête-à-tête à S BB (interpolée)."""
    return float(_vectors(S)[0][class_index(cls)])


def hu_call_freq(cls: str, S: float) -> float:
    """Fréquence Nash de call de `cls` en BB tête-à-tête face au tapis Nash à S BB (interpolée)."""
    return float(_vectors(S)[1][class_index(cls)])


def hu_push_pct(S: float) -> float:
    return weighted_pct(_vectors(S)[0])


def hu_call_pct(S: float) -> float:
    return weighted_pct(_vectors(S)[1])


def hu_push_range(S: float, threshold: float = 0.5) -> list[str]:
    """Classes poussées à au moins `threshold` (ordre canonique)."""
    push = _vectors(S)[0]
    return [cls for i, cls in enumerate(HAND_CLASSES) if push[i] >= threshold]


def hu_call_range(S: float, threshold: float = 0.5) -> list[str]:
    call = _vectors(S)[1]
    return [cls for i, cls in enumerate(HAND_CLASSES) if call[i] >= threshold]


def push_ranking(S: float) -> list[str]:
    """Classes triées par EV de tapis décroissante face à la range de call Nash à S BB (sert au secours 0,57 × HU)."""
    _, call = _vectors(S)
    ev = ev_push_vector(S, call)
    order = np.argsort(-ev, kind="stable")
    return [HAND_CLASSES[i] for i in order]


if __name__ == "__main__":  # pragma: no cover
    from core.nash.tables import hrc_reference

    data = build_cache(verbose=True)
    print(f"cache écrit : {CACHE_PATH} en {data['generation_seconds']} s")
    print("comparaison HRC (push / call) :")
    for S, ref in hrc_reference().items():
        r = data["results"][f"{float(S):.1f}"]
        print(f"  {S:>4} BB  calculé {r['push_pct']:5.1f} / {r['call_pct']:5.1f}   HRC {ref['push']:5.1f} / {ref['call']:5.1f}"
              f"   écart {r['push_pct'] - ref['push']:+5.1f} / {r['call_pct'] - ref['call']:+5.1f}")

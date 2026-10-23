"""Calls à 3 joueurs face au tapis du bouton (chip EV, tapis égaux S, blindes 0,5 / 1 BB, sans ante).

Le bouton pousse avec la grille RangeMyHand fixée (`core.nash.btn3`). La SB paie ou jette avec la BB derrière qui peut
sur-payer ; la BB paie ou jette face au tapis seul (SB couchée) et face au tapis + call de la SB (over-call). SB et BB
s'ajustent l'un à l'autre par meilleures réponses itérées (amortissement 0,5 puis moyenne de jeu fictif) pour S = 3..25
par pas de 1. EV en BB **relative au jet** (jeter = 0).

Équité à 3 joueurs : approximation fermée dérivée de la matrice HU 169 × 169 (`equity3_tensor`, formule « union » :
P(a gagne) = 1 − l_b − l_c + P(perd contre les deux), P(perd contre les deux) interpolée entre indépendance et borne
comonotone), puis **raffinement Monte Carlo exact** (graine fixe) pour les mains proches de la frontière de décision.
Précision mesurée : voir `core/nash/NOTES_M2.md`. Cache : `knowledge/nash_calls3.json`
(régénération : `python -m core.nash.calls3`).
"""
from __future__ import annotations

import json
import random
import time
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Sequence

import eval7
import numpy as np

from core import KNOWLEDGE_DIR
from core.equity.engine import HAND_CLASSES, class_index, preflop_matrix
from core.nash.btn3 import ATTRIBUTION, btn_push_vector
from core.nash.removal import COMBOS, COMBO_CLASS, N_CLASSES, class_weights, removal_weights_3, weighted_pct

SMALL_BLIND = 0.5
BIG_BLIND = 1.0
STACKS: list[int] = list(range(3, 26))
CACHE_PATH = KNOWLEDGE_DIR / "nash_calls3.json"
CACHE_VERSION = 1
DAMPING = 0.5
WARMUP_ITERATIONS = 40
MAX_ITERATIONS = 600
EPS_CHANGE = 1e-4
E3_GAMMA = 0.5                 # exposant de l'interpolation indépendance → comonotone (calibré sur 900 triplets exacts)
REFINE_DEALS = 16_000          # tirages Monte Carlo par main raffinée (σ ≈ 0,4 point d'équité)
REFINE_MARGIN_SB = 0.6         # BB : mains SB raffinées si |EV| < marge
REFINE_MARGIN_BB_PER_BB = 0.045  # × 3S : mains BB (over-call) raffinées si |EV| < marge
SOURCE = ("calcul propre point fixe à 3 joueurs (chip EV, bouton = grille RangeMyHand, équité 3-way approchée puis "
          "raffinée par Monte Carlo à la frontière)")


# ----------------------------------------------------------------------------------------------------------------
# équité à 3 joueurs
# ----------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=2)
def equity3_tensor(gamma: float = E3_GAMMA) -> np.ndarray:
    """E3[a][b][c] ≈ part du pot de a contre b et c (préflop, tous à tapis), depuis la matrice HU. l_x = P(a perd
    contre x) ; P(a perd contre les deux) = l_b·l_c + λ·(min(l_b, l_c) − l_b·l_c), λ = ((l_b + l_c)/2)^γ ;
    puis normalisation des trois parts à 1."""
    E = preflop_matrix()
    lb = (1.0 - E)[:, :, None]
    lc = (1.0 - E)[:, None, :]
    prod = lb * lc
    lam = ((lb + lc) / 2.0) ** gamma
    pa = 1.0 - lb - lc + prod + lam * (np.minimum(lb, lc) - prod)
    pa = np.maximum(pa, 1e-9)
    total = pa + np.transpose(pa, (1, 0, 2)) + np.transpose(pa, (2, 1, 0))
    return (pa / total).astype(np.float32)


def mc_equity_vs_two_ranges(hero: str, range_b: np.ndarray, range_c: np.ndarray, deals: int = REFINE_DEALS,
                            seed: int = 0) -> float:
    """Équité Monte Carlo (graine fixe) d'une classe contre deux ranges pondérées (169 fréquences chacune), combos en
    conflit rejetés : c'est exactement la pondération par retrait de cartes du point fixe."""
    rng = random.Random(f"{hero}|{seed}|{deals}")
    hero_combos = [COMBOS[k] for k in np.flatnonzero(COMBO_CLASS == class_index(hero))]
    wb = np.asarray(range_b, dtype=float)[COMBO_CLASS]
    wc = np.asarray(range_c, dtype=float)[COMBO_CLASS]
    ib, ic = np.flatnonzero(wb > 0), np.flatnonzero(wc > 0)
    if len(ib) == 0 or len(ic) == 0:
        return float("nan")
    pool_b = rng.choices(ib.tolist(), weights=wb[ib].tolist(), k=deals * 3)
    pool_c = rng.choices(ic.tolist(), weights=wc[ic].tolist(), k=deals * 3)
    deck = eval7.Deck().cards
    acc, n, pb, pc = 0.0, 0, 0, 0
    while n < deals:
        if pb >= len(pool_b) or pc >= len(pool_c):
            pool_b = rng.choices(ib.tolist(), weights=wb[ib].tolist(), k=deals)
            pool_c = rng.choices(ic.tolist(), weights=wc[ic].tolist(), k=deals)
            pb = pc = 0
        h = rng.choice(hero_combos)
        b = COMBOS[pool_b[pb]]
        pb += 1
        if b[0] in h or b[1] in h:
            continue
        c = COMBOS[pool_c[pc]]
        pc += 1
        if c[0] in h or c[1] in h or c[0] in b or c[1] in b:
            continue
        used = {h[0], h[1], b[0], b[1], c[0], c[1]}
        while True:
            board = rng.sample(deck, 5)
            if not used.intersection(board):
                break
        vals = (eval7.evaluate(list(h) + board), eval7.evaluate(list(b) + board), eval7.evaluate(list(c) + board))
        m = max(vals)
        if vals[0] == m:
            acc += 1.0 / vals.count(m)
        n += 1
    return acc / deals


# ----------------------------------------------------------------------------------------------------------------
# EV vectorielles
# ----------------------------------------------------------------------------------------------------------------
class _Model:
    """Tenseurs d'une profondeur S, contractés une fois pour toutes : chaque EV devient un produit matrice-vecteur."""

    def __init__(self, S: float):
        self.S = float(S)
        self.push = btn_push_vector(S)
        W3 = removal_weights_3().astype(np.float64)
        E2 = preflop_matrix()
        E3 = equity3_tensor().astype(np.float64)
        self.eq_offset_sb = np.zeros(N_CLASSES)   # raffinement MC : équité exacte − approchée (conditionnelle à l'over-call)
        self.eq_offset_bb = np.zeros(N_CLASSES)   # idem pour l'over-call de la BB
        S = self.S
        # --- SB (héros s) : poids (b, c) sachant s et le tapis du bouton, normalisés
        w = W3 * self.push[None, :, None]
        w /= np.maximum(w.sum(axis=(1, 2), keepdims=True), 1e-12)
        gain_hu = E2 * (2 * S + BIG_BLIND) - S                     # BB couche : pot 2S + 1
        gain_3 = E3 * (3 * S) - S                                  # BB sur-paie : pot 3S
        self.w_sb = w                                              # (s, b, c)
        self.wsb_b = w.sum(axis=2)                                 # (s, b)
        self.gain_hu = gain_hu
        self.G3 = (w * gain_3).sum(axis=1)                         # (s, c) : Σ_b w·gain_3
        self.Gq = (w * E3).sum(axis=1)                             # (s, c) : Σ_b w·E3
        self.Wc = w.sum(axis=1)                                    # (s, c) : Σ_b w
        # --- BB (héros c) : poids (b, s) sachant c et le tapis du bouton, avant normalisation par le call/fold de la SB
        wb = W3 * self.push[None, :, None]                         # (c, b, s)
        self.Zm = wb.sum(axis=1)                                   # (c, s)
        self.H3 = (wb * E3).sum(axis=1)                            # (c, s) : Σ_b wb·E3
        self.H2 = (wb * E2[:, :, None]).sum(axis=1)                # (c, s) : Σ_b wb·E2

    def p_overcall(self, over: np.ndarray) -> np.ndarray:
        return self.Wc @ over

    def ev_sb_call(self, over: np.ndarray) -> np.ndarray:
        """EV (relative au jet) du call de la SB, la BB sur-payant avec `over`."""
        S = self.S
        m = np.tensordot(self.w_sb, over, axes=([2], [0]))        # (s, b) : Σ_c w·over
        term_hu = (self.gain_hu * (self.wsb_b - m)).sum(axis=1)
        term_3 = self.G3 @ over
        return SMALL_BLIND + term_hu + term_3 + self.p_overcall(over) * 3 * S * self.eq_offset_sb

    def ev_bb_overcall(self, sbcall: np.ndarray) -> np.ndarray:
        """EV (relative au jet) du sur-call de la BB face au tapis + call de la SB (pot 3S)."""
        S = self.S
        eq = (self.H3 @ sbcall) / np.maximum(self.Zm @ sbcall, 1e-12) + self.eq_offset_bb
        return BIG_BLIND + eq * 3 * S - S

    def ev_bb_call_alone(self, sbcall: np.ndarray) -> np.ndarray:
        """EV (relative au jet) du call de la BB face au tapis seul, SB couchée (pot 2S + 0,5)."""
        S = self.S
        f = 1.0 - sbcall
        eq = (self.H2 @ f) / np.maximum(self.Zm @ f, 1e-12)
        return BIG_BLIND + eq * (2 * S + SMALL_BLIND) - S

    def approx_equity_sb(self, over: np.ndarray) -> np.ndarray:
        """Équité approchée de chaque main SB contre (tapis, over-call), conditionnelle à l'over-call."""
        return (self.Gq @ over) / np.maximum(self.p_overcall(over), 1e-12)

    def approx_equity_bb(self, sbcall: np.ndarray) -> np.ndarray:
        return (self.H3 @ sbcall) / np.maximum(self.Zm @ sbcall, 1e-12)


def _fixed_point(model: _Model, sbcall: np.ndarray, over: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    it = 0
    for _ in range(WARMUP_ITERATIONS):
        br_sb = (model.ev_sb_call(over) > 0).astype(float)
        br_bb = (model.ev_bb_overcall(sbcall) > 0).astype(float)
        sbcall = (1 - DAMPING) * sbcall + DAMPING * br_sb
        over = (1 - DAMPING) * over + DAMPING * br_bb
        it += 1
    k = 1
    while it < WARMUP_ITERATIONS + MAX_ITERATIONS:
        br_sb = (model.ev_sb_call(over) > 0).astype(float)
        br_bb = (model.ev_bb_overcall(sbcall) > 0).astype(float)
        step = 1.0 / (k + 1)
        new_sb = (1 - step) * sbcall + step * br_sb
        new_bb = (1 - step) * over + step * br_bb
        change = max(np.abs(new_sb - sbcall).max(), np.abs(new_bb - over).max())
        sbcall, over = new_sb, new_bb
        k += 1
        it += 1
        if change < EPS_CHANGE:
            break
    # polissage : mains nettement rentables / perdantes rendues pures
    ev_sb, ev_bb = model.ev_sb_call(over), model.ev_bb_overcall(sbcall)
    sbcall = np.where(ev_sb > 0.003, 1.0, np.where(ev_sb < -0.003, 0.0, sbcall))
    over = np.where(ev_bb > 0.003, 1.0, np.where(ev_bb < -0.003, 0.0, over))
    return np.round(sbcall, 4), np.round(over, 4), it


def _max_gain(model: _Model, sbcall: np.ndarray, over: np.ndarray) -> float:
    """Gain maximal (BB par main) d'une déviation unilatérale de la SB ou de la BB (sur-call) : ≈ 0 au point fixe."""
    f = class_weights()
    ev_sb = model.ev_sb_call(over)
    ev_bb = model.ev_bb_overcall(sbcall)
    g_sb = float((f * (np.maximum(ev_sb, 0) - sbcall * ev_sb)).sum())
    g_bb = float((f * (np.maximum(ev_bb, 0) - over * ev_bb)).sum())
    return max(g_sb, g_bb)


def solve_calls3(S: float, refine: bool = True, deals: int = REFINE_DEALS, verbose: bool = False) -> dict:
    """Résout les calls à 3 à S BB. `refine` : raffinement Monte Carlo exact des mains proches de la frontière, puis
    nouveau point fixe avec les corrections d'équité."""
    model = _Model(S)
    sbcall = np.ones(N_CLASSES)
    over = np.ones(N_CLASSES)
    sbcall, over, it = _fixed_point(model, sbcall, over)
    refined = {"sb": [], "bb": []}
    if refine:
        ev_sb, ev_bb = model.ev_sb_call(over), model.ev_bb_overcall(sbcall)
        approx_sb, approx_bb = model.approx_equity_sb(over), model.approx_equity_bb(sbcall)
        margin_bb = REFINE_MARGIN_BB_PER_BB * 3 * S
        for i in np.flatnonzero(np.abs(ev_sb) < REFINE_MARGIN_SB):
            if over.sum() == 0:
                break
            exact = mc_equity_vs_two_ranges(HAND_CLASSES[i], model.push, over, deals, seed=int(S))
            model.eq_offset_sb[i] = exact - approx_sb[i]
            refined["sb"].append(HAND_CLASSES[i])
        for i in np.flatnonzero(np.abs(ev_bb) < margin_bb):
            exact = mc_equity_vs_two_ranges(HAND_CLASSES[i], model.push, sbcall, deals, seed=100 + int(S))
            model.eq_offset_bb[i] = exact - approx_bb[i]
            refined["bb"].append(HAND_CLASSES[i])
        sbcall, over, it2 = _fixed_point(model, sbcall, over)
        it += it2
    alone = (model.ev_bb_call_alone(sbcall) > 0).astype(float)
    res = {"S": float(S), "sb_call": sbcall, "bb_call_alone": alone, "bb_overcall": over,
           "btn_push_pct": weighted_pct(model.push), "sb_call_pct": weighted_pct(sbcall),
           "bb_call_alone_pct": weighted_pct(alone), "bb_overcall_pct": weighted_pct(over),
           "max_gain_bb": _max_gain(model, sbcall, over), "iterations": it, "refined": refined}
    if verbose:
        print(f"S={S:4.0f}  BTN {res['btn_push_pct']:5.1f} %  SB call {res['sb_call_pct']:5.1f} %  "
              f"BB seul {res['bb_call_alone_pct']:5.1f} %  BB over {res['bb_overcall_pct']:5.1f} %  "
              f"gain max {res['max_gain_bb']:.5f}  raffinées {len(refined['sb'])}+{len(refined['bb'])}")
    return res


# ----------------------------------------------------------------------------------------------------------------
# cache JSON et accès
# ----------------------------------------------------------------------------------------------------------------
def source_used() -> str:
    """Source des calls à 3 affichée avec chaque chiffre."""
    return SOURCE


def _method() -> dict:
    return {"game": "bouton pousse (grille RangeMyHand fixée), SB paie/jette avec la BB derrière, BB paie/jette face au "
                    "tapis seul ou face au tapis + call (over-call) ; chip EV, tapis égaux, blindes 0,5/1, sans ante",
            "btn_range": ATTRIBUTION,
            "algorithm": "meilleures réponses itérées SB ↔ BB : amortissement %.1f (%d itérations) puis moyenne de jeu "
                         "fictif (pas 1/k) jusqu'à variation < %g" % (DAMPING, WARMUP_ITERATIONS, EPS_CHANGE),
            "equity3": {"approximation": "formule « union » γ = %.2f sur la matrice HU 169×169, parts normalisées" % E3_GAMMA,
                        "refinement": "Monte Carlo exact %d tirages (graine fixe) pour les mains à moins de %.2f BB (SB) "
                                      "/ %.3f × 3S BB (BB) de la frontière, puis nouveau point fixe"
                                      % (REFINE_DEALS, REFINE_MARGIN_SB, REFINE_MARGIN_BB_PER_BB),
                        "precision": "voir core/nash/NOTES_M2.md"},
            "ev_convention": "EV en BB relative au jet (jeter = 0)"}


def build_cache(path: Path = CACHE_PATH, stacks: Sequence[int] = STACKS, refine: bool = True,
                verbose: bool = False) -> dict:
    t0 = time.time()
    results = {}
    for S in stacks:
        r = solve_calls3(S, refine=refine, verbose=verbose)
        results[str(int(S))] = {k: [round(float(x), 4) for x in r[k]] for k in ("sb_call", "bb_call_alone", "bb_overcall")}
        results[str(int(S))].update({k: round(float(r[k]), 2) for k in
                                     ("btn_push_pct", "sb_call_pct", "bb_call_alone_pct", "bb_overcall_pct")})
        results[str(int(S))].update({"max_gain_bb": round(r["max_gain_bb"], 6), "iterations": r["iterations"],
                                     "refined": r["refined"]})
    data = {"label": "[NASH + CALCUL] calls à 3 face au tapis du bouton (SB, BB seule, BB over-call), S = 3..25 BB",
            "version": CACHE_VERSION, "date": date.today().isoformat(), "source": SOURCE, "attribution": ATTRIBUTION,
            "method": _method(), "generation_seconds": round(time.time() - t0, 1), "classes": HAND_CLASSES,
            "stacks": [int(s) for s in stacks], "results": results}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    calls3_table.cache_clear()
    return data


@lru_cache(maxsize=1)
def calls3_table() -> dict:
    """Charge le cache (le construit s'il manque ou si sa version diffère : plusieurs minutes)."""
    if CACHE_PATH.exists():
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        if data.get("version") == CACHE_VERSION and data.get("classes") == HAND_CLASSES:
            return data
    return build_cache()


def _vector(key: str, S: float) -> np.ndarray:
    table = calls3_table()
    stacks = table["stacks"]
    S = min(max(float(S), stacks[0]), stacks[-1])
    lo = max(s for s in stacks if s <= S + 1e-9)
    hi = min(s for s in stacks if s >= S - 1e-9)
    a = np.array(table["results"][str(lo)][key])
    if hi == lo:
        return a
    b = np.array(table["results"][str(hi)][key])
    t = (S - lo) / (hi - lo)
    return (1 - t) * a + t * b


def sb_call_vs_btn_shove(cls: str, S: float) -> float:
    """Fréquence de call de la SB face au tapis du bouton (BB derrière), interpolée entre tapis entiers."""
    return float(_vector("sb_call", S)[class_index(cls)])


def bb_call_vs_btn_shove(cls: str, S: float) -> float:
    """Fréquence de call de la BB face au tapis seul du bouton (SB couchée)."""
    return float(_vector("bb_call_alone", S)[class_index(cls)])


def bb_overcall(cls: str, S: float) -> float:
    """Fréquence de sur-call de la BB face au tapis du bouton + call de la SB."""
    return float(_vector("bb_overcall", S)[class_index(cls)])


def sb_call_pct(S: float) -> float:
    return weighted_pct(_vector("sb_call", S))


def bb_call_pct(S: float) -> float:
    return weighted_pct(_vector("bb_call_alone", S))


def bb_overcall_pct(S: float) -> float:
    return weighted_pct(_vector("bb_overcall", S))


def calls3_summary(S: float) -> dict:
    """Résumé affichable : pourcentages, ranges ≥ 50 %, source et attribution."""
    out = {"S": float(S), "source": source_used(), "attribution": ATTRIBUTION}
    for key, name in (("sb_call", "sb_call"), ("bb_call_alone", "bb_call"), ("bb_overcall", "bb_overcall")):
        v = _vector(key, S)
        out[name + "_pct"] = round(weighted_pct(v), 1)
        out[name + "_range"] = [c for i, c in enumerate(HAND_CLASSES) if v[i] >= 0.5]
    return out


if __name__ == "__main__":  # pragma: no cover
    data = build_cache(verbose=True)
    print(f"cache écrit : {CACHE_PATH} en {data['generation_seconds']} s — {source_used()}")

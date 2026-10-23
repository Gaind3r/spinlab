"""Équité : énumération exacte après le flop (maison, sur `eval7.evaluate`), Monte Carlo déterministe préflop.

Pourquoi maison : `eval7.py_hand_vs_range_exact` renvoie 0 ou 1 sur la build utilisée. `eval7.evaluate` (7 cartes, C)
est correct et rapide ; on énumère nous-mêmes les tirages restants (990 au flop, 44 au turn, 1 au river).
Préflop : Monte Carlo avec graine dérivée de la clé (déterministe), 1 à 3 joueurs. Matrice 169 × 169 en cache disque.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import random
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional, Sequence

import eval7

from core import ROOT

RANKS = "AKQJT98765432"
RANK_VALUE = {r: 14 - i for i, r in enumerate(RANKS)}
SUITS = "shdc"

# ordre canonique des 169 classes : AA, AKs, AQs, ..., AKo, KK, ... (ligne = première carte, colonne = seconde ; au-dessus
# de la diagonale = assorti, en dessous = dépareillé)
HAND_CLASSES: list[str] = []
for i, r1 in enumerate(RANKS):
    for j, r2 in enumerate(RANKS):
        if i == j:
            HAND_CLASSES.append(r1 + r2)
        elif i < j:
            HAND_CLASSES.append(r1 + r2 + "s")
        else:
            HAND_CLASSES.append(r2 + r1 + "o")
# dédoublonnage en gardant l'ordre : 13 paires + 78 assorties + 78 dépareillées = 169
_seen: set[str] = set()
HAND_CLASSES = [h for h in HAND_CLASSES if not (h in _seen or _seen.add(h))]
assert len(HAND_CLASSES) == 169
_CLASS_INDEX = {h: i for i, h in enumerate(HAND_CLASSES)}


def class_index(cls: str) -> int:
    return _CLASS_INDEX[cls]


def class_combos(cls: str) -> int:
    if len(cls) == 2:
        return 6
    return 4 if cls.endswith("s") else 12


def parse_cards(text: str | Sequence[str]) -> tuple[eval7.Card, ...]:
    if isinstance(text, str):
        parts = text.replace(",", " ").split()
        if len(parts) == 1 and len(text) % 2 == 0 and len(text) >= 4:
            parts = [text[i:i + 2] for i in range(0, len(text), 2)]
    else:
        parts = list(text)
    return tuple(eval7.Card(p) for p in parts)


def hand_class(cards: str | Sequence[str]) -> str:
    """`Ah Kd` → `AKo` ; `7s 7d` → `77` ; `Ts 9s` → `T9s`."""
    c = parse_cards(cards)
    if len(c) != 2:
        raise ValueError(cards)
    r1, r2 = RANKS[12 - c[0].rank], RANKS[12 - c[1].rank]
    if RANK_VALUE[r1] < RANK_VALUE[r2]:
        r1, r2 = r2, r1
    if r1 == r2:
        return r1 + r2
    return r1 + r2 + ("s" if c[0].suit == c[1].suit else "o")


def range_to_combos(range_text: str, dead: Iterable[eval7.Card] = ()) -> list[tuple[tuple[eval7.Card, eval7.Card], float]]:
    dead_set = set(dead)
    out = []
    for combo, w in eval7.HandRange(range_text):
        if combo[0] in dead_set or combo[1] in dead_set:
            continue
        out.append((combo, w))
    return out


# ----------------------------------------------------------------------------------------------------------------
# cache disque
# ----------------------------------------------------------------------------------------------------------------
_CACHE_LOCK = threading.Lock()
_CACHE_CONN: Optional[sqlite3.Connection] = None


def _cache_path() -> Path:
    env = os.environ.get("SPINLAB_CACHE_DIR")
    base = Path(env) if env else ROOT / "data" / "cache"
    base.mkdir(parents=True, exist_ok=True)
    return base / "equity_cache.sqlite"


def _cache() -> sqlite3.Connection:
    global _CACHE_CONN
    if _CACHE_CONN is None:
        _CACHE_CONN = sqlite3.connect(str(_cache_path()), check_same_thread=False)
        _CACHE_CONN.execute("CREATE TABLE IF NOT EXISTS eq (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
        _CACHE_CONN.commit()
    return _CACHE_CONN


def _cache_get(key: str):
    with _CACHE_LOCK:
        row = _cache().execute("SELECT v FROM eq WHERE k = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def _cache_put(key: str, value) -> None:
    with _CACHE_LOCK:
        _cache().execute("INSERT OR REPLACE INTO eq(k, v) VALUES (?, ?)", (key, json.dumps(value)))
        _cache().commit()


def _seed_from(key: str) -> int:
    return int(hashlib.sha1(key.encode()).hexdigest()[:8], 16)


# ----------------------------------------------------------------------------------------------------------------
# équité multi-joueurs, mains connues
# ----------------------------------------------------------------------------------------------------------------
def _canon_key(hands: Sequence[str], board: Sequence[str]) -> str:
    return "H|" + "|".join(" ".join(sorted(h.split())) for h in hands) + "|B|" + " ".join(board)


def equity_multi(hands: Sequence[str], board: Sequence[str] = (), iterations: int = 100_000,
                 use_cache: bool = True) -> list[float]:
    """Équité de chaque main (toutes connues) sur le tableau donné. Exacte dès le flop, Monte Carlo déterministe
    préflop (graine dérivée des cartes)."""
    key = _canon_key(hands, board)
    if use_cache:
        cached = _cache_get(key)
        if cached is not None:
            return cached
    hcards = [parse_cards(h) for h in hands]
    bcards = list(parse_cards(board)) if board else []
    used = {c for h in hcards for c in h} | set(bcards)
    deck = [c for c in eval7.Deck().cards if c not in used]
    need = 5 - len(bcards)
    n = len(hands)
    wins = [0.0] * n
    if need <= 2:
        total = 0
        for run in itertools.combinations(deck, need):
            b = bcards + list(run)
            vals = [eval7.evaluate(list(h) + b) for h in hcards]
            m = max(vals)
            ws = [i for i, v in enumerate(vals) if v == m]
            for i in ws:
                wins[i] += 1.0 / len(ws)
            total += 1
        res = [w / total for w in wins]
    elif n == 2:
        eval7.xorshift_rand.seed(_seed_from(key))
        rng = eval7.HandRange("".join(str(c) for c in hcards[1]))
        e = eval7.py_hand_vs_range_monte_carlo(hcards[0], rng, bcards, iterations)
        res = [float(e), 1.0 - float(e)]
    else:
        rng_py = random.Random(_seed_from(key))
        iters = max(20_000, iterations // 4)
        for _ in range(iters):
            run = rng_py.sample(deck, need)
            b = bcards + run
            vals = [eval7.evaluate(list(h) + b) for h in hcards]
            m = max(vals)
            ws = [i for i, v in enumerate(vals) if v == m]
            for i in ws:
                wins[i] += 1.0 / len(ws)
        res = [w / iters for w in wins]
    if use_cache:
        _cache_put(key, res)
    return res


def equity_vs_hand(hero: str, villain: str, board: Sequence[str] = ()) -> float:
    return equity_multi([hero, villain], board)[0]


def equity_vs_range(hero: str, range_text: str, board: Sequence[str] = (), iterations: int = 50_000,
                    use_cache: bool = True) -> float:
    """Équité du héros contre une range (notation PokerStove / eval7 : `22+, A2s+, KTo+`) ; combos en conflit retirés.
    Exacte après le flop (énumération), Monte Carlo déterministe préflop."""
    key = "R|" + " ".join(sorted(hero.split())) + "|" + range_text + "|B|" + " ".join(board)
    if use_cache:
        cached = _cache_get(key)
        if cached is not None:
            return cached
    hc = parse_cards(hero)
    bc = list(parse_cards(board)) if board else []
    combos = range_to_combos(range_text, dead=list(hc) + bc)
    if not combos:
        return 0.5
    need = 5 - len(bc)
    if need <= 2:
        deck = [c for c in eval7.Deck().cards if c not in hc and c not in bc]
        tot = 0.0
        eq = 0.0
        for combo, w in combos:
            d = [c for c in deck if c not in combo]
            for run in itertools.combinations(d, need):
                b = bc + list(run)
                hv = eval7.evaluate(list(hc) + b)
                vv = eval7.evaluate(list(combo) + b)
                eq += w * (1.0 if hv > vv else 0.5 if hv == vv else 0.0)
                tot += w
        res = eq / tot if tot else 0.5
    else:
        eval7.xorshift_rand.seed(_seed_from(key))
        rng = eval7.HandRange(range_text)
        res = float(eval7.py_hand_vs_range_monte_carlo(hc, rng, bc, iterations))
    if use_cache:
        _cache_put(key, res)
    return res


# ----------------------------------------------------------------------------------------------------------------
# matrice 169 × 169 préflop tête-à-tête
# ----------------------------------------------------------------------------------------------------------------
def _representatives(cls: str) -> list[tuple[eval7.Card, eval7.Card]]:
    out = []
    for combo, _ in eval7.HandRange(cls):
        out.append(combo)
    return out


@lru_cache(maxsize=1)
def preflop_matrix(iterations: int = 20_000):
    """Matrice M[i][j] = équité de la classe i contre la classe j (tête-à-tête, préflop), moyenne sur tous les
    couples de combos compatibles, Monte Carlo déterministe (graine fixe). Cache disque `knowledge/equity_169.json`
    (fichier dérivé, régénérable avec `python -m core.equity.engine`)."""
    import numpy as np

    path = ROOT / "knowledge" / "equity_169.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("classes") == HAND_CLASSES:
            return np.array(data["matrix"], dtype=float)
    m = np.zeros((169, 169))
    for i, ci in enumerate(HAND_CLASSES):
        for j, cj in enumerate(HAND_CLASSES):
            if j < i:
                m[i][j] = 1.0 - m[j][i]
                continue
            if i == j:
                m[i][j] = 0.5
                continue
            # un combo représentatif de i contre toute la classe j (eval7 gère les conflits de cartes)
            total, acc = 0, 0.0
            for combo in _representatives(ci):
                eval7.xorshift_rand.seed(_seed_from(f"M|{ci}|{cj}|{combo}"))
                e = eval7.py_hand_vs_range_monte_carlo(combo, eval7.HandRange(cj), [], iterations)
                acc += float(e)
                total += 1
            m[i][j] = acc / total
    path.write_text(json.dumps({"label": "[CALCUL] équité préflop HU 169×169, Monte Carlo déterministe eval7",
                                "iterations_per_pair": iterations, "classes": HAND_CLASSES,
                                "matrix": [[round(x, 5) for x in row] for row in m]}), encoding="utf-8")
    return m


if __name__ == "__main__":  # pragma: no cover
    import time

    t = time.time()
    mat = preflop_matrix()
    print("matrice 169×169 prête en %.1f s ; AA vs KK = %.4f ; AKs vs 22 = %.4f" % (
        time.time() - t, mat[class_index("AA")][class_index("KK")], mat[class_index("AKs")][class_index("22")]))

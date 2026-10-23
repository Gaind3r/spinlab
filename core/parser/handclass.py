"""Classe de main du héros, texture du tableau et rang préflop 169 (section 5.3).

Tout est relatif au héros : une paire ou un brelan qui n'est que sur le tableau ne compte pas. Les catégories
« faites » viennent de `eval7.evaluate` / `eval7.handtype` ; les tirages sont comptés à la main (rangs et couleurs).
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Optional, Sequence

import eval7

from core import KNOWLEDGE_DIR
from core.equity.engine import HAND_CLASSES

RANK_CHARS = "23456789TJQKA"
HAND_CLASS_ORDER = ("nothing", "draw", "weak_pair", "mid_pair", "top_pair", "overpair", "two_pair", "set_plus",
                    "straight_plus")
PAIR_CLASSES = ("weak_pair", "mid_pair", "top_pair", "overpair")
_STRAIGHT_PLUS_TYPES = ("Straight", "Flush", "Full House", "Quads", "Straight Flush")
_RANDOM_RANGE = "22+, A2+, K2+, Q2+, J2+, T2+, 92+, 82+, 72+, 62+, 52+, 42+, 32"
PREFLOP_RANK_PATH = KNOWLEDGE_DIR / "preflop_rank_169.json"
PREFLOP_RANK_ITERATIONS = 200_000


# ----------------------------------------------------------------------------------------------------------------
# cartes
# ----------------------------------------------------------------------------------------------------------------
def split_cards(cards: str | Sequence[str]) -> list[str]:
    """`"Kc 5c"` ou `["Kc", "5c"]` → `["Kc", "5c"]` (normalisé `Rs`)."""
    parts = cards.replace(",", " ").split() if isinstance(cards, str) else list(cards)
    out = []
    for p in parts:
        p = p.strip()
        if len(p) != 2 or p[0].upper() not in RANK_CHARS or p[1].lower() not in "shdc":
            raise ValueError(f"carte invalide : {p!r}")
        out.append(p[0].upper() + p[1].lower())
    return out


def rank_of(card: str) -> int:
    """`Kc` → 13, `As` → 14, `2d` → 2."""
    return RANK_CHARS.index(card[0].upper()) + 2


def suit_of(card: str) -> str:
    return card[1].lower()


def _eval(cards: Sequence[str]) -> int:
    return eval7.evaluate([eval7.Card(c) for c in cards])


# ----------------------------------------------------------------------------------------------------------------
# classe de main
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class HandClassInfo:
    cls: str                                  # nothing / draw / weak_pair / … / straight_plus
    pair_rank: Optional[int]                  # rang de la paire (ou du brelan) du héros, 2..14
    kicker_rank: Optional[int]                # carte du héros hors paire (ou meilleure carte si rien)
    redraw: bool                              # paire + tirage couleur ou quinte ouverte
    draw_type: Optional[str]                  # flush_draw / oesd / gutshot / combo
    is_top_pair_good_kicker: bool             # top paire avec kicker ≥ T
    outs: int                                 # approximation entière (tirages seulement)
    handtype: str = ""                        # catégorie eval7 des 7 cartes (information)

    def to_dict(self) -> dict:
        return asdict(self)


def _straight_ranks_present(ranks: set[int]) -> bool:
    """Vrai si l'ensemble de rangs contient une quinte (As haut ou bas)."""
    r = set(ranks)
    if 14 in r:
        r.add(1)
    return any(all(x in r for x in range(lo, lo + 5)) for lo in range(1, 11))


def _straight_outs(hero_ranks: Sequence[int], board_ranks: Sequence[int]) -> int:
    """Nombre de rangs qui complètent une quinte utilisant au moins une carte du héros."""
    present = set(hero_ranks) | set(board_ranks)
    if _straight_ranks_present(present):
        return 0
    outs = 0
    for r in range(2, 15):
        if r in present:
            continue
        combined = present | {r}
        if not _straight_ranks_present(combined):
            continue
        # la quinte doit passer par une carte du héros
        comb = set(combined)
        if 14 in comb:
            comb.add(1)
        hero = set(hero_ranks) | ({1} if 14 in hero_ranks else set())
        for lo in range(1, 11):
            window = set(range(lo, lo + 5))
            if window <= comb and window & hero:
                outs += 1
                break
    return outs


def _flush_draw(hero: Sequence[str], board: Sequence[str]) -> bool:
    """Quatre cartes d'une couleur dont au moins une du héros."""
    counts = Counter(suit_of(c) for c in list(hero) + list(board))
    hero_suits = {suit_of(c) for c in hero}
    return any(n == 4 and s in hero_suits for s, n in counts.items())


def _pocket_class(pair: int, top: int, second: int) -> str:
    if pair > top:
        return "overpair"
    if pair > second:
        return "mid_pair"
    return "weak_pair"


def _hit_class(rank: int, top: int, second: int) -> str:
    if rank == top:
        return "top_pair"
    if rank == second:
        return "mid_pair"
    return "weak_pair"


def classify_hand(hero_cards: str | Sequence[str], board: Sequence[str] | str) -> HandClassInfo:
    """Classe la main du héros sur un tableau de 3 à 5 cartes (voir module)."""
    hero = split_cards(hero_cards)
    board = split_cards(board)
    if len(hero) != 2:
        raise ValueError(f"deux cartes attendues : {hero_cards!r}")
    if not 3 <= len(board) <= 5:
        raise ValueError(f"tableau de 3 à 5 cartes attendu : {board!r}")
    hr = [rank_of(c) for c in hero]
    br = sorted((rank_of(c) for c in board), reverse=True)
    top, second = br[0], br[1]
    pocket = hr[0] == hr[1]
    board_set = set(br)
    hits = sorted({r for r in hr if r in board_set}, reverse=True)
    val = _eval(hero + board)
    handtype = eval7.handtype(val)

    cls: str
    pair_rank: Optional[int] = None
    kicker: Optional[int] = None
    if handtype in _STRAIGHT_PLUS_TYPES:
        plays_board = len(board) == 5 and _eval(board) == val
        cls = "nothing" if plays_board else "straight_plus"
    elif handtype == "Trips":
        trip = [r for r, n in Counter(hr + br).items() if n >= 3][0]
        if trip in hr:
            cls, pair_rank = "set_plus", trip
        else:
            cls = "nothing"                    # brelan sur le tableau
    elif handtype == "Two Pair":
        if pocket:
            cls, pair_rank = _pocket_class(hr[0], top, second), hr[0]
        elif len(hits) == 2:
            cls, pair_rank = "two_pair", hits[0]
        elif len(hits) == 1:
            cls, pair_rank = _hit_class(hits[0], top, second), hits[0]
            kicker = [r for r in hr if r != hits[0]][0]
        else:
            cls = "nothing"                    # deux paires sur le tableau
    elif handtype == "Pair":
        if pocket:
            cls, pair_rank = _pocket_class(hr[0], top, second), hr[0]
        elif hits:
            cls, pair_rank = _hit_class(hits[0], top, second), hits[0]
            kicker = [r for r in hr if r != hits[0]][0]
        else:
            cls = "nothing"                    # paire sur le tableau
    else:
        cls = "nothing"
    if cls == "nothing":
        kicker = max(hr)

    # tirages (une carte à venir au moins)
    draw_type: Optional[str] = None
    outs = 0
    if len(board) < 5 and cls != "straight_plus":
        fd = _flush_draw(hero, board)
        s_outs = _straight_outs(hr, br)
        if fd and s_outs:
            draw_type, outs = "combo", 9 + 3 * s_outs
        elif fd:
            draw_type, outs = "flush_draw", 9
        elif s_outs >= 2:
            draw_type, outs = "oesd", 4 * s_outs
        elif s_outs == 1:
            draw_type, outs = "gutshot", 4
    redraw = cls not in ("nothing", "straight_plus") and draw_type in ("flush_draw", "oesd", "combo")
    if cls == "nothing" and draw_type is not None:
        cls = "draw"
    return HandClassInfo(
        cls=cls, pair_rank=pair_rank, kicker_rank=kicker, redraw=redraw, draw_type=draw_type,
        is_top_pair_good_kicker=(cls == "top_pair" and kicker is not None and kicker >= 10), outs=outs,
        handtype=handtype,
    )


# ----------------------------------------------------------------------------------------------------------------
# texture du tableau
# ----------------------------------------------------------------------------------------------------------------
def _max_ranks_in_window(ranks: set[int]) -> int:
    """Plus grand nombre de rangs distincts du tableau dans une fenêtre de 5 rangs consécutifs (As haut ou bas)."""
    r = set(ranks)
    if 14 in r:
        r.add(1)
    return max(len(r & set(range(lo, lo + 5))) for lo in range(1, 11))


def board_texture(board: Sequence[str] | str, eff_stack_bb: Optional[float] = None) -> dict:
    """Texture d'un tableau de 3 à 5 cartes : couleurs (sur le flop), pairé, quatre à la quinte, hauteur, connexion,
    adversaire cappé (flop As-x ; flop Roi-x sous 10 BB)."""
    cards = split_cards(board)
    if len(cards) < 3:
        return {}
    ranks = sorted((rank_of(c) for c in cards), reverse=True)
    flop = cards[:3]
    flop_max_suit = max(Counter(suit_of(c) for c in flop).values())
    suits = "monotone" if flop_max_suit == 3 else "two_tone" if flop_max_suit == 2 else "rainbow"
    flush_possible = max(Counter(suit_of(c) for c in cards).values()) >= 3
    distinct = set(ranks)
    paired = len(distinct) < len(ranks)
    top = ranks[0]
    height = "high_card" if top >= 12 else "mid" if top >= 9 else "low"
    low_ranks = distinct | ({1} if 14 in distinct else set())
    adjacent = any(r + 1 in low_ranks for r in low_ranks)
    connected = adjacent or _max_ranks_in_window(distinct) >= 3
    flop_top = max(rank_of(c) for c in flop)
    capped = flop_top == 14 or (flop_top == 13 and eff_stack_bb is not None and eff_stack_bb < 10)
    return {
        "suits": suits,
        "flush_possible": flush_possible,
        "paired": paired,
        "straight_four": _max_ranks_in_window(distinct) >= 4,
        "height": height,
        "connected": connected,
        "villain_capped": capped,
        "top_rank": top,
        "second_rank": ranks[1],
        "n_cards": len(cards),
    }


# ----------------------------------------------------------------------------------------------------------------
# rang préflop 1..169 (équité contre une main aléatoire, Monte Carlo déterministe)
# ----------------------------------------------------------------------------------------------------------------
def _seed(key: str) -> int:
    return int(hashlib.sha1(key.encode()).hexdigest()[:8], 16)


def _compute_preflop_ranking(iterations: int = PREFLOP_RANK_ITERATIONS) -> list[dict]:
    rng = eval7.HandRange(_RANDOM_RANGE)
    rows = []
    for idx, cls in enumerate(HAND_CLASSES):
        combo = next(iter(eval7.HandRange(cls)))[0]      # un combo représentatif suffit contre une main aléatoire
        eval7.xorshift_rand.seed(_seed(f"PR169|{cls}"))
        eq = float(eval7.py_hand_vs_range_monte_carlo(combo, rng, [], iterations))
        rows.append({"cls": cls, "equity": round(eq, 5), "_idx": idx})
    rows.sort(key=lambda r: (-r["equity"], r["_idx"]))
    for rank, r in enumerate(rows, 1):
        r["rank"] = rank
        del r["_idx"]
    return rows


@lru_cache(maxsize=1)
def preflop_ranking() -> dict[str, int]:
    """Classe 169 → rang 1..169 ; calculé une fois et mis en cache dans `knowledge/preflop_rank_169.json`."""
    path = Path(PREFLOP_RANK_PATH)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            ranking = data.get("ranking", [])
            if {r["cls"] for r in ranking} == set(HAND_CLASSES):
                return {r["cls"]: int(r["rank"]) for r in ranking}
        except (ValueError, KeyError, TypeError):
            pass
    rows = _compute_preflop_ranking()
    path.parent.mkdir(parents=True, exist_ok=True)
    header = {
        "label": "[CALCUL]",
        "version": "1",
        "date": date.today().isoformat(),
        "source": "équité préflop de chaque classe contre une main aléatoire (tête-à-tête), Monte Carlo déterministe "
                  "eval7 (graine sha1 par classe), un combo représentatif par classe",
        "iterations_per_class": PREFLOP_RANK_ITERATIONS,
    }
    body = ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in rows)
    text = json.dumps(header, ensure_ascii=False, indent=2)[:-2] + ',\n  "ranking": [\n' + body + "\n  ]\n}\n"
    path.write_text(text, encoding="utf-8")
    return {r["cls"]: int(r["rank"]) for r in rows}


def preflop_rank(cls169: str) -> int:
    """Rang 1 (AA) … 169 de la classe préflop (`AKo`, `77`, `T9s`)."""
    return preflop_ranking()[cls169]

"""Ranges adverses par classe de main sur le tableau réel, et équité du héros contre une distribution de classes.

Principe : la population est décrite par une distribution de classes (rien / tirage / petite paire / … / quinte+),
mesurée sur les mains montrées du nœud (6.4) ou tirée des priors ; chaque classe est instanciée en combos concrets sur
le tableau courant (cartes mortes retirées), puis l'équité est calculée exactement (turn/river) ou par échantillon
déterministe (flop)."""
from __future__ import annotations

import hashlib
import itertools
import random
from functools import lru_cache
from typing import Optional, Sequence

import eval7

from core.equity import HAND_CLASSES, class_combos, hand_class
from core.parser.handclass import classify_hand, preflop_ranking

CLASS_ORDER = ["nothing", "draw", "weak_pair", "mid_pair", "top_pair", "overpair", "two_pair", "set_plus", "straight_plus"]
STRONG = {"two_pair", "set_plus", "straight_plus"}
ALL_CARDS = [str(c) for c in eval7.Deck().cards]


def _seed(key: str) -> int:
    return int(hashlib.sha1(key.encode()).hexdigest()[:8], 16)


@lru_cache(maxsize=4096)
def class_combos_on_board(board: tuple[str, ...], dead: tuple[str, ...]) -> dict[str, list[tuple[str, str]]]:
    """Tous les combos possibles groupés par classe sur ce tableau (cartes mortes = héros + tableau)."""
    used = set(board) | set(dead)
    cards = [c for c in ALL_CARDS if c not in used]
    out: dict[str, list[tuple[str, str]]] = {c: [] for c in CLASS_ORDER}
    for a, b in itertools.combinations(cards, 2):
        try:
            cls = classify_hand(f"{a} {b}", list(board)).cls
        except Exception:
            cls = "nothing"
        out.setdefault(cls, []).append((a, b))
    return out


def sample_combos(combos: Sequence[tuple[str, str]], k: int, key: str) -> list[tuple[str, str]]:
    if len(combos) <= k:
        return list(combos)
    rng = random.Random(_seed(key))
    return rng.sample(list(combos), k)


def equity_vs_combos(hero: str, combos: Sequence[tuple[str, str]], board: Sequence[str], max_runouts: int = 120) -> float:
    """Équité moyenne du héros contre une liste de combos sur le tableau (exact au turn/river, échantillon au flop)."""
    if not combos:
        return 0.5
    hc = [eval7.Card(c) for c in hero.split()]
    bc = [eval7.Card(c) for c in board]
    need = 5 - len(bc)
    used = set(hero.split()) | set(board)
    deck_all = [c for c in ALL_CARDS if c not in used]
    total = 0.0
    eq = 0.0
    for a, b in combos:
        vc = [eval7.Card(a), eval7.Card(b)]
        deck = [eval7.Card(c) for c in deck_all if c not in (a, b)]
        if need == 0:
            runouts = [()]
        elif need == 1:
            runouts = [(c,) for c in deck]
        else:
            all_r = list(itertools.combinations(deck, need))
            if len(all_r) > max_runouts:
                rng = random.Random(_seed(f"{hero}|{a}{b}|{''.join(board)}"))
                runouts = rng.sample(all_r, max_runouts)
            else:
                runouts = all_r
        for r in runouts:
            b5 = bc + list(r)
            hv = eval7.evaluate(hc + b5)
            vv = eval7.evaluate(vc + b5)
            eq += 1.0 if hv > vv else 0.5 if hv == vv else 0.0
            total += 1
    return eq / total if total else 0.5


def remap_empty_classes(dist: dict[str, float], groups: dict[str, list]) -> dict[str, float]:
    """Une classe sans combo sur ce tableau (ex. « top paire » quand la carte haute est doublée : Kx = brelan) reporte
    son poids sur la classe plus forte la plus proche qui existe (top_pair → overpair → two_pair → set_plus …) ; les
    classes faibles absentes vont vers la classe plus faible la plus proche."""
    out: dict[str, float] = {}
    for cls, w in dist.items():
        if w <= 0 or cls not in CLASS_ORDER:
            continue
        if groups.get(cls):
            out[cls] = out.get(cls, 0.0) + w
            continue
        i = CLASS_ORDER.index(cls)
        target = None
        for j in range(i + 1, len(CLASS_ORDER)):
            if groups.get(CLASS_ORDER[j]):
                target = CLASS_ORDER[j]
                break
        if target is None:
            for j in range(i - 1, -1, -1):
                if groups.get(CLASS_ORDER[j]):
                    target = CLASS_ORDER[j]
                    break
        if target:
            out[target] = out.get(target, 0.0) + w
    return out


def equity_vs_class_dist(hero: str, board: Sequence[str], dist: dict[str, float], max_per_class: int = 16) -> tuple[float, dict]:
    """Équité du héros contre une distribution de classes {classe: poids}. Rend (équité, détail par classe)."""
    board_t = tuple(board)
    dead = tuple(hero.split())
    groups = class_combos_on_board(board_t, dead)
    dist = remap_empty_classes(dist, groups)
    total_w = sum(dist.values())
    if total_w <= 0:
        return 0.5, {}
    eq = 0.0
    detail = {}
    for cls, w in dist.items():
        combos = groups.get(cls)
        if not combos or w <= 0:
            continue
        e = _equity_vs_class_cached(hero, board_t, cls, max_per_class)
        detail[cls] = {"weight": round(w / total_w, 3), "equity": round(e, 3), "combos_available": len(combos)}
        eq += (w / total_w) * e
    return eq, detail


@lru_cache(maxsize=20000)
def _equity_vs_class_cached(hero: str, board_t: tuple, cls: str, max_per_class: int) -> float:
    groups = class_combos_on_board(board_t, tuple(hero.split()))
    combos = groups.get(cls) or []
    sample = sample_combos(combos, max_per_class, f"{hero}|{''.join(board_t)}|{cls}")
    return equity_vs_combos(hero, sample, list(board_t), max_runouts=60)


# ----------------------------------------------------------------------------------------------------------------
# équité « relative » : la distribution de classes est lue par rapport à la main du héros (fort = devant, paire plus
# faible, tirage, rien), puis instanciée en combos réels du tableau. C'est la lecture des bilans (« 14 fort / 7 top paire
# / 5 petite paire / 6 rien → équité ≈ 25 % ») et elle reste juste sur les tableaux pairés où « top paire » = brelan.
PAIR_CLASSES = ("weak_pair", "mid_pair", "top_pair", "overpair")


@lru_cache(maxsize=4096)
def relative_buckets(board: tuple[str, ...], hero: str) -> dict[str, list[tuple[str, str]]]:
    """Combos du tableau rangés par rapport au héros : ahead (bat le héros maintenant), same (même classe, devant ou
    derrière au kicker), pair_behind, draw, nothing."""
    hc = [eval7.Card(c) for c in hero.split()]
    bc = [eval7.Card(c) for c in board]
    hero_val = eval7.evaluate(hc + bc)
    hero_cls = classify_hand(hero, list(board)).cls
    groups = class_combos_on_board(board, tuple(hero.split()))
    out = {"ahead": [], "same": [], "pair_behind": [], "draw": [], "nothing": []}
    for cls, combos in groups.items():
        for a, b in combos:
            val = eval7.evaluate([eval7.Card(a), eval7.Card(b)] + bc)
            if val > hero_val:
                out["ahead"].append((a, b))
            elif cls == hero_cls:
                out["same"].append((a, b))
            elif cls in PAIR_CLASSES or cls in STRONG:
                out["pair_behind"].append((a, b))
            elif cls == "draw":
                out["draw"].append((a, b))
            else:
                out["nothing"].append((a, b))
    return out


def relative_weights(dist: dict[str, float], hero_cls: str) -> dict[str, float]:
    """Poids des seaux relatifs à partir d'une distribution de classes absolues et de la classe du héros."""
    hi = CLASS_ORDER.index(hero_cls) if hero_cls in CLASS_ORDER else 0
    w = {"ahead": 0.0, "same": 0.0, "pair_behind": 0.0, "draw": 0.0, "nothing": 0.0}
    for cls, x in dist.items():
        if cls not in CLASS_ORDER or x <= 0:
            continue
        ci = CLASS_ORDER.index(cls)
        if ci > hi:
            w["ahead"] += x
        elif ci == hi:
            w["same"] += x
        elif cls == "draw":
            w["draw"] += x
        elif cls == "nothing":
            w["nothing"] += x
        else:
            w["pair_behind"] += x
    return w


@lru_cache(maxsize=20000)
def _equity_vs_bucket(hero: str, board_t: tuple, bucket: str, k: int = 12) -> Optional[float]:
    combos = relative_buckets(board_t, hero).get(bucket) or []
    if not combos:
        return None
    sample = sample_combos(combos, k, f"{hero}|{''.join(board_t)}|{bucket}")
    return equity_vs_combos(hero, sample, list(board_t), max_runouts=60)


def equity_vs_dist_relative(hero: str, board: Sequence[str], dist: dict[str, float], hero_cls: Optional[str] = None) -> tuple[float, dict]:
    """Équité du héros contre une distribution de classes lue relativement à sa main. Un seau vide sur ce tableau
    reporte son poids sur le seau voisin (ahead ↔ same ↔ pair_behind ↔ draw ↔ nothing)."""
    board_t = tuple(board)
    if not hero or len(board_t) < 3:
        return 0.5, {}
    hero_cls = hero_cls or classify_hand(hero, list(board_t)).cls
    w = relative_weights(dist, hero_cls)
    order = ["ahead", "same", "pair_behind", "draw", "nothing"]
    # la part « même classe » se répartit entre combos qui battent le héros et combos battus, selon le tableau réel
    # (ex. deux paires du bas : la plupart des autres deux paires sont devant)
    if w["same"] > 0:
        groups = class_combos_on_board(board_t, tuple(hero.split()))
        buckets = relative_buckets(board_t, hero)
        same_cls = groups.get(hero_cls) or []
        n_same_total = len(same_cls)
        n_same_behind = len(buckets.get("same") or [])
        if n_same_total > 0:
            share_ahead = max(0.0, min(1.0, 1 - n_same_behind / n_same_total))
            w["ahead"] += w["same"] * share_ahead
            w["same"] = w["same"] * (1 - share_ahead)
    eqs = {b: _equity_vs_bucket(hero, board_t, b) for b in order}
    # report des poids des seaux vides
    for i, b in enumerate(order):
        if w[b] > 0 and eqs[b] is None:
            for j in list(range(i + 1, len(order))) + list(range(i - 1, -1, -1)):
                if eqs[order[j]] is not None:
                    w[order[j]] += w[b]
                    w[b] = 0.0
                    break
    tot = sum(w.values())
    if tot <= 0:
        return 0.5, {}
    eq = sum(w[b] * eqs[b] for b in order if eqs[b] is not None and w[b] > 0) / tot
    detail = {b: {"weight": round(w[b] / tot, 3), "equity": round(eqs[b], 3)} for b in order if eqs[b] is not None and w[b] > 0}
    return eq, detail


def dist_from_counts(counts: dict[str, float]) -> dict[str, float]:
    tot = sum(counts.values())
    return {k: v / tot for k, v in counts.items()} if tot else {}


def strong_part(dist: dict[str, float], min_class: str = "top_pair") -> dict[str, float]:
    """Sous-distribution des classes ≥ `min_class` (la partie qui continue face à une relance)."""
    idx = CLASS_ORDER.index(min_class)
    return {c: w for c, w in dist.items() if c in CLASS_ORDER and CLASS_ORDER.index(c) >= idx}


def top_fraction_of_dist(dist: dict[str, float], fraction: float) -> dict[str, float]:
    """Les `fraction` meilleures parts d'une distribution (ordre de force des classes)."""
    if fraction >= 1:
        return dict(dist)
    out: dict[str, float] = {}
    left = fraction
    for cls in reversed(CLASS_ORDER):
        w = dist.get(cls, 0.0)
        if w <= 0:
            continue
        take = min(w, left)
        if take > 0:
            out[cls] = take
            left -= take
        if left <= 1e-9:
            break
    return out


# ----------------------------------------------------------------------------------------------------------------
# préflop : ranges par classement
# ----------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _ranked_classes() -> list[str]:
    rk = preflop_ranking()
    return sorted(HAND_CLASSES, key=lambda c: rk.get(c, 169))


def top_pct_range(fraction: float, ordering: Optional[Sequence[str]] = None) -> dict[str, float]:
    """Range des `fraction` meilleures mains (en combos) : {classe: fréquence 0..1}. Ordre par défaut : équité vs
    main aléatoire (knowledge/preflop_rank_169.json)."""
    order = list(ordering) if ordering else _ranked_classes()
    target = max(0.0, min(1.0, fraction)) * 1326
    out: dict[str, float] = {}
    acc = 0.0
    for cls in order:
        n = class_combos(cls)
        if acc + n <= target:
            out[cls] = 1.0
            acc += n
        elif acc < target:
            out[cls] = (target - acc) / n
            acc = target
        else:
            break
    return out


def freqs_to_rangestring(freqs: dict[str, float]) -> str:
    """{classe: fréquence} → syntaxe eval7 pondérée `0.5(AA,KK),QQ` (poids arrondis au centième, groupés)."""
    groups: dict[float, list[str]] = {}
    for cls, w in freqs.items():
        if w <= 0.005:
            continue
        key = 1.0 if w >= 0.995 else round(w, 2)
        groups.setdefault(key, []).append(cls)
    parts = []
    for w, classes in sorted(groups.items(), reverse=True):
        if w >= 1.0:
            parts.append(",".join(classes))
        else:
            parts.append(f"{w}({','.join(classes)})")
    return ",".join(parts)


def range_to_eval7(freqs: dict[str, float], dead: Sequence[str] = ()) -> Optional[eval7.HandRange]:
    text = freqs_to_rangestring(freqs)
    if not text:
        return None
    try:
        return eval7.HandRange(text)
    except Exception:
        return None


def range_pct(freqs: dict[str, float]) -> float:
    return sum(class_combos(c) * w for c, w in freqs.items()) / 1326.0


@lru_cache(maxsize=1)
def _matrix():
    from core.equity.engine import preflop_matrix, class_index
    return preflop_matrix(), class_index


def equity_vs_freqs(hero: str, freqs: dict[str, float], board: Sequence[str] = (), iterations: int = 20_000) -> float:
    """Équité du héros contre une range pondérée par classe. Préflop : matrice 169 × 169 (instantané, effets de
    blocage ignorés) ; après le flop : énumération/Monte Carlo eval7."""
    if not board:
        m, idx = _matrix()
        hi = idx(hand_class(hero))
        num = den = 0.0
        for cls, w in freqs.items():
            if w <= 0:
                continue
            k = class_combos(cls) * w
            num += k * m[hi][idx(cls)]
            den += k
        return num / den if den else 0.5
    from core.equity.engine import equity_vs_range
    text = freqs_to_rangestring(freqs)
    if not text:
        return 0.5
    return equity_vs_range(hero, text, list(board), iterations=iterations)


# ----------------------------------------------------------------------------------------------------------------
# équité à trois joueurs (sur-call d'un tapis déjà payé) : Monte Carlo déterministe contre deux ranges pondérées
# ----------------------------------------------------------------------------------------------------------------
_EQ3_CACHE: dict = {}


def _sample_combo(rng: random.Random, classes: list, weights: list, dead: set):
    for _ in range(50):
        cls = rng.choices(classes, weights)[0]
        combos = [c for c in eval7.HandRange(cls)]
        combo, _w = rng.choice(combos)
        if combo[0] in dead or combo[1] in dead:
            continue
        return combo
    return None


def equity_vs_two_freqs(hero: str, freqs_a: dict[str, float], freqs_b: dict[str, float], iterations: int = 3000) -> float:
    """Équité préflop du héros contre deux adversaires dont les mains sont tirées de deux ranges pondérées par classe
    (poids = fréquence × combos). Monte Carlo à graine fixe (même entrée → même sortie), mis en cache."""
    key = (hand_class(hero), tuple(sorted((k, round(v, 3)) for k, v in freqs_a.items() if v > 0)),
           tuple(sorted((k, round(v, 3)) for k, v in freqs_b.items() if v > 0)), iterations)
    if key in _EQ3_CACHE:
        return _EQ3_CACHE[key]
    rng = random.Random(int(hashlib.sha1(repr(key).encode()).hexdigest()[:8], 16))
    hero_cards = eval7.HandRange(hero.replace(" ", ""))
    hero_combo = next(iter(hero_cards))[0]
    ca, wa = zip(*[(c, class_combos(c) * w) for c, w in freqs_a.items() if w > 0]) if freqs_a else ((), ())
    cb, wb = zip(*[(c, class_combos(c) * w) for c, w in freqs_b.items() if w > 0]) if freqs_b else ((), ())
    if not ca or not cb:
        return 0.33
    deck_all = eval7.Deck().cards
    wins = 0.0
    done = 0
    while done < iterations:
        dead = {hero_combo[0], hero_combo[1]}
        a = _sample_combo(rng, list(ca), list(wa), dead)
        if a is None:
            continue
        dead |= {a[0], a[1]}
        b = _sample_combo(rng, list(cb), list(wb), dead)
        if b is None:
            continue
        dead |= {b[0], b[1]}
        deck = [c for c in deck_all if c not in dead]
        board = rng.sample(deck, 5)
        vals = [eval7.evaluate(list(hero_combo) + board), eval7.evaluate(list(a) + board), eval7.evaluate(list(b) + board)]
        m = max(vals)
        ws = [i for i, v in enumerate(vals) if v == m]
        if 0 in ws:
            wins += 1.0 / len(ws)
        done += 1
    res = wins / iterations
    _EQ3_CACHE[key] = res
    return res

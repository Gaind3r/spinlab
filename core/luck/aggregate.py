"""Agrégats de chance et de niveau : CEV par partie, victoires attendues, mérité (trois modes), chance des
multiplicateurs, chance des cartes reçues, chance des tapis, fourchettes bootstrap, zones et positions."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterable, Optional, Sequence

import eval7

from core.equity import HAND_CLASSES, class_combos, hand_class
from core.luck.cev import METHODS, HandLuck, hand_luck
from core.luck.stakes import StakeTables, breakeven, load_stakes
from core.models import Hand, Tournament

START_CHIPS = 500
TOTAL_CHIPS = 1500

# ----------------------------------------------------------------------------------------------------------------
# classification des mains (zones, positions)
# ----------------------------------------------------------------------------------------------------------------
def position_of_hero(hand: Hand) -> str:
    """BTN / SB HU / BB HU / SB 3J / BB 3J."""
    pos = hand.hero_player.position
    if hand.heads_up:
        return f"{pos} HU"
    return "BTN" if pos == "BTN" else f"{pos} 3J"


def preflop_was_limped(hand: Hand) -> bool:
    """Pot limpé : aucune relance préflop et au moins un call volontaire (limp) avant le flop."""
    pre = [a for a in hand.actions if a.street == "preflop" and a.voluntary]
    return not any(a.type == "raise" for a in pre) and any(a.type == "call" for a in pre)


def zone_of_hand(hand: Hand) -> str:
    """HU préflop / 3J préflop / HU postflop / 3J postflop / limpé.

    La zone est la rue où le pot s'est décidé (dernière action volontaire) : un tapis préflop suivi d'un tirage reste
    « préflop ». « limpé » = pot vu au flop sans relance préflop. Les cinq zones somment exactement au CEV."""
    hu = "HU" if hand.heads_up else "3J"
    if hand.hero_player.folded_street == "preflop" or hand.last_action_street() == "preflop":
        return f"{hu} préflop"
    if preflop_was_limped(hand):
        return "limpé"
    return f"{hu} postflop"


# ----------------------------------------------------------------------------------------------------------------
# chance des cartes reçues
# ----------------------------------------------------------------------------------------------------------------
_RANDOM_EQ: dict[str, float] = {}
_ALL_HANDS = eval7.HandRange(",".join(HAND_CLASSES))


def equity_vs_random(cls: str) -> float:
    """Équité préflop d'une classe contre une main aléatoire (Monte Carlo déterministe, calculé une fois)."""
    if not _RANDOM_EQ:
        for c in HAND_CLASSES:
            combo = next(iter(eval7.HandRange(c)))[0]
            eval7.xorshift_rand.seed(12345)
            _RANDOM_EQ[c] = float(eval7.py_hand_vs_range_monte_carlo(combo, _ALL_HANDS, [], 40_000))
    return _RANDOM_EQ[cls]


def hand_decile(cls: str) -> int:
    """Tranche de 10 % de la force de la main (1 = meilleures 10 % des combos, 10 = pires)."""
    order = sorted(HAND_CLASSES, key=lambda c: -equity_vs_random(c))
    cum = 0
    total = 1326
    for c in order:
        cum += class_combos(c)
        if c == cls:
            return min(10, max(1, math.ceil(cum / total * 10)))
    return 10


@dataclass
class CardLuckModel:
    """EV moyenne (jetons, chance des tapis retirée) par (nombre de joueurs, décile de main), sur la base."""
    means: dict[tuple[int, int], float]
    overall: dict[int, float]
    counts: dict[tuple[int, int], int]
    n_hands: int

    def luck_of(self, hand: Hand) -> float:
        if not hand.hero_cards:
            return 0.0
        key = (min(hand.n_players, 3), hand_decile(hand_class(hand.hero_cards)))
        if key not in self.means:
            return 0.0
        return self.means[key] - self.overall.get(key[0], 0.0)


def card_luck_model(hands: Iterable[tuple[Hand, float]]) -> CardLuckModel:
    """`hands` : couples (main, jetons chance des tapis retirée)."""
    sums: dict[tuple[int, int], float] = {}
    counts: dict[tuple[int, int], int] = {}
    tot: dict[int, float] = {}
    totn: dict[int, int] = {}
    n = 0
    for hand, chips in hands:
        if not hand.hero_cards:
            continue
        key = (min(hand.n_players, 3), hand_decile(hand_class(hand.hero_cards)))
        sums[key] = sums.get(key, 0.0) + chips
        counts[key] = counts.get(key, 0) + 1
        tot[key[0]] = tot.get(key[0], 0.0) + chips
        totn[key[0]] = totn.get(key[0], 0) + 1
        n += 1
    means = {k: sums[k] / counts[k] for k in sums}
    overall = {k: tot[k] / totn[k] for k in tot}
    return CardLuckModel(means=means, overall=overall, counts=counts, n_hands=n)


# ----------------------------------------------------------------------------------------------------------------
# résultats par partie
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class TournamentResult:
    tournament: Tournament
    chips_real: int
    luck: dict[str, float]                       # méthode → jetons de chance des tapis
    allins: dict[str, list[HandLuck]]            # méthode → tapis de la partie
    card_luck_chips: float = 0.0
    zones: dict[str, dict[str, float]] = field(default_factory=dict)      # méthode → zone → jetons
    positions: dict[str, dict[str, float]] = field(default_factory=dict)  # méthode → position → jetons
    hand_luck: dict[str, list[float]] = field(default_factory=dict)       # méthode → chance par main

    @property
    def id(self) -> int:
        return self.tournament.id

    @property
    def stake(self) -> float:
        return self.tournament.stake

    @property
    def started_at(self) -> datetime:
        return self.tournament.started_at

    def cev(self, method: str = "hero_called") -> float:
        return self.chips_real - self.luck[method]

    def cev_corrected(self, method: str = "hero_called") -> float:
        return self.cev(method) - self.card_luck_chips

    def p_win(self, method: str = "hero_called", corrected: bool = False, clip: bool = True) -> float:
        """P(victoire) = (500 + CEV) / 1500, bornée [0, 1] (spec). `clip=False` reproduit le bilan 8 (non borné)."""
        c = self.cev_corrected(method) if corrected else self.cev(method)
        p = (START_CHIPS + c) / TOTAL_CHIPS
        return min(1.0, max(0.0, p)) if clip else p

    @property
    def result_eur(self) -> float:
        return self.tournament.hero_result_eur

    @property
    def won(self) -> bool:
        return self.tournament.hero_place == 1


def tournament_results(tournaments: Sequence[Tournament], methods: Sequence[str] = METHODS,
                       card_model: Optional[CardLuckModel] = None) -> list[TournamentResult]:
    out: list[TournamentResult] = []
    for t in tournaments:
        if t.ignored:
            continue
        luck = {m: 0.0 for m in methods}
        allins = {m: [] for m in methods}
        zones = {m: {} for m in methods}
        positions = {m: {} for m in methods}
        per_hand = {m: [] for m in methods}
        chips_real = t.hero_result_chips
        for h in t.hands:
            z = zone_of_hand(h)
            p = position_of_hero(h)
            for m in methods:
                hl = hand_luck(h, m)
                if hl.allin:
                    allins[m].append(hl)
                luck[m] += hl.luck
                per_hand[m].append(hl.luck)
                adj = h.hero_result - hl.luck
                zones[m][z] = zones[m].get(z, 0.0) + adj
                positions[m][p] = positions[m].get(p, 0.0) + adj
        # partie coupée comptée comme défaite : les jetons restants sont perdus
        if t.counted and not t.has_summary and not t.hero_eliminated_in_file and t.treat_as == "loss":
            chips_real = -START_CHIPS
        r = TournamentResult(tournament=t, chips_real=chips_real, luck=luck, allins=allins, zones=zones,
                             positions=positions, hand_luck=per_hand)
        if card_model is not None:
            r.card_luck_chips = sum(card_model.luck_of(h) for h in t.hands)
        out.append(r)
    return out


# ----------------------------------------------------------------------------------------------------------------
# fourchettes
# ----------------------------------------------------------------------------------------------------------------
def bootstrap_ci(values: Sequence[float], n_boot: int = 10_000, level: float = 0.95, seed: int = 7) -> tuple[float, float, float]:
    """(moyenne, borne basse, borne haute) par bootstrap ; normale en secours si n < 30."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0.0
    mean = sum(values) / n
    if n < 30:
        sd = math.sqrt(sum((v - mean) ** 2 for v in values) / max(1, n - 1))
        half = 1.96 * sd / math.sqrt(n)
        return mean, mean - half, mean + half
    rng = random.Random(seed)
    means = []
    vals = list(values)
    for _ in range(n_boot):
        s = 0.0
        for _ in range(n):
            s += vals[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    lo = means[int((1 - level) / 2 * n_boot)]
    hi = means[min(n_boot - 1, int((1 + level) / 2 * n_boot))]
    return mean, lo, hi


def normal_ci(values: Sequence[float]) -> tuple[float, float, float, float]:
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0.0, 0.0
    mean = sum(values) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / max(1, n - 1))
    half = 1.96 * sd / math.sqrt(n)
    return mean, mean - half, mean + half, sd


def prob_above(values: Sequence[float], threshold: float) -> float:
    """P(niveau réel > seuil) sous l'approximation normale de la moyenne."""
    mean, _, _, sd = normal_ci(values)
    n = len(values)
    if n < 2 or sd == 0:
        return 1.0 if mean > threshold else 0.0
    z = (mean - threshold) / (sd / math.sqrt(n))
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


# ----------------------------------------------------------------------------------------------------------------
# synthèse d'un ensemble de parties
# ----------------------------------------------------------------------------------------------------------------
LANDMARKS = [
    (300, "rien"), (500, "début"), (1000, "tendance (±27)"), (2000, "palier de stable (±19)"),
    (3000, "verdict provisoire (±15)"), (7000, "distingue +40 de +50"),
]


def summarize(results: Sequence[TournamentResult], method: str = "hero_called", w_mode: str = "places",
              tables: Optional[StakeTables] = None, n_boot: int = 2000, clip_p: bool = True) -> dict:
    """Bilan chiffré d'un ensemble de parties comptées : CEV (brut, corrigé), fourchettes 95 %, victoires,
    euros (réel, mérité, multiplicateurs, cartes, tapis), zones, positions, tapis gagnés/attendus."""
    tables = tables or load_stakes()
    rs = [r for r in results if r.tournament.counted]
    n = len(rs)
    if n == 0:
        return {"games": 0}
    cevs = [r.cev(method) for r in rs]
    cevs_corr = [r.cev_corrected(method) for r in rs]
    mean, lo, hi = bootstrap_ci(cevs, n_boot=n_boot)
    mean_c, lo_c, hi_c = bootstrap_ci(cevs_corr, n_boot=n_boot)
    real_eur = sum(r.result_eur for r in rs)
    wins = sum(1 for r in rs if r.won)
    exp_wins = sum(r.p_win(method, clip=clip_p) for r in rs)
    exp_wins_corr = sum(r.p_win(method, corrected=True, clip=clip_p) for r in rs)
    # euros mérités, par partie (la cave peut varier)
    merit = merit_corr = mult_luck = mult_x2 = mult_x4 = cards_eur = 0.0
    for r in rs:
        stake = r.stake
        w1, w2, w3 = tables.W(w_mode, stake)
        for corrected, acc in ((False, "m"), (True, "c")):
            p = r.p_win(method, corrected=corrected, clip=clip_p)
            if w_mode == "places":
                p2 = p3 = (1 - p) / 2
                val = stake * (p * w1 + p2 * w2 + p3 * w3 - 1)
            else:
                val = stake * (p * w1 - 1)
            if corrected:
                merit_corr += val
            else:
                merit += val
        t = r.tournament
        mult = t.multiplier or 0.0
        if t.hero_place == 1 and mult:
            gain = t.hero_won_eur - w1 * stake
            mult_luck += gain
            if mult <= 2:
                mult_x2 += gain
            else:
                mult_x4 += gain
        elif w_mode == "places" and t.hero_place in (2, 3) and mult:
            w = w2 if t.hero_place == 2 else w3
            gain = t.hero_won_eur - w * stake
            mult_luck += gain
        cards_eur += (r.card_luck_chips / TOTAL_CHIPS) * w1 * stake
    allin_luck_eur = real_eur - merit_corr - mult_luck - cards_eur
    # tapis
    n_allin = sum(len(r.allins[method]) for r in rs)
    allin_won = sum(hl.won or 0.0 for r in rs for hl in r.allins[method])
    allin_exp = sum(hl.equity or 0.0 for r in rs for hl in r.allins[method])
    zones: dict[str, float] = {}
    positions: dict[str, float] = {}
    for r in rs:
        for z, v in r.zones[method].items():
            zones[z] = zones.get(z, 0.0) + v
        for p, v in r.positions[method].items():
            positions[p] = positions.get(p, 0.0) + v
    _, _, _, sd = normal_ci(cevs)
    return {
        "games": n,
        "method": method,
        "w_mode": w_mode,
        "cev": round(mean, 2), "cev_ci95": [round(lo, 1), round(hi, 1)],
        "cev_corrected": round(mean_c, 2), "cev_corrected_ci95": [round(lo_c, 1), round(hi_c, 1)],
        "cev_sd": round(sd, 1),
        "p_above_38": round(prob_above(cevs_corr, 38.0), 3),
        "p_above_55": round(prob_above(cevs_corr, 55.0), 3),
        "card_luck_per_game": round(mean - mean_c, 2),
        "real_eur": round(real_eur, 2),
        "merit_eur": round(merit, 2),
        "merit_corrected_eur": round(merit_corr, 2),
        "multiplier_luck_eur": round(mult_luck, 2),
        "multiplier_luck_x2_eur": round(mult_x2, 2),
        "multiplier_luck_x4plus_eur": round(mult_x4, 2),
        "cards_luck_eur": round(cards_eur, 2),
        "allin_luck_eur": round(allin_luck_eur, 2),
        "wins": wins, "expected_wins": round(exp_wins, 2), "expected_wins_corrected": round(exp_wins_corr, 2),
        "allins": n_allin, "allins_won": round(allin_won, 1), "allins_expected": round(allin_exp, 1),
        "zones": {k: round(v / n, 2) for k, v in zones.items()},
        "positions": {k: round(v / n, 2) for k, v in positions.items()},
        "breakeven": {m: round(breakeven(m, 2.0, tables), 2) for m in ("pool", "places", "winner")},
        "landmarks": LANDMARKS,
    }

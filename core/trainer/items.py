"""Items d'entraînement (§7.4 « Entraîneur », §3.9 cursus) : dataclass `TrainingItem` et générateurs.

Sources d'items : `preflop` (drills générés depuis les grilles Nash / RangeMyHand), `mistake` (mes erreurs, depuis un
verdict), `population` (fréquences mesurées), `manual`. Chaque item porte la **source de sa réponse** (« Nash HU calculé »,
« RangeMyHand CC BY 4.0 », « population n = 120 », « ta main du 21/10 ») et **l'hypothèse d'adversaire** dont elle dépend.

Imports défensifs : `core.equity` et `core.nash` sont écrits par d'autres agents ; si l'un manque, un secours documenté
(`RankBackend`, rang 169 par équité contre une main aléatoire + pourcentages de la table §3.3) prend le relais pour
que les tests et la génération tournent. Les EV sont en BB, convention §6.5 : **jeter = 0**.
"""
from __future__ import annotations

import json
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Sequence

# ----------------------------------------------------------------------------------------------------------------
# imports défensifs
# ----------------------------------------------------------------------------------------------------------------
RANKS = "AKQJT98765432"
SUITS_UTF = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}


def _local_hand_classes() -> list[str]:
    out = []
    for i, a in enumerate(RANKS):
        for j, b in enumerate(RANKS):
            if i == j:
                out.append(a + a)
            elif i < j:
                out.append(a + b + "s")
            else:
                out.append(b + a + "o")
    return out


def _local_class_combos(cls: str) -> int:
    if len(cls) == 2:
        return 6
    return 4 if cls.endswith("s") else 12


def _local_hand_class(cards) -> str:
    txt = cards if isinstance(cards, str) else " ".join(cards)
    toks = txt.replace(",", " ").split()
    if len(toks) == 1 and len(toks[0]) == 4:
        toks = [toks[0][:2], toks[0][2:]]
    r1, s1, r2, s2 = toks[0][0].upper(), toks[0][1].lower(), toks[1][0].upper(), toks[1][1].lower()
    if r1 == r2:
        return r1 + r2
    if RANKS.index(r1) > RANKS.index(r2):
        r1, r2 = r2, r1
    return r1 + r2 + ("s" if s1 == s2 else "o")


try:  # pragma: no cover - dépend de l'environnement
    from core.equity import HAND_CLASSES, class_combos, hand_class  # type: ignore
except Exception:  # ImportError ou cache manquant
    HAND_CLASSES = _local_hand_classes()
    class_combos = _local_class_combos
    hand_class = _local_hand_class

try:  # pragma: no cover
    import core.nash as _nash  # type: ignore
except Exception:
    _nash = None

try:
    from core import KNOWLEDGE_DIR
except Exception:  # pragma: no cover
    KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "knowledge"

TOTAL_COMBOS = sum(class_combos(c) for c in HAND_CLASSES)

# ----------------------------------------------------------------------------------------------------------------
# vocabulaire
# ----------------------------------------------------------------------------------------------------------------
SOURCES = ("preflop", "mistake", "population", "manual")
CATEGORIES = ("preflop_auto", "hu_preflop", "hu_postflop", "bvb_3way", "exploit")   # cursus §3.9, niveaux 1 à 5
CATEGORY_LEVEL = {c: i + 1 for i, c in enumerate(CATEGORIES)}
MODES = ("normal", "rng", "population", "predecision")
DEPTH_BANDS = ("≤7", "8–12", "13–17", "18–25")

OPTION_FR = {
    "fold": "jeter", "shove": "faire tapis", "call": "payer", "check": "checker", "limp": "limper",
    "minraise": "relancer 2 BB", "raise": "relancer", "iso3": "relancer 3 BB (iso)", "iso": "iso-relancer",
    "iso_shove": "iso à tapis", "3bet": "sur-relancer", "3bet_shove": "sur-relancer à tapis", "complete": "compléter",
    "bet": "miser", "bet_small": "miser petit (≈ ⅓ pot)", "bet_medium": "miser moyen (≈ ⅔ pot)",
    "bet_big": "miser gros (≈ pot)", "checkraise": "check-relancer", "donk": "donk-miser",
}
POSITION_FR = {"SB": "petite blinde", "BB": "grosse blinde", "BTN": "bouton"}
VILLAIN_FR = {"rec": "récréatif", "reg": "régulier", "unknown": "inconnu (traité en récréatif)",
              "equilibrium": "à l'équilibre (Nash)", "population": "population mesurée"}
STREET_FR = {"preflop": "préflop", "flop": "flop", "turn": "turn", "river": "river"}
FACING_FR = {"nothing": "personne n'a parlé", "limp": "limp adverse", "minraise": "min-raise 2 BB adverse",
             "raise": "relance adverse", "3bet": "sur-relance adverse", "shove": "tapis adverse", "bet": "mise adverse",
             "raise_postflop": "relance adverse", "checkraise": "check-raise adverse", "donk": "donk-bet adverse"}

MIXED_LOW, MIXED_HIGH = 0.2, 0.8          # nœud mixte → mode RNG (§7.4)
SYMBOLIC_EV_FALLBACK_BB = 0.5             # EV symbolique quand aucun moteur d'EV n'est disponible (documenté)
REC_SHOVE_TIGHTER_FACTOR = 0.85           # prior « recs poussent plus serré que Nash » (knowledge/priors.yaml)
FOLD_TO_ISO_PRIOR = 0.26                  # [JOUEUR] bilan 8 (knowledge/priors.yaml)
OOP_REALISATION = 0.85                    # §6.5 : check hors position = 0,85 × équité × pot
ISO_SIZE_BB = 3.0
BTN_OPEN_25BB_FALLBACK = "22+, A2s+, K4s+, Q6s+, J7s+, T7s+, 97s+, 86s+, 75s+, 65s, A2o+, K8o+, Q9o+, J9o+, T9o"

LABEL_NASH_HU = "Nash HU calculé (knowledge/nash_hu.json)"
LABEL_RMH = "RangeMyHand Nash push/fold ranges (www.rangemyhand.com), CC BY 4.0"
LABEL_CALLS3 = "calls à 3 calculés (knowledge/nash_calls3.json, point fixe SpinLab)"
LABEL_R3 = "grille R3 (garde-fou §3.5, [JOUEUR])"
LABEL_LIMP_SHOVE = "repère prudent « tapis sur limp » (§6.3, [NASH + CALCUL])"
LABEL_OPEN = "liste d'ouverture GTO Gecko 25 BB (§3.2, [SOLVEUR])"
LABEL_ISO = "approximation SpinLab : fold à l'iso 26 % [JOUEUR], réalisation d'équité 85 % hors position"
LABEL_FALLBACK = "secours : rang 169 par équité + pourcentages §3.3 (core.nash indisponible)"


def now_iso(now: Optional[datetime | str] = None) -> str:
    if isinstance(now, str):
        return now
    d = now or datetime.now(timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.isoformat(timespec="seconds")


def depth_band(eff_bb: float) -> str:
    """≤7 / 8–12 / 13–17 / 18–25 (seuils de core/parser/spots.py : 7,5 / 12,5 / 17,5)."""
    if eff_bb < 7.5:
        return DEPTH_BANDS[0]
    if eff_bb < 12.5:
        return DEPTH_BANDS[1]
    if eff_bb < 17.5:
        return DEPTH_BANDS[2]
    return DEPTH_BANDS[3]


def make_node_key(street: str, players: int, position: str, facing: str, band: str, size_band: Optional[str]) -> str:
    """Même format que core/parser/spots.py : street|players|position|facing|band|size."""
    return f"{street}|{players}|{position}|{facing}|{band}|{size_band or '-'}"


def fmt_bb(x: float) -> str:
    s = f"{x:.1f}".replace(".", ",")
    return s[:-2] if s.endswith(",0") else s


def cards_from_class(cls: str, rng: Optional[random.Random] = None) -> tuple[str, str]:
    """Deux cartes concrètes d'une classe : (« A♠ 5♦ », « As 5d »)."""
    rng = rng or random.Random()
    suits = list("shdc")
    r1, r2 = cls[0], cls[1]
    if len(cls) == 2:
        s1, s2 = rng.sample(suits, 2)
    elif cls.endswith("s"):
        s1 = s2 = rng.choice(suits)
    else:
        s1, s2 = rng.sample(suits, 2)
    ascii_ = f"{r1}{s1} {r2}{s2}"
    utf = f"{r1}{SUITS_UTF[s1]} {r2}{SUITS_UTF[s2]}"
    return utf, ascii_


def cards_utf(ascii_cards: Optional[str]) -> Optional[str]:
    if not ascii_cards:
        return ascii_cards
    out = []
    if isinstance(ascii_cards, (list, tuple)):
        ascii_cards = " ".join(str(c) for c in ascii_cards)
    for tok in str(ascii_cards).replace(",", " ").split():
        if len(tok) >= 2 and tok[-1].lower() in SUITS_UTF:
            out.append(tok[:-1].upper() + SUITS_UTF[tok[-1].lower()])
        else:
            out.append(tok)
    return " ".join(out)


# ----------------------------------------------------------------------------------------------------------------
# notation de ranges (« 22+, A2s+, K8o+, T9o »)
# ----------------------------------------------------------------------------------------------------------------
def range_classes(text: Optional[str]) -> set[str]:
    """Classes 169 d'une range en notation courte. Gère `XX+`, `XYs+`, `XYo+`, `XY+` (s et o), `XYs-XZs`, entrées
    simples ; les annotations entre parenthèses sont ignorées."""
    out: set[str] = set()
    if not text:
        return out
    for tok in text.split(","):
        tok = tok.split("(")[0].strip()
        if not tok:
            continue
        if "-" in tok:
            a, b = [t.strip() for t in tok.split("-", 1)]
            if len(a) == 2 and a[0] == a[1]:
                lo, hi = sorted((RANKS.index(a[0]), RANKS.index(b[0])))
                out.update(RANKS[i] * 2 for i in range(lo, hi + 1))
            else:
                hi_card, suf = a[0], a[2:] if len(a) > 2 else ""
                lo, hi = sorted((RANKS.index(a[1]), RANKS.index(b[1])))
                for i in range(lo, hi + 1):
                    for s in (suf,) if suf else ("s", "o"):
                        out.add(hi_card + RANKS[i] + s)
            continue
        plus = tok.endswith("+")
        tok = tok.rstrip("+")
        if len(tok) == 2 and tok[0] == tok[1]:
            idx = RANKS.index(tok[0])
            out.update(RANKS[i] * 2 for i in range(0, idx + 1)) if plus else out.add(tok)
            continue
        hi_card, lo_card = tok[0], tok[1]
        suf = tok[2:] if len(tok) > 2 else ""
        suffixes = (suf,) if suf else ("s", "o")
        hi_i, lo_i = RANKS.index(hi_card), RANKS.index(lo_card)
        if hi_i > lo_i:
            hi_i, lo_i = lo_i, hi_i
            hi_card = RANKS[hi_i]
        lows = range(hi_i + 1, lo_i + 1) if plus else (lo_i,)
        for i in lows:
            for s in suffixes:
                out.add(hi_card + RANKS[i] + s)
    return out


# ----------------------------------------------------------------------------------------------------------------
# classement 169 (secours et approximations : équité contre une main aléatoire)
# ----------------------------------------------------------------------------------------------------------------
class HandRanking:
    """Rang 1..169 et équité contre une main aléatoire (knowledge/preflop_rank_169.json, [CALCUL]) ; à défaut, formule
    de Chen (approximation documentée) et équité linéaire 0,66 → 0,32."""

    def __init__(self, path: Optional[Path] = None):
        self.source = "knowledge/preflop_rank_169.json [CALCUL]"
        self.equity: dict[str, float] = {}
        p = path or (KNOWLEDGE_DIR / "preflop_rank_169.json")
        order: list[str] = []
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
            for row in sorted(data["ranking"], key=lambda r: r["rank"]):
                order.append(row["cls"])
                self.equity[row["cls"]] = float(row["equity"])
        except Exception:
            self.source = "formule de Chen (secours, approximation)"
            order = sorted(HAND_CLASSES, key=lambda c: -self._chen(c))
            for k, c in enumerate(order):
                self.equity[c] = 0.66 - 0.34 * k / 168
        self.rank = {c: k + 1 for k, c in enumerate(order)}
        acc = 0
        self.share: dict[str, float] = {}
        for c in order:
            acc += class_combos(c)
            self.share[c] = acc / TOTAL_COMBOS
        self.order = order

    @staticmethod
    def _chen(cls: str) -> float:
        val = {"A": 10, "K": 8, "Q": 7, "J": 6, "T": 5}
        v1 = val.get(cls[0], int(cls[0]) / 2)
        v2 = val.get(cls[1], int(cls[1]) / 2)
        if len(cls) == 2:
            return max(5, v1 * 2)
        score = v1 + (2 if cls.endswith("s") else 0)
        gap = RANKS.index(cls[1]) - RANKS.index(cls[0]) - 1
        score -= {0: 0, 1: 1, 2: 2, 3: 4}.get(gap, 5)
        if gap <= 1 and RANKS.index(cls[0]) >= RANKS.index("Q"):
            score += 1
        return score

    def top_share(self, pct: float) -> set[str]:
        """Classes dont la part cumulée de combos (par rang) est ≤ pct (0..1)."""
        return {c for c in self.order if self.share[c] <= pct + 1e-9}


_RANKING: Optional[HandRanking] = None


def ranking() -> HandRanking:
    global _RANKING
    if _RANKING is None:
        _RANKING = HandRanking()
    return _RANKING


# ----------------------------------------------------------------------------------------------------------------
# façade Nash
# ----------------------------------------------------------------------------------------------------------------
class NashBackend:
    """Façade sur `core.nash`. Fréquences 0..1 par classe ; EV en BB (jeter = 0). Chaque méthode d'EV rend None quand le
    moteur n'est pas disponible : les générateurs retombent alors sur une approximation documentée."""

    name = "core.nash"
    label_hu = LABEL_NASH_HU
    label_btn = LABEL_RMH
    label_calls3 = LABEL_CALLS3

    def __init__(self, module=None):
        self.m = module if module is not None else _nash
        if self.m is None:
            raise ImportError("core.nash indisponible")
        self.label_btn = getattr(self.m, "ATTRIBUTION", LABEL_RMH)
        self._vec_cache: dict = {}

    @property
    def available(self) -> bool:
        return True

    # fréquences --------------------------------------------------------------------------------------------
    def hu_push_freq(self, cls: str, S: float) -> float:
        return float(self.m.hu_push_freq(cls, S))

    def hu_call_freq(self, cls: str, S: float) -> float:
        return float(self.m.hu_call_freq(cls, S))

    def btn_push_freq(self, cls: str, S: float) -> tuple[float, str]:
        fn = getattr(self.m, "btn_push_freq_any", None)
        if fn is not None:
            f, label = fn(cls, S)
            return float(f), (self.label_btn if "secours" not in str(label).lower() else str(label))
        return float(self.m.btn_push_freq(cls, S)), self.label_btn

    def sb_call_vs_btn_shove(self, cls: str, S: float) -> float:
        return float(self.m.sb_call_vs_btn_shove(cls, S))

    def bb_call_vs_btn_shove(self, cls: str, S: float) -> float:
        return float(self.m.bb_call_vs_btn_shove(cls, S))

    def r3_call_range(self, villain_bb: float) -> Optional[str]:
        return self.m.r3_call_range(villain_bb)

    def btn_open_range(self, S: float) -> tuple[str, str]:
        try:
            block = self.m.target_frequencies("btn_open", max(S, 20.0))
            if block and block.get("range_raise"):
                return block["range_raise"], f"{block.get('source', LABEL_OPEN)} {block.get('label', '')}".strip()
        except Exception:
            pass
        return BTN_OPEN_25BB_FALLBACK, LABEL_OPEN

    # vecteurs 169 -------------------------------------------------------------------------------------------
    def _vector(self, kind: str, S: float) -> list[float]:
        key = (kind, round(float(S), 2))
        if key not in self._vec_cache:
            fn = {"btn_push": self.m.btn_push_freq, "sb_call": self.m.sb_call_vs_btn_shove,
                  "bb_call": self.m.bb_call_vs_btn_shove}[kind]
            self._vec_cache[key] = [float(fn(c, S)) for c in HAND_CLASSES]
        return self._vec_cache[key]

    def hu_ranges(self, S: float) -> tuple[dict, dict]:
        eq = self.m.nash_hu(S)
        return eq["push"], eq["call"]

    def tight_push_vector(self, S: float, factor: float = REC_SHOVE_TIGHTER_FACTOR) -> Optional[list[float]]:
        """Range de tapis « récréatif » : les meilleures mains (par EV de tapis Nash) jusqu'à factor × % Nash."""
        try:
            target = factor * self.m.hu_push_pct(S) / 100.0 * TOTAL_COMBOS
            v = [0.0] * len(HAND_CLASSES)
            acc = 0.0
            idx = {c: i for i, c in enumerate(HAND_CLASSES)}
            for cls in self.m.push_ranking(S):
                n = class_combos(cls)
                if acc + n <= target:
                    v[idx[cls]] = 1.0
                    acc += n
                else:
                    v[idx[cls]] = max(0.0, (target - acc) / n)
                    break
            return v
        except Exception:
            return None

    # EV ------------------------------------------------------------------------------------------------------
    def ev_push_hu(self, cls: str, S: float) -> Optional[float]:
        try:
            _, call = self.hu_ranges(S)
            return float(self.m.ev_push(cls, S, call))
        except Exception:
            return None

    def ev_call_hu(self, cls: str, S: float, push_range=None) -> Optional[float]:
        try:
            if push_range is None:
                push_range, _ = self.hu_ranges(S)
            return float(self.m.ev_call(cls, S, push_range))
        except Exception:
            return None

    def equity_vs_vector(self, cls: str, S: float, vec: Sequence[float]) -> Optional[tuple[float, float]]:
        """(équité contre la range quand elle est jouée, probabilité qu'elle le soit) avec retrait de cartes."""
        try:
            fn = getattr(self.m, "equity_vs_call_range")
            import numpy as np  # noqa: WPS433
            eq, p = fn(cls, S, np.asarray(vec, dtype=float))
            return float(eq), float(p)
        except Exception:
            return None

    def ev_push_btn(self, cls: str, S: float) -> Optional[float]:
        """Approximation documentée (pas d'`ev_push` à 3 dans core.nash) : adversaires traités l'un après l'autre,
        équités tête-à-tête, sans sur-call de la BB, tapis égaux S. SB paie (BB couchée, 1 BB mort) : pot 2S + 1 ;
        BB paie seule (SB couchée, 0,5 BB mort) : pot 2S + 0,5 ; les deux couchent : +1,5 BB. Jeter = 0."""
        try:
            sb = self.equity_vs_vector(cls, S, self._vector("sb_call", S))
            bb = self.equity_vs_vector(cls, S, self._vector("bb_call", S))
            if sb is None or bb is None:
                return None
            (eq_sb, p_sb), (eq_bb, p_bb) = sb, bb
            when_sb_folds = p_bb * (eq_bb * (2 * S + 0.5) - S) + (1 - p_bb) * 1.5
            return p_sb * (eq_sb * (2 * S + 1) - S) + (1 - p_sb) * when_sb_folds
        except Exception:
            return None

    def ev_call_vs_btn(self, cls: str, S: float, position: str) -> Optional[float]:
        """EV du call face au tapis du bouton (grille RangeMyHand), équité HU avec retrait de cartes. SB : la BB couche
        (son 1 BB est mort) → eq × (2S + 1) − (S − 0,5) ; BB seule → eq × (2S + 0,5) − (S − 1). Sur-call ignoré."""
        got = self.equity_vs_vector(cls, S, self._vector("btn_push", S))
        if got is None:
            return None
        eq, _ = got
        if position == "SB":
            return eq * (2 * S + 1) - (S - 0.5)
        return eq * (2 * S + 0.5) - (S - 1)

    def shove_over_limp(self, cls: str, S: float, fold_to_shove: Optional[float] = None) -> Optional[dict]:
        try:
            return dict(self.m.shove_over_limp_detail(cls, S, fold_to_shove))
        except Exception:
            return None

    def equity_random(self, cls: str) -> float:
        return ranking().equity.get(cls, 0.5)


class RankBackend:
    """Secours quand `core.nash` n'importe pas : fréquences 0/1 par seuil de rang (part de combos) selon les
    pourcentages de la table §3.3 (SB HU RangeMyHand, BB HU HRC, BTN à 3 RangeMyHand) ; EV ≈ 2 BB × (part du seuil −
    part de la main). Sert aussi de stub de test. Jamais présenté comme une grille Nash : étiquette « secours »."""

    name = "secours"
    label_hu = LABEL_FALLBACK
    label_btn = LABEL_FALLBACK
    label_calls3 = LABEL_FALLBACK
    available = False

    PUSH_PCT = {3: 80.0, 5: 72.2, 6: 68.7, 7: 66.2, 8: 62.5, 10: 58.2, 12: 51.7, 15: 45.4, 18: 42.0, 20: 40.4, 25: 35.3}
    CALL_PCT = {3: 75.0, 5: 68.6, 6: 59.6, 7: 50.8, 8: 48.4, 10: 38.5, 12: 33.0, 15: 28.4, 18: 23.8, 20: 21.7, 25: 17.3}
    BTN_PCT = {3: 43.0, 5: 40.3, 6: 38.5, 7: 36.2, 8: 34.7, 10: 33.0, 12: 30.3, 15: 26.0, 18: 22.3, 20: 19.8, 25: 16.1}

    def __init__(self, freq_fn: Optional[Callable[[str, float, str], float]] = None):
        self.freq_fn = freq_fn            # (cls, S, kind) → fréquence, pour les tests
        self.r = ranking()

    @staticmethod
    def _interp(table: dict, S: float) -> float:
        xs = sorted(table)
        S = min(max(S, xs[0]), xs[-1])
        for a, b in zip(xs, xs[1:]):
            if a <= S <= b:
                t = 0.0 if b == a else (S - a) / (b - a)
                return table[a] + t * (table[b] - table[a])
        return table[xs[-1]]

    def _cut(self, kind: str, S: float) -> float:
        table = {"hu_push": self.PUSH_PCT, "hu_call": self.CALL_PCT, "btn_push": self.BTN_PCT}
        if kind == "sb_call":
            return 0.5 * self._interp(self.CALL_PCT, S) / 100
        if kind == "bb_call":
            return 0.9 * self._interp(self.CALL_PCT, S) / 100
        return self._interp(table[kind], S) / 100

    def freq(self, cls: str, S: float, kind: str) -> float:
        if self.freq_fn is not None:
            return float(self.freq_fn(cls, S, kind))
        return 1.0 if self.r.share[cls] <= self._cut(kind, S) else 0.0

    def ev(self, cls: str, S: float, kind: str) -> float:
        return round(2.0 * (self._cut(kind, S) - self.r.share[cls]), 3)

    def hu_push_freq(self, cls, S):
        return self.freq(cls, S, "hu_push")

    def hu_call_freq(self, cls, S):
        return self.freq(cls, S, "hu_call")

    def btn_push_freq(self, cls, S):
        return self.freq(cls, S, "btn_push"), self.label_btn

    def sb_call_vs_btn_shove(self, cls, S):
        return self.freq(cls, S, "sb_call")

    def bb_call_vs_btn_shove(self, cls, S):
        return self.freq(cls, S, "bb_call")

    def r3_call_range(self, villain_bb: float) -> Optional[str]:
        if villain_bb > 10:
            return "33+, A5s+, A7o+, KTs+, KJo+"
        if villain_bb >= 6:
            return "22+, A2s+, A2o+, K2s+, K5o+, Q7s+, Q8o+, J9s+, JTo, T9s"
        return None

    def btn_open_range(self, S: float) -> tuple[str, str]:
        return BTN_OPEN_25BB_FALLBACK, LABEL_OPEN

    def tight_push_vector(self, S, factor=REC_SHOVE_TIGHTER_FACTOR):
        return None

    def ev_push_hu(self, cls, S):
        return self.ev(cls, S, "hu_push")

    def ev_call_hu(self, cls, S, push_range=None):
        return self.ev(cls, S, "hu_call")

    def ev_push_btn(self, cls, S):
        return self.ev(cls, S, "btn_push")

    def ev_call_vs_btn(self, cls, S, position):
        return self.ev(cls, S, "sb_call" if position == "SB" else "bb_call")

    def shove_over_limp(self, cls, S, fold_to_shove=None):
        return None

    def equity_random(self, cls):
        return self.r.equity.get(cls, 0.5)


_BACKEND = None


def default_backend():
    """`NashBackend` si `core.nash` importe, sinon `RankBackend` (secours étiqueté)."""
    global _BACKEND
    if _BACKEND is None:
        try:
            _BACKEND = NashBackend()
        except Exception:
            _BACKEND = RankBackend()
    return _BACKEND


def set_default_backend(backend) -> None:
    global _BACKEND
    _BACKEND = backend


# ----------------------------------------------------------------------------------------------------------------
# dataclass
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class TrainingItem:
    """Un item d'entraînement (table `training_items`).

    `question` (dict) : `text` (français simple), `hero_cards`, `hero_class`, `board`, `stacks_bb` (les trois tapis quand
    ils existent, §3.2), `eff_stack_bb`, `position`, `players`, `villain_action`, `villain_type`, `hypothesis`,
    `options`, `options_fr`, `mode` (normal / rng / population / predecision), `source` (source de la réponse),
    et pour le mode RNG `rng` (tirage 0–99) + `threshold_pct` (tirage < seuil → action).
    `answer` : option correcte, ou « action@fréquence » pour un nœud mixte (ex. `shove@0.39`).
    `ev_table` : [{option, ev_bb}] en BB, jeter = 0.
    """
    source: str
    category: str
    node_key: str
    question: dict
    answer: str
    ev_table: list = field(default_factory=list)
    id: Optional[int] = None
    spot_id: Optional[int] = None
    sm2_interval: float = 1.0
    sm2_ease: float = 2.5
    sm2_reps: int = 0
    due_at: str = ""
    history: list = field(default_factory=list)
    active: bool = True
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self):
        if self.source not in SOURCES:
            raise ValueError(f"source inconnue : {self.source}")
        if self.category not in CATEGORIES:
            raise ValueError(f"catégorie inconnue : {self.category}")
        now = now_iso()
        self.created_at = self.created_at or now
        self.updated_at = self.updated_at or now
        self.due_at = self.due_at or now
        self.question.setdefault("mode", "normal")
        self.question.setdefault("options", [o["option"] for o in self.ev_table] if self.ev_table else [])
        self.question.setdefault("options_fr", {o: OPTION_FR.get(o, o) for o in self.question["options"]})

    # réponses ------------------------------------------------------------------------------------------------
    @property
    def mode(self) -> str:
        return self.question.get("mode", "normal")

    @property
    def is_mixed(self) -> bool:
        return "@" in self.answer

    def target(self) -> tuple[str, Optional[float]]:
        """(action cible, fréquence cible ou None)."""
        if self.is_mixed:
            a, f = self.answer.split("@", 1)
            return a, float(f)
        return self.answer, None

    def alt_option(self, action: str) -> str:
        opts = [o for o in self.question.get("options", []) if o != action]
        return opts[0] if opts else "fold"

    def correct_option(self, rng_draw: Optional[int] = None) -> str:
        """Option correcte ; pour un nœud mixte, résolue par le tirage RNG (tirage < seuil → action)."""
        action, freq = self.target()
        if freq is None:
            return action
        draw = self.question.get("rng") if rng_draw is None else rng_draw
        threshold = self.question.get("threshold_pct", round(freq * 100))
        if draw is None:
            return action if freq >= 0.5 else self.alt_option(action)
        return action if int(draw) < threshold else self.alt_option(action)

    def ev_of(self, option: str) -> Optional[float]:
        for row in self.ev_table or []:
            if row.get("option") == option:
                return None if row.get("ev_bb") is None else float(row["ev_bb"])
        return None

    def ev_best(self) -> Optional[float]:
        evs = [float(r["ev_bb"]) for r in self.ev_table or [] if r.get("ev_bb") is not None]
        return max(evs) if evs else None

    def ev_at_stake(self) -> float:
        """« Enjeu affiché » du mode pression : écart entre la meilleure et la pire option (BB)."""
        evs = [float(r["ev_bb"]) for r in self.ev_table or [] if r.get("ev_bb") is not None]
        return round(max(evs) - min(evs), 3) if len(evs) >= 2 else 0.0

    def is_borderline(self, gap_bb: float = 0.3) -> bool:
        evs = sorted((float(r["ev_bb"]) for r in self.ev_table or [] if r.get("ev_bb") is not None), reverse=True)
        return len(evs) >= 2 and (evs[0] - evs[1]) < gap_bb

    # persistance ----------------------------------------------------------------------------------------------
    def to_row(self) -> dict:
        return {
            "id": self.id, "source": self.source, "spot_id": self.spot_id, "category": self.category,
            "node_key": self.node_key, "question_json": json.dumps(self.question, ensure_ascii=False, sort_keys=True),
            "answer": self.answer, "ev_table_json": json.dumps(self.ev_table, ensure_ascii=False),
            "sm2_interval": float(self.sm2_interval), "sm2_ease": float(self.sm2_ease), "sm2_reps": int(self.sm2_reps),
            "due_at": self.due_at, "history_json": json.dumps(self.history, ensure_ascii=False),
            "active": 1 if self.active else 0, "created_at": self.created_at, "updated_at": self.updated_at,
        }

    @classmethod
    def from_row(cls, row) -> "TrainingItem":
        d = dict(row) if not isinstance(row, dict) else row
        return cls(
            id=d.get("id"), source=d["source"], spot_id=d.get("spot_id"), category=d["category"],
            node_key=d.get("node_key") or "", question=json.loads(d["question_json"]) if d.get("question_json") else {},
            answer=d["answer"], ev_table=json.loads(d["ev_table_json"]) if d.get("ev_table_json") else [],
            sm2_interval=float(d.get("sm2_interval", 1.0)), sm2_ease=float(d.get("sm2_ease", 2.5)),
            sm2_reps=int(d.get("sm2_reps", 0)), due_at=d.get("due_at") or "",
            history=json.loads(d["history_json"]) if d.get("history_json") else [],
            active=bool(d.get("active", 1)), created_at=d.get("created_at") or "", updated_at=d.get("updated_at") or "",
        )

    def summary_fr(self) -> str:
        q = self.question
        return f"[{self.category}] {q.get('text', '')} → {q.get('options_fr', {}).get(self.correct_option(), self.answer)} " \
               f"(source : {q.get('source', '?')})"


# ----------------------------------------------------------------------------------------------------------------
# construction commune
# ----------------------------------------------------------------------------------------------------------------
def _stacks_text(stacks: dict, hero: str) -> str:
    parts = []
    for pos, bb in stacks.items():
        who = "toi" if pos == hero else pos
        parts.append(f"{who} {fmt_bb(bb)} BB")
    return ", ".join(parts)


def _ev_rows(**evs: Optional[float]) -> list[dict]:
    return [{"option": k, "ev_bb": None if v is None else round(float(v), 3)} for k, v in evs.items()]


def _binary_item(*, category: str, node_key: str, text: str, action: str, alt: str, freq: float, evs: list[dict],
                 question: dict, rng: Optional[random.Random], rng_mode: bool = True, now=None) -> TrainingItem:
    """Item à deux options (action / alternative) depuis une fréquence cible : 0,2–0,8 → nœud mixte en mode RNG (le
    tirage 0–99 est affiché ; tirage < seuil → action) ; sinon action si f ≥ 0,5, alternative sinon."""
    rng = rng or random.Random()
    q = dict(question)
    q["options"] = [action, alt]
    q["options_fr"] = {action: OPTION_FR.get(action, action), alt: OPTION_FR.get(alt, alt)}
    q["target_freq"] = round(freq, 3)
    q["ev_convention"] = "BB, jeter = 0"
    if rng_mode and MIXED_LOW <= freq <= MIXED_HIGH:
        draw = rng.randint(0, 99)
        threshold = int(round(freq * 100))
        q["mode"] = "rng"
        q["rng"] = draw
        q["threshold_pct"] = threshold
        q["text"] = (f"{text} Nœud mixte : fréquence cible de {OPTION_FR.get(action, action)} {threshold} %. "
                     f"Tirage RNG : {draw} (sur 100 ; tirage < {threshold} → {OPTION_FR.get(action, action)}).")
        answer = f"{action}@{freq:.2f}"
    else:
        q["mode"] = "normal"
        q["text"] = text
        answer = action if freq >= 0.5 else alt
    return TrainingItem(source="preflop", category=category, node_key=node_key, question=q, answer=answer,
                        ev_table=evs, due_at=now_iso(now), created_at=now_iso(now), updated_at=now_iso(now))


def _fallback_ev(freq: float) -> tuple[float, float]:
    """EV symbolique quand aucun moteur n'est disponible : ±0,5 BB selon la fréquence (documenté)."""
    e = SYMBOLIC_EV_FALLBACK_BB * (1 if freq >= 0.5 else -1)
    return e, 0.0


# ----------------------------------------------------------------------------------------------------------------
# (a) drills préflop
# ----------------------------------------------------------------------------------------------------------------
def drill_hu_push(cls: str, S: float, stacks: Optional[dict] = None, backend=None, rng: Optional[random.Random] = None,
                  now=None) -> TrainingItem:
    """SB (bouton) tête-à-tête, première à parler : tapis ou jeter ? Réponse : fréquence Nash HU calculée ; EV via
    `ev_push` face à la range de call Nash."""
    be = backend or default_backend()
    rng = rng or random.Random()
    stacks = stacks or {"SB": float(S), "BB": float(S)}
    eff = min(stacks.values())
    cards, ascii_ = cards_from_class(cls, rng)
    f = be.hu_push_freq(cls, eff)
    ev = be.ev_push_hu(cls, eff)
    ev_shove, ev_fold = (ev, 0.0) if ev is not None else _fallback_ev(f)
    text = (f"Tête-à-tête, tu es en petite blinde (bouton) avec {cards}. Tapis : {_stacks_text(stacks, 'SB')} "
            f"(tapis effectif {fmt_bb(eff)} BB, sans ante). Personne n'a encore parlé. Tapis ou jeter ?")
    q = {"kind": "hu_push", "hero_cards": cards, "hero_cards_ascii": ascii_, "hero_class": cls, "board": None,
         "stacks_bb": stacks, "eff_stack_bb": eff, "depth_band": depth_band(eff), "position": "SB", "players": 2,
         "villain_action": "personne n'a parlé", "villain_type": "equilibrium",
         "hypothesis": "la grosse blinde paie avec la range de call Nash (adversaire à l'équilibre)",
         "source": be.label_hu if ev is not None or be.available else LABEL_FALLBACK,
         "ev_note": None if ev is not None else "EV symbolique ±0,5 BB (moteur d'EV indisponible)"}
    return _binary_item(category="preflop_auto", node_key=make_node_key("preflop", 2, "SB", "nothing", depth_band(eff), None),
                        text=text, action="shove", alt="fold", freq=f, evs=_ev_rows(shove=ev_shove, fold=ev_fold),
                        question=q, rng=rng, now=now)


def drill_hu_call(cls: str, S: float, stacks: Optional[dict] = None, backend=None, rng: Optional[random.Random] = None,
                  now=None) -> TrainingItem:
    """BB tête-à-tête face au tapis de la SB : payer ou jeter ? Réponse : call Nash HU ; EV via `ev_call` face à la
    range de tapis Nash."""
    be = backend or default_backend()
    rng = rng or random.Random()
    stacks = stacks or {"SB": float(S), "BB": float(S)}
    eff = min(stacks.values())
    cards, ascii_ = cards_from_class(cls, rng)
    f = be.hu_call_freq(cls, eff)
    ev = be.ev_call_hu(cls, eff)
    ev_call, ev_fold = (ev, 0.0) if ev is not None else _fallback_ev(f)
    text = (f"Tête-à-tête, tu es en grosse blinde avec {cards}. La petite blinde fait tapis ({fmt_bb(stacks['SB'])} BB). "
            f"Tapis : {_stacks_text(stacks, 'BB')} (tapis effectif {fmt_bb(eff)} BB). Payer ou jeter ?")
    q = {"kind": "hu_call", "hero_cards": cards, "hero_cards_ascii": ascii_, "hero_class": cls, "board": None,
         "stacks_bb": stacks, "eff_stack_bb": eff, "depth_band": depth_band(eff), "position": "BB", "players": 2,
         "villain_action": f"tapis {fmt_bb(eff)} BB", "villain_type": "equilibrium",
         "hypothesis": "la petite blinde pousse la range de tapis Nash (adversaire à l'équilibre) ; un récréatif pousse "
                       "plus serré : resserrer contre lui",
         "source": be.label_hu if ev is not None or be.available else LABEL_FALLBACK,
         "ev_note": None if ev is not None else "EV symbolique ±0,5 BB (moteur d'EV indisponible)"}
    return _binary_item(category="preflop_auto", node_key=make_node_key("preflop", 2, "BB", "shove", depth_band(eff), "all-in"),
                        text=text, action="call", alt="fold", freq=f, evs=_ev_rows(call=ev_call, fold=ev_fold),
                        question=q, rng=rng, now=now)


def drill_btn_push(cls: str, S: float, stacks: Optional[dict] = None, backend=None, rng: Optional[random.Random] = None,
                   now=None) -> TrainingItem:
    """Bouton à 3, personne n'a ouvert : tapis ou jeter ? Réponse : grille RangeMyHand (CC BY 4.0) sur le tapis
    effectif (plus petit des trois). EV : approximation documentée (`NashBackend.ev_push_btn`)."""
    be = backend or default_backend()
    rng = rng or random.Random()
    stacks = stacks or {"BTN": float(S), "SB": float(S), "BB": float(S)}
    eff = min(stacks.values())
    cards, ascii_ = cards_from_class(cls, rng)
    f, label = be.btn_push_freq(cls, eff)
    ev = be.ev_push_btn(cls, eff)
    ev_shove, ev_fold = (ev, 0.0) if ev is not None else _fallback_ev(f)
    model_note = ""
    if eff > 10.5:
        model_note = (" (à 11–15 BB le vrai arbre mélange relance 2 BB et tapis ; la grille tapis/jeter est une "
                      "approximation : la liste main par main n'est pas publiée)")
    text = (f"À 3 joueurs, tu es au bouton avec {cards}. Tapis : {_stacks_text(stacks, 'BTN')} (tapis effectif "
            f"{fmt_bb(eff)} BB). Personne n'a parlé. Tapis ou jeter ?{model_note}")
    q = {"kind": "btn_push", "hero_cards": cards, "hero_cards_ascii": ascii_, "hero_class": cls, "board": None,
         "stacks_bb": stacks, "eff_stack_bb": eff, "depth_band": depth_band(eff), "position": "BTN", "players": 3,
         "villain_action": "personne n'a parlé", "villain_type": "equilibrium",
         "hypothesis": "les blindes paient avec les ranges de call Nash à 3 (calcul SpinLab) ; adversaires à l'équilibre",
         "source": label, "attribution": LABEL_RMH,
         "ev_note": ("approximation : adversaires l'un après l'autre, équités tête-à-tête, sans sur-call"
                     if ev is not None else "EV symbolique ±0,5 BB (moteur d'EV indisponible)")}
    return _binary_item(category="preflop_auto", node_key=make_node_key("preflop", 3, "BTN", "nothing", depth_band(eff), None),
                        text=text, action="shove", alt="fold", freq=f, evs=_ev_rows(shove=ev_shove, fold=ev_fold),
                        question=q, rng=rng, now=now)


def drill_call_vs_shove(cls: str, S: float, position: str = "BB", players: int = 2, reference: str = "nash",
                        villain_bb: Optional[float] = None, backend=None, rng: Optional[random.Random] = None,
                        now=None) -> TrainingItem:
    """Call face à tapis. `players = 2` : BB tête-à-tête face au tapis de la SB ; `players = 3` : SB ou BB face au tapis
    du bouton (calls à 3 calculés). `reference = "nash"` : réponse Nash ; `reference = "r3"` : garde-fou R3 (§3.5,
    adversaire inconnu / récréatif qui pousse plus serré que Nash), EV calculée face à 0,85 × la range Nash."""
    be = backend or default_backend()
    rng = rng or random.Random()
    S = float(S)
    villain_bb = float(villain_bb or S)
    eff = min(S, villain_bb)
    cards, ascii_ = cards_from_class(cls, rng)
    if players == 2:
        stacks = {"SB": villain_bb, "BB": S}
        who = "La petite blinde"
        hyp = "la petite blinde pousse la range de tapis Nash (adversaire à l'équilibre)"
        label = be.label_hu
        f_nash = be.hu_call_freq(cls, eff)
        ev_nash = be.ev_call_hu(cls, eff)
        node = make_node_key("preflop", 2, "BB", "shove", depth_band(eff), "all-in")
        pos = "BB"
    else:
        pos = "SB" if position == "SB" else "BB"
        stacks = {"BTN": villain_bb, "SB": S, "BB": S} if pos == "SB" else {"BTN": villain_bb, "SB": S, "BB": S}
        who = "Le bouton"
        hyp = ("le bouton pousse la grille Nash RangeMyHand ; " +
               ("la grosse blinde parle après toi (sur-call Nash calculé)" if pos == "SB" else "la petite blinde a jeté"))
        label = f"{be.label_calls3} ; tapis du bouton : {LABEL_RMH}"
        f_nash = be.sb_call_vs_btn_shove(cls, eff) if pos == "SB" else be.bb_call_vs_btn_shove(cls, eff)
        ev_nash = be.ev_call_vs_btn(cls, eff, pos)
        node = make_node_key("preflop", 3, pos, "shove", depth_band(eff), "all-in")
    where = "Tête-à-tête" if players == 2 else "À 3 joueurs"
    after = "" if players == 2 or pos == "BB" else " La grosse blinde parle après toi."
    base_text = (f"{where}, tu es en {POSITION_FR[pos]} avec {cards}. {who} fait tapis {fmt_bb(villain_bb)} BB. "
                 f"Tapis : {_stacks_text(stacks, pos)} (tapis effectif {fmt_bb(eff)} BB).{after} Payer ou jeter ?")
    q = {"kind": f"call_vs_shove_{reference}", "hero_cards": cards, "hero_cards_ascii": ascii_, "hero_class": cls,
         "board": None, "stacks_bb": stacks, "eff_stack_bb": eff, "depth_band": depth_band(eff), "position": pos,
         "players": players, "villain_action": f"tapis {fmt_bb(villain_bb)} BB", "villain_type": "equilibrium",
         "hypothesis": hyp, "source": label}
    if reference == "r3":
        grid = be.r3_call_range(villain_bb)
        in_grid = grid is not None and cls in range_classes(grid)
        f = 1.0 if in_grid else 0.0
        tight = be.tight_push_vector(eff)
        ev = be.ev_call_hu(cls, eff, tight) if tight is not None else None
        if ev is None:
            ev = ev_nash
        q.update({"villain_type": "unknown", "guardrail": "R3", "r3_range": grid or "pas de grille sous 6 BB (large)",
                  "hypothesis": "garde-fou R3 : adversaire inconnu ou n < 30, traité en récréatif qui pousse plus serré que "
                                "Nash (0,85 × la range Nash, prior [COACH])",
                  "source": LABEL_R3 + (" ; EV face à 0,85 × la range Nash" if tight is not None else ""),
                  "nash_answer": "call" if f_nash >= 0.5 else "fold"})
        text = base_text + f" (Garde-fou R3, adversaire inconnu à {fmt_bb(villain_bb)} BB.)"
        if grid is None:
            f = f_nash   # sous 6 BB : « large », pas de grille fixe → Nash
            q["source"] = label + " (R3 sans grille sous 6 BB)"
        evs = _ev_rows(call=(ev if ev is not None else _fallback_ev(f)[0]), fold=0.0)
        return _binary_item(category="preflop_auto", node_key=node, text=text, action="call", alt="fold", freq=f,
                            evs=evs, question=q, rng=rng, rng_mode=False, now=now)
    ev_call, ev_fold = (ev_nash, 0.0) if ev_nash is not None else _fallback_ev(f_nash)
    if players == 3:
        q["ev_note"] = "approximation : équité tête-à-tête contre la grille du bouton, sur-call ignoré"
    if not be.available:
        q["source"] = LABEL_FALLBACK
    return _binary_item(category="preflop_auto", node_key=node, text=base_text, action="call", alt="fold", freq=f_nash,
                        evs=_ev_rows(call=ev_call, fold=ev_fold), question=q, rng=rng, now=now)


def drill_iso_vs_limp(cls: str, S: float, backend=None, rng: Optional[random.Random] = None, now=None,
                      fold_to_shove: Optional[float] = None) -> TrainingItem:
    """BB tête-à-tête face au limp de la SB (§3.3). ≤ 10 BB : tapis ou check, réponse = repère prudent « tapis sur limp »
    (tapis si EV > 0, EV du check prise à 0 = référence du repère). > 10 BB : relancer 3 BB ou checker, EV approchée
    (fold à l'iso 26 % [JOUEUR], réalisation 85 % hors position), recoupée avec R4 (top 60 % → iso)."""
    be = backend or default_backend()
    rng = rng or random.Random()
    S = float(S)
    stacks = {"SB": S, "BB": S}
    cards, ascii_ = cards_from_class(cls, rng)
    eq = be.equity_random(cls)
    node = make_node_key("preflop", 2, "BB", "limp", depth_band(S), None)
    base = {"kind": "iso_vs_limp", "hero_cards": cards, "hero_cards_ascii": ascii_, "hero_class": cls, "board": None,
            "stacks_bb": stacks, "eff_stack_bb": S, "depth_band": depth_band(S), "position": "BB", "players": 2,
            "villain_action": "limp (pot 2 BB)", "villain_type": "equilibrium"}
    if S <= 10.5:
        detail = be.shove_over_limp(cls, S, fold_to_shove)
        if detail is not None:
            ev_shove = float(detail["ev_bb"])
            hyp = detail.get("hypothesis", "le limpeur paie avec la range de call Nash complète")
            src = LABEL_LIMP_SHOVE
            if fold_to_shove is not None:
                hyp = f"fold du limpeur face au tapis mesuré : {fold_to_shove:.0%} (population)"
                src += f" ajusté par le fold mesuré {fold_to_shove:.0%}"
        else:   # secours : équité contre une main aléatoire, limpeur qui paie 45 % du temps
            p_call = 0.45
            ev_shove = (1 - p_call) * 2 + p_call * (eq * 2 * S - S)
            hyp = "secours : le limpeur paie 45 % du temps, équité contre une main aléatoire"
            src = LABEL_FALLBACK
        text = (f"Tête-à-tête, tu es en grosse blinde avec {cards}. La petite blinde a limpé (pot 2 BB). Tapis : "
                f"{_stacks_text(stacks, 'BB')} (tapis effectif {fmt_bb(S)} BB). Tapis ou checker ?")
        q = {**base, "hypothesis": hyp, "source": src,
             "ev_note": "EV du check prise à 0 : référence du repère prudent (§6.3)"}
        f = 1.0 if ev_shove > 0 else 0.0
        return _binary_item(category="hu_preflop", node_key=node, text=text, action="shove", alt="check", freq=f,
                            evs=_ev_rows(shove=ev_shove, check=0.0), question=q, rng=rng, rng_mode=False, now=now)
    pot = 2.0
    added = ISO_SIZE_BB - 1.0
    ev_iso = FOLD_TO_ISO_PRIOR * pot + (1 - FOLD_TO_ISO_PRIOR) * (OOP_REALISATION * eq * (pot + 2 * added) - added)
    ev_check = OOP_REALISATION * eq * pot
    r4_iso = ranking().share.get(cls, 1.0) <= 0.60
    text = (f"Tête-à-tête, tu es en grosse blinde avec {cards}. La petite blinde a limpé (pot 2 BB). Tapis : "
            f"{_stacks_text(stacks, 'BB')} (tapis effectif {fmt_bb(S)} BB). Relancer 3 BB ou checker ? "
            f"(« checker l'option est une fuite », §3.3)")
    q = {**base, "villain_type": "population",
         "hypothesis": "le limpeur jette 26 % face à l'iso (bilan 8, [JOUEUR]) et réalise le reste du pot à l'équité ; "
                       "hors position, réalisation 85 % (§6.5)",
         "source": LABEL_ISO, "guardrail": "R4", "r4_says": "iso3" if r4_iso else "check",
         "equity_vs_random": round(eq, 3), "ev_note": "approximation (aucune grille main par main publiée)"}
    f = 1.0 if ev_iso > ev_check else 0.0
    return _binary_item(category="hu_preflop", node_key=node, text=text, action="iso3", alt="check", freq=f,
                        evs=_ev_rows(iso3=ev_iso, check=ev_check), question=q, rng=rng, rng_mode=False, now=now)


def drill_btn_open(cls: str, S: float, backend=None, rng: Optional[random.Random] = None, now=None,
                   stacks: Optional[dict] = None) -> TrainingItem:
    """Bouton à 3, ≥ 16 BB : relancer 2 BB ou jeter (zéro limp, §3.2). Réponse : liste d'ouverture GTO Gecko 25 BB.
    Le tapis n'est jamais la réponse hors liste R9 ; EV approchée ±0,5 BB (aucune EV publiée)."""
    be = backend or default_backend()
    rng = rng or random.Random()
    stacks = stacks or {"BTN": float(S), "SB": float(S), "BB": float(S)}
    eff = min(stacks.values())
    cards, ascii_ = cards_from_class(cls, rng)
    rng_text, label = be.btn_open_range(eff)
    opens = cls in range_classes(rng_text)
    f = 1.0 if opens else 0.0
    share = ranking().share.get(cls, 1.0)
    ev_raise = round(2.0 * (0.39 - share), 3)   # approximation : 2 BB × (part cible 39 % − part de la main)
    text = (f"À 3 joueurs, tu es au bouton avec {cards}. Tapis : {_stacks_text(stacks, 'BTN')} (tapis effectif "
            f"{fmt_bb(eff)} BB). Personne n'a parlé. Relancer 2 BB ou jeter ? (le bouton ne limpe jamais)")
    q = {"kind": "btn_open", "hero_cards": cards, "hero_cards_ascii": ascii_, "hero_class": cls, "board": None,
         "stacks_bb": stacks, "eff_stack_bb": eff, "depth_band": depth_band(eff), "position": "BTN", "players": 3,
         "villain_action": "personne n'a parlé", "villain_type": "equilibrium",
         "hypothesis": "blindes à l'équilibre (défense BB 65–70 %, 3-bet 10–14 %)", "source": label,
         "open_range": rng_text, "ev_note": "approximation : 2 BB × (part cible 39 % − part de la main par rang)"}
    return _binary_item(category="preflop_auto", node_key=make_node_key("preflop", 3, "BTN", "nothing", depth_band(eff), None),
                        text=text, action="minraise", alt="fold", freq=f, evs=_ev_rows(minraise=ev_raise, fold=0.0),
                        question=q, rng=rng, rng_mode=False, now=now)


def drill_transition(cls: str, depths: Sequence[float] = (20, 15, 10), position: str = "BTN", backend=None,
                     rng: Optional[random.Random] = None, now=None) -> list[TrainingItem]:
    """Transition de niveau (§3.2) : la même main à trois profondeurs successives. Bouton : raise-or-fold (≥ 16 BB,
    liste d'ouverture) → grille tapis/jeter RangeMyHand (11–15 BB, approximation signalée) → push/fold (≤ 10 BB).
    SB / BB tête-à-tête : tapis/jeter Nash à chaque profondeur. Les items sont liés par `question["series"]`."""
    rng = rng or random.Random()
    series = {"id": uuid.uuid4().hex[:8], "depths": [float(d) for d in depths], "of": len(depths)}
    out = []
    seed = rng.random()                      # même graine à chaque étape : mêmes cartes (« la même main »)
    for k, S in enumerate(depths):
        step_rng = random.Random(seed)
        if position == "BTN":
            it = drill_btn_open(cls, S, backend, step_rng, now) if S >= 16 else drill_btn_push(cls, S, None, backend, step_rng, now)
        elif position == "SB":
            it = drill_hu_push(cls, S, None, backend, step_rng, now)
        else:
            it = drill_hu_call(cls, S, None, backend, step_rng, now)
        it.question["series"] = {**series, "step": k + 1}
        it.question["kind"] = "transition"
        it.question["text"] = f"Transition de niveau ({k + 1}/{len(depths)}, {fmt_bb(S)} BB). " + it.question["text"]
        out.append(it)
    return out


def drill_unequal_stacks(cls: str, stacks: dict, position: str = "BTN", backend=None, rng: Optional[random.Random] = None,
                         now=None) -> TrainingItem:
    """Tapis inégaux : les trois tapis sont affichés, la décision se prend sur le tapis effectif (le plus petit tapis
    avant de poster). BTN à 3 → grille RangeMyHand ; SB HU → tapis Nash ; BB HU → call Nash."""
    if position == "BTN":
        it = drill_btn_push(cls, min(stacks.values()), dict(stacks), backend, rng, now)
    elif position == "SB":
        it = drill_hu_push(cls, min(stacks.values()), dict(stacks), backend, rng, now)
    else:
        it = drill_hu_call(cls, min(stacks.values()), dict(stacks), backend, rng, now)
    it.question["kind"] = "unequal_stacks"
    it.question["text"] = "Tapis inégaux. " + it.question["text"] + " (Décide sur le tapis effectif.)"
    return it


DRILL_KINDS = ("hu_push", "hu_call", "btn_push", "btn_open", "call_vs_shove_sb3", "call_vs_shove_bb3",
               "call_vs_shove_hu_r3", "iso_vs_limp", "unequal_stacks", "transition")


def generate_preflop_drills(n: int = 30, seed: Optional[int] = None, backend=None, kinds: Sequence[str] = DRILL_KINDS,
                            now=None) -> list[TrainingItem]:
    """Tire `n` drills préflop variés (mains et profondeurs aléatoires, reproductibles avec `seed`). Profondeurs par
    drill : tapis/jeter SB HU 3–10 BB (au-delà, min-raise ou limp est le modèle, §3.3) ; call HU 3–20 ; bouton
    tapis/jeter 3–15 ; ouverture bouton 16–25 ; calls à 3 3–20 ; iso 5–25."""
    rng = random.Random(seed)
    be = backend or default_backend()
    out: list[TrainingItem] = []
    half = lambda a, b: round(rng.uniform(a, b) * 2) / 2  # noqa: E731
    while len(out) < n:
        kind = rng.choice(list(kinds))
        cls = rng.choice(HAND_CLASSES)
        if kind == "hu_push":
            out.append(drill_hu_push(cls, half(3, 10), None, be, rng, now))
        elif kind == "hu_call":
            out.append(drill_hu_call(cls, half(3, 20), None, be, rng, now))
        elif kind == "btn_push":
            out.append(drill_btn_push(cls, half(3, 15), None, be, rng, now))
        elif kind == "btn_open":
            out.append(drill_btn_open(cls, half(16, 25), be, rng, now))
        elif kind == "call_vs_shove_sb3":
            out.append(drill_call_vs_shove(cls, half(3, 20), "SB", 3, "nash", None, be, rng, now))
        elif kind == "call_vs_shove_bb3":
            out.append(drill_call_vs_shove(cls, half(3, 20), "BB", 3, "nash", None, be, rng, now))
        elif kind == "call_vs_shove_hu_r3":
            out.append(drill_call_vs_shove(cls, half(4, 20), "BB", 2, "r3", None, be, rng, now))
        elif kind == "iso_vs_limp":
            out.append(drill_iso_vs_limp(cls, half(5, 25), be, rng, now))
        elif kind == "unequal_stacks":
            pos = rng.choice(["BTN", "SB", "BB"])
            if pos == "BTN":
                stacks = {"BTN": half(4, 25), "SB": half(4, 25), "BB": half(4, 25)}
            else:
                stacks = {"SB": half(3, 20), "BB": half(3, 20)}
            if len(set(stacks.values())) < len(stacks):
                continue
            out.append(drill_unequal_stacks(cls, stacks, pos, be, rng, now))
        elif kind == "transition":
            out.extend(drill_transition(cls, (20, 15, 10), "BTN", be, rng, now))
        else:
            raise ValueError(f"drill inconnu : {kind}")
    if len(out) > n:                         # ne jamais couper une série de transition
        cut = n
        last = out[n - 1].question.get("series")
        while last and cut < len(out) and (out[cut].question.get("series") or {}).get("id") == last.get("id"):
            cut += 1
        out = out[:cut]
    return out


# ----------------------------------------------------------------------------------------------------------------
# (b) mes erreurs : depuis un verdict
# ----------------------------------------------------------------------------------------------------------------
EXPLOIT_FAMILIES = {"mistyped_villain", "cbet_too_much_vs_reg", "overfold_vs_reg_cbet", "overcall_vs_rec_cbet"}


def _loads(x) -> Any:
    if x is None or x == "":
        return None
    if isinstance(x, (dict, list)):
        return x
    try:
        return json.loads(x)
    except Exception:
        return None


def category_for_spot(spot: dict, verdict: Optional[dict] = None) -> str:
    """Niveau du cursus (§3.9) d'un spot réel : exploitation si la fuite est de typage / vs reg ; préflop automatique
    (tapis/jeter, calls face à tapis, ≤ 10 BB) ; HU préflop ; HU postflop ; BvB et pots à 3."""
    v = verdict or {}
    fam = v.get("leak_family") or ""
    vt = (spot.get("villain_type") or "").split("/")[0]
    if fam in EXPLOIT_FAMILIES or vt == "reg":
        return "exploit"
    street = spot.get("street") or "preflop"
    hu = bool(spot.get("heads_up")) or int(spot.get("players_in_hand") or 2) <= 2
    eff = float(spot.get("eff_stack_bb") or 0)
    facing = spot.get("facing") or "nothing"
    if street == "preflop":
        if facing == "shove" or (facing in ("nothing", "limp") and eff <= 10.5 and spot.get("action_taken") in ("shove", "fold")):
            return "preflop_auto"
        return "hu_preflop" if hu else "bvb_3way"
    return "hu_postflop" if hu else "bvb_3way"


def _date_fr(iso: Optional[str]) -> Optional[str]:
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        try:
            from zoneinfo import ZoneInfo
            d = d.astimezone(ZoneInfo("Europe/Paris"))
        except Exception:
            pass
        return d.strftime("%d/%m")
    except Exception:
        return None


def from_verdict(spot_row: dict, verdict_row: dict, now=None) -> TrainingItem:
    """Item « mes erreurs » depuis une ligne `spots` et sa ligne `verdicts` (dicts). Mode pré-décision : la main s'arrête
    avant la décision, le joueur répond, puis voit la table d'EV et l'explication. Source : « ta main du JJ/MM »."""
    spot = dict(spot_row)
    v = dict(verdict_row)
    features = _loads(spot.get("features_json")) or {}
    slots = _loads(v.get("slots_json")) or {}
    ev_table = _loads(v.get("ev_table_json")) or slots.get("ev_table") or []
    ev_table = [{"option": r["option"], "ev_bb": r.get("ev_bb")} for r in ev_table if r.get("option")]
    best = v.get("best_option") or (max(ev_table, key=lambda r: r["ev_bb"] or 0)["option"] if ev_table else None)
    taken = spot.get("action_taken") or "fold"
    if not ev_table:
        delta = float(v.get("delta_ev_bb") or 0.0)
        ev_table = [{"option": best or taken, "ev_bb": delta}, {"option": taken, "ev_bb": 0.0}] if best and best != taken \
            else [{"option": taken, "ev_bb": 0.0}]
    options = [r["option"] for r in ev_table]
    for o in (best, taken):
        if o and o not in options:
            options.append(o)
    street = spot.get("street") or "preflop"
    hu = bool(spot.get("heads_up")) or int(spot.get("players_in_hand") or 2) <= 2
    pos = spot.get("hero_position") or "BB"
    eff = float(spot.get("eff_stack_bb") or 0)
    hero_cards = cards_utf(features.get("hero_cards") or spot.get("hero_cards")) or spot.get("hero_hand_class") or "?"
    board = cards_utf(features.get("board") or spot.get("board"))
    vt = (spot.get("villain_type") or v.get("villain_type_used") or "unknown")
    vt_fr = VILLAIN_FR.get(vt.split("/")[0], vt)
    facing = spot.get("facing") or "nothing"
    size = spot.get("facing_size_band")
    facing_fr = FACING_FR.get(facing, facing) + (f" ({size} % du pot)" if size and size not in ("all-in", "-") else "")
    stacks = {pos: eff}
    if spot.get("villain_stack_bb") is not None:
        stacks["adversaire"] = float(spot["villain_stack_bb"])
    date_fr = _date_fr(spot.get("played_at") or features.get("played_at"))
    label = f"ta main du {date_fr}" if date_fr else f"ta main (spot {spot.get('id') or v.get('spot_id')})"
    to_call = float(spot.get("to_call_bb") or 0)
    text = (f"{label.capitalize()} : {STREET_FR.get(street, street)}, {POSITION_FR.get(pos, pos)} "
            f"{'en tête-à-tête' if hu else 'à 3 joueurs'}, {hero_cards}"
            + (f", tableau {board}" if board and street != "preflop" else "")
            + f". Tapis effectif {fmt_bb(eff)} BB"
            + (f" (adversaire {fmt_bb(stacks['adversaire'])} BB)" if "adversaire" in stacks else "")
            + f", pot {fmt_bb(float(spot.get('pot_bb') or 0))} BB, {facing_fr}"
            + (f", {fmt_bb(to_call)} BB à payer" if to_call > 0 else "")
            + f". Adversaire : {vt_fr}. Que fais-tu ?")
    q = {"kind": "mistake", "mode": "predecision", "hero_cards": hero_cards, "hero_class": spot.get("hero_hand_class"),
         "board": board, "stacks_bb": stacks, "eff_stack_bb": eff, "depth_band": spot.get("depth_band") or depth_band(eff),
         "position": pos, "players": 2 if hu else 3, "street": street, "villain_action": facing_fr,
         "villain_type": vt, "hypothesis": f"adversaire {vt_fr}" + (f" ({slots['evidence_fr']})" if slots.get("evidence_fr") else ""),
         "evidence": slots.get("evidence"),
         "source": label, "options": options, "options_fr": {o: OPTION_FR.get(o, o) for o in options},
         "text": text, "action_taken": taken, "verdict": v.get("verdict"), "delta_ev_bb": v.get("delta_ev_bb"),
         "leak_family": v.get("leak_family"), "explanation": v.get("explanation_text"),
         "alt_best_equilibrium": v.get("alt_best_equilibrium"), "alt_ev_equilibrium_bb": v.get("alt_ev_equilibrium_bb"),
         "hand_id": spot.get("hand_id"), "tags": [t for t in (v.get("leak_family"), spot.get("node_key")) if t]}
    return TrainingItem(source="mistake", category=category_for_spot(spot, v), node_key=spot.get("node_key") or "",
                        question=q, answer=best or taken, ev_table=ev_table, spot_id=spot.get("id") or v.get("spot_id"),
                        due_at=now_iso(now), created_at=now_iso(now), updated_at=now_iso(now))


# ----------------------------------------------------------------------------------------------------------------
# (c) population
# ----------------------------------------------------------------------------------------------------------------
METRIC_FR = {
    "fold_to_bet": "jette face à ta mise", "fold_to_cbet": "jette face à ton c-bet", "fold_to_raise": "jette face à ta relance",
    "fold_to_iso": "jette face à ton iso", "fold_to_shove_over_limp": "jette face à ton tapis sur son limp",
    "fold_to_minraise": "jette face à ton min-raise", "call_shove_rate": "paie ton tapis", "limp_rate": "limpe",
    "shove_rate": "fait tapis", "cbet_rate": "fait un c-bet", "river_raise_rate": "relance à la river",
    "fold_to_shove": "jette face à ton tapis",
}
SIZE_FR = {"<45": "⅓ pot", "45–80": "½–¾ pot", "80–120": "pot", ">120": "sur-mise", "all-in": "tapis"}


def _round5(x: float) -> int:
    return int(5 * round(x / 5))


def from_population_freq(freq, node_key: str, depth_band_: str, villain_type: str, stake: float,
                         hero_action_fr: Optional[str] = None, min_n: int = 30, category: str = "exploit",
                         now=None) -> Optional[TrainingItem]:
    """Drill population : « face à ta mise ⅓ pot au flop, la population jette : 25 / 40 / 55 % ? ». Bonne réponse = la
    valeur mesurée arrondie à 5 points ; options = valeur ± 15 points. `freq` : `core.population.Freq` (ou objet à
    `.metric`, `.p`, `.trials`, `.ci`). None si moins de `min_n` occasions (« peu fiable »)."""
    p = getattr(freq, "p", None)
    trials = float(getattr(freq, "trials", 0) or 0)
    if p is None or trials < min_n:
        return None
    metric = str(getattr(freq, "metric", "fold_to_bet"))
    base_metric, _, size = metric.partition("@")
    parts = node_key.split("|") if node_key else []
    street = parts[0] if parts else "flop"
    size = size or (parts[5] if len(parts) > 5 and parts[5] != "-" else "")
    verb = METRIC_FR.get(base_metric, base_metric.replace("_", " "))
    if base_metric.startswith("fold_to_"):
        verb_short = "jette"
    elif base_metric == "call_shove_rate":
        verb_short = "paie"
    else:
        verb_short = verb
    if hero_action_fr is None:
        if base_metric.startswith("fold_to_") or base_metric == "call_shove_rate":
            act = {"fold_to_bet": "ta mise", "fold_to_cbet": "ton c-bet", "fold_to_raise": "ta relance", "fold_to_iso": "ton iso",
                   "fold_to_shove_over_limp": "ton tapis sur son limp", "fold_to_minraise": "ton min-raise",
                   "call_shove_rate": "ton tapis", "fold_to_shove": "ton tapis"}.get(base_metric, "ton action")
            hero_action_fr = act + (f" {SIZE_FR.get(size, size)}" if size and base_metric in ("fold_to_bet", "fold_to_raise", "fold_to_cbet") else "")
        else:
            hero_action_fr = ""
    value = _round5(p * 100)
    opts = sorted({max(0, value - 15), value, min(100, value + 15)})
    lo, hi = getattr(freq, "ci", (0.0, 1.0))
    try:
        rel = freq.reliability
    except Exception:
        rel = ""
    vt_fr = {"rec": "récréatifs", "reg": "réguliers", "unknown": "inconnus", "all": "tous types"}.get(villain_type, villain_type)
    where = f"au {STREET_FR.get(street, street)}" if street != "preflop" else "préflop"
    text = (f"À {stake:g} €, tapis {depth_band_} BB, {'face à ' + hero_action_fr + ' ' if hero_action_fr else ''}{where}, "
            f"la population ({vt_fr}) {verb_short if hero_action_fr else verb} : {' / '.join(str(o) for o in opts)} % ?")
    q = {"kind": "population", "mode": "population", "text": text, "hero_cards": None, "board": None, "stacks_bb": None,
         "eff_stack_bb": None, "depth_band": depth_band_, "position": parts[2] if len(parts) > 2 else None,
         "players": int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None, "street": street,
         "villain_action": None, "villain_type": villain_type, "metric": metric, "stake": stake,
         "hypothesis": f"population mesurée à {stake:g} € ({vt_fr}), fenêtre {getattr(freq, 'window', 'cumul')}",
         "source": f"population n = {int(trials)} (IC95 [{lo * 100:.0f} % ; {hi * 100:.0f} %]{', ' + rel if rel else ''})",
         "measured_pct": round(p * 100, 1), "ci95_pct": [round(lo * 100), round(hi * 100)], "n": int(trials),
         "options": [str(o) for o in opts], "options_fr": {str(o): f"{o} %" for o in opts},
         "ev_note": "pas de table d'EV : écart converti en 0 BB si bonne réponse, sinon 0,1 BB symbolique"}
    return TrainingItem(source="population", category=category, node_key=node_key, question=q, answer=str(value),
                        ev_table=[], due_at=now_iso(now), created_at=now_iso(now), updated_at=now_iso(now))


# ----------------------------------------------------------------------------------------------------------------
# (d) manuel
# ----------------------------------------------------------------------------------------------------------------
def manual_item(text: str, options: Sequence[str], answer: str, category: str = "hu_postflop", node_key: str = "",
                ev_table: Optional[list] = None, source: str = "saisie manuelle", hypothesis: str = "",
                extra: Optional[dict] = None, now=None) -> TrainingItem:
    """Item saisi à la main (depuis le replayer : « ajouter à l'entraînement », « cas limite »)."""
    if answer not in options:
        raise ValueError("la réponse doit être l'une des options")
    q = {"kind": "manual", "mode": "normal", "text": text, "options": list(options),
         "options_fr": {o: OPTION_FR.get(o, o) for o in options}, "source": source,
         "hypothesis": hypothesis or "hypothèse d'adversaire non précisée (item manuel)", **(extra or {})}
    return TrainingItem(source="manual", category=category, node_key=node_key, question=q, answer=answer,
                        ev_table=list(ev_table or []), due_at=now_iso(now), created_at=now_iso(now), updated_at=now_iso(now))


# ----------------------------------------------------------------------------------------------------------------
# niveau de preuve d'un item (badge de l'entraîneur) : mains réelles → verdict ; drills → nature de la source
# ----------------------------------------------------------------------------------------------------------------
CALCULATED_KINDS = {"hu_push", "hu_call", "btn_push", "call_vs_shove_nash", "call_vs_shove_sb3", "call_vs_shove_bb3", "unequal_stacks"}
RULE_KINDS = {"btn_open", "iso_vs_limp", "call_vs_shove_r3", "call_vs_shove_hu_r3", "transition"}


def evidence_for_item(source: str, question: dict, verdict_evidence: Optional[dict] = None) -> dict:
    """{level, label_fr, n} : calculé (Nash / équité), mesuré / tendance (population, n), règle par défaut (tables de la
    spec), modélisé (EV approchée sans effectif). Les mains réelles reprennent le niveau du verdict."""
    q = question or {}
    if source in ("mistake", "manual") and verdict_evidence:
        return dict(verdict_evidence)
    if source == "population":
        n = int(q.get("n") or 0)
        return {"level": "mesure" if n >= 100 else "tendance", "label_fr": f"mesuré (n = {n})" if n >= 100 else f"tendance (n = {n})", "n": n}
    kind = str(q.get("kind") or "")
    if kind in CALCULATED_KINDS or (kind == "transition" and set(q.get("options") or []) <= {"shove", "fold", "call"}):
        return {"level": "calcule", "label_fr": "calculé (Nash / équité)", "n": 0}
    if kind in RULE_KINDS:
        return {"level": "regle", "label_fr": "règle de référence (tables de la spec)", "n": 0}
    return {"level": "modele", "label_fr": "modélisé (EV approchée)", "n": 0}

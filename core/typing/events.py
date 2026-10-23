"""Observables par adversaire : ce que l'historique montre d'un joueur, main par main (6.9).

Tout est reconstitué en rejouant `hand.actions` (pot avant l'action, à payer, tapis, position, tête-à-tête). Les
observables sont des faits bruts (« limp SB à 11,7 BB », « c-bet 60 % du pot », « call sur deux rues avec 4e paire ») ;
les marqueurs et leurs poids (`knowledge/markers.yaml`) sont appliqués par `core.typing.classifier`. Le héros n'est
jamais typé. Pur : pas de base, pas de web.

Conventions :
- tapis en BB = `stack_start / hand.bb` (avant de poster) ; `eff_bb` d'un joueur = plus petit de son tapis et du plus
  gros tapis adverse encore en jeu (c'est contre lui que sa décision engage des jetons) ;
- en tête-à-tête, le bouton est la SB (`HandPlayer.position`) ;
- la force d'une main montrée vient de `core.parser.handclass.classify_hand` si le module existe, sinon d'un
  classifieur local minimal (rang de la paire par rapport au tableau) ;
- la comparaison push/call ≤ 10 BB aux grilles Nash n'est faite que si `core.nash` (ou `core.nash.hu_pushfold`)
  s'importe ; sinon les champs `nash_*` restent à `None` et le critère est ignoré.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional

from core.models import STREET_INDEX, STREETS, Action, Hand
from core.population.stats import depth_band

# ----------------------------------------------------------------------------------------------------------------
# dépendances optionnelles (classe de main, Nash)
# ----------------------------------------------------------------------------------------------------------------
try:  # écrit en parallèle par un autre agent : on s'en sert s'il existe
    from core.parser.handclass import classify_hand as _classify_hand
    HANDCLASS_SOURCE = "core.parser.handclass"
except Exception:  # pragma: no cover - secours
    _classify_hand = None
    HANDCLASS_SOURCE = "local"

try:
    from core.equity import hand_class as _hand_class169
except Exception:  # pragma: no cover
    _hand_class169 = None

_hu_push_freq: Optional[Callable[[str, float], float]] = None
_hu_call_freq: Optional[Callable[[str, float], float]] = None
NASH_SOURCE: Optional[str] = None
try:
    from core.nash import hu_call_freq as _hu_call_freq, hu_push_freq as _hu_push_freq  # type: ignore
    NASH_SOURCE = "core.nash"
except Exception:
    try:
        from core.nash.hu_pushfold import hu_call_freq as _hu_call_freq, hu_push_freq as _hu_push_freq  # type: ignore
        NASH_SOURCE = "core.nash.hu_pushfold"
    except Exception:  # pragma: no cover - Nash absent : critère sauté
        NASH_SOURCE = None

NASH_MAX_STACK_BB = 25.0          # borne de la grille HU (3..25 BB)
RANK_CHARS = "23456789TJQKA"
STRONG_CLASSES = ("two_pair", "set_plus", "straight_plus")
PAIR_CLASSES = ("weak_pair", "mid_pair", "top_pair", "overpair")
NO_PAIR_CLASSES = ("nothing", "draw")

PREFLOP_ORDER = {3: ("BTN", "SB", "BB"), 2: ("SB", "BB")}
POSTFLOP_ORDER = {3: ("SB", "BB", "BTN"), 2: ("BB", "SB")}


# ----------------------------------------------------------------------------------------------------------------
# événement
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class VillainEvent:
    """Un observable (ou un marqueur) pour un joueur dans une main. `detail` porte les chiffres."""
    tournament_id: int
    player: str
    event: str
    street: Optional[str]
    hand_id: str
    weight: float = 1.0
    detail: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# ----------------------------------------------------------------------------------------------------------------
# force d'une main montrée
# ----------------------------------------------------------------------------------------------------------------
def _rank(card: str) -> int:
    return RANK_CHARS.index(card[0].upper()) + 2


def _local_strength(cards: list[str], board: list[str]) -> tuple[str, Optional[int]]:
    """Secours minimal : paire du joueur par rapport au tableau (pas de quinte ni de couleur)."""
    h = [_rank(c) for c in cards]
    b = [_rank(c) for c in board]
    if h[0] == h[1]:
        if h[0] in b:
            return "set_plus", h[0]
        top, second = sorted(set(b), reverse=True)[:2] if len(set(b)) >= 2 else (max(b), max(b))
        return ("overpair" if h[0] > top else "mid_pair" if h[0] > second else "weak_pair"), h[0]
    hits = sorted({r for r in h if r in b}, reverse=True)
    if len(hits) == 2:
        return "two_pair", hits[0]
    if len(hits) == 1:
        top = max(b)
        return ("top_pair" if hits[0] == top else "mid_pair"), hits[0]
    return "nothing", None


def pair_order(cls: str, pair_rank: Optional[int], board: list[str]) -> Optional[int]:
    """0 = deux paires ou mieux ; 1 = top paire / overpair ; 2 = 2e paire… ; None = pas de paire."""
    if cls in STRONG_CLASSES:
        return 0
    if cls in PAIR_CLASSES and pair_rank is not None:
        above = {_rank(c) for c in board if _rank(c) > pair_rank}
        return 1 + len(above)
    return None


def hand_strength(cards: str, board: list[str]) -> Optional[dict]:
    """{cls, pair_rank, pair_order, source} pour deux cartes connues sur un tableau de 3 à 5 cartes."""
    hole = cards.split()
    if len(hole) != 2 or not 3 <= len(board) <= 5:
        return None
    try:
        if _classify_hand is not None:
            info = _classify_hand(cards, board)
            cls, pr, src = info.cls, info.pair_rank, HANDCLASS_SOURCE
        else:
            (cls, pr), src = _local_strength(hole, board), "local"
    except (ValueError, KeyError, IndexError):
        return None
    return {"cls": cls, "pair_rank": pr, "pair_order": pair_order(cls, pr, board), "source": src}


def _cls169(cards: Optional[str]) -> Optional[str]:
    if not cards or _hand_class169 is None:
        return None
    try:
        return _hand_class169(cards)
    except Exception:
        return None


def _nash_freq(kind: str, cls169: Optional[str], S: float) -> Optional[float]:
    """Fréquence Nash tête-à-tête (push en SB / call en BB) de la classe à S BB ; None si indisponible."""
    fn = _hu_push_freq if kind == "push" else _hu_call_freq
    if fn is None or cls169 is None or S <= 0 or S > NASH_MAX_STACK_BB:
        return None
    try:
        return round(float(fn(cls169, S)), 4)
    except Exception:  # pragma: no cover - cache Nash illisible
        return None


# ----------------------------------------------------------------------------------------------------------------
# ordre de parole
# ----------------------------------------------------------------------------------------------------------------
def acting_order(hand: Hand, street: str) -> list[str]:
    """Ordre de parole de la rue : préflop BTN, SB, BB (HU : SB, BB) ; postflop SB, BB, BTN (HU : BB, SB)."""
    table = PREFLOP_ORDER if street == "preflop" else POSTFLOP_ORDER
    wanted = table.get(hand.n_players)
    by_pos = {p.position: p.name for p in hand.players}
    if wanted and set(wanted) == set(by_pos) and len(by_pos) == hand.n_players:
        return [by_pos[x] for x in wanted]
    # secours par sièges (bouton mort, positions inattendues) : préflop après la BB, postflop après le bouton
    seats = sorted(hand.players, key=lambda p: p.seat)
    if street == "preflop":
        bb = next((p for p in seats if p.position == "BB"), None)
        anchor = bb.seat if bb else hand.button_seat
    else:
        anchor = hand.button_seat
    i = next((k for k, p in enumerate(seats) if p.seat > anchor), 0)
    names = [p.name for p in seats]
    return names[i:] + names[:i]


def _acts_before(order: list[str], a: str, b: str) -> bool:
    return a in order and b in order and order.index(a) < order.index(b)


def _in_position(order: list[str], player: str, live: list[str]) -> bool:
    """Vrai si le joueur parle en dernier parmi les joueurs encore en jeu."""
    live_in_order = [n for n in order if n in live]
    return bool(live_in_order) and live_in_order[-1] == player


# ----------------------------------------------------------------------------------------------------------------
# extraction
# ----------------------------------------------------------------------------------------------------------------
def extract_villain_events(hands: list[Hand]) -> list[VillainEvent]:
    """Tous les observables des adversaires (jamais du héros) sur une liste de mains d'un même tournoi."""
    out: list[VillainEvent] = []
    for h in hands:
        out.extend(hand_events(h))
    return out


def hand_events(hand: Hand) -> list[VillainEvent]:
    """Observables d'une main : préflop (limps, ouvertures, tapis, calls, folds), postflop (c-bet, donk, check-raise,
    relance river) et abattage (call-down, check-back fort, trois checks)."""
    hero = hand.hero
    bb = hand.bb or 1
    names = [p.name for p in hand.players]
    opponents = [n for n in names if n != hero]
    if not opponents:
        return []
    stack0 = {p.name: p.stack_start for p in hand.players}
    position = {p.name: p.position for p in hand.players}
    events: list[VillainEvent] = []

    def emit(player: str, event: str, street: Optional[str], detail: dict) -> None:
        events.append(VillainEvent(hand.tournament_id, player, event, street, hand.id, 1.0, detail))

    folded: set[str] = set()
    street: Optional[str] = None
    order: list[str] = []
    street_acts: list[Action] = []
    aggressor: dict[str, Optional[str]] = {}
    checked: dict[str, set[str]] = {}
    bet_seen: dict[str, bool] = {}
    calls_by: dict[str, set[str]] = {n: set() for n in names}
    checks_by: dict[str, set[str]] = {n: set() for n in names}
    bets_by: dict[str, set[str]] = {n: set() for n in names}
    n_raises_pre = 0
    limpers: list[str] = []
    entered: set[str] = set()

    for a in hand.actions:
        if a.street != street:
            street = a.street
            street_acts = []
            order = acting_order(hand, street)
            checked[street] = set()
            bet_seen[street] = False
            aggressor.setdefault(street, None)
        if a.voluntary:
            p = a.player
            live = [n for n in names if n not in folded]
            opp_live = [n for n in live if n != p]
            eff_chips = min(stack0[p], max(stack0[o] for o in opp_live)) if opp_live else stack0[p]
            eff_bb = eff_chips / bb
            base = {
                "position": position[p], "heads_up": hand.heads_up, "eff_bb": round(eff_bb, 2),
                "band": depth_band(eff_bb), "stack_bb": round(stack0[p] / bb, 2), "hand_idx": hand.idx, "ord": a.ord,
                "players_live": len(live), "pot_bb": round(a.pot_before / bb, 2),
            }
            if p != hero:
                if street == "preflop":
                    _preflop_events(hand, a, base, street_acts, n_raises_pre, limpers, entered, stack0, emit)
                else:
                    _postflop_events(hand, a, base, street, order, live, aggressor, bet_seen, checked, emit)
            # état
            if a.type == "fold":
                folded.add(p)
            elif a.type == "check":
                checked[street].add(p)
                if street != "preflop":
                    checks_by[p].add(street)
            elif a.type == "call":
                if street == "preflop" and n_raises_pre == 0:
                    limpers.append(p)
                elif street != "preflop":
                    calls_by[p].add(street)
            if a.aggressive:
                aggressor[street] = p
                bet_seen[street] = True
                if street != "preflop":
                    bets_by[p].add(street)
                if street == "preflop":
                    n_raises_pre += 1
            if street == "preflop" and p not in entered:
                entered.add(p)
        street_acts.append(a)

    _showdown_events(hand, opponents, folded, calls_by, checks_by, bets_by, checked, bet_seen, emit)
    return events


def _preflop_events(hand: Hand, a: Action, base: dict, street_acts: list[Action], n_raises_pre: int,
                    limpers: list[str], entered: set[str], stack0: dict[str, int], emit) -> None:
    p = a.player
    bb = hand.bb or 1
    pos = base["position"]
    hu = hand.heads_up
    facing_raise = n_raises_pre > 0
    raises = [x for x in street_acts if x.aggressive]
    last_raise = raises[-1] if raises else None
    facing_allin = bool(last_raise is not None and (last_raise.is_allin or (a.to_call > 0 and a.to_call >= a.stack_before)))
    facing = "shove" if (facing_raise and facing_allin) else "raise" if facing_raise else "limp" if limpers else "nothing"
    first_in = facing == "nothing" and pos != "BB"
    after_limp = p in limpers
    shown = hand.shown.get(p)
    if p not in entered:
        emit(p, "preflop_entry", "preflop", {
            **base, "vpip": a.type in ("call", "raise"), "action": a.type, "facing": facing, "first_in": first_in,
            "n_raises_before": n_raises_pre, "to_call_bb": round(a.to_call / bb, 2),
        })
    if a.type == "call" and not facing_raise:
        if pos == "BTN" and not hu and not limpers:
            emit(p, "btn_open_limp", "preflop", dict(base))
        elif pos == "SB":
            emit(p, "sb_limp", "preflop", {**base, "first_in": not limpers, "over_limp": bool(limpers)})
    elif a.type == "raise" and not facing_raise:
        iso = bool(limpers)
        if a.is_allin:
            cls = _cls169(shown)
            nash = _nash_freq("push", cls, base["eff_bb"]) if (hu and pos == "SB" and not iso) else None
            emit(p, "open_shove", "preflop", {
                **base, "iso": iso, "size_bb": round(a.to_amount / bb, 2), "cards": shown, "cls169": cls,
                "nash_freq": nash, "nash_source": NASH_SOURCE if nash is not None else None, "allin_aggressive": True,
            })
        else:
            emit(p, "open_raise", "preflop", {**base, "iso": iso, "size_bb": round(a.to_amount / bb, 2)})
    elif a.type == "raise" and facing_raise:
        emit(p, "three_bet", "preflop", {
            **base, "is_allin": a.is_allin, "size_bb": round(a.to_amount / bb, 2), "n_raises_before": n_raises_pre,
            "facing_allin": facing_allin, "after_limp": after_limp,
            "allin_aggressive": bool(a.is_allin and not facing_allin),   # sur-relance à tapis face à un tapis = call
        })
    elif a.type == "call" and facing_raise:
        if facing_allin or a.is_allin:
            shover = last_raise.player if last_raise else None
            S = round(min(stack0[p], stack0[shover]) / bb, 2) if shover else base["eff_bb"]
            cls = _cls169(shown)
            open_shove_hu = bool(hu and pos == "BB" and n_raises_pre == 1 and last_raise is not None
                                 and last_raise.is_allin and shover not in limpers)
            nash = _nash_freq("call", cls, S) if open_shove_hu else None
            emit(p, "call_shove", "preflop", {
                **base, "S": S, "shover": shover, "cards": shown, "cls169": cls, "n_raises_before": n_raises_pre,
                "nash_freq": nash, "nash_source": NASH_SOURCE if nash is not None else None, "after_limp": after_limp,
            })
        else:
            emit(p, "call_raise", "preflop", {
                **base, "size_bb": round(last_raise.to_amount / bb, 2) if last_raise else None,
                "n_raises_before": n_raises_pre, "after_limp": after_limp,
            })
    elif a.type == "fold":
        emit(p, "preflop_fold", "preflop", {
            **base, "facing": facing, "after_limp": after_limp,
            "size_bb": round(last_raise.to_amount / bb, 2) if last_raise else None,
        })


def _postflop_events(hand: Hand, a: Action, base: dict, street: str, order: list[str], live: list[str],
                     aggressor: dict[str, Optional[str]], bet_seen: dict[str, bool], checked: dict[str, set[str]],
                     emit) -> None:
    p = a.player
    prev = STREETS[STREET_INDEX[street] - 1]
    prev_aggr = aggressor.get(prev)
    pct = round(a.amount / a.pot_before, 3) if a.pot_before > 0 else None
    base = {**base, "is_allin": a.is_allin, "pct_pot": pct, "in_position": _in_position(order, p, live),
            "limped_pot": aggressor.get("preflop") is None}
    if a.type == "bet":
        first_bet = not bet_seen[street]
        if street == "flop" and prev_aggr == p and first_bet:
            emit(p, "cbet", street, base)
        elif (prev_aggr is not None and prev_aggr != p and prev_aggr in live and first_bet
              and _acts_before(order, p, prev_aggr)):
            emit(p, "donk", street, {**base, "vs": prev_aggr})
        else:
            emit(p, "bet", street, {**base, "kind": "barrel" if prev_aggr == p else "stab"})
    elif a.type == "raise":
        cr = p in checked[street]
        if cr:
            emit(p, "check_raise", street, base)
        if street == "river":
            emit(p, "river_raise", street, {**base, "check_raise": cr})


def _showdown_events(hand: Hand, opponents: list[str], folded: set[str], calls_by, checks_by, bets_by, checked,
                     bet_seen, emit) -> None:
    if not hand.went_to_showdown or len(hand.board) < 5:
        return
    board = list(hand.board)
    river_order = acting_order(hand, "river")
    live = [n for n in (p.name for p in hand.players) if n not in folded]
    for p in opponents:
        if p in folded:
            continue
        cards = hand.shown.get(p)
        if not cards:
            continue
        st = hand_strength(cards, board)
        if st is None:
            continue
        common = {"cards": cards, "board": " ".join(board), "hand_idx": hand.idx, **st}
        streets_called = sorted(calls_by[p], key=STREET_INDEX.get)
        if len(streets_called) >= 2:
            emit(p, "call_down_showdown", "river", {**common, "streets": streets_called,
                                                     "n_streets": len(streets_called)})
        if p in checked.get("river", set()) and not bet_seen.get("river", False):
            emit(p, "river_check_showdown", "river", {**common, "strong": st["cls"] in STRONG_CLASSES,
                                                       "in_position": _in_position(river_order, p, live)})
        if {"flop", "turn", "river"} <= checks_by[p] and not bets_by[p]:
            emit(p, "three_checks_showdown", "river", {**common, "no_pair": st["cls"] in NO_PAIR_CLASSES,
                                                        "no_calls": not calls_by[p],
                                                        "in_position": _in_position(river_order, p, live)})


# ----------------------------------------------------------------------------------------------------------------
# utilitaires d'agrégation
# ----------------------------------------------------------------------------------------------------------------
def events_by_player(events: list[VillainEvent]) -> dict[str, list[VillainEvent]]:
    out: dict[str, list[VillainEvent]] = {}
    for e in events:
        out.setdefault(e.player, []).append(e)
    return out


def count_events(events: list[VillainEvent]) -> Counter:
    return Counter(e.event for e in events)

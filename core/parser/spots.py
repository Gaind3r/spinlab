"""Extraction des « spots » (section 5.3) : une ligne par décision volontaire du héros.

L'état au moment d'agir (pot, à payer, tapis, engagement par rue, agresseurs, limpeurs) est reconstitué en rejouant
`hand.actions`. Tout est pur : pas de base, pas de web. Les décisions non couvertes par la spec sont consignées dans
`core/parser/NOTES_SPOTS.md`.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import timezone
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

from core.equity.engine import hand_class
from core.models import STREET_INDEX, Action, Hand
from core.parser.handclass import board_texture, classify_hand, preflop_rank

PARIS = ZoneInfo("Europe/Paris")
DEPTH_BANDS = ("≤7", "8–12", "13–17", "18–25")
SIZE_BANDS = ("<45", "45–80", "80–120", ">120", "all-in")
FACINGS = ("nothing", "limp", "minraise", "raise", "3bet", "shove", "bet", "raise_postflop", "checkraise", "donk")
FACINGS_PREFLOP_AGGRESSIVE = ("minraise", "raise", "3bet", "shove")
FACINGS_POSTFLOP_AGGRESSIVE = ("bet", "raise_postflop", "checkraise", "donk", "shove")
ACTIONS_TAKEN = ("fold", "check", "call", "limp", "minraise", "raise", "3bet", "shove", "bet", "checkraise", "donk",
                 "iso", "complete")
DEEP_FROM_BB = 25.5               # ≥ 26 BB (arrondi) → bande 18–25 + features["deep"]
SHOVE_FRACTION = 0.5              # préflop : à payer ≥ 50 % du tapis effectif restant → « shove »
VILLAIN_DEEP_BB = 15.0


# ----------------------------------------------------------------------------------------------------------------
# bandes
# ----------------------------------------------------------------------------------------------------------------
def depth_band(eff_stack_bb: float) -> str:
    """≤7 / 8–12 / 13–17 / 18–25 (les tapis ≥ 26 BB restent dans 18–25, cf. `is_deep`)."""
    if eff_stack_bb < 7.5:
        return DEPTH_BANDS[0]
    if eff_stack_bb < 12.5:
        return DEPTH_BANDS[1]
    if eff_stack_bb < 17.5:
        return DEPTH_BANDS[2]
    return DEPTH_BANDS[3]


def is_deep(eff_stack_bb: float) -> bool:
    return eff_stack_bb >= DEEP_FROM_BB


def size_band(pct_pot: Optional[float], allin: bool = False) -> Optional[str]:
    """Bande de taille en % du pot avant la mise : <45 / 45–80 / 80–120 / >120 / all-in."""
    if allin:
        return "all-in"
    if pct_pot is None:
        return None
    if pct_pot < 45:
        return "<45"
    if pct_pot < 80:
        return "45–80"
    if pct_pot <= 120:
        return "80–120"
    return ">120"


def pct_of_pot(action: Action) -> Optional[float]:
    """Jetons ajoutés par l'action en % du pot avant l'action."""
    if action.pot_before <= 0:
        return None
    return round(100.0 * action.amount / action.pot_before, 1)


# ----------------------------------------------------------------------------------------------------------------
# ordre de parole et adversaires
# ----------------------------------------------------------------------------------------------------------------
def acting_order(hand: Hand, street: str) -> list[str]:
    """Joueurs dans l'ordre de parole de la rue (par sièges) : préflop après la BB, postflop après le bouton."""
    seats = sorted(hand.players, key=lambda p: p.seat)
    if street == "preflop":
        bb = next((p for p in seats if p.position == "BB"), None)
        anchor = bb.seat if bb else hand.button_seat
    else:
        anchor = hand.button_seat
    idx = next((i for i, p in enumerate(seats) if p.seat > anchor), 0)
    names = [p.name for p in seats]
    return names[idx:] + names[:idx]


def next_live_left(order: Sequence[str], hero: str, live: set[str]) -> Optional[str]:
    """Adversaire encore en jeu le plus proche à gauche du héros (le prochain à parler)."""
    if hero not in order:
        cands = [n for n in order if n in live and n != hero]
        return cands[0] if cands else None
    i = order.index(hero)
    for k in range(1, len(order)):
        n = order[(i + k) % len(order)]
        if n in live and n != hero:
            return n
    return None


def preflop_limpers(prior: Sequence[Action]) -> list[str]:
    """Joueurs qui ont payé la BB avant toute relance (héros compris)."""
    out: list[str] = []
    for a in prior:
        if a.type == "raise":
            break
        if a.type == "call":
            out.append(a.player)
    return out


def is_shove(aggr: Action, to_call: int, hero_remaining: int, villain_remaining: int, street: str = "preflop") -> bool:
    """Mise/relance adverse « à tapis » : annoncée all-in, ou payer met le héros à tapis ; préflop aussi quand
    à payer ≥ 50 % du tapis effectif restant (plus petit des tapis restants du héros et de l'adversaire après sa
    relance)."""
    if aggr.is_allin:
        return True
    if hero_remaining > 0 and to_call >= hero_remaining:
        return True
    if street != "preflop":
        return False
    eff_remaining = min(hero_remaining, villain_remaining)
    return eff_remaining > 0 and to_call >= SHOVE_FRACTION * eff_remaining


# ----------------------------------------------------------------------------------------------------------------
# facing
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class FacingInfo:
    facing: str
    facing_raw: str                               # avant la requalification en « shove »
    villain: Optional[str]
    aggressive_action: Optional[Action]           # mise/relance adverse affrontée
    size_pct_pot: Optional[float]
    n_raises: int                                 # relances sur la rue avant la décision (préflop : toutes)
    limpers: list[str] = field(default_factory=list)
    hero_checked: bool = False

    @property
    def size_band(self) -> Optional[str]:
        if self.facing in ("nothing", "limp"):
            return None
        return size_band(self.size_pct_pot, allin=(self.facing == "shove"))


def facing_from_actions(street: str, hero: str, prior: Sequence[Action], bb: int, to_call: int,
                        hero_remaining: int, remaining: dict[str, int], live: set[str], order: Sequence[str],
                        prev_aggressor: Optional[str] = None) -> FacingInfo:
    """Qualifie ce que le héros affronte à partir des actions de la rue qui précèdent sa décision (blindes
    comprises). Pur : `remaining` = tapis restants au moment de la décision, `live` = joueurs non couchés,
    `order` = ordre de parole de la rue, `prev_aggressor` = dernier agresseur de la rue précédente."""
    vol = [a for a in prior if a.voluntary]
    aggr = [a for a in vol if a.aggressive]
    last = aggr[-1] if aggr else None
    hero_checked = any(a.player == hero and a.type == "check" for a in vol)
    n_raises = sum(1 for a in vol if a.type == "raise")
    limpers = preflop_limpers(prior) if street == "preflop" else []
    if last is None or last.player == hero:
        if street == "preflop":
            opp_limpers = [n for n in limpers if n != hero]
            if opp_limpers:
                return FacingInfo("limp", "limp", opp_limpers[0], None, None, n_raises, limpers, hero_checked)
        return FacingInfo("nothing", "nothing", next_live_left(order, hero, live), None, None, n_raises, limpers,
                          hero_checked)
    villain = last.player
    if street == "preflop":
        if n_raises >= 2:
            raw = "3bet"
        elif last.to_amount == 2 * bb:
            raw = "minraise"
        else:
            raw = "raise"
    elif last.type == "bet":
        donk = (prev_aggressor is not None and villain != prev_aggressor and prev_aggressor in live
                and prev_aggressor in order and villain in order
                and order.index(villain) < order.index(prev_aggressor))
        raw = "donk" if donk else "bet"
    else:
        villain_checked = any(a.player == villain and a.type == "check" for a in vol)
        raw = "checkraise" if villain_checked else "raise_postflop"
    facing = "shove" if is_shove(last, to_call, hero_remaining, remaining.get(villain, 0), street) else raw
    return FacingInfo(facing, raw, villain, last, pct_of_pot(last), n_raises, limpers, hero_checked)


# ----------------------------------------------------------------------------------------------------------------
# action du héros
# ----------------------------------------------------------------------------------------------------------------
def action_taken_label(action: Action, street: str, hero_position: str, n_dealt: int, bb: int,
                       n_raises_before: int, limpers_before: Sequence[str], hero_checked: bool,
                       prev_aggressor: Optional[str], live: set[str], order: Sequence[str]) -> str:
    """Étiquette de la décision du héros (fold / check / call / limp / complete / minraise / raise / 3bet / iso /
    shove / bet / donk / checkraise)."""
    hero = action.player
    t = action.type
    if t in ("fold", "check"):
        return t
    if t == "call":
        if street == "preflop" and n_raises_before == 0:
            return "complete" if (hero_position == "SB" and n_dealt > 2) else "limp"
        return "call"
    if action.is_allin:
        return "shove"
    if t == "raise":
        if street != "preflop":
            return "checkraise" if hero_checked else "raise"
        if n_raises_before >= 1:
            return "3bet"
        if any(n != hero for n in limpers_before):
            return "iso"
        return "minraise" if action.to_amount == 2 * bb else "raise"
    # bet
    donk = (prev_aggressor is not None and prev_aggressor != hero and prev_aggressor in live
            and hero in order and prev_aggressor in order and order.index(hero) < order.index(prev_aggressor))
    return "donk" if donk else "bet"


# ----------------------------------------------------------------------------------------------------------------
# Spot
# ----------------------------------------------------------------------------------------------------------------
@dataclass
class Spot:
    hand_id: str
    tournament_id: int
    action_ord: int
    street: str
    players_in_hand: int
    hero_position: str
    heads_up: bool
    eff_stack_bb: float
    depth_band: str
    facing: str
    facing_size_band: Optional[str]
    villain: Optional[str]
    villain_stack_bb: Optional[float]
    villain_deep: Optional[bool]
    villain_type: Optional[str]
    pot_bb: float
    to_call_bb: float
    pot_odds: Optional[float]
    spr: Optional[float]
    hero_hand_class: Optional[str]
    hero_hand_detail: dict
    board_texture: dict
    action_taken: str
    size_taken_pct_pot: Optional[float]
    villain_shown: Optional[str]
    tables_open: Optional[int]
    session_minute: Optional[int]
    after_midnight: Optional[bool]
    post_loss_window: Optional[bool]
    node_key: str
    features: dict

    def to_row(self) -> dict:
        """Dict prêt pour SQLite (table `spots`) : booléens en entiers, dicts sérialisés en JSON."""
        d = asdict(self)
        for k in ("hero_hand_detail", "board_texture", "features"):
            d[k + "_json"] = json.dumps(d.pop(k), ensure_ascii=False, sort_keys=True)
        for k in ("heads_up", "villain_deep", "after_midnight", "post_loss_window"):
            d[k] = None if d[k] is None else int(bool(d[k]))
        return d


def make_node_key(street: str, players_in_hand: int, hero_position: str, facing: str, band: str,
                  facing_size_band: Optional[str]) -> str:
    return f"{street}|{players_in_hand}|{hero_position}|{facing}|{band}|{facing_size_band or '-'}"


def after_midnight_paris(played_at) -> bool:
    """Vrai entre 0 h et 6 h, heure de Paris (R8 : « pas après minuit »)."""
    if played_at.tzinfo is None:
        played_at = played_at.replace(tzinfo=timezone.utc)
    return played_at.astimezone(PARIS).hour < 6


# ----------------------------------------------------------------------------------------------------------------
# extraction
# ----------------------------------------------------------------------------------------------------------------
def extract_spots(hand: Hand, context: Optional[dict] = None) -> list[Spot]:
    """Une ligne par décision volontaire du héros (fold / check / call / bet / raise ; pas les blindes)."""
    ctx = context or {}
    hero = hand.hero
    bb = hand.bb or 1
    try:
        hero_player = hand.hero_player
    except KeyError:
        return []
    stack_start = {p.name: p.stack_start for p in hand.players}
    remaining = dict(stack_start)
    folded: set[str] = set()
    allin: set[str] = set()
    aggressor: dict[str, Optional[str]] = {}
    orders: dict[str, list[str]] = {}
    street: Optional[str] = None
    street_actions: list[Action] = []
    pot_street_start = 0
    n_raises_pre = 0
    spots: list[Spot] = []

    after_midnight = ctx.get("after_midnight") if "after_midnight" in ctx else after_midnight_paris(hand.played_at)
    hero_cls169 = hand_class(hand.hero_cards) if hand.hero_cards else None

    for a in hand.actions:
        if a.street != street:
            street = a.street
            street_actions = []
            pot_street_start = a.pot_before
            aggressor.setdefault(street, None)
            orders[street] = acting_order(hand, street)
        if a.player == hero and a.voluntary:
            spots.append(_build_spot(
                hand, a, ctx, hero_player.position, hero_cls169, street_actions, stack_start, remaining, folded,
                allin, aggressor, orders[street], pot_street_start, n_raises_pre, after_midnight,
            ))
        # mise à jour de l'état
        street_actions.append(a)
        remaining[a.player] = a.stack_before - a.amount
        if a.type == "fold":
            folded.add(a.player)
        if a.is_allin:
            allin.add(a.player)
        if a.aggressive:
            aggressor[street] = a.player
        if street == "preflop" and a.type == "raise":
            n_raises_pre += 1
    return spots


def _prev_street(street: str) -> Optional[str]:
    i = STREET_INDEX[street]
    return None if i == 0 else list(STREET_INDEX)[i - 1]


def _build_spot(hand: Hand, a: Action, ctx: dict, hero_position: str, hero_cls169: Optional[str],
                street_actions: list[Action], stack_start: dict[str, int], remaining: dict[str, int],
                folded: set[str], allin: set[str], aggressor: dict[str, Optional[str]], order: list[str],
                pot_street_start: int, n_raises_pre: int, after_midnight: Optional[bool]) -> Spot:
    hero = hand.hero
    bb = hand.bb or 1
    street = a.street
    live = {p.name for p in hand.players if p.name not in folded}
    opps = [n for n in live if n != hero]
    players_live = len([n for n in live if n not in allin])
    prev = _prev_street(street)
    prev_aggressor = aggressor.get(prev) if prev else None

    info = facing_from_actions(street, hero, street_actions, bb, a.to_call, a.stack_before, remaining, live, order,
                               prev_aggressor)
    villain = info.villain
    eff_chips = min([stack_start[hero]] + [stack_start[o] for o in opps]) if opps else stack_start[hero]
    eff_bb = eff_chips / bb
    band = depth_band(eff_bb)

    street_commit = {}
    for x in street_actions:
        if x.type not in ("post_ante", "post_dead"):
            street_commit[x.player] = x.to_amount
    hero_commit = street_commit.get(hero, 0)
    hero_start_street = a.stack_before + hero_commit

    spr = None
    spr_now = None
    if street != "preflop" and pot_street_start > 0:
        ref = villain if villain in live else None
        if ref:
            v_start = remaining.get(ref, 0) + street_commit.get(ref, 0)
            v_now = remaining.get(ref, 0)
        else:
            v_start = max((remaining.get(o, 0) + street_commit.get(o, 0) for o in opps), default=0)
            v_now = max((remaining.get(o, 0) for o in opps), default=0)
        spr = round(min(hero_start_street, v_start) / pot_street_start, 2)
        if a.pot_before > 0:
            spr_now = round(min(a.stack_before, v_now) / a.pot_before, 2)

    # main du héros
    board = hand.board_at(street)
    detail: dict = {}
    texture: dict = {}
    hero_class: Optional[str] = None
    if street == "preflop":
        if hero_cls169:
            hero_class = hero_cls169
            detail = {"rank169": preflop_rank(hero_cls169), "cls": hero_cls169}
    elif hand.hero_cards and len(board) >= 3:
        hc = classify_hand(hand.hero_cards, board)
        hero_class = hc.cls
        detail = hc.to_dict()
        texture = board_texture(board, eff_bb)

    # action du héros
    limpers = preflop_limpers(street_actions) if street == "preflop" else []
    taken = action_taken_label(a, street, hero_position, hand.n_players, bb, n_raises_pre, limpers,
                               info.hero_checked, prev_aggressor, live, order)
    size_pct = pct_of_pot(a) if (street != "preflop" and a.aggressive) else None
    size_bb = round(a.to_amount / bb, 2) if (street == "preflop" and a.type in ("call", "raise")) else None
    to_call = a.to_call
    pot_odds = round(to_call / (a.pot_before + to_call), 4) if to_call > 0 else None
    allin_decision = bool(a.is_allin or (to_call > 0 and to_call >= a.stack_before))

    features = {
        "players_live": players_live,
        "players_dealt": hand.n_players,
        "hero_stack_bb": round(stack_start[hero] / bb, 2),
        "hero_stack_chips": stack_start[hero],
        "hero_remaining_chips": a.stack_before,
        "eff_stack_chips": eff_chips,
        "eff_stack_vs_villain_bb": round(min(stack_start[hero], stack_start[villain]) / bb, 2) if villain else None,
        "pot_chips": a.pot_before,
        "to_call_chips": to_call,
        "bb": bb,
        "sb": hand.sb,
        "ante": hand.ante,
        "level": hand.level,
        "is_allin_decision": allin_decision,
        "aggressor_prev_street": prev_aggressor,
        "hero_was_aggressor_prev_street": prev_aggressor == hero,
        "last_aggressor_street": aggressor.get(street),
        "limpers": limpers,
        "hero_limped": hero in limpers,
        "n_raises_preflop": n_raises_pre,
        "size_bb": size_bb,
        "facing_raw": info.facing_raw,
        "facing_size_pct_pot": info.size_pct_pot,
        "facing_size_bb": round(info.aggressive_action.to_amount / bb, 2) if info.aggressive_action else None,
        "villain_remaining_chips": remaining.get(villain) if villain else None,
        "villains_live": opps,
        "board": list(board),
        "street_index": STREET_INDEX[street],
        "spr_at_decision": spr_now,
        "hero_cards": hand.hero_cards,
        "deep": is_deep(eff_bb),
        "action_type": a.type,
        "action_amount_chips": a.amount,
    }
    facing_band = info.size_band
    return Spot(
        hand_id=hand.id,
        tournament_id=hand.tournament_id,
        action_ord=a.ord,
        street=street,
        players_in_hand=len(live),
        hero_position=hero_position,
        heads_up=hand.heads_up,
        eff_stack_bb=round(eff_bb, 2),
        depth_band=band,
        facing=info.facing,
        facing_size_band=facing_band,
        villain=villain,
        villain_stack_bb=round(stack_start[villain] / bb, 2) if villain else None,
        villain_deep=(stack_start[villain] / bb >= VILLAIN_DEEP_BB) if villain else None,
        villain_type=None,
        pot_bb=round(a.pot_before / bb, 2),
        to_call_bb=round(to_call / bb, 2),
        pot_odds=pot_odds,
        spr=spr,
        hero_hand_class=hero_class,
        hero_hand_detail=detail,
        board_texture=texture,
        action_taken=taken,
        size_taken_pct_pot=size_pct,
        villain_shown=hand.shown.get(villain) if villain else None,
        tables_open=ctx.get("tables_open"),
        session_minute=ctx.get("session_minute"),
        after_midnight=after_midnight,
        post_loss_window=ctx.get("post_loss_window"),
        node_key=make_node_key(street, len(live), hero_position, info.facing, band, facing_band),
        features=features,
    )

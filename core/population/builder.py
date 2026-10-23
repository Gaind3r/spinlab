"""Construction des stats de population (6.4) à partir des mains : occasions puis agrégats par
(stake, node_key, depth_band, villain_type) × métrique × fenêtre (cumul / 60 j ou 1 000 parties / demi-vie 500).

Deux perspectives :
- **réponses aux actions du joueur** (clé = nœud du héros, métriques `fold_to_bet@<taille>`, `fold_to_iso`,
  `fold_to_shove_over_limp`, `call_shove_rate`, `fold_to_minraise`, `fold_to_cbet@…`, `fold_to_raise@…`) ;
- **fréquences spontanées des adversaires** (clé = nœud de l'adversaire vu comme héros, métriques `v_limp_rate`,
  `v_shove_rate`, `v_open_raise_rate`, `v_cbet_rate`, `v_donk_rate`, `v_river_bet_rate`, `v_river_raise_rate`,
  `v_fold_vs_bet@…`, `v_call_shove_rate`) et **ranges montrées** (`v_shown:<action>` : distribution par classe de main).
Biais de sélection (6.4) : les ranges montrées ne contiennent que les mains arrivées à l'abattage.
"""
from __future__ import annotations

import dataclasses
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Iterable, Optional, Sequence

from core.equity import class_combos, hand_class
from core.models import Hand
from core.parser.spots import Spot, extract_spots
from core.population.stats import size_band
from core.population.store import StatRow

AGGRESSIVE_HERO = {"bet", "donk", "raise", "checkraise", "shove", "iso", "minraise", "3bet"}
EWMA_HALF_LIFE_GAMES = 500
WINDOW_DAYS = 60
WINDOW_GAMES = 1000

LabelFn = Callable[[int, str], str]


def default_label(tournament_id: int, player: str) -> str:
    return "unknown"


@dataclass
class Occasion:
    stake: float
    tournament_id: int
    hand_id: str
    played_at: datetime
    game_index: int                 # rang de la partie dans la limite (ordre chronologique)
    node_key: str
    depth_band: str
    villain: str
    villain_type: str
    metric: str
    success: float                  # 0 / 1 (ou poids)
    shown_class: Optional[str] = None
    detail: dict = field(default_factory=dict)


def villain_view(hand: Hand, name: str) -> Hand:
    """La même main vue par l'adversaire `name` (ses cartes si montrées), pour réutiliser `extract_spots`."""
    p = hand.player(name)
    return dataclasses.replace(hand, hero=name, hero_cards=p.cards)


def _responders(hand: Hand, hero_action_ord: int, hero: str) -> list[tuple[str, str]]:
    """Réponses des adversaires à l'action agressive du héros sur la même rue : [(joueur, fold/call/raise)]."""
    acts = hand.actions
    street = acts[hero_action_ord].street
    seen: dict[str, str] = {}
    for a in acts[hero_action_ord + 1:]:
        if a.street != street:
            break
        if a.player == hero:
            break
        if not a.voluntary or a.player in seen:
            continue
        seen[a.player] = "fold" if a.type == "fold" else ("raise" if a.type == "raise" else ("call" if a.type == "call" else "check"))
    return [(p, r) for p, r in seen.items() if r != "check"]


def _band_of_hero_size(spot: Spot) -> Optional[str]:
    """Bande de taille de l'action du héros. `size_taken_pct_pot` est en **pour cent** (25.0 = 25 % du pot)."""
    f = spot.features or {}
    if f.get("is_allin_decision") and spot.action_taken == "shove":
        return "all-in"
    if spot.size_taken_pct_pot is None:
        return None
    return size_band(spot.size_taken_pct_pot / 100.0)


def hero_occasions(hand: Hand, stake: float, game_index: int, label_fn: LabelFn, spots: Optional[Sequence[Spot]] = None) -> list[Occasion]:
    out: list[Occasion] = []
    spots = spots if spots is not None else extract_spots(hand)
    for s in spots:
        if s.action_taken not in AGGRESSIVE_HERO:
            continue
        responders = _responders(hand, s.action_ord, hand.hero)
        if not responders:
            continue
        band = _band_of_hero_size(s)
        f = s.features or {}
        metrics: list[str] = []
        if s.street == "preflop":
            if s.action_taken in ("minraise", "raise") and s.facing in ("nothing",):
                metrics = ["fold_to_minraise" if s.action_taken == "minraise" else "fold_to_open_raise"]
            elif s.action_taken == "iso":
                metrics = ["fold_to_iso"]
            elif s.action_taken == "shove" and s.facing == "limp":
                metrics = ["fold_to_shove_over_limp"]
            elif s.action_taken == "shove" and s.facing == "nothing":
                metrics = ["fold_to_shove", "call_shove_rate"]
            elif s.action_taken == "shove" and s.facing in ("minraise", "raise", "3bet"):
                metrics = ["fold_to_3bet_shove"]
            elif s.action_taken == "3bet":
                metrics = ["fold_to_3bet"]
        else:
            if s.action_taken in ("bet", "donk"):
                metrics = [f"fold_to_bet@{band}" if band else "fold_to_bet"]
                if s.street == "flop" and f.get("hero_was_aggressor_prev_street"):
                    metrics.append(f"fold_to_cbet@{band}" if band else "fold_to_cbet")
                if s.street == "river":
                    metrics.append(f"call_river_bet@{band}" if band else "call_river_bet")
            elif s.action_taken in ("raise", "checkraise"):
                metrics = [f"fold_to_raise@{band}" if band else "fold_to_raise"]
            elif s.action_taken == "shove":
                metrics = ["fold_to_shove_post"]
        if not metrics:
            continue
        for villain, resp in responders:
            vt = label_fn(hand.tournament_id, villain)
            for m in metrics:
                if m.startswith("call_shove") or m.startswith("call_river"):
                    success = 1.0 if resp in ("call", "raise") else 0.0
                else:
                    success = 1.0 if resp == "fold" else 0.0
                occ = Occasion(stake, hand.tournament_id, hand.id, hand.played_at, game_index, s.node_key, s.depth_band,
                               villain, vt, m, success, detail={"hero_action": s.action_taken, "size_band": band,
                                                                "villain_bb": hand.player(villain).stack_start / hand.bb,
                                                                "eff_bb": s.eff_stack_bb})
                out.append(occ)
                # range montrée de l'adversaire qui a payé/relancé notre action
                vp = hand.player(villain)
                if resp in ("call", "raise") and vp.cards:
                    cls = _class_at(vp.cards, hand, s.street)
                    out.append(Occasion(stake, hand.tournament_id, hand.id, hand.played_at, game_index, s.node_key, s.depth_band,
                                        villain, vt, f"shown:{resp}_vs_{m.split('@')[0]}", 1.0, shown_class=cls,
                                        detail={"cards": vp.cards}))
    return out


def _class_at(cards: str, hand: Hand, street: str) -> str:
    if street == "preflop":
        return hand_class(cards)
    from core.parser.handclass import classify_hand
    board = hand.board_at(street)
    try:
        return classify_hand(cards, board).cls
    except Exception:
        return "unknown"


def villain_occasions(hand: Hand, stake: float, game_index: int, label_fn: LabelFn) -> list[Occasion]:
    out: list[Occasion] = []
    for p in hand.players:
        if p.name == hand.hero:
            continue
        vt = label_fn(hand.tournament_id, p.name)
        try:
            vspots = extract_spots(villain_view(hand, p.name))
        except Exception:
            continue
        for s in vspots:
            f = s.features or {}
            a = s.action_taken
            metrics: list[tuple[str, float]] = []
            if s.street == "preflop":
                if s.facing == "nothing":
                    metrics += [("v_limp_rate", float(a in ("limp", "complete"))), ("v_shove_rate", float(a == "shove")),
                                ("v_open_raise_rate", float(a in ("minraise", "raise"))), ("v_open_fold_rate", float(a == "fold"))]
                    if a in ("minraise", "raise"):
                        metrics.append(("v_open_size_gt2bb", float((f.get("size_bb") or 0) > 2.0)))
                elif s.facing == "limp":
                    metrics += [("v_iso_rate", float(a in ("iso", "raise", "minraise"))), ("v_shove_over_limp_rate", float(a == "shove")),
                                ("v_fold_vs_limp", float(a == "fold"))]
                elif s.facing in ("minraise", "raise"):
                    metrics += [("v_fold_vs_minraise", float(a == "fold")), ("v_3bet_shove_rate", float(a == "shove")),
                                ("v_call_vs_minraise", float(a == "call"))]
                elif s.facing == "shove":
                    metrics += [("v_call_shove_rate", float(a == "call"))]
            else:
                if s.facing == "nothing":
                    if f.get("hero_was_aggressor_prev_street") and s.street == "flop":
                        metrics.append(("v_cbet_rate", float(a in ("bet", "donk"))))
                        if a in ("bet", "donk") and s.size_taken_pct_pot is not None:
                            metrics.append(("v_cbet_gt_half_pot", float(s.size_taken_pct_pot > 50.0)))
                    elif not f.get("hero_was_aggressor_prev_street"):
                        metrics.append(("v_donk_rate" if a == "donk" or (a == "bet" and f.get("aggressor_prev_street")) else "v_bet_rate", float(a in ("bet", "donk"))))
                    if s.street == "river":
                        metrics.append(("v_river_bet_rate", float(a in ("bet", "donk"))))
                elif s.facing in ("bet", "donk"):
                    band = s.facing_size_band
                    metrics += [(f"v_fold_vs_bet@{band}" if band else "v_fold_vs_bet", float(a == "fold")),
                                (f"v_raise_vs_bet@{band}" if band else "v_raise_vs_bet", float(a in ("raise", "checkraise", "shove")))]
                    if s.street == "river":
                        metrics.append(("v_river_raise_rate", float(a in ("raise", "checkraise", "shove"))))
                elif s.facing in ("raise_postflop", "checkraise", "shove"):
                    metrics.append(("v_fold_vs_raise", float(a == "fold")))
            for m, succ in metrics:
                out.append(Occasion(stake, hand.tournament_id, hand.id, hand.played_at, game_index, s.node_key, s.depth_band,
                                    p.name, vt, m, succ, detail={"villain_bb": p.stack_start / hand.bb, "eff_bb": s.eff_stack_bb,
                                                                 "size_band": s.facing_size_band}))
            # ranges montrées sur les actions de l'adversaire
            if p.cards and a in ("shove", "call", "raise", "checkraise", "bet", "donk", "3bet", "limp", "iso", "minraise"):
                if s.street == "preflop" and a not in ("shove", "call", "3bet"):
                    continue
                cls = _class_at(p.cards, hand, s.street)
                band = _band_of_hero_size(s) if a in ("bet", "donk", "raise", "checkraise") else None
                metric = f"v_shown:{a}" + (f"@{band}" if band else "")
                out.append(Occasion(stake, hand.tournament_id, hand.id, hand.played_at, game_index, s.node_key, s.depth_band,
                                    p.name, vt, metric, 1.0, shown_class=cls, detail={"cards": p.cards, "size_band": band}))
                if s.street != "preflop" and a in ("raise", "checkraise", "shove") and s.facing in ("bet", "donk"):
                    # relances postflop toutes tailles confondues (relance, check-raise, tapis) : effectifs poolés
                    out.append(Occasion(stake, hand.tournament_id, hand.id, hand.played_at, game_index, s.node_key, s.depth_band,
                                        p.name, vt, "v_shown:raise_any", 1.0, shown_class=cls, detail={"cards": p.cards}))
    return out


def coarse_key(node_key: str) -> str:
    """Clé grossière d'un nœud : rue et action affrontée seulement (`river|*|*|bet|*|*`), pour les ranges montrées
    (effectifs faibles : on poole positions, profondeurs et tailles, le repli fin → grossier est explicite)."""
    parts = node_key.split("|")
    if len(parts) < 4:
        return node_key
    return f"{parts[0]}|*|*|{parts[3]}|*|*"


def build_occasions(tournaments: Iterable[tuple[dict, list[Hand]]], label_fn: LabelFn = default_label,
                    spots_by_hand: Optional[dict[str, list[Spot]]] = None) -> list[Occasion]:
    """`tournaments` : (méta {id, stake, started_at}, mains) dans l'ordre chronologique. Les ranges montrées sont aussi
    émises sous leur clé grossière (rue × action affrontée)."""
    out: list[Occasion] = []
    idx_by_stake: dict[float, int] = defaultdict(int)
    for meta, hands in tournaments:
        stake = float(meta["stake"])
        idx_by_stake[stake] += 1
        gi = idx_by_stake[stake]
        for h in hands:
            spots = spots_by_hand.get(h.id) if spots_by_hand else None
            occ = hero_occasions(h, stake, gi, label_fn, spots) + villain_occasions(h, stake, gi, label_fn)
            out += occ
            for o in occ:
                if o.shown_class and "shown:" in o.metric:
                    out.append(dataclasses.replace(o, node_key=coarse_key(o.node_key), depth_band="all"))
    return out


# ----------------------------------------------------------------------------------------------------------------
def aggregate(occasions: Sequence[Occasion], now: Optional[datetime] = None) -> list[StatRow]:
    """Agrège par limite ; types `rec`/`reg`/`unknown` + `all` ; profondeur réelle + `all` ; trois fenêtres."""
    if not occasions:
        return []
    by_stake: dict[float, list[Occasion]] = defaultdict(list)
    for o in occasions:
        by_stake[o.stake].append(o)
    rows: list[StatRow] = []
    for stake, occs in by_stake.items():
        last_idx = max(o.game_index for o in occs)
        last_date = max(o.played_at for o in occs)
        win_start_date = last_date - timedelta(days=WINDOW_DAYS)
        win_start_idx = last_idx - WINDOW_GAMES
        acc: dict[tuple, list] = defaultdict(lambda: [0.0, 0.0, defaultdict(float), defaultdict(float)])
        for o in occs:
            weights = {"cumul": 1.0,
                       "60j": 1.0 if (o.played_at >= win_start_date and o.game_index > win_start_idx) else 0.0,
                       "ewma500": 0.5 ** ((last_idx - o.game_index) / EWMA_HALF_LIFE_GAMES)}
            for vt in {o.villain_type, "all"}:
                for depth in {o.depth_band, "all"}:
                    for w, wt in weights.items():
                        if wt == 0:
                            continue
                        a = acc[(stake, o.node_key, depth, vt, o.metric, w)]
                        a[0] += o.success * wt
                        a[1] += wt
                        if o.shown_class:
                            a[2][o.shown_class] += wt
                            if len(o.shown_class) <= 3 and o.shown_class[0].isupper():
                                a[3][o.shown_class] += wt
        for (stake_, node, depth, vt, metric, w), (s, t, dist, combos) in acc.items():
            extra = None
            if dist:
                extra = {"dist": {k: round(v, 3) for k, v in sorted(dist.items(), key=lambda kv: -kv[1])}}
                if combos:
                    extra["combos"] = {k: round(v, 3) for k, v in combos.items()}
            rows.append(StatRow(stake_, node, depth, vt, metric, round(s, 4), round(t, 4), w, extra))
    return rows

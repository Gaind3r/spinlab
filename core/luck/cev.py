"""CEV par main : chaque couche de pot où le héros est à tapis (cartes à venir) est remplacée par équité × couche.

Deux méthodes pour la rue de référence (`allin_luck_street`) :
- `last_action` : rue de la dernière action volontaire de la main (bilans 3–15) ;
- `hero_called` : rue de la dernière action volontaire du héros (bilan 15b ; défaut).
Elles ne diffèrent que dans les pots à 3 où l'action continue après que le héros est à tapis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from core.equity import equity_multi
from core.models import BOARD_CARDS_AT, Hand

METHODS = ("last_action", "hero_called")


@dataclass
class HandLuck:
    allin: bool = False                 # tapis avec cartes à venir impliquant le héros
    street: Optional[str] = None        # rue de référence
    equity: Optional[float] = None      # équité du héros dans la couche principale
    expected_chips: float = 0.0         # jetons attendus des couches à tapis
    actual_chips: float = 0.0           # jetons réellement ramassés sur ces couches
    won: Optional[float] = None         # 1 gagné / 0 perdu / 0.5 partagé (couche principale)
    contenders: list[str] = field(default_factory=list)
    layers: list[dict] = field(default_factory=list)
    note: str = ""

    @property
    def luck(self) -> float:
        """Jetons de chance = réel − attendu (positif = chanceux)."""
        return self.actual_chips - self.expected_chips if self.allin else 0.0


def _lock_street(hand: Hand, method: str) -> str:
    if method == "last_action":
        return hand.last_action_street()
    if method == "hero_called":
        return hand.hero_last_action_street()
    raise ValueError(method)


def _hero_collected_by_layer(hand: Hand, hero_name: str, layers) -> dict[int, int]:
    """Jetons ramassés par le héros, par indice de couche."""
    names = [n for (p, a, n) in hand.collected if p == hero_name]
    out: dict[int, int] = {}
    if names and len({n for (_, _, n) in hand.collected}) == len(layers) and all(
            n == "pot" or n == "main pot" or n.startswith("side pot") for n in names):
        for (p, a, n) in hand.collected:
            if p != hero_name:
                continue
            idx = 0 if n in ("pot", "main pot") else int(n.split()[-1])
            if idx < len(layers):
                out[idx] = out.get(idx, 0) + a
            else:
                out[len(layers) - 1] = out.get(len(layers) - 1, 0) + a
        return out
    left = hand.player(hero_name).collected
    # couches non contestées d'abord
    for li, layer in enumerate(layers):
        if layer.eligible == [hero_name]:
            take = min(left, layer.amount)
            out[li] = take
            left -= take
    for li, layer in enumerate(layers):
        if hero_name in layer.eligible and li not in out:
            take = min(left, layer.amount)
            out[li] = take
            left -= take
    return out


def hand_luck(hand: Hand, method: str = "hero_called") -> HandLuck:
    """Calcule la chance des tapis du héros sur une main (0 si pas de tapis avec cartes à venir)."""
    out = HandLuck()
    try:
        hero = hand.hero_player
    except KeyError:
        return out
    if hero.folded:
        return out
    live = hand.live_players
    if len(live) < 2:
        return out
    if not any(p.is_allin for p in live):
        return out
    street = _lock_street(hand, method)
    n_board = BOARD_CARDS_AT[street]
    if n_board >= 5:
        return out
    board = hand.board_at(street)
    if len(board) < n_board:
        # tableau incomplet dans le fichier (main coupée) : pas de correction
        out.note = "tableau incomplet"
        return out
    layers = hand.pot_layers()
    expected = 0.0
    actual = 0.0
    main_eq: Optional[float] = None
    contenders_main: list[str] = []
    # ramassé par couche : Winamax nomme les pots (« pot » / « main pot » / « side pot k ») dans l'ordre des couches ;
    # la mise non payée est rendue comme dernier side pot. Si les noms ne s'alignent pas sur les couches calculées,
    # on sert d'abord les couches non contestées puis le reste depuis le main pot.
    by_layer = _hero_collected_by_layer(hand, hero.name, layers)
    any_layer = False
    for li, layer in enumerate(layers):
        if hero.name not in layer.eligible:
            continue
        known = [n for n in layer.eligible if n == hero.name or hand.player(n).cards]
        unknown = [n for n in layer.eligible if n != hero.name and not hand.player(n).cards]
        if len(layer.eligible) == 1:
            eq = 1.0
        elif unknown and len(known) == 1:
            out.note = "cartes adverses inconnues"
            eq = None
        else:
            hands = [hero.cards or hand.hero_cards] + [hand.player(n).cards for n in known if n != hero.name]
            if not hands[0]:
                return HandLuck(note="cartes du héros inconnues")
            eq = equity_multi(hands, board)[0]
        take = by_layer.get(li, 0)
        if eq is None:
            continue
        any_layer = True
        expected += eq * layer.amount
        actual += take
        out.layers.append({"amount": layer.amount, "eligible": layer.eligible, "equity": round(eq, 4), "collected": take})
        if main_eq is None:
            main_eq = eq
            contenders_main = [n for n in known if n != hero.name]
    if not any_layer or main_eq is None or not contenders_main:
        return out
    out.allin = True
    out.street = street
    out.equity = main_eq
    out.expected_chips = expected
    out.actual_chips = actual
    out.contenders = contenders_main
    first = out.layers[0]
    if first["collected"] >= first["amount"] - 1:
        out.won = 1.0
    elif first["collected"] > 0:
        out.won = 0.5
    else:
        out.won = 0.0
    return out

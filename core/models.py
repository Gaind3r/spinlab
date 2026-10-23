"""Modèle de données du parser : Tournament / Hand / HandPlayer / Action / PotLayer.

Convention : montants en jetons entiers ; `amount` = jetons ajoutés par l'action ; les mises non payées restent
comptées dans le pot et sont rendues via `collected` (c'est ainsi que Winamax écrit ses historiques).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

STREETS = ("preflop", "flop", "turn", "river")
STREET_INDEX = {s: i for i, s in enumerate(STREETS)}
BOARD_CARDS_AT = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}


@dataclass
class Action:
    street: str
    ord: int
    player: str
    type: str                 # post_sb / post_bb / post_ante / fold / check / call / bet / raise
    amount: int               # jetons ajoutés
    to_amount: int            # total engagé sur la rue après l'action
    pot_before: int           # pot total avant l'action
    to_call: int              # ce qu'il fallait payer avant d'agir
    stack_before: int
    is_allin: bool = False

    @property
    def voluntary(self) -> bool:
        return self.type in ("fold", "check", "call", "bet", "raise")

    @property
    def aggressive(self) -> bool:
        return self.type in ("bet", "raise")


@dataclass
class HandPlayer:
    name: str
    seat: int
    stack_start: int
    position: str             # BTN / SB / BB
    cards: Optional[str] = None       # "Ah Kd" si connues
    committed: int = 0
    collected: int = 0
    folded_street: Optional[str] = None
    is_allin: bool = False
    is_hero: bool = False

    @property
    def result(self) -> int:
        return self.collected - self.committed

    @property
    def folded(self) -> bool:
        return self.folded_street is not None

    @property
    def stack_end(self) -> int:
        return self.stack_start - self.committed + self.collected


@dataclass
class PotLayer:
    amount: int
    eligible: list[str]        # joueurs non couchés éligibles à cette couche
    level: int                 # engagement cumulé plafonné pour cette couche


@dataclass
class Hand:
    id: str
    tournament_id: int
    tournament_name: str
    idx: int
    played_at: datetime
    level: int
    sb: int
    bb: int
    ante: int
    button_seat: int
    hero: str
    players: list[HandPlayer] = field(default_factory=list)
    hero_cards: Optional[str] = None
    board: list[str] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    collected: list[tuple[str, int, str]] = field(default_factory=list)   # (joueur, jetons, nom du pot)
    total_pot: int = 0
    shown: dict[str, str] = field(default_factory=dict)
    went_to_showdown: bool = False
    buyin: float = 0.0
    fee: float = 0.0
    warnings: list[str] = field(default_factory=list)

    # ----- accès pratiques -----
    def player(self, name: str) -> HandPlayer:
        for p in self.players:
            if p.name == name:
                return p
        raise KeyError(name)

    @property
    def hero_player(self) -> HandPlayer:
        return self.player(self.hero)

    @property
    def n_players(self) -> int:
        return len(self.players)

    @property
    def heads_up(self) -> bool:
        return len(self.players) == 2

    @property
    def hero_result(self) -> int:
        return self.hero_player.result

    @property
    def live_players(self) -> list[HandPlayer]:
        return [p for p in self.players if not p.folded]

    def board_at(self, street: str) -> list[str]:
        return self.board[: BOARD_CARDS_AT[street]]

    def voluntary_actions(self) -> list[Action]:
        return [a for a in self.actions if a.voluntary]

    def last_action_street(self) -> str:
        acts = self.voluntary_actions()
        return acts[-1].street if acts else "preflop"

    def hero_last_action_street(self) -> str:
        acts = [a for a in self.actions if a.player == self.hero and a.voluntary]
        return acts[-1].street if acts else "preflop"

    @property
    def any_allin(self) -> bool:
        return any(p.is_allin for p in self.players)

    def pot_layers(self) -> list[PotLayer]:
        """Découpe le pot en couches (main pot / side pots) à partir des engagements totaux."""
        commits = {p.name: p.committed for p in self.players}
        live = [p.name for p in self.players if not p.folded]
        levels = sorted({commits[n] for n in live if commits[n] > 0})
        layers: list[PotLayer] = []
        prev = 0
        for lvl in levels:
            amount = sum(min(c, lvl) - min(c, prev) for c in commits.values())
            eligible = [n for n in live if commits[n] >= lvl]
            if amount > 0:
                layers.append(PotLayer(amount=amount, eligible=eligible, level=lvl))
            prev = lvl
        # jetons des joueurs couchés au-dessus du dernier niveau (ne devrait pas arriver) → dernière couche
        rest = sum(max(0, c - prev) for c in commits.values())
        if rest and layers:
            layers[-1].amount += rest
        return layers


@dataclass
class TournamentSummary:
    tournament_id: int
    name: str
    player: str
    buyin: float
    fee: float
    registered: int
    prize_pool: float
    levels: list[tuple[int, int, int]]        # (sb, bb, ante)
    started_at: Optional[datetime]
    played_seconds: Optional[int]
    place: Optional[int]
    won_eur: float
    mode: str = ""
    type: str = ""
    speed: str = ""
    source_file: str = ""


@dataclass
class Tournament:
    id: int
    name: str
    buyin: float
    fee: float
    hero: str
    hands: list[Hand] = field(default_factory=list)
    summary: Optional[TournamentSummary] = None
    source_file: str = ""
    # dérivés / conventions
    truncated: bool = False
    excluded: bool = False
    ignored: bool = False
    exclusion_reason: str = ""
    treat_as: str = ""           # loss / excluded / ignore (override config)

    @property
    def stake(self) -> float:
        return round(self.buyin + self.fee, 2)

    @property
    def is_expresso(self) -> bool:
        return self.name.lower().startswith("expresso")

    @property
    def is_freeroll(self) -> bool:
        return self.buyin + self.fee <= 0

    @property
    def started_at(self) -> datetime:
        if self.summary and self.summary.started_at:
            return self.summary.started_at
        return self.hands[0].played_at

    @property
    def ended_at(self) -> Optional[datetime]:
        return self.hands[-1].played_at if self.hands else None

    @property
    def has_summary(self) -> bool:
        return self.summary is not None

    @property
    def multiplier(self) -> Optional[float]:
        # multiplicateur = prizepool ÷ cave (x2 = 4 € pour une cave de 2 €) ; la formule « 3 × mise nette » du
        # cahier des charges ne rend pas des entiers sur les fichiers réels (8 € / (3 × 1,86) = 1,43) → voir NOTES.md
        if self.summary and self.stake > 0:
            return round(self.summary.prize_pool / self.stake, 4)
        return None

    @property
    def hero_final_stack(self) -> Optional[int]:
        if not self.hands:
            return None
        last = self.hands[-1]
        try:
            return last.hero_player.stack_end
        except KeyError:
            return 0

    @property
    def hero_eliminated_in_file(self) -> bool:
        return self.hero_final_stack == 0

    @property
    def hero_won_in_file(self) -> bool:
        last = self.hands[-1] if self.hands else None
        if not last:
            return False
        total = sum(p.stack_start for p in last.players)
        return self.hero_final_stack == total and total >= 1500

    @property
    def hero_place(self) -> Optional[int]:
        if self.summary and self.summary.place:
            return self.summary.place
        if self.hero_won_in_file:
            return 1
        if self.hero_eliminated_in_file:
            # éliminé : 2e si tête-à-tête à la dernière main, sinon 3e
            return 2 if self.hands[-1].n_players == 2 else 3
        return None

    @property
    def hero_won_eur(self) -> float:
        if self.summary:
            return self.summary.won_eur
        return 0.0

    @property
    def hero_result_eur(self) -> float:
        return round(self.hero_won_eur - self.stake, 2)

    @property
    def hero_result_chips(self) -> int:
        return sum(h.hero_result for h in self.hands)

    @property
    def hand_count(self) -> int:
        return len(self.hands)

    @property
    def counted(self) -> bool:
        """Compte dans les totaux (parties, euros, CEV)."""
        return not (self.excluded or self.ignored)

    @property
    def players(self) -> set[str]:
        return {p.name for h in self.hands for p in h.players}

"""Formules d'EV (6.5), en BB ou en jetons selon l'unité des arguments — toutes pures et testables.

- jeter : 0 ; check : EV de continuation (équité × pot, × 0,85 hors position, 6.5 ; affiné par 6.8) ;
- payer : équité × (pot + to_call) − to_call ;
- miser/relancer s : fold_eq × pot + (1 − fold_eq) × (équité_si_payé × (pot + 2 s) − s) ;
- tapis : idem avec fold-to-shove et range de call montrée.
Équité requise = to_call / (pot + to_call) ; folds nécessaires pour un bluff s = s / (1 + s) (s en fraction du pot).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


def required_equity(pot: float, to_call: float) -> float:
    return to_call / (pot + to_call) if (pot + to_call) > 0 else 0.0


def folds_needed(size_fraction_of_pot: float) -> float:
    s = size_fraction_of_pot
    return s / (1 + s) if s > 0 else 0.0


def spr(stack_behind: float, pot: float) -> Optional[float]:
    return stack_behind / pot if pot > 0 else None


def ev_fold() -> float:
    return 0.0


def ev_check(equity: float, pot: float, in_position: bool, oop_factor: float = 0.85) -> float:
    """EV de continuation d'un check (v2 : équité × pot, × 0,85 hors position)."""
    return equity * pot * (1.0 if in_position else oop_factor)


def ev_call(equity: float, pot: float, to_call: float) -> float:
    return equity * (pot + to_call) - to_call


def ev_bet(size: float, pot: float, fold_eq: float, equity_if_called: float, villain_can_call: float | None = None) -> float:
    """Mise/relance de taille `size` (même unité que `pot`). `villain_can_call` plafonne la mise payable (tapis adverse)."""
    s = size if villain_can_call is None else min(size, villain_can_call)
    return fold_eq * pot + (1 - fold_eq) * (equity_if_called * (pot + 2 * s) - s)


def ev_shove(stack: float, pot: float, fold_eq: float, equity_if_called: float, villain_stack: float | None = None) -> float:
    """Tapis : la part payable est min(tapis, tapis adverse)."""
    s = stack if villain_stack is None else min(stack, villain_stack)
    return ev_bet(s, pot, fold_eq, equity_if_called)


def ev_call_shove(equity: float, pot: float, to_call: float) -> float:
    return ev_call(equity, pot, to_call)


@dataclass
class Option:
    name: str                       # fold / check / call / bet_small / bet_medium / bet_big / shove / raise / iso / limp / minraise
    ev: float                       # en BB
    size_bb: Optional[float] = None
    size_pct_pot: Optional[float] = None
    equity: Optional[float] = None
    required_equity: Optional[float] = None
    fold_equity_needed: Optional[float] = None
    fold_equity_observed: Optional[float] = None
    n_pop: Optional[int] = None
    prior_weight: Optional[float] = None
    detail: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"option": self.name, "ev_bb": round(self.ev, 3), "size_bb": self.size_bb, "size_pct_pot": self.size_pct_pot,
                "equity": None if self.equity is None else round(self.equity, 4),
                "required_equity": None if self.required_equity is None else round(self.required_equity, 4),
                "fold_equity_needed": None if self.fold_equity_needed is None else round(self.fold_equity_needed, 4),
                "fold_equity_observed": None if self.fold_equity_observed is None else round(self.fold_equity_observed, 4),
                "n_pop": self.n_pop, "prior_weight": None if self.prior_weight is None else round(self.prior_weight, 3),
                **{k: v for k, v in self.detail.items() if k not in ("option",)}}

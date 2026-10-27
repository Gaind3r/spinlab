"""Verdicts (6.6) : mistake / missed_value / good / strong / neutral / borderline, à partir d'une table d'EV.

- `mistake` : delta_ev ≥ 0,5 BB et confiance moyenne+, ou garde-fou violé sans données contraires ;
- `missed_value` : une option agressive a ev > ev_taken + 0,5 BB ;
- `good` / `strong` : ev_taken − ev_safe ≥ 1 BB (strong) ;
- `neutral` : n < 10 et pas de règle ; `borderline` : deux options à < 0,3 BB.
Deux coûts : `delta_ev` (contre la population, pour le verdict) et `cost_vs_actual` (contre la vraie main adverse).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence

from core.decision.ev import Option

AGGRESSIVE = {"bet", "bet_small", "bet_medium", "bet_big", "raise", "shove", "iso", "iso_shove", "minraise", "3bet", "checkraise"}
SAFE = {"fold", "check"}

MISTAKE_BB = 0.5
MISSED_BB = 0.5
STRONG_BB = 1.0
BORDERLINE_BB = 0.3
NEUTRAL_N = 10


@dataclass
class Verdict:
    verdict: str
    best_option: str
    taken: str
    ev_taken: float
    ev_best: float
    delta_ev: float                    # ev_best − ev_taken (BB), ≥ 0
    confidence: str                    # faible / moyenne / forte
    n_pop: int
    rules_triggered: list[str] = field(default_factory=list)
    guardrail_violated: Optional[str] = None
    leak_family: Optional[str] = None
    cost_vs_actual: Optional[float] = None
    alt_best_equilibrium: Optional[str] = None
    alt_ev_equilibrium: Optional[float] = None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"verdict": self.verdict, "best_option": self.best_option, "taken": self.taken,
                "ev_taken_bb": round(self.ev_taken, 3), "ev_best_bb": round(self.ev_best, 3), "delta_ev_bb": round(self.delta_ev, 3),
                "confidence": self.confidence, "n_pop": self.n_pop, "rules_triggered": self.rules_triggered,
                "guardrail_violated": self.guardrail_violated, "leak_family": self.leak_family,
                "cost_vs_actual_bb": None if self.cost_vs_actual is None else round(self.cost_vs_actual, 3),
                "alt_best_equilibrium": self.alt_best_equilibrium,
                "alt_ev_equilibrium_bb": None if self.alt_ev_equilibrium is None else round(self.alt_ev_equilibrium, 3),
                "notes": self.notes}


def confidence_from_n(n: int, spread: float = 0.0) -> str:
    """Confiance : effectif de population (et écart entre options)."""
    if n >= 100:
        return "forte"
    if n >= 30:
        return "moyenne"
    return "faible"


def decide(options: Sequence[Option], taken: str, n_pop: int, guardrail: Optional[str] = None,
           guardrail_blocks: Sequence[str] = (), rules: Sequence[str] = (), has_contrary_data: bool = False,
           equilibrium_options: Optional[Sequence[Option]] = None) -> Verdict:
    """Compare l'option prise à toutes les autres. `guardrail` = identifiant de règle violée (R1, R2, …) quand
    l'action prise fait partie de `guardrail_blocks` ; il ne pèse que sans données contraires (n < 30)."""
    by = {o.name: o for o in options}
    if taken not in by:
        # action prise non évaluée (ex. taille atypique) : on la rattache à la famille la plus proche
        fallback = _closest(taken, by)
        taken_opt = by[fallback]
        taken_name = fallback
    else:
        taken_opt = by[taken]
        taken_name = taken
    # options écartées de la recommandation (`detail.excluded`, ex. tapis sur limp à tapis profond sans données) :
    # évaluées et affichées, jamais « meilleure »
    eligible = [o for o in options if not o.detail.get("excluded")] or list(options)
    best = max(eligible, key=lambda o: o.ev)
    delta = max(0.0, best.ev - taken_opt.ev)
    conf = confidence_from_n(n_pop)
    rules_l = list(rules)
    alt_best = alt_ev = None
    if equilibrium_options:
        elig_eq = [o for o in equilibrium_options if not o.detail.get("excluded")] or list(equilibrium_options)
        eb = max(elig_eq, key=lambda o: o.ev)
        alt_best, alt_ev = eb.name, eb.ev
    v = Verdict(verdict="neutral", best_option=best.name, taken=taken_name, ev_taken=taken_opt.ev, ev_best=best.ev,
                delta_ev=delta, confidence=conf, n_pop=n_pop, rules_triggered=rules_l, alt_best_equilibrium=alt_best,
                alt_ev_equilibrium=alt_ev)
    violated = guardrail if (guardrail and taken_name in guardrail_blocks and not has_contrary_data) else None
    v.guardrail_violated = violated
    safe_ev = max((o.ev for o in options if o.name in SAFE), default=0.0)
    second = sorted(eligible, key=lambda o: -o.ev)
    close = len(second) >= 2 and (second[0].ev - second[1].ev) < BORDERLINE_BB and taken_name in (second[0].name, second[1].name)
    passive_taken = taken_name in SAFE or taken_name in ("call", "limp", "complete")
    if violated:
        v.verdict = "mistake"
        v.notes.append(f"garde-fou {violated} violé sans données contraires (n = {n_pop})")
        if v.delta_ev < MISTAKE_BB:
            # la règle prime sur le modèle (prior sans effectif) : coût minimal d'une règle violée, le modèle ne chiffre
            # pas cette ligne sans données
            v.delta_ev = MISTAKE_BB
            v.notes.append(f"coût minimal d'une règle violée : {MISTAKE_BB} BB (ligne non chiffrée par le modèle)")
    elif taken_opt.detail.get("excluded"):
        # ligne hors référence que le modèle ne sait pas chiffrer : ni bonne ni erreur comptée
        v.verdict = "borderline"
        v.notes.append(str(taken_opt.detail["excluded"]))
    elif passive_taken and best.name in AGGRESSIVE and best.ev > taken_opt.ev + MISSED_BB and conf in ("moyenne", "forte"):
        v.verdict = "missed_value"          # manque à gagner : l'option agressive rapportait plus
    elif delta >= MISTAKE_BB and conf in ("moyenne", "forte"):
        v.verdict = "mistake"
    elif close:
        v.verdict = "borderline"
    elif n_pop < NEUTRAL_N and not rules_l:
        v.verdict = "neutral"
    elif taken_opt.ev - safe_ev >= STRONG_BB and taken_name == best.name:
        v.verdict = "strong"
    elif taken_name == best.name or delta < MISTAKE_BB:
        v.verdict = "good"
    else:
        v.verdict = "mistake" if conf != "faible" else "neutral"
    # une erreur par EV avec données faibles reste « neutral » sauf règle
    return v


def _closest(taken: str, by: dict) -> str:
    if taken in by:
        return taken
    groups = {
        "bet": ["bet_medium", "bet_small", "bet_big", "bet", "raise", "shove"],
        "raise": ["raise", "minraise", "iso", "bet_big", "shove"],
        "shove": ["shove", "raise", "bet_big"],
        "iso": ["iso", "raise", "minraise"],
        "minraise": ["minraise", "raise", "iso"],
        "limp": ["limp", "call", "check"],
        "complete": ["limp", "call", "check"],
        "call": ["call", "check", "limp"],
        "check": ["check", "fold"],
        "fold": ["fold", "check"],
        "3bet": ["3bet", "raise", "iso", "shove"],
        "checkraise": ["checkraise", "raise", "shove"],
        "donk": ["bet_medium", "bet_small", "bet"],
        "iso_shove": ["shove", "iso"],
    }
    for cand in groups.get(taken, []):
        if cand in by:
            return cand
    return next(iter(by))

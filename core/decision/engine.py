"""Moteur de décision (6.5) : EV en BB de chaque option sous l'hypothèse d'adversaire `villain_type` (et, en second
affichage, sous l'hypothèse « équilibre »), verdict (6.6), famille de fuite, coût contre la vraie main adverse.

Convention : toutes les EV sont des variations de tapis **par rapport au tapis restant au moment de décider** (les
jetons déjà engagés sont perdus de toute façon) : jeter = 0 ; payer = équité × (pot + à payer) − à payer ; etc.
Chaque nombre porte son origine : fréquence de population (n, prior), Nash, règle, prior externe."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from types import SimpleNamespace
from typing import Optional

import yaml

from core import KNOWLEDGE_DIR
from core.decision import nash_adapter as nash
from core.decision.ev import Option, ev_bet, ev_call, ev_check, folds_needed, required_equity
from core.decision.families import family_for
from core.decision.defaults import apply_defaults, evidence_level
from core.decision.preflop_targets import ZONE_FR, hand_percentile, play_target, zone_for, zone_for_hand
from core.decision.ranges import (equity_vs_two_freqs, CLASS_ORDER, STRONG, dist_from_counts, equity_vs_dist_relative as equity_vs_class_dist,
                                  equity_vs_combos, equity_vs_freqs, range_pct, strong_part, top_fraction_of_dist, top_pct_range)
from core.decision.rules import evaluate_rules, guardrail_for
from core.decision.verdict import Verdict, decide
from core.equity import equity_multi, hand_class
from core.models import Hand
from core.population.builder import coarse_key
from core.population.stats import Freq, shrink_strength
from core.population.store import PopulationLookup

PRIOR_EVIDENCE = 30   # un prior étiqueté (Nash, solveur, mesure des bilans) vaut 30 occasions dans la confiance (« tendance »)

MIN_N_FOR_EV = 30
SHOWN_MIN_N = 10
SIZES = {"bet_small": 0.33, "bet_medium": 0.67, "bet_big": 1.0}


@lru_cache(maxsize=1)
def _knowledge() -> dict:
    pr = yaml.safe_load((KNOWLEDGE_DIR / "priors.yaml").read_text(encoding="utf-8"))
    pf = yaml.safe_load((KNOWLEDGE_DIR / "postflop_rules.yaml").read_text(encoding="utf-8"))
    ex = yaml.safe_load((KNOWLEDGE_DIR / "exploits.yaml").read_text(encoding="utf-8"))
    return {"priors": pr.get("priors", {}), "range_priors": pr.get("range_priors", {}), "postflop": pf, "exploits": ex}


def exploit_weight(stake: float) -> float:
    table = _knowledge()["exploits"].get("exploit_weight_by_stake", {})
    best = min(table, key=lambda k: abs(float(k) - stake)) if table else None
    return float(table[best]) if best else 0.85


def range_prior(name: str) -> dict[str, float]:
    raw = _knowledge()["range_priors"].get(name, {})
    return {k: float(v) for k, v in raw.items() if k in CLASS_ORDER}


def prior_value(name: str, default: float) -> float:
    p = _knowledge()["priors"].get(name)
    if isinstance(p, dict) and "value" in p:
        return float(p["value"])
    return default


# ----------------------------------------------------------------------------------------------------------------
@dataclass
class Evaluation:
    spot_id: Optional[int]
    situation: str
    options: list[Option]
    options_equilibrium: list[Option]
    verdict: Verdict
    slots: dict
    villain_type_used: str
    n_pop: int
    family: Optional[str] = None
    rules: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"spot_id": self.spot_id, "situation": self.situation, "villain_type_used": self.villain_type_used,
                "n_pop": self.n_pop, "family": self.family, "options": [o.as_dict() for o in self.options],
                "options_equilibrium": [o.as_dict() for o in self.options_equilibrium], "verdict": self.verdict.as_dict(),
                "slots": self.slots, "rules": [r.reason_fr for r in self.rules]}


def spot_from_row(row) -> SimpleNamespace:
    d = dict(row)
    for k in ("hero_hand_detail_json", "board_texture_json", "features_json"):
        base = k[:-5]
        try:
            d[base] = json.loads(d.pop(k) or "{}")
        except Exception:
            d[base] = {}
    for k in ("heads_up", "villain_deep", "after_midnight", "post_loss_window"):
        if k in d and d[k] is not None:
            d[k] = bool(d[k])
    return SimpleNamespace(**d)


def villain_remaining_bb(hand: Hand, name: str, before_ord: int) -> float:
    p = hand.player(name)
    committed = sum(a.amount for a in hand.actions if a.player == name and a.ord < before_ord)
    return max(0.0, (p.stack_start - committed) / hand.bb)


def villain_position(hand: Hand, name: Optional[str]) -> str:
    if not name:
        return "BB"
    try:
        return hand.player(name).position
    except KeyError:
        return "BB"


def street_commits(hand: Hand, spot) -> dict[str, int]:
    """Jetons engagés par chaque joueur sur la rue de la décision, avant la décision (antes exclues : argent mort)."""
    out: dict[str, int] = {p.name: 0 for p in hand.players}
    for a in hand.actions:
        if a.ord >= spot.action_ord or a.street != spot.street or a.type in ("post_ante", "post_dead"):
            continue
        out[a.player] = out.get(a.player, 0) + a.amount
    return out


def playable_pot_bb(hand: Hand, spot) -> float:
    """Pot que le héros joue réellement (BB) : la part d'une mise adverse qui dépasse ce que le héros peut payer (son
    tapis) n'est pas en jeu — elle lui serait rendue. Audit 2026-10-26 : sans ce plafonnement, un tapis de 52 BB face à
    un héros de 22 BB donnait 28 % d'équité requise au lieu de 48 %."""
    bb = hand.bb or 1
    f = spot.features or {}
    pot = int(f.get("pot_chips") or round(spot.pot_bb * bb))
    tc = int(f.get("to_call_chips") or round(spot.to_call_bb * bb))
    commits = street_commits(hand, spot)
    hero_total = commits.get(hand.hero, 0) + tc
    excess = sum(max(0, c - hero_total) for p, c in commits.items() if p != hand.hero)
    return max(0.0, (pot - excess) / bb)


def shover_depth_bb(hand: Hand, spot) -> float:
    """Profondeur à laquelle lire la range du joueur qui a fait tapis : son tapis face au plus gros tapis encore en jeu
    quand il a poussé (héros compris), pas le plus petit tapis de la table (un joueur à 1 BB déjà à tapis ne change
    pas la range d'un tapis de 52 BB dans 22 BB)."""
    bb = hand.bb or 1
    if not spot.villain:
        return float(spot.eff_stack_bb)
    try:
        vp = hand.player(spot.villain)
    except KeyError:
        return float(spot.eff_stack_bb)
    aggr = [a for a in hand.actions if a.player == spot.villain and a.ord < spot.action_ord and a.street == spot.street and a.type in ("raise", "bet")]
    shove_ord = aggr[-1].ord if aggr else spot.action_ord
    folded = {a.player for a in hand.actions if a.type == "fold" and a.ord < shove_ord}
    others = [p.stack_start for p in hand.players if p.name != spot.villain and p.name not in folded]
    if not others:
        return float(spot.eff_stack_bb)
    return round(min(vp.stack_start, max(others)) / bb, 2)


def _villain_node(spot, hand: Hand, facing_for_villain: str) -> str:
    vpos = villain_position(hand, spot.villain)
    return f"{spot.street}|{spot.players_in_hand}|{vpos}|{facing_for_villain}|{spot.depth_band}|{spot.facing_size_band or '-'}"


# ----------------------------------------------------------------------------------------------------------------
class Engine:
    def __init__(self, lookup: PopulationLookup, stake: float):
        self.lookup = lookup
        self.stake = stake
        self.w_exploit = exploit_weight(stake)

    # ------------------------------------------------------------------ utilitaires population
    def freq(self, node_key: str, depth: str, vt: str, metric: str, prior: float, prior_label: str = "") -> Freq:
        return self.lookup.freq(node_key, depth, vt, metric, prior=prior, prior_label=prior_label, min_n=MIN_N_FOR_EV)

    def shown_dist(self, node_key: str, depth: str, vt: str, action: str, prior_name: str) -> tuple[dict, int, str]:
        """Distribution de classes d'une action adverse : mesurée (n ≥ 10) sinon prior ; rend (dist, n, source)."""
        got = self.lookup.shown_range(node_key, depth, vt, action, min_n=SHOWN_MIN_N)
        if not (got and got["n"] >= SHOWN_MIN_N and got["dist"]):
            coarse = self.lookup.shown_range(coarse_key(node_key), "all", vt, action, min_n=SHOWN_MIN_N)
            if coarse and coarse["n"] >= SHOWN_MIN_N and coarse["dist"] and coarse["n"] > (got["n"] if got else 0):
                got = coarse
        prior = range_prior(prior_name)
        if got and got["n"] >= SHOWN_MIN_N and got["dist"]:
            meas = dist_from_counts({k: v for k, v in got["dist"].items() if k in CLASS_ORDER})
            n = int(got["n"])
            w = n / (n + shrink_strength())
            keys = set(meas) | set(prior)
            mixed = {k: w * meas.get(k, 0.0) + (1 - w) * prior.get(k, 0.0) for k in keys}
            return mixed, n, f"range montrée (n = {n}, prior {1 - w:.0%})"
        return prior, 0, f"prior {prior_name}"

    # ------------------------------------------------------------------ évaluation principale
    def evaluate(self, spot, hand: Hand, villain_type: str, evidence_fr: str = "", spot_id: Optional[int] = None) -> Evaluation:
        vt = villain_type if villain_type in ("rec", "reg") else ("rec" if self.stake < 10 else "unknown")
        if spot.street == "preflop":
            if spot.facing == "shove":
                res = self._preflop_vs_shove(spot, hand, vt)
            elif spot.facing == "limp":
                res = self._preflop_vs_limp(spot, hand, vt)
            elif spot.facing in ("minraise", "raise", "3bet"):
                res = self._preflop_vs_raise(spot, hand, vt)
            else:
                res = self._preflop_open(spot, hand, vt)
        else:
            if spot.facing == "nothing":
                res = self._postflop_open(spot, hand, vt)
            elif spot.facing in ("bet", "donk"):
                res = self._postflop_vs_bet(spot, hand, vt)
            else:
                res = self._postflop_vs_raise(spot, hand, vt)
        situation, options, options_eq, slots, n_pop = res
        default_notes = apply_defaults(spot, situation, options, options_eq, slots)
        # tapis restant de l'adversaire au moment de décider (R2 : pas de bluff contre un tapis < pot)
        try:
            spot.villain_remaining_bb = villain_remaining_bb(hand, spot.villain, spot.action_ord) if spot.villain else None
        except Exception:
            spot.villain_remaining_bb = None
        hits = evaluate_rules(spot)
        taken = spot.action_taken
        g = guardrail_for(taken, hits)
        has_data = n_pop >= MIN_N_FOR_EV
        contrary = has_data and self._ev_supports_taken(options, taken)
        # un garde-fou qui s'applique sans données (n < 30), ou violé sans données contraires, écarte ses actions bloquées
        # de la recommandation : la « bonne réponse » enseignée est l'action de la règle, jamais une option que la règle
        # interdit (audit 2026-10-26 : 234 verdicts enseignaient « payer » avec un R1/R3 violé)
        for h in hits:
            if not (h.applies and h.blocked_actions):
                continue
            if has_data and not (g is h and not contrary):
                continue
            for o in options:
                if o.name in h.blocked_actions and not o.detail.get("excluded"):
                    o.detail["excluded"] = f"garde-fou {h.rule_id} (sans données contraires, n = {n_pop}) : {h.reason_fr.split(' : ', 1)[-1]}"
                    default_notes.append(f"{o.name} : {o.detail['excluded']}")
        if default_notes:
            slots["defaults_applied"] = default_notes
        n_conf = max(n_pop, PRIOR_EVIDENCE)   # les EV reposent toujours sur un prior étiqueté quand n est faible
        verdict = decide(options, taken, n_conf, guardrail=g.rule_id if g else None,
                         guardrail_blocks=g.blocked_actions if g else (), rules=[h.rule_id for h in hits if h.applies],
                         has_contrary_data=contrary, equilibrium_options=options_eq)
        verdict.n_pop = n_pop
        if n_pop < MIN_N_FOR_EV and not g:
            verdict.notes.append(f"confiance : prior étiqueté (n population = {n_pop})")
        # taille : quand l'action prise et la meilleure sont toutes deux des mises/relances, l'écart vient du modèle de
        # taille (approché à ± 3 BB) : noté, pas compté comme erreur sous 3,5 BB
        agg = {"bet", "bet_small", "bet_medium", "bet_big", "raise", "shove", "checkraise", "donk", "iso", "3bet"}
        one_pair = (spot.hero_hand_class or "") in ("weak_pair", "mid_pair", "top_pair", "overpair")
        overbet_shove_pair = verdict.taken == "shove" and one_pair          # sur-mise à tapis avec une paire : famille à part
        if (verdict.verdict in ("mistake", "missed_value") and not g and verdict.taken in agg and verdict.best_option in agg
                and verdict.delta_ev < 3.5 and spot.street != "preflop" and not overbet_shove_pair):
            safe_ev = max((o.ev for o in options if o.name in ("fold", "check")), default=0.0)
            verdict.verdict = "strong" if verdict.ev_taken - safe_ev >= 1.0 else "good"
            verdict.notes.append(f"taille : {verdict.best_option} rapporterait {verdict.delta_ev:.1f} BB de plus selon le modèle (approché)")
        # ouverture profonde : relance 2 BB et tapis sont deux lignes standard ; un écart < 1,5 BB du modèle (réalisation
        # postflop approchée) ne fait pas une erreur
        if (spot.street == "preflop" and spot.facing == "nothing" and spot.eff_stack_bb >= 16 and verdict.verdict == "mistake"
                and not g and {verdict.taken, verdict.best_option} <= {"minraise", "shove"} and verdict.delta_ev < 1.5):
            verdict.verdict = "borderline"
            verdict.notes.append("relance 2 BB et tapis : deux lignes standard, écart du modèle < 1,5 BB")
        # préflop : ouverture / défense face à un min-raise ou un limp → zone solveur (jouer / jeter / limite)
        tgt = play_target(spot.street, spot.facing, bool(spot.heads_up), spot.hero_position, spot.players_in_hand, spot.eff_stack_bb) \
            if spot.street == "preflop" and spot.facing in ("nothing", "minraise", "raise", "3bet", "limp") and spot.hero_hand_class else None
        if tgt and not g:
            hp = hand_percentile(spot.hero_hand_class, spot.eff_stack_bb)
            z = zone_for_hand(spot.hero_hand_class, hp, tgt)
            slots.update({"target_pct": tgt["target"], "hand_pct": hp, "zone_fr": ZONE_FR[z], "target_source": tgt["source"]})
            passive = verdict.taken in ("fold",) or (spot.facing == "limp" and verdict.taken in ("check", "complete", "limp", "call"))
            passive_ref = "check" if any(o.name == "check" for o in options) else ("complete" if any(o.name == "complete" for o in options) else "fold")
            # coût gradué : 0,5 BB à la frontière, +2 BB par tranche de 100 % d'écart au seuil (proxy monotone, documenté)
            graded = 0.5 + 2.0 * abs(tgt["target"] - hp)
            if passive and z == "play":
                if verdict.verdict not in ("mistake",):
                    verdict.verdict = "missed_value"
                verdict.delta_ev = max(verdict.delta_ev, graded)
                verdict.best_option = tgt["lines"][0] if verdict.best_option in ("fold", "check") else verdict.best_option
                verdict.notes.append(f"zone solveur : {spot.hero_hand_class} est dans les {hp:.0%} meilleures mains, la référence en joue {tgt['target']:.0%} ({tgt['source']})")
            elif passive and z == "fold":
                verdict.verdict = "good"
                verdict.delta_ev = 0.0
                verdict.best_option = verdict.taken          # la ligne passive est la référence : pas de « meilleure » agressive affichée
                verdict.notes.append(f"zone solveur : {spot.hero_hand_class} ({hp:.0%}) est hors des {tgt['target']:.0%} joués → jeter est la référence")
            elif not passive and z == "fold":
                verdict.verdict = "mistake"
                verdict.delta_ev = max(verdict.delta_ev, graded)
                verdict.best_option = "fold" if spot.facing != "limp" else passive_ref
                verdict.notes.append(f"zone solveur : {spot.hero_hand_class} ({hp:.0%}) est hors des {tgt['target']:.0%} que la référence joue ({tgt['source']})")
            elif z == "edge":
                if verdict.verdict in ("mistake", "missed_value"):
                    verdict.verdict = "borderline"
                verdict.notes.append(f"zone solveur : {spot.hero_hand_class} ({hp:.0%}) est à la limite des {tgt['target']:.0%} joués")
            else:  # jouée dans la zone : les lignes standard entre elles ne sont pas des erreurs sous 1,5 BB
                if verdict.verdict in ("mistake", "missed_value") and verdict.taken != "fold" and verdict.delta_ev < 1.5:
                    verdict.verdict = "borderline"
                    verdict.notes.append("lignes standard : écart du modèle < 1,5 BB")
                if verdict.taken in tgt["lines"] and verdict.best_option in ("fold", "check", "complete") and verdict.verdict not in ("mistake",):
                    # la ligne standard jouée dans la zone est la référence : « jeter » (EV brute approchée) n'est pas la bonne réponse
                    verdict.best_option = verdict.taken
                    verdict.delta_ev = 0.0
                    if verdict.verdict == "borderline":
                        verdict.verdict = "good"
                    verdict.notes.append(f"zone solveur : {verdict.taken} est une ligne de référence ici ({tgt['source']})")
                elif verdict.taken in tgt["lines"] and verdict.best_option == verdict.taken and verdict.verdict == "borderline":
                    verdict.verdict = "good"      # ligne de référence jouée dans la zone : bonne décision, pas « cas limite »
        verdict.cost_vs_actual = self._cost_vs_actual(spot, hand, options, verdict)
        slots["evidence"] = evidence_level(situation, spot, verdict, options, slots)
        fam = family_for(spot, verdict.verdict, verdict.taken, verdict.best_option, g.rule_id if g else None, vt)
        if tgt and not g and verdict.verdict in ("mistake", "missed_value") and slots.get("zone_fr") and (
                fam in ("preflop_other", None) or str(fam).startswith("preflop:")):
            # verdict rendu par la zone solveur (jouée hors zone / jetée dans la zone) : famille de zone, lisible dans « Fuites »
            if str(fam).endswith(">fold") or (verdict.verdict == "mistake" and verdict.best_option in ("fold", "check", "complete")):
                fam = "preflop_too_wide"
            elif verdict.verdict == "missed_value" and verdict.taken in ("fold", "check", "complete", "limp", "call"):
                fam = "preflop_overfold"
        verdict.leak_family = fam
        slots.update({"villain_type": vt, "evidence_fr": evidence_fr, "verdict": verdict.verdict, "delta_ev": verdict.delta_ev,
                      "cost_vs_actual": verdict.cost_vs_actual, "n_pop": n_pop or None, "ev_table": [o.as_dict() for o in options],
                      "alt_best": verdict.alt_best_equilibrium, "alt_ev": verdict.alt_ev_equilibrium,
                      "hero_hand_class": spot.hero_hand_class if spot.street != "preflop" else spot.hero_hand_class,
                      "hero_cards": _pretty(hand.hero_cards), "board": _pretty(" ".join(hand.board_at(spot.street))) or None,
                      "street_fr": {"preflop": "préflop", "flop": "flop", "turn": "turn", "river": "river"}[spot.street],
                      "pot_bb": spot.pot_bb, "to_call_bb": spot.to_call_bb or None, "villain_name": spot.villain,
                      "villain_bb": spot.villain_stack_bb, "eff_bb": spot.eff_stack_bb, "facing": spot.facing,
                      "position_fr": _position_fr(spot), "spr": spot.spr,
                      "guardrail": g.rule_id if g else None, "guardrail_text": g.reason_fr.split(" : ", 1)[-1] if g else None,
                      "reliability": Freq("x", 0, n_pop).reliability if n_pop else None})
        return Evaluation(spot_id, situation, options, options_eq, verdict, slots, vt, n_pop, fam, hits)

    @staticmethod
    def _ev_supports_taken(options, taken) -> bool:
        from core.decision.verdict import _closest
        by = {o.name: o for o in options}
        taken = _closest(taken, by) if by else taken
        if taken not in by or by[taken].detail.get("excluded"):
            return False
        eligible = [o for o in options if not o.detail.get("excluded")] or list(options)
        best = max(eligible, key=lambda o: o.ev)
        return best.ev - by[taken].ev < 0.5

    # ------------------------------------------------------------------ coût contre la vraie main
    def _cost_vs_actual(self, spot, hand: Hand, options, verdict: Verdict) -> Optional[float]:
        if not spot.villain or not hand.hero_cards:
            return None
        try:
            vp = hand.player(spot.villain)
        except KeyError:
            return None
        if not vp.cards:
            return None
        board = hand.board_at(spot.street)
        eq = equity_multi([hand.hero_cards, vp.cards], board)[0]
        pot, tc = spot.pot_bb, spot.to_call_bb or 0.0
        by = {o.name: o for o in options}
        taken = by.get(verdict.taken)
        best = by.get(verdict.best_option)
        if taken is None or best is None:
            return None

        def actual_ev(o: Option) -> float:
            # l'adversaire a montré : il n'a pas jeté → fold equity 0 pour les mises/relances
            if o.name == "fold":
                return 0.0
            if o.name == "check":
                return eq * pot
            if o.name == "call":
                return eq * (pot + tc) - tc
            s = o.size_bb if o.size_bb is not None else tc
            return eq * (pot + 2 * s) - s
        return actual_ev(taken) - actual_ev(best)

    # ------------------------------------------------------------------ préflop
    def _preflop_vs_shove(self, spot, hand, vt):
        hero = hand.hero_cards
        cls = spot.hero_hand_class
        pot, tc = playable_pot_bb(hand, spot), spot.to_call_bb   # pot payable : la part du tapis adverse au-delà du nôtre est rendue
        S = shover_depth_bb(hand, spot)                            # profondeur de la range du pousseur (son tapis vs le plus gros en jeu)
        vpos = villain_position(hand, spot.villain)
        facing_v = "nothing"
        prev_hero = [a for a in hand.actions if a.player == hand.hero and a.voluntary and a.street == "preflop" and a.ord < spot.action_ord]
        if prev_hero:
            facing_v = {"call": "limp", "raise": "minraise"}.get(prev_hero[-1].type, "nothing")
        vnode = _villain_node(spot, hand, facing_v)
        # range de tapis : montrée (n) mélangée à Nash
        got = self.lookup.shown_range(vnode, spot.depth_band, vt, "shove", min_n=SHOWN_MIN_N)
        nash_range, nash_src = (nash.hu_push_range(S) if spot.heads_up or vpos != "BTN" else nash.btn_push_range(S))
        if facing_v == "minraise" and S > 10:
            # re-tapis sur notre relance : 3.2 « 3-bet 10–14 % à 20–25 BB », « 3-bets = tapis à ≤ 18 BB », 15 BB « fold ou tapis dominent »
            p3 = 0.30 if S <= 15 else (0.20 if S <= 20 else 0.12)
            nash_range = top_pct_range(p3, nash.ordering())
            nash_src = f"[SOLVEUR] range de re-tapis sur relance ≈ {p3:.0%} à {S:.0f} BB (3.2)"
        eq_nash = equity_vs_freqs(hero, nash_range)
        n_shown = int(got["n"]) if got else 0
        if got and n_shown >= SHOWN_MIN_N and got.get("combos"):
            freqs = {}
            tot = sum(got["combos"].values())
            for c169, cnt in got["combos"].items():
                freqs[c169] = min(1.0, cnt / tot * 1326 / 6)   # fréquence relative approchée par classe
            eq_meas = equity_vs_freqs(hero, {k: v / max(freqs.values()) for k, v in freqs.items()})
            w = n_shown / (n_shown + shrink_strength())
            eq = w * eq_meas + (1 - w) * eq_nash
            src = f"range montrée (n = {n_shown}) mélangée à {nash_src}"
        else:
            # recs poussent plus serré que Nash : prior rec_shove_tighter_than_nash
            factor = prior_value("rec_shove_tighter_than_nash", 0.85) if vt == "rec" else 1.0
            rng = top_pct_range(range_pct(nash_range) * factor, nash.ordering()) if factor < 1 else nash_range
            eq = equity_vs_freqs(hero, rng)
            src = f"{nash_src}{' × ' + str(factor) + ' (récréatif)' if factor < 1 else ''}"
        req = required_equity(pot, tc)
        # sur-call : un autre joueur a déjà payé le tapis (ou est lui-même à tapis) avant nous → équité à trois contre
        # sa range de call Nash ; s'il lui reste des jetons, le pot se joue encore postflop : réalisation × 0,8 en
        # position, × 0,7 hors position (approximation étiquetée, 3.4 « modificateur micro »)
        overcall = self._overcallers(spot, hand)
        real = 1.0
        eq3_src = None
        if overcall:
            other = overcall[0]
            o_rng, o_src = (nash.call_vs_btn_shove_range(S, other["position"]) if (vpos == "BTN" and other["position"] in ("SB", "BB"))
                            else nash.hu_call_range(S))
            if not o_rng:
                o_rng = top_pct_range(0.5, nash.ordering())
            shover_rng = top_pct_range(range_pct(nash_range) * (prior_value("rec_shove_tighter_than_nash", 0.85) if vt == "rec" else 1.0), nash.ordering())
            eq = equity_vs_two_freqs(hero, shover_rng, o_rng)
            eq_nash = equity_vs_two_freqs(hero, nash_range, o_rng)
            if other["behind_bb"] >= 1.0:
                real = 0.8 if other["hero_in_position"] else 0.7
            eq3_src = (f"équité à 3 joueurs (Monte Carlo) : tapis {src} ; {other['name']} a payé avec ≈ {o_src}"
                       + (f" ; il lui reste {other['behind_bb']:.1f} BB → réalisation × {real}" if real < 1 else ""))
            src = eq3_src
        call = Option("call", eq * real * (pot + tc) - tc, size_bb=tc, equity=eq, required_equity=req, n_pop=n_shown,
                      detail={"source": src, "range_pct": round(range_pct(nash_range), 3), "realization": real})
        fold = Option("fold", 0.0)
        call_eq = Option("call", eq_nash * real * (pot + tc) - tc, equity=eq_nash, required_equity=req, detail={"source": nash_src})
        slots = {"required_equity": req, "equity": eq, "ev_call": call.ev, "shove_range_pct": range_pct(nash_range),
                 "shove_range_source": src, "shove_n": n_shown or None, "playable_pot_bb": round(pot, 2), "shover_depth_bb": S,
                 "overcall": ({"caller": overcall[0]["name"], "behind_bb": overcall[0]["behind_bb"], "realization": real,
                               "required_equity_after_realization": round(req / real, 4) if real else None} if overcall else None)}
        return "call_shove", [fold, call], [Option("fold", 0.0), call_eq], slots, n_shown

    @staticmethod
    def _overcallers(spot, hand: Hand) -> list[dict]:
        """Joueurs (hors héros et pousseur) encore dans le coup qui ont payé le tapis avant la décision : nom, position,
        jetons restants en BB, et si le héros parle après eux postflop."""
        bb = hand.bb or 1
        acts = [a for a in hand.actions if a.street == "preflop" and a.ord < spot.action_ord]
        shove_ord = max((a.ord for a in acts if a.is_allin), default=-1)
        if shove_ord < 0:
            return []
        out = []
        order = {"SB": 0, "BB": 1, "BTN": 2}   # ordre de parole postflop à 3 (SB, BB, BTN) ; en HU : SB puis BB
        hero_pos = spot.hero_position
        for a in acts:
            if a.ord <= shove_ord or a.player == hand.hero or a.type not in ("call", "raise"):
                continue
            if a.player == spot.villain and not a.is_allin:
                continue
            try:
                p = hand.player(a.player)
            except Exception:
                continue
            behind = (p.stack_start - sum(x.amount for x in hand.actions if x.player == a.player and x.ord < spot.action_ord)) / bb
            hero_ip = order.get(hero_pos, 1) > order.get(p.position, 0)
            out.append({"name": a.player, "position": p.position, "behind_bb": round(max(0.0, behind), 2), "hero_in_position": hero_ip, "allin": a.is_allin})
        return out

    def _preflop_open(self, spot, hand, vt):
        """Premier à parler (ou après des folds) : jeter / limper / relancer 2 BB / tapis."""
        hero = hand.hero_cards
        cls = spot.hero_hand_class
        S = spot.eff_stack_bb
        f = spot.features or {}
        pot = spot.pot_bb
        bb = hand.bb or 1
        hero_stack = float(f.get("hero_stack_bb", S))
        hero_rem = float(f.get("hero_remaining_chips", hero_stack * bb)) / bb      # tapis restant au moment de décider
        committed = max(0.0, hero_stack - hero_rem)                                  # blinde déjà postée par le héros
        n_resp = 2 if (spot.players_in_hand >= 3 and spot.hero_position == "BTN") else 1
        commits = street_commits(hand, spot)
        folded_before = {a.player for a in hand.actions if a.type == "fold" and a.ord < spot.action_ord}
        live_v = [p for p in hand.players if p.name != hand.hero and p.name not in folded_before]
        # montant total que chacun peut perdre (tapis avant de poster) et argent mort (blindes des joueurs couchés, antes)
        E = min(hero_stack, max((p.stack_start / bb for p in live_v), default=hero_stack))
        caller = max(live_v, key=lambda p: commits.get(p.name, 0)) if live_v else None     # le payeur type : la BB
        dead = pot - committed - (commits.get(caller.name, 0) / bb if caller else 0.0)   # ce qui reste en plus du duel
        # --- tapis
        call_rng, call_src = (nash.hu_call_range(S) if spot.heads_up else nash.call_vs_btn_shove_range(S, "BB"))
        nash_call_pct = range_pct(call_rng)
        f_shove = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_shove", prior=1 - nash_call_pct, prior_label="Nash")
        p_fold_each = f_shove.shrunk if f_shove.shrunk is not None else 1 - nash_call_pct
        p_call_each = 1 - p_fold_each
        caller_rng = top_pct_range(min(1.0, p_call_each), nash.ordering())
        eq_called = equity_vs_freqs(hero, caller_rng)
        p_nocall = p_fold_each ** n_resp
        pot_if_called = 2 * E + dead
        cost_sh = E - committed
        ev_sh = p_nocall * pot + (1 - p_nocall) * (eq_called * pot_if_called - cost_sh)
        shove = Option("shove", ev_sh, size_bb=hero_rem, equity=eq_called, fold_equity_observed=p_fold_each, n_pop=int(f_shove.trials),
                       prior_weight=f_shove.prior_weight, detail={"source": f"fold-to-shove {f_shove.label_fr()} ; prior {call_src}",
                                                                   "caller_range_pct": round(range_pct(caller_rng), 3),
                                                                   "pot_if_called": round(pot_if_called, 2), "cost": round(cost_sh, 2)})
        # --- relance 2 BB : le pot payé vaut 2 + 2 + l'argent mort (tête-à-tête : 4 BB ; bouton à 3 : 4,5 BB)
        prior_fold_mr = prior_value(f"bb_fold_vs_minraise_{'reg' if vt == 'reg' else 'rec'}", 0.5)
        f_mr = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_minraise", prior=prior_fold_mr, prior_label="[COACH/SOLVEUR]")
        p_fold_mr = f_mr.shrunk if f_mr.shrunk is not None else prior_fold_mr
        # re-tapis adverse sur notre relance : fréquence spontanée mesurée au nœud de l'adversaire (prior solveur 3.3 :
        # « 3-bet-tapis le reste » ≈ 20–30 % à 11–20 BB ; ≈ 10 % au-delà de 20 BB)
        vnode_mr = f"preflop|{spot.players_in_hand}|BB|minraise|{spot.depth_band}|80–120"
        prior_3b = 0.25 if S <= 20 else 0.10
        f_3b = self.freq(vnode_mr, spot.depth_band, vt, "v_3bet_shove_rate", prior=prior_3b, prior_label="[SOLVEUR] 3.3")
        p_3bet = f_3b.shrunk if f_3b.shrunk is not None else prior_3b
        p_nofold = 1 - p_fold_mr ** n_resp
        defend_rng = top_pct_range(min(1.0, 1 - p_fold_mr), nash.ordering())
        eq_def = equity_vs_freqs(hero, defend_rng)
        real = 1.0 if spot.hero_position in ("BTN",) or (spot.heads_up and spot.hero_position == "SB") else 0.85
        cost_mr = 2.0 - committed
        pot_after = 2.0 + 2.0 + dead
        ev_mr = (1 - p_nofold) * pot + p_nofold * ((1 - p_3bet) * (eq_def * real * pot_after - cost_mr) + p_3bet * (-cost_mr))
        minraise = Option("minraise", ev_mr, size_bb=2.0, equity=eq_def, fold_equity_observed=p_fold_mr, fold_equity_needed=cost_mr / (pot + cost_mr),
                          n_pop=int(f_mr.trials), prior_weight=f_mr.prior_weight,
                          detail={"source": f"fold-to-minraise {f_mr.label_fr()} ; re-tapis adverse {f_3b.label_fr()}", "realization": real,
                                  "pot_if_called": round(pot_after, 2), "cost": round(cost_mr, 2)})
        # --- limp (SB HU ou SB à 3 : compléter ; BTN : limp)
        options = [Option("fold", 0.0), minraise, shove]
        options_eq = [Option("fold", 0.0)]
        if spot.hero_position in ("SB", "BTN"):
            vnode = f"preflop|{spot.players_in_hand}|BB|limp|{spot.depth_band}|-"
            f_iso = self.freq(vnode, spot.depth_band, vt, "v_iso_rate", prior=0.30, prior_label="[COACH]")
            f_shov = self.freq(vnode, spot.depth_band, vt, "v_shove_over_limp_rate", prior=0.10, prior_label="[COACH]")
            p_iso = (f_iso.shrunk or 0.3) + (f_shov.shrunk or 0.1)
            cost_limp = 1.0 - committed
            pot_limp = pot + cost_limp
            eq_rand = equity_vs_freqs(hero, {c: 1.0 for c in nash.ordering()})
            real_l = 1.0 if spot.hero_position == "BTN" else 0.85
            ev_limp = (1 - p_iso) * (eq_rand * real_l * pot_limp - cost_limp) + p_iso * (-cost_limp)
            limp_name = "limp" if (spot.heads_up or spot.hero_position == "BTN") else "complete"
            options.append(Option(limp_name, ev_limp, size_bb=1.0, equity=eq_rand, fold_equity_observed=1 - p_iso,
                                  n_pop=int(f_iso.trials), detail={"source": f"iso adverse {f_iso.label_fr()}", "cost": round(cost_limp, 2),
                                                                   "pot_if_checked": round(pot_limp, 2)}))
        # équilibre : Nash pur pour le tapis ; relance 2 BB avec défense solveur
        pf_nash = (1 - nash_call_pct) ** n_resp
        eq_nash_called = equity_vs_freqs(hero, call_rng)
        ev_sh_eq = pf_nash * pot + (1 - pf_nash) * (eq_nash_called * pot_if_called - cost_sh)
        options_eq.append(Option("shove", ev_sh_eq, equity=eq_nash_called, fold_equity_observed=1 - nash_call_pct, detail={"source": call_src}))
        defend_eq = range_prior("preflop_minraise_defend")
        p_def_eq = float(_knowledge()["range_priors"].get("preflop_minraise_defend", {}).get("reg", 0.68))
        eq_def_eq = equity_vs_freqs(hero, top_pct_range(p_def_eq, nash.ordering()))
        ev_mr_eq = (1 - p_def_eq) * pot + p_def_eq * (0.9 * (eq_def_eq * real * pot_after - cost_mr) + 0.1 * (-cost_mr))
        options_eq.append(Option("minraise", ev_mr_eq, equity=eq_def_eq, fold_equity_observed=1 - p_def_eq, detail={"source": "[SOLVEUR] défense 65–70 %"}))
        push_f, push_src = nash.push_freq(cls, S, spot.heads_up, spot.hero_position)
        n_pop = int(max(f_shove.trials, f_mr.trials))
        slots = {"nash_push_freq": push_f, "nash_source": push_src, "nash_push_pct": range_pct(nash.hu_push_range(S)[0] if spot.heads_up else nash.btn_push_range(S)[0]),
                 "call_rate": p_call_each, "call_n": int(f_shove.trials) or None, "nash_call_pct": nash_call_pct, "equity_if_called": eq_called}
        situation = "deep_open_shove" if (S > 15 and spot.action_taken == "shove") else ("sb_3way" if (not spot.heads_up and spot.hero_position == "SB") else "preflop_pushfold")
        return situation, options, options_eq, slots, n_pop

    def _preflop_vs_limp(self, spot, hand, vt):
        hero = hand.hero_cards
        S = spot.eff_stack_bb
        pot = spot.pot_bb
        f = spot.features or {}
        hero_rem = f.get("hero_stack_bb", S)
        limpers = f.get("limpers") or ([spot.villain] if spot.villain else [])
        n_l = max(1, len(limpers))
        # SB face au limp du bouton : la BB parle encore ; ses folds comptent dans la fold equity (iso et tapis)
        behind = 1 if (int(spot.players_in_hand or 2) >= 3 and spot.hero_position == "SB") else 0
        # range du limpeur : tout sauf le haut (cappée) ≈ 60 % médianes ; prior simple
        limp_rng = {c: 1.0 for c in nash.ordering()[int(0.08 * 169):int(0.75 * 169)]}
        eq_limp = equity_vs_freqs(hero, limp_rng)
        real = 0.85 if spot.hero_position == "BB" and not spot.heads_up else (1.0 if spot.hero_position == "BB" and spot.heads_up else 0.85)
        # en HU la BB est hors position postflop
        real = 0.85
        if behind:
            # SB face au limp du bouton : la ligne passive est « compléter » (0,5 BB de plus), pas un check gratuit
            check = Option("complete", eq_limp * real * (pot + 0.5) - 0.5, size_bb=0.5, equity=eq_limp,
                           detail={"source": "équité vs range de limp cappée × 0,85 (hors position), compléter 0,5 BB"})
        else:
            check = Option("check", eq_limp * real * pot, equity=eq_limp, detail={"source": "équité vs range de limp cappée × 0,85 (hors position)"})
        f_iso = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_iso", prior=prior_value("fold_to_iso", 0.26), prior_label="[JOUEUR]")
        p_fold_iso = f_iso.shrunk if f_iso.shrunk is not None else 0.26
        iso_size = 3.0 if S > 10 else 2.5
        cost_iso = iso_size - 1.0
        pot_after = pot + cost_iso + (iso_size - 1.0) * n_l
        eq_iso_called = equity_vs_freqs(hero, top_pct_range(0.5, nash.ordering()))
        ev_iso = (p_fold_iso ** (n_l + behind)) * pot + (1 - p_fold_iso ** (n_l + behind)) * (eq_iso_called * real * pot_after - cost_iso)
        iso = Option("iso", ev_iso, size_bb=iso_size, equity=eq_iso_called, fold_equity_observed=p_fold_iso, n_pop=int(f_iso.trials),
                     prior_weight=f_iso.prior_weight, detail={"source": f"fold-to-iso {f_iso.label_fr()}"})
        call_rng, call_src = nash.hu_call_range(S)
        nash_call_pct = range_pct(call_rng)
        # prior de fold face au tapis sur limp : mesuré à tapis court (bilan 8 : 58–66 %) ; au-delà de 12 BB un limpeur
        # ne paie pas un tapis plus large que la range de call Nash de la profondeur (récréatif : 0,85 × Nash, R3), soit
        # ≈ 82 % de folds à 20 BB (3.3 : « le tapis fait coucher la SB ≈ 82 % à 20 BB »)
        prior_sh = prior_value("fold_to_shove_over_limp", 0.62)
        if S > 12:
            prior_sh = max(prior_sh, 1.0 - (0.85 if vt != "reg" else 1.0) * nash_call_pct)
        f_sh = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_shove_over_limp", prior=prior_sh,
                         prior_label="[JOUEUR]" if S <= 12 else "[NASH + CALCUL] 1 − 0,85 × call Nash")
        p_fold_sh = f_sh.shrunk if f_sh.shrunk is not None else prior_sh
        caller = top_pct_range(min(1.0, 1 - p_fold_sh), nash.ordering())
        eq_sh = equity_vs_freqs(hero, caller)
        E = min(S, villain_remaining_bb(hand, limpers[0], spot.action_ord) + 1.0) if limpers and limpers[0] else S
        ev_sh = (p_fold_sh ** (n_l + behind)) * pot + (1 - p_fold_sh ** (n_l + behind)) * (eq_sh * (2 * E) - (E - 1.0))
        shove = Option("shove", ev_sh, size_bb=hero_rem, equity=eq_sh, fold_equity_observed=p_fold_sh, n_pop=int(f_sh.trials),
                       prior_weight=f_sh.prior_weight, detail={"source": f"fold-to-shove-over-limp {f_sh.label_fr()}"})
        # R4 / 3.3 : au-delà de 15 BB, la référence face à un limp est l'iso (3 BB, 60 % des mains) ; le modèle d'EV ne
        # compte pas la valeur postflop de l'iso (pot préflop seulement) et surestime donc le tapis avec les mains fortes.
        # Le tapis n'est retenu comme meilleure option que si la population le justifie (n ≥ 30 à ce nœud).
        shove_note = None
        if S > 15 and f_sh.trials < MIN_N_FOR_EV:
            shove_note = (f"R4 : au-delà de 15 BB, le tapis sur limp n'est pas retenu sans données (n = {int(f_sh.trials)} < {MIN_N_FOR_EV}) ; "
                          f"référence 3.3 : iso {iso_size:g} BB avec les 60 % meilleures mains, checker le reste. "
                          "Son EV affichée ne compte pas la valeur postflop de l'iso")
            shove.detail["excluded"] = shove_note
        options = [check, iso, shove]
        # équilibre : limpeur paie le tapis avec la range de call Nash complète (6.3) ; iso défendue 50 %
        pf_eq = 1 - nash_call_pct
        eq_eq = equity_vs_freqs(hero, call_rng)
        ev_sh_eq = pf_eq * pot + (1 - pf_eq) * (eq_eq * 2 * E - (E - 1.0))
        shove_eq = Option("shove", ev_sh_eq, equity=eq_eq, fold_equity_observed=pf_eq, detail={"source": call_src})
        if S > 15:
            shove_eq.detail["excluded"] = "solveur : au-delà de 15 BB, iso avec les mains fortes (3.3) ; EV sans valeur postflop de l'iso"
        options_eq = [Option(check.name, check.ev, equity=eq_limp), Option("iso", (0.5 * pot + 0.5 * (eq_iso_called * real * pot_after - cost_iso)), equity=eq_iso_called),
                      shove_eq]
        n_pop = int(max(f_iso.trials, f_sh.trials))
        srt = sorted([o for o in options if not o.detail.get("excluded")], key=lambda o: -o.ev)
        both = f"{srt[0].name} / {srt[1].name}" if len(srt) > 1 and srt[0].ev - srt[1].ev < 0.3 else None
        slots = {"fold_to_iso": p_fold_iso, "fold_to_iso_n": int(f_iso.trials) or None, "fold_to_shove": p_fold_sh,
                 "fold_to_shove_n": int(f_sh.trials) or None, "iso_size_bb": iso_size, "iso_source": "[SOLVEUR] 3 BB / 6 BB / tapis (3.3)",
                 "limp_count": f"{n_l} limpeur(s)", "both_good": both, "shove_note": shove_note}
        return "vs_limp", options, options_eq, slots, n_pop

    def _preflop_vs_raise(self, spot, hand, vt):
        hero = hand.hero_cards
        S = spot.eff_stack_bb
        pot, tc = playable_pot_bb(hand, spot), spot.to_call_bb
        f = spot.features or {}
        bb = hand.bb or 1
        hero_stack = float(f.get("hero_stack_bb", S))
        hero_rem = float(f.get("hero_remaining_chips", hero_stack * bb)) / bb
        committed = max(0.0, hero_stack - hero_rem)
        open_pct = 0.40 if spot.facing == "minraise" else 0.30
        open_rng = top_pct_range(open_pct, nash.ordering())
        eq_open = equity_vs_freqs(hero, open_rng)
        real = 0.85
        call = Option("call", eq_open * real * (pot + tc) - tc, size_bb=tc, equity=eq_open, required_equity=required_equity(pot, tc),
                      detail={"source": f"équité vs range d'ouverture ≈ {open_pct:.0%} × 0,85 (hors position)"})
        f_f3 = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_3bet_shove", prior=0.55, prior_label="[COACH]")
        p_fold = f_f3.shrunk if f_f3.shrunk is not None else 0.55
        caller = top_pct_range(open_pct * (1 - p_fold), nash.ordering())
        eq_c = equity_vs_freqs(hero, caller)
        commits = street_commits(hand, spot)
        v_stack = (hand.player(spot.villain).stack_start / bb) if spot.villain else S
        E = min(hero_stack, v_stack)                                       # montant total que chacun peut perdre
        v_commit = commits.get(spot.villain, 0) / bb if spot.villain else tc
        dead = max(0.0, pot - committed - v_commit)                          # blindes des joueurs couchés
        pot_if_called = 2 * E + dead
        cost_sh = E - committed
        ev_sh = p_fold * pot + (1 - p_fold) * (eq_c * pot_if_called - cost_sh)
        shove = Option("shove", ev_sh, size_bb=hero_rem, equity=eq_c, fold_equity_observed=p_fold, n_pop=int(f_f3.trials),
                       prior_weight=f_f3.prior_weight, detail={"source": f"fold-to-3bet-shove {f_f3.label_fr()}", "pot_if_called": round(pot_if_called, 2),
                                                               "cost": round(cost_sh, 2)})
        options = [Option("fold", 0.0), call, shove]
        # 3-bet non à tapis (3.2 : à 20–25 BB, 3-bet ≈ 3× l'ouverture, 4-bet = tapis) : évalué dès 18 BB face à une
        # première relance ; EV approchée (pot préflop + réalisation 0,85 hors position), re-tapis adverse ≈ 10 % [COACH]
        three_bet = None
        if spot.facing in ("minraise", "raise") and S >= 18 and spot.villain:
            size = min(hero_stack, round(3.0 * max(v_commit, 2.0), 1))
            cost_3b = size - committed
            f_f3b = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_3bet", prior=prior_value("fold_to_3bet_rec" if vt != "reg" else "fold_to_3bet_reg", 0.45),
                              prior_label="[COACH/SOLVEUR] approximation")
            p_fold_3b = f_f3b.shrunk if f_f3b.shrunk is not None else 0.45
            p_jam = prior_value("raise_vs_3bet_rate", 0.10)
            cont_rng = top_pct_range(open_pct * 0.55, nash.ordering())
            eq_cont = equity_vs_freqs(hero, cont_rng)
            pot_3b = 2 * size + dead
            hp = hand_percentile(spot.hero_hand_class, S) if spot.hero_hand_class else 1.0
            if hp <= 0.12:
                eq_j = equity_vs_freqs(hero, top_pct_range(0.12, nash.ordering()))
                ev_vs_jam = eq_j * pot_if_called - cost_sh
            else:
                ev_vs_jam = -cost_3b
            ev_3b = p_fold_3b * pot + (1 - p_fold_3b) * ((1 - p_jam) * (eq_cont * real * pot_3b - cost_3b) + p_jam * ev_vs_jam)
            three_bet = Option("3bet", ev_3b, size_bb=size, equity=eq_cont, fold_equity_observed=p_fold_3b, fold_equity_needed=cost_3b / (pot + cost_3b),
                               n_pop=int(f_f3b.trials), prior_weight=f_f3b.prior_weight,
                               detail={"source": f"fold-to-3bet {f_f3b.label_fr()} ; 3-bet ≈ 3× l'ouverture (3.2) ; EV sans valeur postflop (approximation)",
                                       "pot_if_called": round(pot_3b, 2), "cost": round(cost_3b, 2), "realization": real})
            options.append(three_bet)
        options_eq = [Option("fold", 0.0), Option("call", call.ev, equity=eq_open),
                      Option("shove", 0.5 * pot + 0.5 * (equity_vs_freqs(hero, top_pct_range(open_pct * 0.5, nash.ordering())) * pot_if_called - cost_sh), detail={"source": "[SOLVEUR] 3-bet = tapis ≤ 18 BB"})]
        if three_bet is not None:
            options_eq.append(Option("3bet", three_bet.ev, size_bb=three_bet.size_bb, equity=three_bet.equity, detail={"source": "[SOLVEUR] 3-bet ≈ 3× à 20–25 BB (3.2)"}))
        slots = {"required_equity": required_equity(pot, tc), "equity": eq_open, "ev_call": call.ev, "playable_pot_bb": round(pot, 2)}
        return "generic", options, options_eq, slots, int(f_f3.trials)

    # ------------------------------------------------------------------ postflop
    def _in_position(self, spot, hand) -> bool:
        f = spot.features or {}
        if spot.heads_up:
            return spot.hero_position == "SB"
        return spot.hero_position == "BTN"

    def _postflop_open(self, spot, hand, vt):
        hero = hand.hero_cards
        board = hand.board_at(spot.street)
        pot = spot.pot_bb
        f = spot.features or {}
        hero_rem = f.get("hero_stack_bb", spot.eff_stack_bb)
        v_rem = villain_remaining_bb(hand, spot.villain, spot.action_ord) if spot.villain else hero_rem
        eff = min(hero_rem, v_rem)
        ip = self._in_position(spot, hand)
        multi = spot.players_in_hand >= 3
        # équité « showdown » vs range plausible de l'adversaire (celle qui arrive ici) : prior par rue
        hold_prior = {"flop": "flop_bet_caller", "turn": "turn_bet_caller", "river": "river_bet_caller"}[spot.street]
        dist_hold, n_hold, src_hold = self.shown_dist(spot.node_key, spot.depth_band, vt, "call_vs_fold_to_bet", hold_prior)
        eq_show, _ = equity_vs_class_dist(hero, board, {**dist_hold, "nothing": dist_hold.get("nothing", 0.0) + 0.35, "draw": dist_hold.get("draw", 0.0) + 0.15})
        real = 1.0 if (ip or spot.street == "river") else float(_knowledge()["postflop"].get("check_continuation", {}).get("out_of_position_factor", 0.85))
        check = Option("check", ev_check(eq_show, pot, True) * real, equity=eq_show, detail={"source": f"équité vs mains qui arrivent ici ({src_hold}) × {real}"})
        options = [check]
        options_eq = [Option("check", check.ev, equity=eq_show)]
        n_pop = 0
        prior_fold = prior_value("fold_to_flop_bet", 0.40)
        for name, frac in SIZES.items():
            size = min(eff, frac * pot)
            if size <= 0:
                continue
            band = "<45" if frac < 0.45 else ("45–80" if frac <= 0.8 else "80–120")
            metric = f"fold_to_bet@{band}"
            fe = self.freq(spot.node_key, spot.depth_band, vt, metric, prior=prior_fold if spot.street != "river" else 0.45, prior_label="[JOUEUR]")
            p_fold = fe.shrunk if fe.shrunk is not None else prior_fold
            if multi:
                p_fold = p_fold ** 2
            caller_prior = "river_big_bet_caller" if (spot.street == "river" and frac >= 0.8) else hold_prior
            dist_c, n_c, src_c = self.shown_dist(spot.node_key, spot.depth_band, vt, "call_vs_fold_to_bet", caller_prior)
            eq_c, _ = equity_vs_class_dist(hero, board, dist_c)
            ev = ev_bet(size, pot, p_fold, eq_c)
            if spot.street != "river":
                ev *= 1.0 if ip else 0.95
            options.append(Option(name, ev, size_bb=size, size_pct_pot=frac, equity=eq_c, fold_equity_observed=p_fold,
                                  fold_equity_needed=folds_needed(frac), n_pop=int(fe.trials), prior_weight=fe.prior_weight,
                                  detail={"source": f"{metric} {fe.label_fr()} ; payeurs : {src_c}"}))
            n_pop = max(n_pop, int(fe.trials))
            # équilibre : l'adversaire jette exactement s/(1+s) et continue avec le haut de sa range
            pf_eq = folds_needed(frac)
            dist_eq = top_fraction_of_dist({c: 1.0 for c in CLASS_ORDER}, 1 - pf_eq)
            eq_eq, _ = equity_vs_class_dist(hero, board, dist_eq)
            options_eq.append(Option(name, ev_bet(size, pot, pf_eq, eq_eq), size_bb=size, size_pct_pot=frac, equity=eq_eq, fold_equity_observed=pf_eq))
        if eff > 0 and eff <= 2.5 * pot:
            fe = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_shove_post", prior=0.5, prior_label="[COACH]")
            p_fold = fe.shrunk if fe.shrunk is not None else 0.5
            dist_c, n_c, src_c = self.shown_dist(spot.node_key, spot.depth_band, vt, "call_vs_fold_to_shove_post", "shove_caller_postflop")
            eq_c, _ = equity_vs_class_dist(hero, board, dist_c)
            options.append(Option("shove", ev_bet(eff, pot, p_fold, eq_c), size_bb=eff, size_pct_pot=eff / pot if pot else None, equity=eq_c,
                                  fold_equity_observed=p_fold, fold_equity_needed=folds_needed(eff / pot) if pot else None, n_pop=int(fe.trials),
                                  prior_weight=fe.prior_weight, detail={"source": f"fold-to-shove {fe.label_fr()} ; payeurs : {src_c}"}))
            pf_eq = folds_needed(eff / pot) if pot else 0.5
            dist_eq = top_fraction_of_dist({c: 1.0 for c in CLASS_ORDER}, 1 - pf_eq)
            eq_eq, _ = equity_vs_class_dist(hero, board, dist_eq)
            options_eq.append(Option("shove", ev_bet(eff, pot, pf_eq, eq_eq), size_bb=eff, equity=eq_eq, fold_equity_observed=pf_eq))
        best_bet = max((o for o in options if o.name != "check"), key=lambda o: o.ev, default=None)
        situation = "river_bet" if spot.street == "river" else ("cbet_bluff" if spot.street == "flop" else "turn_barrel")
        cls = spot.hero_hand_class
        if cls in ("top_pair", "overpair", "two_pair", "set_plus", "straight_plus") and spot.street != "river":
            situation = "value_bet"
        # part des payeurs battus (value) : mains qui paient que l'on bat
        value_share = None
        if best_bet is not None and best_bet.equity is not None:
            value_share = best_bet.equity
        slots = {"value_share": value_share, "value_n": n_hold or None, "size_pct": best_bet.size_pct_pot if best_bet else None,
                 "folds_observed": best_bet.fold_equity_observed if best_bet else None, "folds_n": best_bet.n_pop if best_bet else None,
                 "folds_needed": best_bet.fold_equity_needed if best_bet else None, "equity_if_called": best_bet.equity if best_bet else None,
                 "texture_fr": _texture_fr(spot.board_texture), "best_size_pct": best_bet.size_pct_pot if best_bet else None,
                 "best_size_ev": best_bet.ev if best_bet else None}
        return situation, options, options_eq, slots, n_pop

    def _postflop_vs_bet(self, spot, hand, vt):
        hero = hand.hero_cards
        board = hand.board_at(spot.street)
        pot, tc = playable_pot_bb(hand, spot), spot.to_call_bb   # pot payable (une mise adverse au-delà de notre tapis nous est rendue)
        f = spot.features or {}
        hero_rem = f.get("hero_stack_bb", spot.eff_stack_bb)
        v_rem = villain_remaining_bb(hand, spot.villain, spot.action_ord) if spot.villain else hero_rem
        vnode = _villain_node(spot, hand, "nothing")
        big = spot.facing_size_band in ("80–120", ">120", "all-in")
        prior_name = ("river_big_bet" if big else "river_small_bet") if spot.street == "river" else ("flop_bet" if spot.street == "flop" else "turn_bet")
        action = "donk" if spot.facing == "donk" else "bet"
        dist, n, src = self.shown_dist(vnode, spot.depth_band, vt, f"{action}@{spot.facing_size_band}" if spot.facing_size_band else action, prior_name)
        if n < SHOWN_MIN_N:
            dist2, n2, src2 = self.shown_dist(vnode, spot.depth_band, vt, action, prior_name)
            if n2 > n:
                dist, n, src = dist2, n2, src2
        eq, detail = equity_vs_class_dist(hero, board, dist)
        req = required_equity(pot, tc)
        real = 1.0 if spot.street == "river" or tc >= hero_rem else 0.9
        call = Option("call", eq * real * (pot + tc) - tc, size_bb=tc, equity=eq, required_equity=req, n_pop=n,
                      detail={"source": f"range de mise : {src}", "by_class": detail})
        options = [Option("fold", 0.0), call]
        options_eq = [Option("fold", 0.0)]
        # équilibre : range de mise polarisée théorique (value : deux paires+ et top paire ; bluffs = (1 − MDF) part)
        s_frac = tc / (pot - tc) if pot - tc > 0 else 1.0
        bluff_share = min(0.5, s_frac / (1 + 2 * s_frac))
        dist_eq = {"straight_plus": 0.15, "set_plus": 0.15, "two_pair": 0.25, "top_pair": 0.45}
        tot = sum(dist_eq.values())
        dist_eq = {k: v / tot * (1 - bluff_share) for k, v in dist_eq.items()}
        dist_eq["nothing"] = bluff_share * 0.7
        dist_eq["draw"] = bluff_share * 0.3
        eq_eq, _ = equity_vs_class_dist(hero, board, dist_eq)
        options_eq.append(Option("call", eq_eq * real * (pot + tc) - tc, equity=eq_eq, required_equity=req, detail={"source": "[SOLVEUR] range polarisée, bluffs = s/(1+2s)"}))
        # relance / tapis
        eff = min(hero_rem, v_rem + tc)
        if hero_rem > tc:
            fr = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_raise", prior=0.45, prior_label="[SOLVEUR] 40–50 % selon la taille")
            p_fold = fr.shrunk if fr.shrunk is not None else 0.45
            cont = strong_part(dist, "top_pair")
            eq_c, _ = equity_vs_class_dist(hero, board, cont or dist)
            raise_to = min(eff, max(2.5 * tc, pot))
            ev_r = p_fold * pot + (1 - p_fold) * (eq_c * (pot + 2 * raise_to - tc) - raise_to)
            name = "shove" if raise_to >= hero_rem - 1e-6 else "raise"
            options.append(Option(name, ev_r, size_bb=raise_to, equity=eq_c, fold_equity_observed=p_fold, n_pop=int(fr.trials),
                                  prior_weight=fr.prior_weight, detail={"source": f"fold-to-raise {fr.label_fr()}"}))
            if name == "raise" and eff > raise_to:
                fs = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_shove_post", prior=0.5, prior_label="[COACH]")
                p_fs = fs.shrunk if fs.shrunk is not None else 0.5
                ev_s = p_fs * pot + (1 - p_fs) * (eq_c * (pot + 2 * eff - tc) - eff)
                options.append(Option("shove", ev_s, size_bb=eff, equity=eq_c, fold_equity_observed=p_fs, n_pop=int(fs.trials), prior_weight=fs.prior_weight,
                                      detail={"source": f"fold-to-shove {fs.label_fr()}"}))
            pf_eq = folds_needed((raise_to - tc) / pot) if pot else 0.4
            cont_eq = strong_part(dist_eq, "top_pair")
            eq_ce, _ = equity_vs_class_dist(hero, board, cont_eq or dist_eq)
            options_eq.append(Option(name, pf_eq * pot + (1 - pf_eq) * (eq_ce * (pot + 2 * raise_to - tc) - raise_to), equity=eq_ce, fold_equity_observed=pf_eq))
        shown = _shown_summary(dist, n)
        slots = {"required_equity": req, "equity": eq, "ev_call": call.ev, "facing_size_bb": tc, **shown,
                 "spr_note": _spr_note(spot.spr), "weak_share": (dist.get("nothing", 0) + dist.get("weak_pair", 0)) if spot.street == "river" and not big else None,
                 "weak_n": n or None}
        return ("postflop_vs_raise" if big else "generic"), options, options_eq, slots, n

    def _postflop_vs_raise(self, spot, hand, vt):
        hero = hand.hero_cards
        board = hand.board_at(spot.street)
        pot, tc = playable_pot_bb(hand, spot), spot.to_call_bb   # pot payable
        f = spot.features or {}
        hero_rem = f.get("hero_stack_bb", spot.eff_stack_bb)
        v_rem = villain_remaining_bb(hand, spot.villain, spot.action_ord) if spot.villain else 0.0
        action = {"raise_postflop": "raise", "checkraise": "checkraise", "shove": "shove"}.get(spot.facing, "raise")
        vnode = _villain_node(spot, hand, "bet")
        deep = (spot.villain_stack_bb or 0) >= 15
        prior_name = "river_raise" if spot.street == "river" else ("turn_raise_deep" if (spot.street == "turn" and deep) else "flop_raise")
        dist, n, src = self.shown_dist(vnode, spot.depth_band, vt, action, prior_name)
        if n < SHOWN_MIN_N:
            d2, n2, s2 = self.shown_dist(vnode, spot.depth_band, vt, "raise_any", prior_name)
            if n2 > n:
                dist, n, src = d2, n2, s2
        eq, detail = equity_vs_class_dist(hero, board, dist)
        req = required_equity(pot, tc)
        allin = tc >= hero_rem - 1e-6 or spot.facing == "shove"
        real = 1.0 if (spot.street == "river" or allin) else 0.9
        call = Option("call", eq * real * (pot + tc) - tc, size_bb=tc, equity=eq, required_equity=req, n_pop=n,
                      detail={"source": f"range de relance : {src}", "by_class": detail})
        options = [Option("fold", 0.0), call]
        dist_eq = {"straight_plus": 0.2, "set_plus": 0.2, "two_pair": 0.25, "top_pair": 0.15, "draw": 0.12, "nothing": 0.08}
        eq_eq, _ = equity_vs_class_dist(hero, board, dist_eq)
        options_eq = [Option("fold", 0.0), Option("call", eq_eq * real * (pot + tc) - tc, equity=eq_eq, required_equity=req, detail={"source": "[SOLVEUR] relance polarisée"})]
        if not allin and hero_rem > tc:
            fs = self.freq(spot.node_key, spot.depth_band, vt, "fold_to_shove_post", prior=0.25, prior_label="[COACH] un relanceur couche peu")
            p_fs = fs.shrunk if fs.shrunk is not None else 0.25
            cont = strong_part(dist, "top_pair")
            eq_c, _ = equity_vs_class_dist(hero, board, cont or dist)
            eff = min(hero_rem, v_rem + tc)
            ev_s = p_fs * pot + (1 - p_fs) * (eq_c * (pot + 2 * eff - tc) - eff)
            options.append(Option("shove", ev_s, size_bb=eff, equity=eq_c, fold_equity_observed=p_fs, n_pop=int(fs.trials), prior_weight=fs.prior_weight,
                                  detail={"source": f"fold-to-shove {fs.label_fr()}"}))
            options_eq.append(Option("shove", 0.2 * pot + 0.8 * (equity_vs_class_dist(hero, board, strong_part(dist_eq, "top_pair"))[0] * (pot + 2 * eff - tc) - eff), equity=eq_c))
        shown = _shown_summary(dist, n)
        slots = {"required_equity": req, "equity": eq, "ev_call": call.ev, "facing_size_bb": tc, **shown, "spr_note": _spr_note(spot.spr)}
        return "postflop_vs_raise", options, options_eq, slots, n


# ----------------------------------------------------------------------------------------------------------------
def _shown_summary(dist: dict, n: int) -> dict:
    if not n:
        return {}
    strong = sum(dist.get(c, 0) for c in STRONG) + dist.get("overpair", 0)
    return {"shown_n": n, "shown_strong": round(strong * n), "shown_top_pair": round(dist.get("top_pair", 0) * n),
            "shown_weak_pair": round((dist.get("weak_pair", 0) + dist.get("mid_pair", 0)) * n),
            "shown_nothing": round((dist.get("nothing", 0) + dist.get("draw", 0)) * n)}


def _spr_note(spr) -> Optional[str]:
    if spr is None:
        return None
    table = _knowledge()["postflop"].get("spr", {}).get("table", [])
    for row in table:
        if spr <= row.get("spr_max", 99):
            return row.get("commit")
    return None


def _texture_fr(tex: dict) -> Optional[str]:
    if not tex:
        return None
    parts = []
    s = tex.get("suits")
    parts.append({"monotone": "monocolore", "two_tone": "bicolore", "rainbow": "arc-en-ciel"}.get(s, s or ""))
    if tex.get("paired"):
        parts.append("pairé")
    if tex.get("straight_four"):
        parts.append("4 cartes de quinte")
    h = tex.get("height")
    parts.append({"high_card": "haut", "mid": "moyen", "low": "bas"}.get(h, h or ""))
    return ", ".join(p for p in parts if p)


def _position_fr(spot) -> str:
    if spot.heads_up:
        return "SB tête-à-tête (bouton)" if spot.hero_position == "SB" else "BB tête-à-tête"
    return {"BTN": "bouton à 3", "SB": "petite blinde à 3", "BB": "grosse blinde à 3"}.get(spot.hero_position, spot.hero_position)


def _pretty(cards: Optional[str]) -> Optional[str]:
    if not cards:
        return None
    return cards.replace("s", "♠").replace("h", "♥").replace("d", "♦").replace("c", "♣")

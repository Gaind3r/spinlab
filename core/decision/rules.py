"""Garde-fous R1–R9 (3.5) : évaluation sur un spot. Chaque règle rend `RuleHit(rule_id, applies, blocked_actions,
reason_fr)` ; le moteur EV tranche quand il a assez de données (n ≥ min_n_for_ev) ou quand l'adversaire est typé avec
des données contraires ; sinon le garde-fou s'applique. Paramètres dans `config/rules.yaml`."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import eval7
import yaml

from core import CONFIG_DIR

PAIR_CLASSES = ("weak_pair", "mid_pair", "top_pair")


@lru_cache(maxsize=1)
def rules_cfg() -> dict:
    return yaml.safe_load((CONFIG_DIR / "rules.yaml").read_text(encoding="utf-8"))


@dataclass
class RuleHit:
    rule_id: str
    applies: bool
    blocked_actions: list[str] = field(default_factory=list)
    allowed_hint: str = ""
    reason_fr: str = ""
    detail: dict = field(default_factory=dict)


@lru_cache(maxsize=16)
def _range_classes(range_text: str) -> frozenset:
    from core.equity import hand_class
    out = set()
    for combo, _ in eval7.HandRange(range_text):
        out.add(hand_class(f"{combo[0]} {combo[1]}"))
    return frozenset(out)


def in_range(cls169: str, range_text: str) -> bool:
    return cls169 in _range_classes(range_text)


def r3_range_for(villain_bb: float) -> Optional[str]:
    r3 = rules_cfg()["rules"]["R3"]
    if villain_bb > 10:
        return r3["range_gt_10bb"]
    if villain_bb >= 6:
        return r3["range_6_10bb"]
    return None   # < 6 BB : large (pas de garde-fou)


def evaluate_rules(spot) -> list[RuleHit]:
    """`spot` : objet avec les champs de 5.3 (street, heads_up, hero_position, facing, facing_size_band, eff_stack_bb,
    villain_stack_bb, villain_deep, hero_hand_class, hero_hand_detail, board_texture, pot_bb, to_call_bb, spr, features)."""
    cfg = rules_cfg()["rules"]
    hits: list[RuleHit] = []
    st = spot.street
    cls = spot.hero_hand_class or ""
    detail = spot.hero_hand_detail or {}
    f = spot.features or {}
    vbb = spot.villain_stack_bb or 0.0
    # ---- R1 : relance / tapis / grosse mise postflop d'un joueur ≥ 15 BB
    if st != "preflop":
        big = spot.facing in ("raise_postflop", "checkraise", "shove") or (
            spot.facing in ("bet", "donk") and spot.facing_size_band in ("80–120", ">120", "all-in"))
        if big and spot.facing != "nothing":
            r1 = cfg["R1"]
            deep = vbb >= r1["villain_min_bb"]
            spr_v = spot.spr if spot.spr is not None else 99
            redraw = bool(detail.get("redraw"))
            # engagement par la table SPR (3.4) : au flop seulement (top paire à SPR ≤ 3,5 ; toute paire à SPR ≤ 1) ;
            # au turn et à la river la relance d'un joueur profond reste le domaine de R1
            committed_pair = st == "flop" and ((cls == "top_pair" and spr_v <= 3.5) or spr_v <= 1.0)
            if deep and cls in PAIR_CLASSES and not redraw and not committed_pair:
                hits.append(RuleHit("R1", True, ["call", "shove", "raise", "checkraise", "3bet"], "jeter",
                                    f"R1 : une paire ou moins face à la relance/grosse mise d'un joueur à {vbb:.1f} BB → jeter par défaut",
                                    {"villain_bb": vbb, "hand_class": cls}))
            elif deep and cls in PAIR_CLASSES:
                hits.append(RuleHit("R1", False, [], "EV", f"R1 : {cls}{' avec redraw' if redraw else ''} à SPR {spr_v:.1f} → engagement par la table SPR (3.4), décision par EV",
                                    {"villain_bb": vbb, "spr": spr_v}))
            elif deep and cls in ("nothing", "draw"):
                hits.append(RuleHit("R1", True, ["call", "shove", "raise", "checkraise"], "jeter",
                                    f"R1 : rien face à la relance/grosse mise d'un joueur à {vbb:.1f} BB → jeter", {"villain_bb": vbb}))
            elif deep:
                hits.append(RuleHit("R1", False, [], "EV", f"R1 : {cls} → décision par EV", {"villain_bb": vbb}))
            elif cls == "top_pair" and r1.get("short_villain_top_pair_ok"):
                hits.append(RuleHit("R1", False, [], "EV", "R1 : adversaire < 15 BB, la top paire suffit", {"villain_bb": vbb}))
    # ---- R2 : river
    if st == "river":
        r2 = cfg["R2"]
        if spot.facing == "nothing" and cls in ("weak_pair", "mid_pair"):
            hits.append(RuleHit("R2", True, ["bet", "bet_small", "bet_medium", "bet_big", "shove", "donk"], "check",
                                "R2 : petite ou moyenne paire à la river → check (payer une petite mise permis)"))
        v_rem = getattr(spot, "villain_remaining_bb", None)
        v_rem = vbb if v_rem is None else v_rem
        if spot.facing == "nothing" and cls in ("nothing", "draw") and v_rem and spot.pot_bb and v_rem < spot.pot_bb and r2.get("no_bluff_if_villain_stack_lt_pot"):
            hits.append(RuleHit("R2", True, ["bet", "bet_small", "bet_medium", "bet_big", "shove"], "check",
                                f"R2 : pas de bluff river contre un tapis restant ({v_rem:.1f} BB) plus petit que le pot ({spot.pot_bb:.1f} BB)"))
        if spot.facing in ("raise_postflop", "checkraise", "shove", "bet") and spot.facing_size_band in ("80–120", ">120", "all-in") and cls in ("weak_pair", "mid_pair"):
            hits.append(RuleHit("R2", True, ["call", "shove", "raise"], "jeter",
                                "R2 : grosse mise ou relance adverse à la river → jeter la paire moyenne"))
    # ---- R3 : call face à tapis préflop — la grille se lit au tapis effectif héros / pousseur (un tapis de 26 BB dans
    # nos 2 BB est un tapis de 2 BB : « < 6 BB : large »), pas au tapis nominal du pousseur (audit 2026-10-26)
    if st == "preflop" and spot.facing == "shove":
        eff_v = f.get("eff_stack_vs_villain_bb") or vbb
        eff_v = min(float(eff_v), vbb) if vbb else float(eff_v or 0)
        rng = r3_range_for(eff_v)
        if rng:
            ok = in_range(cls, rng)
            hits.append(RuleHit("R3", not ok, [] if ok else ["call"], "jeter" if not ok else "payer",
                                f"R3 : {cls} {'dans' if ok else 'hors'} grille de call face à un tapis effectif de {eff_v:.1f} BB ({rng})",
                                {"range": rng, "in_range": ok, "eff_bb": eff_v}))
    # ---- R4 : face à un limp, le joueur en BB
    if st == "preflop" and spot.facing == "limp" and spot.hero_position == "BB":
        s = spot.eff_stack_bb
        hint = "tapis grille 3 ou check" if s <= 10 else ("iso 3 BB top 60 % ou check" if s > 15 else "meilleure des deux par EV")
        hits.append(RuleHit("R4", False, [], hint, f"R4 : face à un limp à {s:.1f} BB → {hint}"))
    # ---- R5 : SB tête-à-tête
    if st == "preflop" and spot.heads_up and spot.hero_position == "SB" and spot.facing == "nothing":
        s = spot.eff_stack_bb
        if s <= cfg["R5"]["pushfold_max_bb"]:
            blocked = ["minraise", "raise"] if s <= 7.5 else []
            hits.append(RuleHit("R5", bool(blocked), blocked, "tapis ou jeter (limp/jam évalué à 8–10 BB)",
                                f"R5 : SB HU à {s:.1f} BB → tapis ou jeter ; à 8–10 BB le limp/jam du solveur est une option évaluée"))
        elif s <= 20:
            hits.append(RuleHit("R5", False, [], "grille tapis → tapis ; AA–JJ/AK/AQ → 2 BB ; reste → jeter ou limp",
                                f"R5 : SB HU à {s:.1f} BB → mix tapis / 2 BB / limp"))
    # ---- R6 : SB et BB à 3
    if st == "preflop" and not spot.heads_up and spot.players_in_hand == 3 and spot.hero_position == "BB" and spot.facing == "minraise" \
            and spot.eff_stack_bb <= cfg["R6"]["bb_vs_minraise_max_bb"]:
        hits.append(RuleHit("R6", True, ["call"], "tapis ou jeter",
                            f"R6 : BB face à 2 BB à {spot.eff_stack_bb:.1f} BB → tapis ou jeter, jamais payer (call {cfg['R6']['call_minraise_cost_bb']} BB/main mesuré)"))
    if st == "preflop" and not spot.heads_up and spot.hero_position == "SB" and spot.facing in ("nothing", "limp"):
        hits.append(RuleHit("R6", False, [], "jeter les faibles plutôt que compléter", "R6 : SB à 3 → jeter les faibles plutôt que compléter"))
    # ---- R7 : pas de tapis avec rien après le flop
    if st != "preflop" and cls in ("nothing",):
        hits.append(RuleHit("R7", True, ["shove"], "pas de tapis", "R7 : tapis avec rien après le flop interdit"))
    # ---- R9 : tapis d'ouverture > 15 BB
    if st == "preflop" and spot.facing in ("nothing", "limp") and spot.eff_stack_bb > 15:
        allowed = cfg["R9"]["allowed"]
        ok = in_range(cls, allowed)
        hits.append(RuleHit("R9", not ok, [] if ok else ["shove"], "2 BB ou jeter",
                            f"R9 : tapis d'ouverture à {spot.eff_stack_bb:.1f} BB {'permis' if ok else 'hors liste'} ({allowed})",
                            {"in_list": ok}))
    return hits


def guardrail_for(taken: str, hits: list[RuleHit]) -> Optional[RuleHit]:
    """La règle violée par l'action prise, s'il y en a une (R1 prioritaire, puis R7, R3, R2, R9, R6, R5)."""
    order = ["R7", "R1", "R3", "R2", "R9", "R6", "R5"]
    for rid in order:
        for h in hits:
            if h.rule_id == rid and h.applies and taken in h.blocked_actions:
                return h
    return None

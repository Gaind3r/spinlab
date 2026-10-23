"""Familles de fuites (6.6) : attribution d'une famille à un verdict `mistake` / `missed_value` selon le spot."""
from __future__ import annotations

from typing import Optional

FAMILIES_FR = {
    "R1_pair_vs_deep_raise": "payer ou re-tapis avec une paire face à une relance d'un joueur profond (R1)",
    "river_bet_weak_pair": "mise river avec une petite paire",
    "river_hero_call": "hero call river face à une grosse mise ou une relance",
    "river_overbet_one_pair": "sur-mise river avec une paire",
    "call_shove_out_of_range": "call de tapis hors range",
    "allin_bluff": "tapis avec rien après le flop (R7)",
    "deep_open_shove": "tapis d'ouverture profond hors liste (R9)",
    "sb_hu_overfold_push": "SB tête-à-tête : pas assez de tapis",
    "sb_hu_no_limp_option": "SB tête-à-tête : limp/jam ignoré à 8–10 BB",
    "bb_hu_no_iso": "BB tête-à-tête : pas d'iso face au limp",
    "river_no_bluff": "river : bluff jamais pris avec rien",
    "limp_btn": "limp au bouton",
    "call_minraise_bb_short": "call d'une relance en BB à ≤ 15 BB",
    "cbet_too_much_vs_reg": "trop de c-bets contre un reg",
    "overfold_vs_reg_cbet": "trop de folds face au c-bet d'un reg",
    "overcall_vs_rec_cbet": "trop de calls face au c-bet d'un récréatif",
    "size_50pct_everywhere": "une seule taille (50 %) partout",
    "multiway_bluff": "bluff dans un pot à 3",
    "multitable": "effet du nombre de tables",
    "late_session": "fin de séance / après minuit",
    "mistyped_villain": "adversaire mal typé",
    "preflop_overfold": "préflop : main jetée alors qu'elle est dans la zone à jouer",
    "preflop_too_wide": "préflop : main jouée hors de la zone cible",
    "preflop_other": "autre erreur préflop",
    "postflop_other": "autre erreur postflop",
}


def family_for(spot, verdict: str, taken: str, best: str, guardrail: Optional[str], villain_type: str) -> Optional[str]:
    """`spot` expose : street, heads_up, hero_position, facing, facing_size_band, hero_hand_class, villain_deep,
    eff_stack_bb, players_in_hand, size_taken_pct_pot, features (dict)."""
    if verdict not in ("mistake", "missed_value"):
        return None
    st = spot.street
    cls = spot.hero_hand_class or ""
    f = spot.features or {}
    pair = cls in ("weak_pair", "mid_pair", "top_pair", "overpair")
    if guardrail == "R1" or (st != "preflop" and spot.facing in ("raise_postflop", "checkraise", "shove", "bet") and pair
                             and spot.villain_deep and taken in ("call", "shove", "raise")):
        if st == "river" and spot.facing in ("raise_postflop", "shove") and taken == "call":
            return "river_hero_call"
        return "R1_pair_vs_deep_raise"
    if guardrail == "R7" or (st != "preflop" and taken == "shove" and cls in ("nothing", "draw")):
        return "allin_bluff"
    if guardrail == "R3" or (st == "preflop" and spot.facing == "shove" and taken == "call"):
        return "call_shove_out_of_range"
    if guardrail == "R9" or (st == "preflop" and taken == "shove" and spot.facing in ("nothing", "limp") and spot.eff_stack_bb > 15):
        return "deep_open_shove"
    if st == "river":
        if taken in ("bet", "bet_small", "bet_medium", "bet_big") and cls in ("weak_pair", "mid_pair"):
            return "river_bet_weak_pair"
        if taken in ("shove", "bet_big") and pair and (spot.size_taken_pct_pot or 0) > 1.0:
            return "river_overbet_one_pair"
        if taken == "call" and spot.facing in ("raise_postflop", "shove", "bet") and (spot.facing_size_band in (">120", "all-in", "80–120")) and pair:
            return "river_hero_call"
        if verdict == "missed_value" and cls in ("nothing", "draw") and best.startswith("bet"):
            return "river_no_bluff"
    if st == "preflop":
        if spot.hero_position == "BTN" and taken == "limp":
            return "limp_btn"
        if spot.heads_up and spot.hero_position == "SB":
            if spot.eff_stack_bb <= 10 and taken == "fold" and best == "shove":
                return "sb_hu_overfold_push"
            if 8 <= spot.eff_stack_bb <= 10 and best == "limp" and taken != "limp":
                return "sb_hu_no_limp_option"
        if spot.heads_up and spot.hero_position == "BB" and spot.facing == "limp" and taken == "check" and best in ("iso", "shove", "iso_shove"):
            return "bb_hu_no_iso"
        if spot.hero_position == "BB" and spot.facing == "minraise" and taken == "call" and spot.eff_stack_bb <= 15:
            return "call_minraise_bb_short"
        return "preflop_other"
    if spot.players_in_hand >= 3 and taken in ("bet", "bet_small", "bet_medium", "bet_big", "shove") and cls in ("nothing", "draw"):
        return "multiway_bluff"
    if st == "flop" and spot.facing == "nothing" and taken.startswith("bet") and villain_type == "reg" and verdict == "mistake":
        return "cbet_too_much_vs_reg"
    if st == "flop" and spot.facing == "bet" and taken == "fold" and villain_type == "reg" and verdict == "missed_value":
        return "overfold_vs_reg_cbet"
    if st == "flop" and spot.facing == "bet" and taken == "call" and villain_type == "rec" and verdict == "mistake":
        return "overcall_vs_rec_cbet"
    return "postflop_other"

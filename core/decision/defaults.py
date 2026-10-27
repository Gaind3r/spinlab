"""Garde-fous par défaut (3.4, 3.5) appliqués **quand la population n'a pas d'effectif** (n < 30) : ils écartent de la
recommandation les lignes que la formule d'EV surévalue structurellement avec un prior (bluffs à fréquence de fold
supposée, tapis à tapis profond, tailles polarisées avec une paire). Une option écartée reste évaluée et affichée
(`detail.excluded` = la raison) ; elle redevient recommandable dès que les données la justifient (n ≥ 30 et fréquence
de fold observée ≥ fréquence nécessaire + 5 points). Niveau de preuve d'une décision (`evidence_level`) pour l'écran.
Sources : spec 3.2–3.5, GTO Wizard [SOLVEUR], lectures par défaut [COACH]. Décisions notées dans NOTES.md « Audit ».
"""
from __future__ import annotations

from typing import Optional

from core.decision.preflop_targets import hand_percentile, play_target, zone_for

MIN_N = 30                 # effectif à partir duquel la population prime sur la règle par défaut
MARGIN_FOLDS = 0.05        # folds observés − folds nécessaires pour qu'un bluff soit « appuyé par les données »
STRONG_PCT = 0.10          # « main forte » préflop : 10 % meilleures (3.3 : ≥ 70 % d'équité → min-raise)
SEMI_BLUFF_OUTS = 8        # tirage sérieux : couleur / quinte ouverte ; en dessous, traité comme de l'air
ONE_PAIR = ("top_pair", "overpair", "mid_pair", "weak_pair")
BLUFF_BETS = ("bet_small", "bet_medium", "bet_big", "bet", "shove")
RAISES = ("raise", "shove", "checkraise", "iso_shove")


def _backed(o) -> bool:
    """L'option est appuyée par la population : effectif suffisant et folds observés au-dessus du nécessaire."""
    n = int(o.n_pop or 0)
    if n < MIN_N:
        return False
    if o.fold_equity_needed is not None and o.fold_equity_observed is not None:
        return o.fold_equity_observed >= o.fold_equity_needed + MARGIN_FOLDS
    return True


def _calls_wide(o) -> bool:
    """Les adversaires paient le tapis au moins une fois sur deux, mesuré (n ≥ 30, fréquence rétrécie) : une main forte
    peut alors pousser pour être payée."""
    return int(o.n_pop or 0) >= MIN_N and o.fold_equity_observed is not None and o.fold_equity_observed <= 0.55


def _exclude(o, why: str, notes: list) -> None:
    if not o.detail.get("excluded"):
        o.detail["excluded"] = why
        notes.append(f"{o.name} : {why}")


def _is_air(spot) -> bool:
    cls = spot.hero_hand_class or ""
    if cls == "nothing":
        return True
    if cls == "draw":
        det = spot.hero_hand_detail or {}
        try:
            return int(det.get("outs") or 0) < SEMI_BLUFF_OUTS
        except (TypeError, ValueError):
            return True
    return False


def apply_defaults(spot, situation: str, options: list, options_eq: list, slots: dict) -> list[str]:
    """Marque `detail.excluded` sur les options hors référence sans données. Rend les notes (une par option écartée)."""
    notes: list[str] = []
    by = {o.name: o for o in options}
    S = float(spot.eff_stack_bb or 0)
    street = spot.street
    f = spot.features or {}
    multi = int(spot.players_in_hand or 2) >= 3
    if street == "preflop":
        try:
            hp = hand_percentile(spot.hero_hand_class, S) if spot.hero_hand_class else 1.0
        except Exception:
            hp = 1.0
        shove = by.get("shove")
        mr = by.get("minraise")
        # D4 — SB premier à parler à 8–10 BB (tête-à-tête ou à 3, bouton couché) : la référence est limp / tapis, pas le
        # min-raise (3.3 : « pas de min-raise » à 8–10 BB ; 3.2 : « limp-jam / open-jam ») ; retenu seulement si la
        # population jette ≥ nécessaire + 5 points face à nos 2 BB (n ≥ 30)
        if spot.facing == "nothing" and spot.hero_position == "SB" and mr is not None and 7.5 < S <= 10.5 and not _backed(mr):
            _exclude(mr, f"3.3 : à 8–10 BB la petite blinde limpe ou fait tapis, pas de min-raise ; retenu seulement si la population "
                         f"jette assez face à 2 BB (n = {int(mr.n_pop or 0)} < {MIN_N} ou folds insuffisants)", notes)
            for o in options_eq:
                if o.name == "minraise":
                    o.detail["excluded"] = "solveur : pas de min-raise à 8–10 BB (3.3)"
        # D1 — premier à parler : au-delà de 15 BB, ouverture 2 BB (ou limp) ; tapis réservé aux mains moyennes à 11–15 BB.
        # Main forte (10 % meilleures) au-delà de 10 BB : le tapis chasse les mains qui paieraient ; la formule d'EV ne
        # compte pas la valeur postflop de la relance, les données sur les folds adverses n'y changent rien → exclu.
        if spot.facing == "nothing" and shove is not None:
            if S > 10 and hp <= STRONG_PCT and not _calls_wide(shove):
                _exclude(shove, f"3.3 : main forte ({hp:.0%} meilleures) → relance 2 BB pour être payé (≥ 70 % d'équité → min-raise) ; "
                                "le modèle ne compte pas la valeur postflop de la relance ; tapis seulement si la population paie ≥ 1 fois sur 2 (n ≥ 30)", notes)
            elif S > 15 and not _backed(shove):
                _exclude(shove, f"3.2/3.3 : au-delà de 15 BB la référence est la relance 2 BB (ou le limp) ; le tapis d'ouverture n'est pas retenu "
                                f"sans données (n = {int(shove.n_pop or 0)} < {MIN_N})", notes)
            for o in options_eq:
                if o.name == "shove" and (S > 15 or (S > 10 and hp <= STRONG_PCT)):
                    o.detail["excluded"] = "solveur : pas de tapis d'ouverture au-delà de 15 BB, ni avec une main forte au-delà de 10 BB (3.2/3.3)"
        # D2 — face à un limp au-delà de 10 BB : main forte → iso (le tapis chasse les mains qui paieraient)
        if spot.facing == "limp" and shove is not None and S > 10 and hp <= STRONG_PCT and not _calls_wide(shove):
            _exclude(shove, f"3.3 : main forte ({hp:.0%} meilleures) face à un limp au-delà de 10 BB → iso pour être payé ; le modèle ne "
                            "compte pas la valeur postflop de l'iso ; tapis seulement si le limpeur paie ≥ 1 fois sur 2 (n ≥ 30)", notes)
            for o in options_eq:
                if o.name == "shove":
                    o.detail["excluded"] = "solveur : iso avec les mains fortes face à un limp (3.3)"
        # D3 — face à une relance : pas de re-tapis (ni 3-bet) bluff hors zone sans données
        if spot.facing in ("minraise", "raise", "3bet"):
            tgt = play_target("preflop", spot.facing, bool(spot.heads_up), spot.hero_position, int(spot.players_in_hand or 2), S)
            in_fold_zone = bool(tgt) and zone_for(hp, tgt["target"]) == "fold"
            for name in ("shove", "3bet"):
                o = by.get(name)
                if o is not None and in_fold_zone and not _backed(o):
                    _exclude(o, f"lecture par défaut : une relance adverse est de la force ; pas de {'re-tapis' if name == 'shove' else '3-bet'} bluff avec une main hors des "
                                f"{tgt['target']:.0%} joués ({hp:.0%}) sans données (n = {int(o.n_pop or 0)} < {MIN_N})", notes)
            # D3 bis — face à une première relance à ≥ 20 BB : la référence est le 3-bet ≈ 3× (4-bet = tapis), pas le tapis
            # direct, qui chasse les mains qui paieraient (3.2) ; tapis retenu seulement si l'ouvreur paie ≥ 1 fois sur 2 (n ≥ 30)
            if spot.facing in ("minraise", "raise") and S >= 20 and shove is not None and by.get("3bet") is not None and not _calls_wide(shove):
                _exclude(shove, f"3.2 : à 20–25 BB, 3-bet ≈ 3× l'ouverture (4-bet = tapis) ; le tapis direct n'est pas la référence sans données "
                                f"(n = {int(shove.n_pop or 0)} < {MIN_N} ou l'ouvreur paie < 1 fois sur 2)", notes)
                for o in options_eq:
                    if o.name == "shove":
                        o.detail["excluded"] = "solveur : 3-bet ≈ 3× à 20–25 BB, 4-bet = tapis (3.2)"
        return notes

    # ---------------------------------------------------------------- postflop
    air = _is_air(spot)
    cls = spot.hero_hand_class or ""
    spr = spot.spr
    aggressor = bool(f.get("hero_was_aggressor_prev_street"))
    if spot.facing == "nothing":
        # D5 — bluff premier à parler : hors référence sans données, sauf c-bet tête-à-tête de l'agresseur au flop
        if air:
            canonical = street == "flop" and not multi and aggressor
            for name in BLUFF_BETS:
                o = by.get(name)
                if o is None or _backed(o):
                    continue
                if canonical and name in ("bet_small", "bet_medium"):
                    continue
                why = ("3.4 : à 3 joueurs, pas de bluff pur" if multi else
                       "3.4 : sans données, le bluff n'est pas la référence (fréquence cible limitée ; « une mise adverse est chargée en value » vaut aussi pour la nôtre)"
                       if street != "river" else
                       "3.4 river : bluffs ≤ ⅓–½ des mises de value, zéro contre une station ; sans données, checker est la référence")
                _exclude(o, f"{why} (n = {int(o.n_pop or 0)} < {MIN_N})", notes)
        # D8 — taille de value : une paire mise moyen (50–67 %), la grosse mise est polarisée ou à SPR ≤ 1,5
        if cls in ONE_PAIR:
            big = by.get("bet_big")
            if big is not None and not _backed(big) and (spr is None or spr > 1.5):
                _exclude(big, "3.4 menu de tailles : avec une paire, mise moyenne (50–67 %) ; la grosse mise est réservée aux mains polarisées ou "
                              f"à SPR ≤ 1,5 (SPR {spr:.1f})" if spr is not None else "3.4 menu de tailles : avec une paire, mise moyenne (50–67 %)", notes)
    else:
        # D6 — face à une mise ou une relance : pas de relance-bluff avec de l'air (tirage < 8 outs compris) sans données
        if air:
            for name in RAISES:
                o = by.get(name)
                if o is not None and not _backed(o):
                    _exclude(o, f"lecture par défaut : une mise adverse est chargée en value ; pas de relance-bluff sans données "
                                f"(n = {int(o.n_pop or 0)} < {MIN_N})", notes)
        # D6b — flotter avec de l'air : seulement tête-à-tête face à une petite mise (≤ ⅓ pot : le solveur défend presque tout)
        if cls == "nothing" and street != "river":
            call = by.get("call")
            pot_before = float(spot.pot_bb or 0) - float(spot.to_call_bb or 0)
            small = pot_before > 0 and float(spot.to_call_bb or 0) <= 0.34 * pot_before
            if call is not None and int(call.n_pop or 0) < MIN_N and (multi or not small):
                _exclude(call, "lecture par défaut : une mise adverse est chargée en value ; sans paire ni tirage, payer n'est une référence "
                               f"que tête-à-tête face à une petite mise (≤ ⅓ pot) (n = {int(call.n_pop or 0)} < {MIN_N})", notes)
        # D7 — river : pas de bluff-catch sans paire sans range montrée
        if street == "river" and cls == "nothing":
            call = by.get("call")
            if call is not None and int(call.n_pop or 0) < MIN_N:
                _exclude(call, f"3.4 river : sans range montrée (n = {int(call.n_pop or 0)} < {MIN_N}), une mise est de la value ; pas de "
                               "bluff-catch sans paire", notes)
    return notes


def evidence_level(situation: str, spot, verdict, options: list, slots: dict) -> dict:
    """Niveau de preuve de la recommandation : calculé (Nash / équité), mesuré (n ≥ 100), tendance (30–99), règle par
    défaut (zone, garde-fou, option écartée), modélisé (EV approchée avec prior)."""
    n = int(getattr(verdict, "n_pop", 0) or 0)
    S = float(spot.eff_stack_bb or 0)
    best = verdict.best_option
    excluded = any(o.detail.get("excluded") for o in options)
    rule = bool(getattr(verdict, "guardrail_violated", None)) or bool(slots.get("zone_fr")) or excluded
    oc = slots.get("overcall") or {}
    if situation == "call_shove" and oc and float(oc.get("realization") or 1.0) < 1.0:
        lvl, label = "regle", "règle (sur-call : équité à 3 et réalisation approchée)"
    elif situation == "call_shove" and "re-tapis" in str(slots.get("shove_range_source") or ""):
        lvl, label = "regle", "règle (range de re-tapis approchée, 3.2)"
    elif situation == "call_shove" or (situation in ("preflop_pushfold", "sb_3way") and S <= 10 and best in ("shove", "fold", "call")):
        lvl, label = "calcule", "calculé (Nash / équité)"
    elif n >= 100:
        lvl, label = "mesure", f"mesuré (n = {n})"
    elif n >= MIN_N:
        lvl, label = "tendance", f"tendance (n = {n})"
    elif rule:
        lvl, label = "regle", "règle par défaut (spec)"
    else:
        lvl, label = "modele", f"modélisé (EV approchée, n = {n})"
    return {"level": lvl, "label_fr": label, "n": n}

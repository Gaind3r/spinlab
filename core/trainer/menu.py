"""Menu d'options complet d'un spot pour l'entraîneur (toutes les actions évaluées par le moteur, avec leur taille) et
correspondance d'une action libre façon Winamax (se coucher / parole / suivre / miser X / relancer à X / tapis) vers
l'option évaluée la plus proche. Tout chiffre vient de la table `evaluations` (hypothèse population) ou du verdict ;
quand une taille n'est pas dans le menu, c'est dit (note) et le coût retenu suit une convention affichée.

Conventions (NOTES.md « Entraîneur v2 ») :
- EV en BB, jeter = 0 ; une option « hors menu » est comptée comme la pire option du menu (réponse non évaluée) ;
- mode `raw` : l'option correcte est aussi la meilleure EV brute → écart d'EV brute pour toute option, sauf l'action
  réellement jouée qui garde le coût gradué du verdict ;
- mode `zone` (préflop : la zone solveur tranche contre l'EV brute approchée) : seules la bonne option (+coût) et
  l'action jouée (0) ont une EV affichée ; toute déviation coûte le coût gradué du verdict.
"""
from __future__ import annotations

from typing import Optional

PASSIVE = ("check", "call", "limp", "complete")
SHOVES = ("shove", "iso_shove")
BET_FRACTION = {"bet_small": 1 / 3, "bet_medium": 2 / 3, "bet_big": 1.0}
# bandes de taille de la population (`core.population.stats.size_band`) : < 45 % petite, 45–80 % moyenne, > 80 % grosse
BET_BAND = (("bet_small", 0.0, 45.0), ("bet_medium", 45.0, 80.0), ("bet_big", 80.0, 1e9))
RAISE_TOLERANCE = 1.5          # relance acceptée comme « proche » d'une taille évaluée jusqu'à ×1,5 d'écart
SHOVE_FRACTION = 0.85          # mise ≥ 85 % du tapis restant = tapis
SYMBOLIC_EV_LOST_BB = 0.1      # option écartée de la référence : coût non chiffré par le modèle → symbolique (comme core/trainer/score.py)


def _hero(state: dict) -> dict:
    return next((s for s in state.get("seats", []) if s.get("is_hero")), {"stack_bb": 0.0, "committed_bb": 0.0})


def _r(x, d=2):
    return None if x is None else round(float(x), d)


def _amount(option: str, size_bb, size_pct, state: dict) -> Optional[float]:
    """Montant affiché d'une option (BB) : « à » pour une relance, montant pour une mise, à payer pour suivre."""
    pot = float(state.get("pot_bb") or 0.0)
    tc = float(state.get("to_call_bb") or 0.0)
    hero = _hero(state)
    stack = float(hero.get("stack_bb") or 0.0)
    committed = float(hero.get("committed_bb") or 0.0)
    if option in SHOVES:
        # total « à » quand il y a déjà une mise sur la rue (préflop : les blindes), montant sinon
        return _r(stack + committed) if (state.get("street") == "preflop" or tc > 0) else _r(stack)
    if option in ("call", "limp", "complete"):
        return _r(tc)
    if option in ("fold", "check"):
        return None
    if size_bb is not None:
        return _r(size_bb)
    if option in BET_FRACTION and pot:
        return _r(BET_FRACTION[option] * pot)
    if option == "minraise":
        return 2.0
    if option in ("iso", "iso3"):
        return 3.0
    return None


def build_menu(answer: str, taken: Optional[str], delta: Optional[float], rows: list[dict], state: dict,
               stored: Optional[list[dict]] = None, force_raw: bool = False) -> dict:
    """Menu complet : `rows` = évaluations population [{option, ev_bb, size_bb?, size_pct_pot?}], `answer` = option
    correcte du verdict, `taken` = action jouée, `delta` = coût gradué du verdict (BB). Ajoute « jeter = 0 » quand le
    héros fait face à une mise et que le moteur ne l'a pas listé."""
    tc = float(state.get("to_call_bb") or 0.0)
    rows = [dict(r) for r in rows if r.get("option")]
    ids = [r["option"] for r in rows]
    if "fold" not in ids and tc > 0:
        rows.append({"option": "fold", "ev_bb": 0.0, "convention": "jeter = 0 BB"})
    evs = {r["option"]: (None if r.get("ev_bb") is None else float(r["ev_bb"])) for r in rows}
    excluded = {r["option"]: r.get("excluded") for r in rows if r.get("excluded")}
    ans_ev = evs.get(answer)
    raw_ok = ans_ev is not None and all(v is None or v <= ans_ev + 1e-9 for o, v in evs.items() if o not in excluded)
    stored_map = {s["option"]: s.get("ev_bb") for s in (stored or []) if s.get("option")}
    mode = "raw" if (raw_ok or force_raw) else "zone"
    cost = float(delta or 0.0)
    if mode == "zone" and answer not in evs:
        rows.append({"option": answer, "ev_bb": None})
    options = []
    for r in rows:
        o = r["option"]
        ev = evs.get(o)
        if mode == "zone":
            ev = cost if o == answer else (0.0 if o == taken else None)
            if o == answer and stored_map.get(o) is not None:
                ev = float(stored_map[o])
        if mode == "zone" and o in excluded:
            ev = evs.get(o)
        options.append({"option": o, "ev_bb": _r(ev, 3), "amount_bb": _amount(o, r.get("size_bb"), r.get("size_pct_pot"), state),
                        "excluded": excluded.get(o),
                        "size_pct_pot": _r(r.get("size_pct_pot"), 1) if r.get("size_pct_pot") is not None else None,
                        "equity": _r(r.get("equity"), 4) if r.get("equity") is not None else None,
                        "fold_equity_observed": _r(r.get("fold_equity_observed"), 3) if r.get("fold_equity_observed") is not None else None,
                        "n_pop": r.get("n_pop"), "convention": r.get("convention")})
    note = None
    if mode == "zone":
        note = ("Préflop : la zone solveur tranche (la grille) ; l'EV brute des autres options est une approximation non "
                "retenue. Toute déviation coûte le coût gradué du verdict.")
    return {"mode": mode, "answer": answer, "taken": taken, "cost_bb": _r(cost, 3), "options": options, "note": note}


def _aggressive(options: list[dict]) -> list[dict]:
    return [o for o in options if o["option"] not in PASSIVE and o["option"] != "fold"]


def match_action(action: str, amount_bb: Optional[float], options: list[dict], state: dict) -> tuple[str, str]:
    """(option du menu, note) pour une action libre. `action` ∈ fold / check / call / bet / raise / allin ;
    `amount_bb` = montant de la mise ou total « à » de la relance. « hors_menu » = taille non évaluée."""
    ids = {o["option"]: o for o in options}
    tc = float(state.get("to_call_bb") or 0.0)
    pot = float(state.get("pot_bb") or 0.0)
    hero = _hero(state)
    stack = float(hero.get("stack_bb") or 0.0)
    committed = float(hero.get("committed_bb") or 0.0)
    shove_id = next((s for s in SHOVES if s in ids), None)
    agg = [o for o in _aggressive(options) if o["option"] not in SHOVES and o.get("amount_bb") is not None]

    if action == "fold":
        return "fold", "" if "fold" in ids else "jeter = 0 BB par convention (parole était gratuite)"
    if action == "check":
        if "check" in ids:
            return "check", ""
        return "hors_menu", "parole n'est pas possible ici"
    if action == "call":
        for o in ("call", "limp", "complete"):
            if o in ids:
                return o, ""
        if "check" in ids and tc <= 0:
            return "check", ""
        return "hors_menu", "suivre n'est pas une option évaluée ici"
    if action == "allin":
        if shove_id:
            return shove_id, ""
        if "call" in ids and tc >= stack - 1e-9:
            return "call", "suivre engage tout ton tapis"
        return "hors_menu", "le tapis n'est pas une option évaluée ici"

    amt = float(amount_bb or 0.0)
    total_for_raise = stack + committed
    is_all_in = (action == "raise" and amt >= total_for_raise * SHOVE_FRACTION) or (action == "bet" and amt >= stack * SHOVE_FRACTION)
    if is_all_in:
        if shove_id:
            return shove_id, "" if amt >= total_for_raise - 1e-9 or amt >= stack - 1e-9 else "classée comme tapis (≥ 85 % du tapis)"
        if "call" in ids and tc >= stack - 1e-9:
            return "call", "suivre engage tout ton tapis"
        return "hors_menu", "le tapis n'est pas une option évaluée ici"

    if action == "bet" and pot > 0 and any(o["option"] in BET_FRACTION for o in agg):
        pct = 100.0 * amt / pot
        band = next(b for b, lo, hi in BET_BAND if lo <= pct < hi)
        if band in ids:
            exact = abs(pct - 100.0 * BET_FRACTION[band]) < 8
            return band, "" if exact else f"mise de {pct:.0f} % du pot classée comme « {_frac_fr(band)} » (bande de taille)"
        cands = [o for o in agg if o["option"] in BET_FRACTION]
        near = min(cands, key=lambda o: abs(100.0 * BET_FRACTION[o["option"]] - pct))
        return near["option"], f"mise de {pct:.0f} % du pot classée comme « {_frac_fr(near['option'])} » (taille évaluée la plus proche)"

    if agg:
        near = min(agg, key=lambda o: abs(_log_ratio(amt, float(o["amount_bb"]))))
        ratio = max(amt, 1e-9) / max(float(near["amount_bb"]), 1e-9)
        if abs(amt - float(near["amount_bb"])) < 0.26:
            return near["option"], ""
        if 1 / RAISE_TOLERANCE <= ratio <= RAISE_TOLERANCE:
            return near["option"], f"{_verb_fr(action)} {_num(amt)} BB classée comme « {_label_fr(near)} » (taille évaluée la plus proche)"
    menu = " / ".join(_label_fr(o) for o in _aggressive(options))
    return "hors_menu", f"{_verb_fr(action)} {_num(amt)} BB : taille absente du menu évalué ici ({menu or 'aucune relance évaluée'})"


def score_choice(menu: dict, option: str) -> tuple[bool, float]:
    """(correcte, EV perdue en BB) d'une option du menu (ou « hors_menu »)."""
    answer = menu["answer"]
    if option == answer:
        return True, 0.0
    cost = float(menu.get("cost_bb") or 0.0)
    if menu["mode"] == "zone":
        return False, round(cost, 4)
    if option == menu.get("taken") and cost > 0:
        return False, round(cost, 4)
    evs = {o["option"]: o["ev_bb"] for o in menu["options"] if o["ev_bb"] is not None}
    best = evs.get(answer)
    if best is None:
        return False, round(cost, 4)
    excluded = {o["option"] for o in menu["options"] if o.get("excluded")}
    if option in excluded:
        # ligne hors référence (R4…) : le modèle ne la chiffre pas ; au moins le coût symbolique (0,1 BB)
        return False, round(max(SYMBOLIC_EV_LOST_BB, best - evs.get(option, best)), 4)
    if option == "fold":
        return False, round(max(0.0, best - evs.get("fold", 0.0)), 4)
    if option in evs:
        return False, round(max(0.0, best - evs[option]), 4)
    worst = min(evs.values()) if evs else 0.0
    return False, round(max(0.0, best - worst), 4)


# ---------------------------------------------------------------------------------------------------- libellés

def _frac_fr(option: str) -> str:
    return {"bet_small": "⅓ pot", "bet_medium": "⅔ pot", "bet_big": "pot"}.get(option, option)


def _verb_fr(action: str) -> str:
    return "relance à" if action == "raise" else "mise de"


def _num(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _label_fr(o: dict) -> str:
    oid = o["option"]
    amt = o.get("amount_bb")
    txt = f"{_num(amt)} BB" if amt is not None else ""
    names = {"minraise": "relance à 2 BB", "iso": f"iso à {txt}", "iso3": f"iso à {txt}", "raise": f"relance à {txt}", "3bet": f"sur-relance à {txt}",
             "bet_small": f"⅓ pot ({txt})", "bet_medium": f"⅔ pot ({txt})", "bet_big": f"pot ({txt})", "bet": f"mise {txt}", "donk": f"mise {txt}",
             "checkraise": f"check-relance à {txt}", "shove": "tapis", "iso_shove": "tapis"}
    return names.get(oid, oid).replace("à  ", "à ").strip()


def _log_ratio(a: float, b: float) -> float:
    import math
    return math.log(max(a, 1e-9) / max(b, 1e-9))

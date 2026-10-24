"""État de table « comme en partie » pour l'entraîneur et le replayer : sièges, bouton, blindes, tapis, mises engagées,
cartes, tableau, pot, historique des actions jusqu'à la décision, options avec montants. Construit depuis une vraie
main (`Hand` + indice d'action) ou depuis un drill synthétique (question du drill)."""
from __future__ import annotations

from typing import Optional

from core.models import Hand

ACTION_FR = {
    "post_sb": "petite blinde", "post_bb": "grosse blinde", "post_ante": "ante", "fold": "se couche", "check": "parole",
    "call": "suit", "bet": "mise", "raise": "relance à", "post_dead": "blinde morte",
}
OPTION_LABEL = {
    "fold": "Se coucher", "check": "Parole", "call": "Suivre", "limp": "Compléter", "complete": "Compléter", "minraise": "Relancer 2 BB",
    "raise": "Relancer", "3bet": "Sur-relancer", "shove": "Tapis", "iso": "Relancer (iso)", "iso_shove": "Tapis (iso)",
    "bet": "Miser", "bet_small": "Miser ⅓ pot", "bet_medium": "Miser ⅔ pot", "bet_big": "Miser pot", "checkraise": "Check-raise", "donk": "Miser",
}
OPTION_KEY = {"fold": "F", "check": "C", "call": "C", "limp": "C", "complete": "C", "minraise": "R", "raise": "R", "3bet": "R", "iso": "R",
              "bet": "R", "bet_small": "R", "bet_medium": "R", "bet_big": "R", "checkraise": "R", "donk": "R", "shove": "A", "iso_shove": "A"}


def _r(x: float, d: int = 1) -> float:
    return round(float(x), d)


VILLAIN_TAG_FR = {"rec": "récréatif", "reg": "reg", "unknown": "inconnu", "equilibrium": "Nash", "population": "population", "all": "population"}
SUB_FR = {"limper": "limpeur", "big_baller": "grosses mises", "sizing_tell": "sizing tell", "fast_player": "rapide", "under_bluffer": "sous-bluffeur",
          "station": "station", "bb_overfolder": "jette trop en BB", "maniac": "maniaque", "nit": "serré", "shover": "pousseur", "min_raiser": "min-raiseur",
          "limp_caller": "paie les iso", "overfolder": "jette trop", "timing_tell": "timing", "shortstack_limper": "limpe court", "trapper": "piégeur"}


def villain_tag(villain_type, sublabels=None) -> Optional[dict]:
    """Étiquette d'adversaire affichée sur la plaque : {label: 'récréatif', sub: 'limpeur'} ; None si rien à dire."""
    if not villain_type:
        return None
    label = VILLAIN_TAG_FR.get(str(villain_type), str(villain_type))
    sub = None
    if sublabels:
        first = sublabels[0] if isinstance(sublabels, list) else str(sublabels)
        sub = SUB_FR.get(str(first), str(first).replace("_", " "))
    return {"label": label, "sub": sub, "type": str(villain_type)}


def table_state_from_hand(hand: Hand, upto_ord: Optional[int] = None, anonymize: bool = False, tags: Optional[dict] = None) -> dict:
    """État juste **avant** l'action d'indice `upto_ord` (toutes les actions si None). `tags` : {pseudo réel: {"label", "sub"}}
    (étiquette d'adversaire affichée sur la plaque, comme une note Winamax)."""
    bb = hand.bb or 1
    n_actions = len(hand.actions) if upto_ord is None else max(0, min(upto_ord, len(hand.actions)))
    acts = hand.actions[:n_actions]
    committed_total = {p.name: 0 for p in hand.players}
    committed_street = {p.name: 0 for p in hand.players}
    folded: set[str] = set()
    allin: set[str] = set()
    street = "preflop"
    history = []
    names = {}
    for i, p in enumerate(sorted(hand.players, key=lambda x: x.seat), 1):
        names[p.name] = p.name if (p.is_hero or not anonymize) else f"Joueur {i}"
    for a in acts:
        if a.street != street:
            street = a.street
            committed_street = {p.name: 0 for p in hand.players}
        committed_total[a.player] += a.amount
        if a.type in ("post_sb", "post_bb", "fold", "check", "call", "bet", "raise"):
            committed_street[a.player] = a.to_amount if a.type != "fold" else committed_street[a.player]
        if a.type == "fold":
            folded.add(a.player)
        if a.is_allin:
            allin.add(a.player)
        pos = hand.player(a.player).position
        if a.type == "raise":
            text = f"relance à {_r(a.to_amount / bb)} BB"
        elif a.type == "bet":
            text = f"mise {_r(a.amount / bb)} BB"
        elif a.type == "call":
            text = f"suit {_r(a.amount / bb)} BB"
        elif a.type in ("post_sb", "post_bb"):
            text = f"{ACTION_FR[a.type]} {_r(a.amount / bb)} BB"
        else:
            text = ACTION_FR.get(a.type, a.type)
        if a.is_allin:
            text += " (tapis)"
        history.append({"ord": a.ord, "street": a.street, "name": names[a.player], "position": pos, "type": a.type,
                        "amount_bb": _r(a.amount / bb, 2), "to_amount_bb": _r(a.to_amount / bb, 2), "allin": a.is_allin,
                        "is_hero": a.player == hand.hero, "text": text})
    next_action = hand.actions[n_actions] if n_actions < len(hand.actions) else None
    cur_street = next_action.street if next_action else (acts[-1].street if acts else "preflop")
    if next_action and next_action.street != (acts[-1].street if acts else "preflop"):
        committed_street = {p.name: 0 for p in hand.players}
    pot = sum(committed_total.values())
    max_street = max(committed_street.values()) if committed_street else 0
    to_act = next_action.player if next_action else None
    seats = []
    for p in sorted(hand.players, key=lambda x: x.seat):
        remaining = p.stack_start - committed_total[p.name]
        seats.append({"seat": p.seat, "name": names[p.name], "position": p.position, "is_hero": p.name == hand.hero,
                      "is_button": p.seat == hand.button_seat or (hand.heads_up and p.position == "SB"),
                      "stack_bb": _r(remaining / bb), "stack_chips": int(remaining), "stack_start_bb": _r(p.stack_start / bb),
                      "committed_bb": _r(committed_street[p.name] / bb, 2), "committed_chips": int(committed_street[p.name]),
                      "cards": (hand.hero_cards if p.name == hand.hero else (p.cards if upto_ord is None else None)),
                      "folded": p.name in folded, "allin": p.name in allin, "to_act": p.name == to_act,
                      "tag": (tags or {}).get(p.name) if p.name != hand.hero else None})
    to_call = 0
    if to_act:
        to_call = min(max(0, max_street - committed_street[to_act]), hand.player(to_act).stack_start - committed_total[to_act])
    board_n = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}[cur_street]
    return {"hand_id": hand.id, "players": hand.n_players, "heads_up": hand.heads_up, "hero": names.get(hand.hero, hand.hero),
            "button_seat": hand.button_seat, "level": {"sb": hand.sb, "bb": hand.bb, "ante": hand.ante}, "street": cur_street,
            "board": hand.board[:board_n], "pot_bb": _r(pot / bb, 2), "pot_chips": int(pot), "to_call_bb": _r(to_call / bb, 2),
            "to_call_chips": int(to_call), "seats": seats, "history": history, "to_act": names.get(to_act) if to_act else None,
            "next_ord": next_action.ord if next_action else None, "finished": next_action is None,
            "played_at": hand.played_at.isoformat()}


def options_with_amounts(option_ids, state: dict, ev_table=None) -> list[dict]:
    """Options affichables façon table : libellé, touche, montant en BB quand il se calcule."""
    pot = state.get("pot_bb") or 0.0
    tc = state.get("to_call_bb") or 0.0
    hero = next((s for s in state.get("seats", []) if s.get("is_hero")), None)
    stack = hero["stack_bb"] if hero else None
    evs = {o.get("option"): o.get("ev_bb") for o in (ev_table or [])}
    out = []
    for oid in option_ids:
        label = OPTION_LABEL.get(oid, oid)
        amount = None
        if oid == "call":
            amount = tc
            label = f"Suivre {_r(tc)} BB" if tc else "Suivre"
        elif oid in ("limp", "complete"):
            amount = tc
        elif oid == "minraise":
            amount = 2.0
        elif oid == "iso":
            amount = 3.0
        elif oid in ("bet_small", "bet_medium", "bet_big"):
            frac = {"bet_small": 0.33, "bet_medium": 0.67, "bet_big": 1.0}[oid]
            amount = _r(frac * pot) if pot else None
            if amount is not None:
                label = f"Miser {amount} BB"
        elif oid in ("shove", "iso_shove"):
            amount = stack
            label = f"Tapis {stack} BB" if stack is not None else "Tapis"
        out.append({"id": oid, "label": label, "key": OPTION_KEY.get(oid, ""), "amount_bb": amount, "ev_bb": evs.get(oid)})
    return out


def table_state_from_question(q: dict, ev_table=None, answer=None) -> Optional[dict]:
    """Drill synthétique → état de table : sièges autour du héros, blindes postées, action adverse éventuelle."""
    if not q or q.get("mode") == "population" or not q.get("hero_cards_ascii") and not q.get("hero_cards"):
        return None
    players = int(q.get("players") or 2)
    hero_pos = q.get("position") or ("SB" if players == 2 else "BTN")
    stacks = q.get("stacks_bb") or {}
    eff = float(q.get("eff_stack_bb") or 10)
    positions = ["SB", "BB"] if players == 2 else ["BTN", "SB", "BB"]
    seats = []
    committed = {"SB": 0.5, "BB": 1.0, "BTN": 0.0}
    for i, pos in enumerate(positions, 1):
        st = float(stacks.get(pos, eff))
        seats.append({"seat": i, "name": "Toi" if pos == hero_pos else f"Adversaire {pos}", "position": pos,
                      "is_hero": pos == hero_pos, "is_button": pos == ("SB" if players == 2 else "BTN"),
                      "stack_bb": _r(st - committed[pos]), "stack_chips": None, "stack_start_bb": _r(st),
                      "committed_bb": committed[pos], "committed_chips": None,
                      "cards": (q.get("hero_cards_ascii") or q.get("hero_cards")) if pos == hero_pos else None,
                      "folded": False, "allin": False, "to_act": pos == hero_pos,
                      "tag": None if pos == hero_pos else villain_tag(q.get("villain_type"))})
    history = [{"street": "preflop", "name": s["name"], "position": s["position"], "type": "post_sb" if s["position"] == "SB" else "post_bb",
                "amount_bb": committed[s["position"]], "to_amount_bb": committed[s["position"]], "allin": False, "is_hero": s["is_hero"],
                "text": f"{'petite' if s['position'] == 'SB' else 'grosse'} blinde {committed[s['position']]} BB"}
               for s in seats if s["position"] in ("SB", "BB")]
    va = (q.get("villain_action") or "").lower()
    kind = (q.get("kind") or "").lower()
    pot = 1.5
    to_call = 1.0 if hero_pos == "BTN" else (0.5 if hero_pos == "SB" else 0.0)
    by_pos = {s["position"]: s for s in seats}
    aggressor = None
    if "limp" in va or "limp" in kind:
        v = by_pos.get("SB") if hero_pos == "BB" else by_pos.get("BTN")
        if v:
            add = 1.0 - v["committed_bb"]
            v["committed_bb"] = 1.0
            v["stack_bb"] = _r(v["stack_start_bb"] - 1.0)
            pot += add
            history.append({"street": "preflop", "name": v["name"], "position": v["position"], "type": "call", "amount_bb": add,
                            "to_amount_bb": 1.0, "allin": False, "is_hero": False, "text": f"suit {add} BB (limp)"})
            to_call = 0.0 if hero_pos == "BB" else 1.0 - committed.get(hero_pos, 0)
    elif "shove" in va or "tapis" in va or kind in ("hu_call", "call_vs_shove"):
        v = by_pos.get("SB") if players == 2 else by_pos.get("BTN")
        if v and not v["is_hero"]:
            amt = v["stack_start_bb"] - v["committed_bb"]
            pot += amt
            v["committed_bb"] = v["stack_start_bb"]
            v["stack_bb"] = 0.0
            v["allin"] = True
            aggressor = v
            history.append({"street": "preflop", "name": v["name"], "position": v["position"], "type": "raise", "amount_bb": _r(amt, 2),
                            "to_amount_bb": v["stack_start_bb"], "allin": True, "is_hero": False, "text": f"tapis {v['stack_start_bb']} BB"})
            hero_seat = by_pos[hero_pos]
            to_call = _r(min(v["stack_start_bb"], hero_seat["stack_start_bb"]) - committed.get(hero_pos, 0), 2)
            if players == 3 and hero_pos == "BB":
                sb = by_pos["SB"]
                history.append({"street": "preflop", "name": sb["name"], "position": "SB", "type": "fold", "amount_bb": 0, "to_amount_bb": 0.5,
                                "allin": False, "is_hero": False, "text": "se couche"})
                sb["folded"] = True
    elif "minraise" in va or "2 bb" in va:
        v = by_pos.get("SB") if players == 2 else by_pos.get("BTN")
        if v and not v["is_hero"]:
            add = 2.0 - v["committed_bb"]
            v["committed_bb"] = 2.0
            v["stack_bb"] = _r(v["stack_start_bb"] - 2.0)
            pot += add
            history.append({"street": "preflop", "name": v["name"], "position": v["position"], "type": "raise", "amount_bb": add,
                            "to_amount_bb": 2.0, "allin": False, "is_hero": False, "text": "relance à 2 BB"})
            to_call = 2.0 - committed.get(hero_pos, 0)
    elif players == 3 and hero_pos in ("SB", "BB") and not va:
        # premier à parler en SB/BB à 3 : le bouton a couché
        btn = by_pos["BTN"]
        btn["folded"] = True
        history.append({"street": "preflop", "name": btn["name"], "position": "BTN", "type": "fold", "amount_bb": 0, "to_amount_bb": 0,
                        "allin": False, "is_hero": False, "text": "se couche"})
        to_call = 0.5 if hero_pos == "SB" else 0.0
    board = q.get("board")
    board_list = [c for c in (board or "").replace("♠", "s").replace("♥", "h").replace("♦", "d").replace("♣", "c").split() if c] if isinstance(board, str) else list(board or [])
    state = {"hand_id": None, "players": players, "heads_up": players == 2, "hero": "Toi", "button_seat": 1,
             "level": {"sb": None, "bb": None, "ante": 0}, "street": "preflop" if not board_list else {3: "flop", 4: "turn", 5: "river"}.get(len(board_list), "preflop"),
             "board": board_list, "pot_bb": _r(pot, 2), "pot_chips": None, "to_call_bb": _r(to_call, 2), "to_call_chips": None,
             "seats": seats, "history": history, "to_act": "Toi", "next_ord": None, "finished": False, "synthetic": True,
             "note": q.get("hypothesis")}
    return state

"""Sérialisation d'une main (`core.models.Hand`) en JSON et retour, avec anonymisation des pseudos (jeu d'or de l'audit :
`tests/golden/`). Le héros reste « Hero » (nom attendu par le parser des fixtures), les adversaires deviennent
« Joueur 1 », « Joueur 2 »… dans l'ordre des sièges."""
from __future__ import annotations

from datetime import datetime, timezone

from core.models import Action, Hand, HandPlayer


def hand_to_json(hand: Hand, anonymize: bool = True) -> dict:
    names = {}
    for i, p in enumerate(sorted(hand.players, key=lambda x: x.seat), 1):
        names[p.name] = p.name if (p.is_hero or not anonymize) else f"Joueur {i}"
    return {
        "id": hand.id if not anonymize else f"golden-{abs(hash(hand.id)) % 10**9}",
        "tournament_id": 0 if anonymize else hand.tournament_id,
        "tournament_name": hand.tournament_name, "idx": hand.idx,
        "played_at": hand.played_at.isoformat() if hand.played_at else None,
        "level": hand.level, "sb": hand.sb, "bb": hand.bb, "ante": hand.ante, "button_seat": hand.button_seat,
        "hero": names.get(hand.hero, hand.hero), "hero_cards": hand.hero_cards, "board": list(hand.board), "total_pot": hand.total_pot,
        "went_to_showdown": hand.went_to_showdown, "buyin": hand.buyin, "fee": hand.fee,
        "players": [{"name": names[p.name], "seat": p.seat, "stack_start": p.stack_start, "position": p.position, "cards": p.cards,
                     "committed": p.committed, "collected": p.collected, "folded_street": p.folded_street, "is_allin": p.is_allin,
                     "is_hero": p.is_hero} for p in hand.players],
        "actions": [{"street": a.street, "ord": a.ord, "player": names[a.player], "type": a.type, "amount": a.amount, "to_amount": a.to_amount,
                     "pot_before": a.pot_before, "to_call": a.to_call, "stack_before": a.stack_before, "is_allin": a.is_allin} for a in hand.actions],
        "collected": [[names.get(p, p), n, pot] for p, n, pot in hand.collected],
        "shown": {names.get(p, p): c for p, c in hand.shown.items()},
    }


def hand_from_json(d: dict) -> Hand:
    played = datetime.fromisoformat(d["played_at"]) if d.get("played_at") else datetime(2026, 1, 1, tzinfo=timezone.utc)
    h = Hand(id=d["id"], tournament_id=int(d.get("tournament_id") or 0), tournament_name=d.get("tournament_name") or "Expresso", idx=int(d.get("idx") or 1),
             played_at=played, level=int(d.get("level") or 1), sb=int(d["sb"]), bb=int(d["bb"]), ante=int(d.get("ante") or 0),
             button_seat=int(d["button_seat"]), hero=d["hero"], hero_cards=d.get("hero_cards"), board=list(d.get("board") or []),
             total_pot=int(d.get("total_pot") or 0), went_to_showdown=bool(d.get("went_to_showdown")), buyin=float(d.get("buyin") or 0),
             fee=float(d.get("fee") or 0))
    for p in d["players"]:
        h.players.append(HandPlayer(name=p["name"], seat=int(p["seat"]), stack_start=int(p["stack_start"]), position=p["position"], cards=p.get("cards"),
                                    committed=int(p.get("committed") or 0), collected=int(p.get("collected") or 0), folded_street=p.get("folded_street"),
                                    is_allin=bool(p.get("is_allin")), is_hero=bool(p.get("is_hero"))))
    for a in d["actions"]:
        h.actions.append(Action(street=a["street"], ord=int(a["ord"]), player=a["player"], type=a["type"], amount=int(a["amount"]), to_amount=int(a.get("to_amount") or 0),
                                pot_before=int(a.get("pot_before") or 0), to_call=int(a.get("to_call") or 0), stack_before=int(a.get("stack_before") or 0),
                                is_allin=bool(a.get("is_allin"))))
    h.collected = [tuple(x) for x in d.get("collected") or []]
    h.shown = dict(d.get("shown") or {})
    return h

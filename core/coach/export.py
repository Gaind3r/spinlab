"""Export d'un pack de mains (7.7) en texte brut pour un Discord ou un coach humain : historique reconstruit rue par
rue (BB avec jetons entre parenthèses, cartes en lettres `Ah Kd`), pseudos adverses remplacés par « Joueur 1/2 »
(sauf `anonymize=False`), décision du joueur, verdict, EV de chaque option, explication (gabarit, pas d'IA), hypothèse
d'adversaire, et une question ouverte en fin de main (gabarit)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Optional

from core.coach.sessions import PARIS
from core.decision.families import FAMILIES_FR
from core.explain.render import FR, VERDICT_FR, VILLAIN_FR, fr_action
from core.models import Action, Hand
from db.repository import load_hand

STREET_FR = {"preflop": "Préflop", "flop": "Flop", "turn": "Turn", "river": "River"}
FACING_FR = {"nothing": "personne n'a encore misé", "limp": "un limp", "minraise": "une relance à 2 BB", "raise": "une relance",
             "3bet": "une sur-relance", "shove": "un tapis", "bet": "une mise", "raise_postflop": "une relance", "checkraise": "un check-raise",
             "donk": "une donk-mise"}
HERO_LABEL = "Héros"

QUESTIONS = {
    "call_shove_out_of_range": "Contre quelle range de tapis à {villain_bb} BB ce call devient-il rentable, et est-ce que ce type d'adversaire la pousse vraiment ?",
    "R1_pair_vs_deep_raise": "Avec une paire face à ce joueur profond ({villain_bb} BB), quelles mains pires relance-t-il ici ? Si la liste est vide, pourquoi ai-je continué ?",
    "river_bet_weak_pair": "Quelles mains pires que la mienne paient cette mise river, et combien de meilleures me relancent ?",
    "river_hero_call": "Quelle part de la range adverse bluffe sur cette river, et ce type de joueur bluffe-t-il à cette taille ?",
    "river_no_bluff": "Combien de folds me faut-il pour que ce bluff soit rentable, et qu'est-ce qui m'a retenu ?",
    "allin_bluff": "Combien de folds me fallait-il pour ce tapis, et contre une population qui paie avec une paire, où les trouver ?",
    "deep_open_shove": "À {eff_bb} BB, qu'est-ce que je gagne à faire tapis plutôt qu'à relancer 2 BB avec cette main ?",
    "bb_hu_no_iso": "Face à ce limp, qu'est-ce que l'iso me rapporte contre un joueur qui jette {fold_pct} (n = {n_pop}) ?",
    "sb_hu_overfold_push": "À {eff_bb} BB en SB, pourquoi cette main n'est-elle pas un tapis ? Quelle range de call me ferait changer d'avis ?",
    "call_minraise_bb_short": "À {eff_bb} BB en BB, que vaut le call par rapport au tapis ou au fold face à cette relance ?",
    "limp_btn": "Qu'est-ce que le limp au bouton me fait gagner que la relance à 2 BB ne ferait pas ?",
    "multiway_bluff": "Dans un pot à trois, combien de joueurs doivent se coucher pour que ce bluff rapporte ?",
    "cbet_too_much_vs_reg": "Sur ce tableau, quelle part de ma range mise face à un reg qui ne jette que {fold_pct} (n = {n_pop}) ?",
    "overfold_vs_reg_cbet": "Face au c-bet de ce reg, quelle part de sa range est du bluff, et ma main bat-elle cette part ?",
    "overcall_vs_rec_cbet": "Face à ce récréatif qui mise, qu'est-ce qui me dit qu'il bluffe assez pour que je paie ?",
    "preflop": "Qu'est-ce qui, avant le flop, aurait dû me faire changer de ligne : la profondeur ({eff_bb} BB), le type d'adversaire ou la taille ?",
    "postflop": "Qu'est-ce qui, dans cette main, aurait dû me faire changer de ligne : le SPR ({spr}), la taille adverse ou le type de joueur ?",
}


# ----------------------------------------------------------------------------------------------------------------
# sélection des mains
# ----------------------------------------------------------------------------------------------------------------
def select_hands(conn: sqlite3.Connection, family: Optional[str] = None, limit: int = 10, since_iso: Optional[str] = None,
                 stake: Optional[float] = None, verdicts: tuple[str, ...] = ("mistake", "missed_value")) -> list[str]:
    conds, params = ["t.ignored = 0"], []
    if verdicts:
        conds.append(f"v.verdict IN ({','.join('?' * len(verdicts))})")
        params += list(verdicts)
    if family:
        conds.append("v.leak_family = ?")
        params.append(family)
    if since_iso:
        conds.append("t.started_at >= ?")
        params.append(since_iso)
    if stake is not None:
        conds.append("ABS(t.stake - ?) < 0.001")
        params.append(stake)
    rows = conn.execute(f"""SELECT s.hand_id, MAX(COALESCE(v.delta_ev_bb, 0)) AS worst FROM verdicts v JOIN spots s ON s.id = v.spot_id
                            JOIN tournaments t ON t.id = s.tournament_id WHERE {' AND '.join(conds)}
                            GROUP BY s.hand_id ORDER BY worst DESC, s.hand_id LIMIT ?""", params + [limit]).fetchall()
    ids = [r["hand_id"] for r in rows]
    if not ids and verdicts:
        return select_hands(conn, family=None, limit=limit, since_iso=since_iso, stake=stake, verdicts=())
    return ids


# ----------------------------------------------------------------------------------------------------------------
# rendu
# ----------------------------------------------------------------------------------------------------------------
def _bb(chips: float, bb: int, d: int = 1) -> str:
    return f"{chips / bb:.{d}f} BB ({int(round(chips))})".replace(".", ",")


def _num(x, d: int = 1) -> str:
    return "—" if x is None else f"{float(x):.{d}f}".replace(".", ",")


def _pct(p, d: int = 0) -> str:
    return "—" if p is None else f"{100 * float(p):.{d}f} %".replace(".", ",")


class _Names:
    def __init__(self, hand: Hand, anonymize: bool):
        self.map: dict[str, str] = {}
        k = 0
        for p in sorted(hand.players, key=lambda p: p.seat):
            if p.is_hero:
                self.map[p.name] = HERO_LABEL if anonymize else p.name
            else:
                k += 1
                self.map[p.name] = f"Joueur {k}" if anonymize else p.name
        self.anonymize = anonymize

    def __call__(self, name: Optional[str]) -> str:
        if not name:
            return "—"
        return self.map.get(name, name)

    def scrub(self, text: Optional[str]) -> str:
        if not text:
            return ""
        out = text
        for real, fake in sorted(self.map.items(), key=lambda kv: -len(kv[0])):
            if real and real != fake:
                out = out.replace(real, fake)
        return out


def _action_text(a: Action, names: _Names, bb: int) -> str:
    who = names(a.player)
    t = a.type
    if t == "post_sb":
        return f"{who} poste la petite blinde {_bb(a.amount, bb)}"
    if t == "post_bb":
        return f"{who} poste la grosse blinde {_bb(a.amount, bb)}"
    if t == "post_ante":
        return f"{who} poste l'ante {_bb(a.amount, bb, 2)}"
    if t == "fold":
        return f"{who} se couche"
    if t == "check":
        return f"{who} checke"
    if t == "call":
        txt = f"{who} paie {_bb(a.amount, bb)}"
    elif t == "bet":
        txt = f"{who} mise {_bb(a.amount, bb)}"
    elif t == "raise":
        txt = f"{who} relance à {_bb(a.to_amount, bb)}"
    else:
        txt = f"{who} {t} {_bb(a.amount, bb)}"
    if a.is_allin:
        txt += " — à tapis"
    return txt


def _question(spot: dict, verdict: Optional[dict], slots: dict) -> str:
    fam = (verdict or {}).get("leak_family")
    key = fam if fam in QUESTIONS else ("preflop" if spot["street"] == "preflop" else "postflop")
    fills = {"villain_bb": _num(spot.get("villain_stack_bb")), "eff_bb": _num(spot.get("eff_stack_bb")), "spr": _num(spot.get("spr"), 1),
             "fold_pct": _pct(slots.get("fold_to_iso") or slots.get("fold_to_cbet") or slots.get("fold_to_bet") or slots.get("fold_to_shove")),
             "n_pop": slots.get("fold_to_iso_n") or slots.get("n_pop") or 0}
    return QUESTIONS[key].format(**fills)


def render_hand(conn: sqlite3.Connection, hand_id: str, index: int = 1, total: int = 1, anonymize: bool = True) -> Optional[str]:
    hand = load_hand(conn, hand_id)
    if hand is None:
        return None
    names = _Names(hand, anonymize)
    bb = hand.bb or 1
    spots = [dict(r) for r in conn.execute("SELECT * FROM spots WHERE hand_id = ? ORDER BY action_ord", (hand_id,)).fetchall()]
    by_ord = {s["action_ord"]: i + 1 for i, s in enumerate(spots)}
    stake = round((hand.buyin or 0) + (hand.fee or 0), 2)
    when = hand.played_at.astimezone(PARIS).strftime("%d/%m/%Y %Hh%M")
    lines = [f"=== Main {index}/{total} — {when} (Paris) — Expresso {f'{stake:g}'.replace('.', ',')} € — blindes {hand.sb}/{hand.bb}"
             + (f" ante {hand.ante}" if hand.ante else "") + f" — {hand.n_players} joueurs ==="]
    for p in sorted(hand.players, key=lambda p: p.seat):
        extra = f" — cartes {hand.hero_cards}" if p.is_hero and hand.hero_cards else ""
        lines.append(f"{names(p.name)} ({p.position}{', bouton' if p.seat == hand.button_seat and p.position != 'BTN' else ''}) : {_bb(p.stack_start, bb)}{extra}")
    street = None
    for a in hand.actions:
        if a.street != street:
            street = a.street
            board = " ".join(hand.board_at(street))
            head = f"--- {STREET_FR[street]}" + (f" : {board}" if board else "") + f" (pot {_bb(a.pot_before, bb)}) ---"
            lines.append(head)
        mark = f"   ← décision {by_ord[a.ord]}" if a.ord in by_ord else ""
        lines.append(_action_text(a, names, bb) + mark)
    res = hand.hero_result
    lines.append(f"--- Résultat : {names(hand.hero)} {res / bb:+.1f} BB ({res:+d}) ; pot {_bb(hand.total_pot, bb)}".replace(".", ","))
    shown = [f"{names(n)} : {c}" for n, c in hand.shown.items() if n != hand.hero]
    if shown:
        lines.append("Montré : " + " ; ".join(shown))
    for k, s in enumerate(spots, 1):
        v = conn.execute("SELECT * FROM verdicts WHERE spot_id = ?", (s["id"],)).fetchone()
        v = dict(v) if v else None
        slots = json.loads(v["slots_json"]) if v and v.get("slots_json") else {}
        evs = conn.execute("SELECT option, ev_bb, hypothesis FROM evaluations WHERE spot_id = ? ORDER BY hypothesis, ev_bb DESC", (s["id"],)).fetchall()
        pop = [e for e in evs if e["hypothesis"] == "population"]
        eq = [e for e in evs if e["hypothesis"] == "equilibrium"]
        facing = FACING_FR.get(s["facing"], s["facing"])
        if s["street"] == "preflop" and s["facing"] == "nothing":
            facing = "premier à parler" if s["hero_position"] != "BB" else "personne n'a relancé"
        band = s.get("facing_size_band")
        size = "" if not band else (" (à tapis)" if band == "all-in" else f" ({band} % du pot)")
        lines.append(f"--- Décision {k} : {STREET_FR[s['street']]}, {s['hero_position']} {'tête-à-tête' if s['heads_up'] else 'à 3'}, "
                     f"{_num(s['eff_stack_bb'])} BB effectifs, face à {facing}{size}, pot {_num(s['pot_bb'])} BB, à payer {_num(s['to_call_bb'])} BB ---")
        taken = fr_action(s["action_taken"])
        if s.get("size_taken_pct_pot") is not None:
            taken += f" ({_num(s['size_taken_pct_pot'], 0)} % du pot)"
        lines.append(f"Décision du joueur : {taken}")
        if v:
            vtxt = VERDICT_FR.get(v["verdict"], v["verdict"])
            if v.get("delta_ev_bb") and v["delta_ev_bb"] > 0:
                vtxt += f" ({_num(v['delta_ev_bb'], 2)} BB de moins que la meilleure option : {fr_action(v.get('best_option'))})"
            if v.get("leak_family"):
                vtxt += f" — famille : {FAMILIES_FR.get(v['leak_family'], v['leak_family'])}"
            lines.append(f"Verdict : {vtxt}")
            vt = v.get("villain_type_used") or "unknown"
            if pop:
                lines.append(f"EV de chaque option (hypothèse : adversaire {VILLAIN_FR.get(vt, vt)}) : "
                             + " ; ".join(f"{fr_action(e['option'])} {_num(e['ev_bb'], 2)} BB" for e in pop if e["ev_bb"] is not None))
            if eq:
                lines.append("EV sous l'équilibre : " + " ; ".join(f"{fr_action(e['option'])} {_num(e['ev_bb'], 2)} BB" for e in eq if e["ev_bb"] is not None))
            elif v.get("alt_best_equilibrium"):
                lines.append(f"Sous l'équilibre, la meilleure option serait {fr_action(v['alt_best_equilibrium'])} ({_num(v.get('alt_ev_equilibrium_bb'), 2)} BB)")
            evidence = names.scrub(slots.get("evidence_fr") or "")
            lines.append(f"Hypothèse d'adversaire : {VILLAIN_FR.get(vt, vt)}" + (f" ({evidence})" if evidence else ""))
            if v.get("explanation_text"):
                lines.append("Explication :")
                lines += ["    " + ln for ln in names.scrub(v["explanation_text"]).splitlines() if ln.strip()]
        else:
            lines.append("Verdict : pas encore évalué")
        lines.append(f"Question : {_question(s, v, slots)}")
    return "\n".join(lines)


def export_pack(conn: sqlite3.Connection, hand_ids: Optional[list[str]] = None, family: Optional[str] = None, limit: int = 10,
                since_iso: Optional[str] = None, anonymize: bool = True, stake: Optional[float] = None) -> str:
    """Pack de mains en texte brut. Sans `hand_ids` : les pires erreurs (de la famille si donnée) depuis `since_iso`."""
    ids = list(hand_ids) if hand_ids else select_hands(conn, family=family, limit=limit, since_iso=since_iso, stake=stake)
    ids = ids[:limit] if limit else ids
    header = [f"SpinLab — pack de {len(ids)} main(s)" + (f" — famille : {FAMILIES_FR.get(family, family)}" if family else "")
              + f" — généré le {datetime.now(PARIS).strftime('%d/%m/%Y %Hh%M')} (Paris)",
              "Montants en BB (jetons entre parenthèses). Les EV sont contre la population typée ; l'alternative sous l'équilibre est donnée quand elle existe.",
              "Pseudos adverses remplacés par Joueur 1/2." if anonymize else "Pseudos réels conservés (anonymize=False).", ""]
    blocks = []
    for i, hid in enumerate(ids, 1):
        txt = render_hand(conn, hid, i, len(ids), anonymize=anonymize)
        if txt:
            blocks.append(txt)
    if not blocks:
        blocks.append("Aucune main à exporter.")
    return "\n".join(header) + "\n\n".join(blocks) + "\n"

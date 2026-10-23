"""Score de l'entraîneur (§7.4) : **EV perdue** (jamais « bonnes réponses » seules), série, temps moyen ; tableau de
transfert drill vs vraies mains (principe 7, §2) ; question d'après-drill « comment ce type d'adversaire jouerait-il ? »."""
from __future__ import annotations

from typing import Any, Optional, Sequence

SYMBOLIC_EV_LOST_BB = 0.1       # drill population ou item sans table d'EV : 0 si bonne réponse, sinon 0,1 BB symbolique
NEAR_BEST_BB = 0.1              # réponse « acceptable » : option à moins de 0,1 BB de la meilleure
BORDERLINE_GAP_BB = 0.3         # cas limite : deux options à < 0,3 BB (même seuil que core/decision/verdict.py)

GRADE_BANDS = ((0.10, "A"), (0.20, "B"), (0.40, "C"))   # EV perdue moyenne par question ; D au-delà (0,2 = seuil §3.9)


def _get(obj: Any, key: str, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    try:
        return obj[key]
    except Exception:
        pass
    return getattr(obj, key, default)


def _norm(answer: Any) -> str:
    return str(answer).strip()


def correct_option(item, rng_draw: Optional[int] = None) -> str:
    fn = getattr(item, "correct_option", None)
    if callable(fn):
        return fn(rng_draw)
    return str(_get(item, "answer"))


def is_correct(item, answer: Any, rng_draw: Optional[int] = None) -> bool:
    """Bonne réponse : l'option correcte (résolue par le tirage pour un nœud mixte), ou la valeur mesurée pour un
    drill population (une réponse à ±5 points de la valeur mesurée est acceptée : arrondi d'affichage)."""
    a = _norm(answer)
    mode = _get(item, "mode", None) or (_get(item, "question", {}) or {}).get("mode", "normal")
    if mode == "population":
        try:
            return abs(float(a) - float(_get(item, "answer"))) <= 5.0
        except ValueError:
            return False
    return a == correct_option(item, rng_draw)


def ev_lost(item, answer: Any, rng_draw: Optional[int] = None) -> float:
    """EV perdue en BB = EV de la meilleure option − EV de l'option choisie.
    - nœud mixte (mode RNG) : 0 si la réponse respecte le seuil du tirage, sinon l'écart d'EV entre les deux options ;
    - drill population (pas d'EV) : 0 si bonne réponse, sinon 0,1 BB symbolique ;
    - option hors table : écart avec la pire option (réponse non évaluée = pire cas) ;
    - item sans table d'EV : 0 si bonne réponse, sinon 0,1 BB symbolique."""
    a = _norm(answer)
    q = _get(item, "question", {}) or {}
    mode = q.get("mode", "normal")
    table = _get(item, "ev_table", None) or []
    evs = {r["option"]: float(r["ev_bb"]) for r in table if r.get("ev_bb") is not None}
    if mode == "population" or not evs:
        return 0.0 if is_correct(item, a, rng_draw) else SYMBOLIC_EV_LOST_BB
    best = max(evs.values())
    if mode == "rng":
        if a == correct_option(item, rng_draw):
            return 0.0
        return round(abs(max(evs.values()) - min(evs.values())), 4)
    if a in evs:
        return round(max(0.0, best - evs[a]), 4)
    return round(max(0.0, best - min(evs.values())), 4)


def is_acceptable(item, answer: Any, rng_draw: Optional[int] = None) -> bool:
    """Réponse acceptable (cas limite) : correcte, ou option à moins de 0,1 BB de la meilleure."""
    if is_correct(item, answer, rng_draw):
        return True
    return ev_lost(item, answer, rng_draw) < NEAR_BEST_BB and bool(_get(item, "ev_table", None))


def grade(attempts: Sequence) -> dict:
    """Score de séance : EV perdue moyenne et totale (BB), note A–D dérivée de l'EV perdue, série de bonnes réponses
    (courante et meilleure), temps de réponse moyen ; le taux de bonnes réponses est donné à titre secondaire."""
    atts = list(attempts)
    n = len(atts)
    if n == 0:
        return {"n": 0, "ev_lost_mean": None, "ev_lost_total": 0.0, "grade": None, "accuracy": None, "best_streak": 0,
                "current_streak": 0, "mean_response_ms": None, "label_fr": "aucune question"}
    ev = [float(_get(a, "ev_lost_bb", 0.0) or 0.0) for a in atts]
    corr = [bool(_get(a, "correct", False)) for a in atts]
    ms = [int(_get(a, "response_ms")) for a in atts if _get(a, "response_ms") is not None]
    best = cur = 0
    for c in corr:
        cur = cur + 1 if c else 0
        best = max(best, cur)
    mean = sum(ev) / n
    letter = "D"
    for bound, g in GRADE_BANDS:
        if mean < bound:
            letter = g
            break
    out = {"n": n, "ev_lost_mean": round(mean, 4), "ev_lost_total": round(sum(ev), 3), "grade": letter,
           "accuracy": round(sum(corr) / n, 4), "best_streak": best, "current_streak": cur,
           "mean_response_ms": int(sum(ms) / len(ms)) if ms else None}
    out["label_fr"] = (f"EV perdue moyenne {mean:.2f} BB par question (note {letter}, {n} questions, "
                       f"bonnes réponses : {sum(corr)}, meilleure série : {best})").replace(".", ",")
    return out


def transfer_table(drill_attempts_by_node: dict, real_verdicts_by_node: dict) -> list[dict]:
    """Tableau de transfert (principe 7) : par nœud, EV perdue moyenne en drill vs delta_ev moyen des vraies mains du
    même nœud, avec effectifs. Une fuite est en voie de correction quand les deux baissent ; « pas de transfert » quand
    le drill est propre mais les vraies mains perdent encore."""
    nodes = sorted(set(drill_attempts_by_node) | set(real_verdicts_by_node))
    rows = []
    for node in nodes:
        d = list(drill_attempts_by_node.get(node, []))
        r = list(real_verdicts_by_node.get(node, []))
        d_ev = [float(_get(a, "ev_lost_bb", 0.0) or 0.0) for a in d]
        r_ev = [float(_get(v, "delta_ev_bb", 0.0) or 0.0) for v in r]
        drill_mean = sum(d_ev) / len(d_ev) if d_ev else None
        real_mean = sum(r_ev) / len(r_ev) if r_ev else None
        if drill_mean is None or real_mean is None:
            verdict = "données insuffisantes"
        elif drill_mean < 0.2 and real_mean < 0.2:
            verdict = "transfert : drill et vraies mains proches de zéro"
        elif drill_mean < 0.2 and real_mean >= 0.2:
            verdict = "pas (encore) de transfert : drill acquis, vraies mains encore coûteuses"
        elif drill_mean >= 0.2 and real_mean < 0.2:
            verdict = "drill à revoir (vraies mains correctes)"
        else:
            verdict = "fuite active : à travailler"
        rows.append({"node_key": node, "drill_n": len(d), "drill_ev_lost_mean": None if drill_mean is None else round(drill_mean, 3),
                     "real_n": len(r), "real_delta_ev_mean": None if real_mean is None else round(real_mean, 3),
                     "gap_bb": None if drill_mean is None or real_mean is None else round(real_mean - drill_mean, 3),
                     "verdict_fr": verdict})
    rows.sort(key=lambda r: (-(r["real_n"] or 0), r["node_key"]))
    return rows


# ----------------------------------------------------------------------------------------------------------------
# après un drill équilibre : « comment ce type d'adversaire jouerait-il ? »
# ----------------------------------------------------------------------------------------------------------------
_HINTS = {
    "hu_push": ("Un récréatif en grosse blinde paie trop serré face au tapis (bilan 8 : 56 % vs 83 % Nash sous 5 BB, 36 vs 41 % à "
                "8–10 BB) : contre lui, pousse plus large que Nash. Un reg paie ≈ Nash : reste sur la grille.",
                "récréatif : paie plus serré → tu pousses plus large ; reg : Nash"),
    "hu_call": ("Un récréatif pousse plus serré que Nash (prior 0,85 × la range) : contre lui, paie plus serré ; un maniaque "
                "pousse plus large : paie plus large (+7,5 points). Un reg pousse ≈ Nash.",
                "récréatif : pousse plus serré → tu paies plus serré ; reg : Nash"),
    "btn_push": ("Des blindes récréatives paient trop serré : pousse un peu plus large au bouton (+5 points, « bb_overfolder ») ; "
                 "un reg en blinde paie ≈ Nash.", "récréatif : paie trop serré → pousse plus large ; reg : grille"),
    "call_vs_shove_nash": ("Un récréatif qui fait tapis a une range plus serrée que Nash : paie plus serré (garde-fou R3 si tu "
                           "ne le connais pas). Un reg pousse ≈ Nash.", "récréatif : paie plus serré ; reg : Nash"),
    "call_vs_shove_r3": ("Ici tu as appliqué le garde-fou R3 (adversaire inconnu). Face à un reg identifié, la grille Nash "
                         "complète redevient la référence.", "reg identifié : Nash ; inconnu : R3"),
    "iso_vs_limp": ("Un limpeur récréatif jette 26 % face à l'iso et 58–66 % face au tapis sur limp (bilan 8) : iso plus large "
                    "(×1,3) et surtout à tapis sous 10 BB. Un reg qui limpe a une range équilibrée : iso plus serré.",
                    "limpeur récréatif : iso plus large, à tapis ≤ 10 BB ; reg : plus serré"),
    "btn_open": ("Face à une BB récréative qui couche 50–60 % (solveur ≈ 30 %), ouvre un peu plus large ; face à un reg qui "
                 "défend 65–70 %, garde la liste.", "BB récréative : ouvre plus large ; reg : liste"),
}


def after_drill_question(item, villain_type: str = "rec") -> Optional[dict]:
    """Après un drill « équilibre » (réponse Nash / solveur), la question de transfert (§3.7) : « Comment ce type
    d'adversaire jouerait-il ? ». Rend {text, choices, expected_fr, hint_fr} ou None si le drill n'est pas un drill
    équilibre (erreur réelle, population, manuel)."""
    q = _get(item, "question", {}) or {}
    if (_get(item, "source") != "preflop") or q.get("villain_type") not in ("equilibrium", "unknown"):
        return None
    kind = str(q.get("kind") or "")
    base = kind
    if kind in ("transition", "unequal_stacks"):
        base = {"SB": "hu_push", "BB": "hu_call", "BTN": "btn_push"}.get(str(q.get("position")), "hu_push")
        if kind == "transition" and "minraise" in (q.get("options") or []):
            base = "btn_open"
    hint, short = _HINTS.get(base, ("Un récréatif joue plus passif préflop et paie trop serré face aux tapis ; un reg suit "
                                    "la grille.", "récréatif : dévie ; reg : grille"))
    vt_fr = {"rec": "un récréatif", "reg": "un reg", "unknown": "un inconnu (traité en récréatif sous 10 €)"}.get(villain_type, villain_type)
    text = (f"Tu viens de répondre face à un adversaire {'à l’équilibre' if q.get('villain_type') == 'equilibrium' else 'inconnu'}"
            f" (réponse : {q.get('source', '?')}). Comment {vt_fr} jouerait-il ce spot, et qu'est-ce que ça change pour toi ?")
    return {"text": text, "choices": ["il dévie : je m'adapte", "il joue ≈ Nash : je garde la grille"],
            "expected_fr": short, "hint_fr": hint, "villain_type": villain_type,
            "source": "knowledge/priors.yaml et knowledge/exploits.yaml ([JOUEUR] bilan 8, [COACH], [SOLVEUR])"}

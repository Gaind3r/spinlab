#!/usr/bin/env python
"""Juge en aveugle du moteur de décision — docs/PROMPT_AUDIT_INDEPENDANT.md §3.4 (lecture seule sur la base).

Sous-commandes :
  sample      échantillon stratifié des items servis par défaut (niveau de preuve ≠ « modélisé ») → cartes sans réponse
              (`cards.json`) + réponses cachées du moteur (`answers.json`)
  calibration 60 situations à réponse connue et prouvable (grilles Nash loin des frontières, cotes, sur-call à trois,
              mains de référence des bilans) → cartes + réponses
  aggregate   accord / acceptable / désaccord par famille à partir des jugements (JSON) → rapport JSON + Markdown
  drills      recalcul indépendant (sans core.trainer ni core.nash) de la réponse de N drills préflop actifs
  nash        solveur Nash HU tapis/jeter indépendant (169 classes, matrice d'équité versionnée) : comparaison aux
              tables du moteur et à HRC
  population  vérification des quiz population (fréquence recalculée depuis la base, effectif, Wilson)
  sessions    poids de service observés sur plusieurs séances par défaut (graines différentes)

Les cartes ne contiennent ni la réponse du moteur, ni ses EV, ni l'identifiant du spot : seulement la situation.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SOLID = ("calcule", "mesure", "tendance", "regle")
RANKS = "AKQJT98765432"
SUIT_UTF = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}
POS_FR = {"SB": "petite blinde", "BB": "grosse blinde", "BTN": "bouton"}
STREET_FR = {"preflop": "préflop", "flop": "flop", "turn": "turn", "river": "river"}


# ----------------------------------------------------------------------------------------------------------------
# familles (pour la stratification et le seuil de 90 % par famille)
# ----------------------------------------------------------------------------------------------------------------
def family_of(street: str, facing: str, pos: str, hu: int, pih: int) -> str:
    hu_pot = bool(hu) or int(pih or 2) <= 2
    if street == "preflop":
        if facing == "shove":
            return "préflop : face à un tapis"
        if facing in ("minraise", "raise", "3bet"):
            return "préflop : face à une relance"
        if facing == "limp":
            if pos == "SB":
                return "SB à 3 : face au limp du bouton"
            return "BB : face à un limp (tête-à-tête)" if hu_pot else "BB à 3 : face à un limp (3 joueurs)"
        if hu and pos == "SB":
            return "SB tête-à-tête : premier à parler"
        if pos == "BTN":
            return "bouton à 3 : ouverture"
        if pos == "SB":
            return "SB à 3 : premier à parler (bouton couché)"
        return "préflop : autre"
    if facing == "nothing":
        return f"{STREET_FR[street]} : premier à parler / parole"
    if facing in ("bet", "donk"):
        return "postflop : face à une mise"
    return "postflop : face à une relance ou un tapis"


DRILL_FAMILY = {"hu_push": "drill : tapis/jeter SB tête-à-tête (Nash)", "hu_call": "drill : call face à tapis tête-à-tête (Nash)",
                "btn_push": "drill : tapis/jeter bouton à 3 (RangeMyHand)", "btn_open": "drill : ouverture bouton (liste)",
                "call_vs_shove_nash": "drill : calls à 3 face au tapis du bouton", "call_vs_shove_r3": "drill : call face à tapis (R3)",
                "iso_vs_limp": "drill : BB face au limp (iso / tapis)", "transition": "drill : transition de niveau",
                "unequal_stacks": "drill : tapis inégaux"}


# ----------------------------------------------------------------------------------------------------------------
# rendu d'une situation (texte en français, sans réponse)
# ----------------------------------------------------------------------------------------------------------------
def pretty(cards) -> str:
    if not cards:
        return "?"
    if isinstance(cards, (list, tuple)):
        cards = " ".join(cards)
    out = []
    for tok in str(cards).split():
        if len(tok) >= 2 and tok[-1] in SUIT_UTF:
            out.append(tok[:-1] + SUIT_UTF[tok[-1]])
        else:
            out.append(tok)
    return " ".join(out)


def fmt(x) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def tag_fr(tag) -> str:
    if not tag:
        return "inconnu"
    label = tag.get("label") or "inconnu"
    sub = tag.get("sub")
    return f"{label} ({sub})" if sub else label


def render_real(state: dict) -> str:
    """Texte complet d'une main réelle jusqu'à la décision (anonymisée)."""
    lvl = state.get("level") or {}
    seats = state.get("seats") or []
    hero = next((s for s in seats if s.get("is_hero")), {})
    n = state.get("players")
    lines = [f"Expresso Winamax à {n} joueurs (table {'tête-à-tête' if state.get('heads_up') else 'à 3'}), blindes {lvl.get('sb')}/{lvl.get('bb')}"
             + (f", ante {lvl.get('ante')}" if lvl.get("ante") else "") + "."]
    parts = []
    for s in sorted(seats, key=lambda s: s["seat"]):
        who = "toi" if s.get("is_hero") else s["name"]
        extra = ""
        if not s.get("is_hero"):
            extra = f", étiquette : {tag_fr(s.get('tag'))}"
        parts.append(f"{who} ({s['position']}{', bouton' if s.get('is_button') else ''}) {fmt(s['stack_start_bb'])} BB au départ{extra}")
    lines.append("Tapis au début de la main : " + " ; ".join(parts) + ".")
    lines.append(f"Tu es {POS_FR.get(hero.get('position'), hero.get('position'))} avec {pretty(hero.get('cards'))}.")
    by_street = defaultdict(list)
    for h in state.get("history") or []:
        if h.get("type") in ("post_sb", "post_bb", "post_ante", "post_dead"):
            continue
        who = "toi" if h.get("is_hero") else h["name"]
        by_street[h["street"]].append(f"{who} ({h['position']}) {h['text']}")
    board = state.get("board") or []
    board_at = {"flop": board[:3], "turn": board[:4], "river": board[:5]}
    for st in ("preflop", "flop", "turn", "river"):
        acts = by_street.get(st)
        if st == "preflop":
            lines.append("Préflop : " + (" ; ".join(acts) if acts else "personne n'a encore parlé") + ".")
        elif acts or state.get("street") == st:
            lines.append(f"{STREET_FR[st].capitalize()} {pretty(board_at[st])} : " + (" ; ".join(acts) if acts else "personne n'a encore parlé") + ".")
    folded = [s["name"] for s in seats if s.get("folded")]
    live = [("toi" if s.get("is_hero") else s["name"]) + f" {fmt(s['stack_bb'])} BB" for s in seats if not s.get("folded")]
    lines.append(f"Maintenant ({STREET_FR[state.get('street', 'preflop')]}) : pot {fmt(state.get('pot_bb'))} BB, à payer {fmt(state.get('to_call_bb'))} BB ; "
                 f"tapis restants : {', '.join(live)}" + (f" ; couchés : {', '.join(folded)}" if folded else "") + ". C'est à toi.")
    return "\n".join(lines)


def strip_rng(text: str) -> str:
    """Retire la phrase « Nœud mixte … Tirage RNG … » (elle contient la réponse)."""
    i = text.find(" Nœud mixte")
    return text[:i] if i > 0 else text


def render_drill(q: dict) -> str:
    text = strip_rng(str(q.get("text") or ""))
    text = text.replace("(Garde-fou R3, adversaire inconnu", "(adversaire inconnu")
    vt = q.get("villain_type")
    hyp = {"equilibrium": "adversaire(s) supposé(s) à l'équilibre (joue les ranges Nash / solveur)",
           "unknown": "adversaire inconnu (aucune information)", "population": "population mesurée de la cave"}.get(vt, str(vt))
    return text + f"\nHypothèse d'adversaire donnée au joueur : {hyp}."


# ----------------------------------------------------------------------------------------------------------------
# sample
# ----------------------------------------------------------------------------------------------------------------
def _connect(db_path: Path):
    import os
    os.environ.setdefault("SPINLAB_DB", str(db_path))
    import api.main  # noqa: F401 — charge l'application avant les routes (import circulaire sinon)
    from db import connect
    return connect(db_path)


def solid_real_items(conn) -> list[dict]:
    rows = conn.execute("""
        SELECT ti.id AS item_id, ti.spot_id, ti.category, ti.answer, s.street, s.facing, s.hero_position AS pos, s.heads_up AS hu,
               s.players_in_hand AS pih, s.eff_stack_bb, s.hero_hand_class, s.depth_band, s.action_taken,
               json_extract(v.slots_json, '$.evidence.level') AS lvl, v.verdict, v.best_option, v.delta_ev_bb
        FROM training_items ti JOIN spots s ON s.id = ti.spot_id JOIN verdicts v ON v.spot_id = s.id
        WHERE ti.active = 1 AND ti.source = 'mistake'""").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d["lvl"] not in SOLID:
            continue
        d["family"] = family_of(d["street"], d["facing"], d["pos"], d["hu"], d["pih"])
        out.append(d)
    return out


def drill_items(conn) -> list[dict]:
    rows = conn.execute("SELECT id AS item_id, category, answer, question_json FROM training_items WHERE active = 1 AND source = 'preflop'").fetchall()
    out = []
    for r in rows:
        q = json.loads(r["question_json"])
        kind = q.get("kind")
        out.append({"item_id": r["item_id"], "category": r["category"], "answer": r["answer"], "kind": kind,
                    "family": DRILL_FAMILY.get(kind, f"drill : {kind}"), "question": q})
    return out


def _state_min(state: dict) -> dict:
    hero = next((s for s in state.get("seats", []) if s.get("is_hero")), {})
    return {"pot_bb": state.get("pot_bb"), "to_call_bb": state.get("to_call_bb"), "street": state.get("street"),
            "seats": [{"is_hero": True, "stack_bb": hero.get("stack_bb"), "committed_bb": hero.get("committed_bb")}]}


def build_real_card(conn, it: dict, cid: str) -> tuple[dict, dict]:
    """(carte, réponse cachée) pour un item « mes erreurs »."""
    from api.routes_trainer import _item_public
    from core.trainer.store import load_item
    item = load_item(conn, it["item_id"])
    pub = _item_public(item, conn)
    state = pub.get("table") or {}
    if "seats" not in state:
        raise RuntimeError(f"pas d'état de table pour l'item {it['item_id']}")
    text = render_real(state)
    card = {"id": cid, "kind": "real", "family": it["family"], "street": it["street"], "text": text}
    evs = conn.execute("SELECT option, ev_bb, equity, fold_equity_observed, n_pop, detail_json FROM evaluations WHERE spot_id = ? AND hypothesis = 'population' ORDER BY ev_bb DESC",
                       (it["spot_id"],)).fetchall()
    options = []
    for e in evs:
        det = json.loads(e["detail_json"] or "{}")
        options.append({"option": e["option"], "ev_bb": e["ev_bb"], "equity": e["equity"], "fold_equity_observed": e["fold_equity_observed"],
                        "n_pop": e["n_pop"], "excluded": det.get("excluded"), "size_bb": det.get("size_bb"), "source": det.get("source")})
    vrow = conn.execute("SELECT verdict, best_option, delta_ev_bb, leak_family, explanation_text, slots_json FROM verdicts WHERE spot_id = ?", (it["spot_id"],)).fetchone()
    slots = json.loads(vrow["slots_json"] or "{}")
    eligible = sorted([o for o in options if not o["excluded"] and o["ev_bb"] is not None], key=lambda o: -o["ev_bb"])
    gap = (eligible[0]["ev_bb"] - eligible[1]["ev_bb"]) if len(eligible) >= 2 else None
    tgt, hp = slots.get("target_pct"), slots.get("hand_pct")
    frontier = {"ev_gap_bb": None if gap is None else round(gap, 3), "ev_close": gap is not None and gap < 0.3,
                "zone_edge": (slots.get("zone_fr") or "").startswith("à la limite") or (tgt is not None and hp is not None and abs(float(tgt) - float(hp)) <= 0.03),
                "both_good": slots.get("both_good")}
    menu_opts = {o["id"]: o for o in state.get("options") or []}
    ans = {"id": cid, "kind": "real", "item_id": it["item_id"], "spot_id": it["spot_id"], "family": it["family"], "category": it["category"],
           "engine_answer": item.answer, "engine_amount_bb": (menu_opts.get(item.answer) or {}).get("amount_bb"),
           "verdict": {"verdict": vrow["verdict"], "best_option": vrow["best_option"], "taken": it["action_taken"], "delta_ev_bb": vrow["delta_ev_bb"],
                       "leak_family": vrow["leak_family"], "evidence": slots.get("evidence"), "guardrail": slots.get("guardrail"),
                       "zone": {k: slots.get(k) for k in ("target_pct", "hand_pct", "zone_fr", "target_source")}, "notes": slots.get("notes")},
           "options": options, "menu": [{"id": o["id"], "amount_bb": o.get("amount_bb"), "ev_bb": o.get("ev_bb")} for o in state.get("options") or []],
           "menu_mode": (state.get("menu") or {}).get("mode"), "explanation": vrow["explanation_text"], "frontier": frontier,
           "state_min": _state_min(state), "spot": {k: it[k] for k in ("street", "facing", "pos", "hu", "pih", "eff_stack_bb", "hero_hand_class", "depth_band")},
           "villain_type_used": slots.get("villain_type")}
    return card, ans


def build_drill_card(it: dict, cid: str) -> tuple[dict, dict]:
    from core.trainer.table_state import table_state_from_question
    q = it["question"]
    text = render_drill(q)
    card = {"id": cid, "kind": "drill", "family": it["family"], "street": "preflop", "text": text}
    answer, freq = (it["answer"].split("@", 1) + [None])[:2] if "@" in it["answer"] else (it["answer"], None)
    resolved = answer
    if freq is not None:
        draw, thr = q.get("rng"), q.get("threshold_pct", round(float(freq) * 100))
        opts = [o for o in q.get("options", []) if o != answer]
        resolved = answer if (draw is None and float(freq) >= 0.5) or (draw is not None and int(draw) < int(thr)) else (opts[0] if opts else answer)
    state = table_state_from_question(q, it.get("ev_table"), it["answer"]) or {}
    evs = {}
    try:
        from core.trainer.store import load_item  # noqa: F401
    except Exception:
        pass
    ans = {"id": cid, "kind": "drill", "item_id": it["item_id"], "family": it["family"], "category": it["category"], "drill_kind": it["kind"],
           "engine_answer": resolved, "mixed_freq": None if freq is None else float(freq), "raw_answer": it["answer"],
           "options": [{"option": o} for o in q.get("options", [])], "hero_class": q.get("hero_class"), "eff_stack_bb": q.get("eff_stack_bb"),
           "stacks_bb": q.get("stacks_bb"), "position": q.get("position"), "players": q.get("players"), "source": q.get("source"),
           "frontier": {"mixed": freq is not None and 0.2 <= float(freq) <= 0.8},
           "state_min": _state_min(state) if state else None, "menu": [{"id": o, "amount_bb": None} for o in q.get("options", [])]}
    return card, ans


def cmd_sample(a) -> int:
    conn = _connect(Path(a.db))
    rng = random.Random(a.seed)
    real = solid_real_items(conn)
    drills = drill_items(conn)
    for it in drills:
        row = conn.execute("SELECT ev_table_json FROM training_items WHERE id = ?", (it["item_id"],)).fetchone()
        it["ev_table"] = json.loads(row["ev_table_json"] or "[]")
    by_fam = defaultdict(list)
    for it in real:
        by_fam[it["family"]].append(it)
    pool_sizes = {f: len(v) for f, v in by_fam.items()}
    chosen = []
    for fam, items in sorted(by_fam.items()):
        rng.shuffle(items)
        chosen += items[: a.per_family]
    dby = defaultdict(list)
    for it in drills:
        dby[it["family"]].append(it)
    chosen_d = []
    per_drill = max(1, a.drills // max(1, len(dby)))
    for fam, items in sorted(dby.items()):
        rng.shuffle(items)
        chosen_d += items[:per_drill]
    rng.shuffle(chosen)
    rng.shuffle(chosen_d)
    cards, answers, errors = [], [], []
    for k, it in enumerate(chosen):
        cid = f"{a.prefix}-r{k + 1:04d}"
        try:
            c, ans = build_real_card(conn, it, cid)
        except Exception as exc:  # noqa: BLE001
            errors.append({"item_id": it["item_id"], "error": repr(exc)[:200]})
            continue
        cards.append(c)
        answers.append(ans)
    for k, it in enumerate(chosen_d):
        cid = f"{a.prefix}-d{k + 1:04d}"
        c, ans = build_drill_card(it, cid)
        cards.append(c)
        answers.append(ans)
    meta = {"seed": a.seed, "per_family": a.per_family, "drills": a.drills, "pool_real_by_family": pool_sizes,
            "pool_drills_by_family": {f: len(v) for f, v in dby.items()}, "n_cards": len(cards), "errors": errors}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"meta": meta, "cards": cards}, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(a.answers).write_text(json.dumps({"meta": meta, "answers": answers}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(cards)} cartes ({len(answers)} réponses), {len(errors)} erreurs ; familles : {json.dumps(pool_sizes, ensure_ascii=False)}")
    return 0


# ----------------------------------------------------------------------------------------------------------------
# nash : solveur HU indépendant (169 classes) — ne dépend pas de core.nash
# ----------------------------------------------------------------------------------------------------------------
def _classes() -> list[str]:
    out = []
    for i, r1 in enumerate(RANKS):
        for j, r2 in enumerate(RANKS):
            if i == j:
                out.append(r1 + r2)
            elif i < j:
                out.append(r1 + r2 + "s")
            else:
                out.append(r2 + r1 + "o")
    seen, res = set(), []
    for h in out:
        if h not in seen:
            seen.add(h)
            res.append(h)
    return res


def _combos_of(cls: str):
    """Combos concrets d'une classe : liste de (carte1, carte2)."""
    suits = "shdc"
    r1, r2 = cls[0], cls[1]
    if len(cls) == 2:
        return [(r1 + a, r1 + b) for i, a in enumerate(suits) for b in suits[i + 1:]]
    if cls.endswith("s"):
        return [(r1 + s, r2 + s) for s in suits]
    return [(r1 + a, r2 + b) for a in suits for b in suits if a != b]


def _removal_weights(classes):
    """W[i][j] = nombre de combos de j compatibles avec un combo fixé de i."""
    import numpy as np
    combos = {c: _combos_of(c) for c in classes}
    rep = {c: combos[c][0] for c in classes}
    W = np.zeros((len(classes), len(classes)))
    for i, ci in enumerate(classes):
        a, b = rep[ci]
        for j, cj in enumerate(classes):
            W[i][j] = sum(1 for x, y in combos[cj] if x not in (a, b) and y not in (a, b))
    return W


def solve_hu_independent(S: float, M, W, iters: int = 400):
    """Point fixe tapis/jeter HU indépendant : SB pousse si EV > 0 face à la range de call ; BB paie si EV > 0 face à
    la range de tapis. EV relatives au jet ; blindes 0,5/1 ; tapis S avant de poster."""
    import numpy as np
    n = M.shape[0]
    push = np.ones(n)
    call = np.ones(n)
    Wn = W / W.sum(axis=1, keepdims=True)
    for k in range(1, iters + 1):
        ev_push = 0.5 + (Wn * ((1 - call)[None, :] * 1.0 + call[None, :] * (2 * S * M - S))).sum(axis=1)
        wp = W * push[None, :]
        wp = wp / np.maximum(wp.sum(axis=1, keepdims=True), 1e-12)
        ev_call = 1.0 + (wp * (2 * S * M - S)).sum(axis=1)
        br_p = (ev_push > 0).astype(float)
        br_c = (ev_call > 0).astype(float)
        step = 1.0 / (k + 1) if k > 40 else 0.5
        push = (1 - step) * push + step * br_p
        call = (1 - step) * call + step * br_c
    ev_push = 0.5 + (Wn * ((1 - call)[None, :] * 1.0 + call[None, :] * (2 * S * M - S))).sum(axis=1)
    wp = W * push[None, :]
    wp = wp / np.maximum(wp.sum(axis=1, keepdims=True), 1e-12)
    ev_call = 1.0 + (wp * (2 * S * M - S)).sum(axis=1)
    push = np.where(ev_push > 0.003, 1.0, np.where(ev_push < -0.003, 0.0, push))
    call = np.where(ev_call > 0.003, 1.0, np.where(ev_call < -0.003, 0.0, call))
    return push, call, ev_push, ev_call


def _load_matrix(classes):
    import numpy as np
    data = json.loads((ROOT / "knowledge" / "equity_169.json").read_text(encoding="utf-8"))
    assert data["classes"] == classes
    return np.array(data["matrix"], dtype=float)


def cmd_nash(a) -> int:
    import numpy as np
    classes = _classes()
    M = _load_matrix(classes)
    W = _removal_weights(classes)
    counts = np.array([len(_combos_of(c)) for c in classes], dtype=float)
    from core.nash import hu_push_pct, hu_call_pct, hrc_reference
    print("S   indépendant push/call   moteur push/call   HRC push/call")
    for S in (5, 6, 7, 8, 10, 12, 15, 20):
        push, call, _, _ = solve_hu_independent(float(S), M, W)
        pp = float((push * counts).sum() / 1326 * 100)
        cp = float((call * counts).sum() / 1326 * 100)
        ref = hrc_reference().get(S, {})
        print(f"{S:>2}  {pp:5.1f} / {cp:5.1f}          {hu_push_pct(S):5.1f} / {hu_call_pct(S):5.1f}        {ref.get('push', float('nan')):5.1f} / {ref.get('call', float('nan')):5.1f}")
    return 0


# ----------------------------------------------------------------------------------------------------------------
# calibration : 60 situations à réponse connue
# ----------------------------------------------------------------------------------------------------------------
def _range_set(text: str) -> set[str]:
    """Parse « 22+, A2s+, K8o+, T9o, A5s-A2s » en classes 169 (parseur propre à l'audit)."""
    out = set()
    for tok in (text or "").split(","):
        tok = tok.split("(")[0].strip()
        if not tok:
            continue
        plus = tok.endswith("+")
        tok = tok.rstrip("+")
        if "-" in tok:
            lo_t, hi_t = [t.strip() for t in tok.split("-", 1)]
            hi_card = lo_t[0]
            suf = lo_t[2:] if len(lo_t) > 2 else ""
            lo_i, hi_i = sorted((RANKS.index(lo_t[1]), RANKS.index(hi_t[1])))
            for i in range(lo_i, hi_i + 1):
                for s in ((suf,) if suf else ("s", "o")):
                    out.add(hi_card + RANKS[i] + s)
            continue
        if len(tok) == 2 and tok[0] == tok[1]:
            idx = RANKS.index(tok[0])
            out.update(RANKS[i] * 2 for i in range(0, idx + 1)) if plus else out.add(tok)
            continue
        hi, lo, suf = tok[0], tok[1], (tok[2:] if len(tok) > 2 else "")
        hi_i, lo_i = RANKS.index(hi), RANKS.index(lo)
        if hi_i > lo_i:
            hi_i, lo_i = lo_i, hi_i
            hi = RANKS[hi_i]
        lows = range(hi_i + 1, lo_i + 1) if plus else (lo_i,)
        for i in lows:
            for s in ((suf,) if suf else ("s", "o")):
                out.add(hi + RANKS[i] + s)
    return out


def cards_of(cls: str, rng: random.Random) -> str:
    suits = list("shdc")
    if len(cls) == 2:
        a, b = rng.sample(suits, 2)
        return f"{cls[0]}{a} {cls[1]}{b}"
    if cls.endswith("s"):
        s = rng.choice(suits)
        return f"{cls[0]}{s} {cls[1]}{s}"
    a, b = rng.sample(suits, 2)
    return f"{cls[0]}{a} {cls[1]}{b}"


def cmd_calibration(a) -> int:
    """60 situations : HU push (15), HU call (10), BTN push (10), calls à 3 (8), sur-call (5), mains de référence (12)."""
    import numpy as np
    rng = random.Random(a.seed)
    classes = _classes()
    M = _load_matrix(classes)
    W = _removal_weights(classes)
    idx = {c: i for i, c in enumerate(classes)}
    cards, answers = [], []

    def add(kind, text, accepted, proof, family, extra=None):
        cid = f"cal-{len(cards) + 1:03d}"
        cards.append({"id": cid, "kind": "calibration", "family": family, "street": "preflop" if kind != "ref" else extra.get("street", "preflop"), "text": text})
        answers.append({"id": cid, "kind": "calibration", "family": family, "calib_kind": kind, "accepted": accepted, "proof": proof, **(extra or {})})

    # HU push/fold et call : solveur indépendant, mains loin de la frontière (|EV| ≥ 0,5 BB)
    def far(ev, flag, want: float, k: int = 20):
        """Les k mains les plus éloignées de la frontière du côté `want` (1 = jouée, 0 = jetée)."""
        cand = [c for c in classes if flag[idx[c]] == want]
        cand.sort(key=lambda c: -ev[idx[c]] if want == 1.0 else ev[idx[c]])
        return cand[:k] or cand
    for S in (5, 6, 7, 8, 9, 10, 5, 7):
        push, call, evp, evc = solve_hu_independent(float(S), M, W)
        strong = far(evp, push, 1.0)
        weak = far(evp, push, 0.0)
        for cls, ans in ((rng.choice(strong), "shove"), (rng.choice(weak), "fold")):
            hc = cards_of(cls, rng)
            accepted = [ans] + (["limp"] if (ans == "shove" and S >= 8) else [])   # 3.3 : à 8–10 BB, limper une main forte est aussi juste
            add("hu_push", f"Tête-à-tête, tu es en petite blinde (bouton) avec {pretty(hc)}. Tapis : toi {S} BB, grosse blinde {S} BB (tapis effectif {S} BB, "
                           f"sans ante). Personne n'a encore parlé. Que fais-tu ?\nHypothèse d'adversaire donnée au joueur : adversaire à l'équilibre (paie la range Nash).",
                accepted, f"Nash HU indépendant : EV(tapis) = {evp[idx[cls]]:+.2f} BB face à la range de call Nash (jeter = 0)",
                "étalonnage : tapis/jeter HU", {"hand": cls, "S": S})
            if len([x for x in answers if x["calib_kind"] == "hu_push"]) >= 15:
                break
        if len([x for x in answers if x["calib_kind"] == "hu_push"]) >= 15:
            break
    for S in (5, 6, 8, 10, 12, 15):
        push, call, evp, evc = solve_hu_independent(float(S), M, W)
        strong = far(evc, call, 1.0)
        weak = far(evc, call, 0.0)
        for cls, ans in ((rng.choice(strong), "call"), (rng.choice(weak), "fold")):
            hc = cards_of(cls, rng)
            add("hu_call", f"Tête-à-tête, tu es en grosse blinde avec {pretty(hc)}. La petite blinde (bouton) fait tapis {S} BB. Tapis : toi {S} BB, elle {S} BB "
                           f"(tapis effectif {S} BB). Que fais-tu ?\nHypothèse d'adversaire donnée au joueur : adversaire à l'équilibre (pousse la range Nash).",
                [ans], f"Nash HU indépendant : EV(payer) = {evc[idx[cls]]:+.2f} BB face à la range de tapis Nash (jeter = 0)",
                "étalonnage : call face à tapis HU", {"hand": cls, "S": S})
            if len([x for x in answers if x["calib_kind"] == "hu_call"]) >= 10:
                break
        if len([x for x in answers if x["calib_kind"] == "hu_call"]) >= 10:
            break
    # bouton à 3 : grille RangeMyHand lue directement dans le CSV (fréquence 1 ou 0), mains loin de la frontière
    rows = defaultdict(dict)
    import csv
    with (ROOT / "knowledge" / "nash_btn_rangemyhand.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["table"] == "6max" and r["seat"] == "BTN" and int(r["players_behind"]) == 2:
                rows[int(r["stack_bb"])][r["hand"]] = float(r["push_freq"])
    from core.decision.preflop_targets import hand_percentile  # ordre par équité, seulement pour s'éloigner de la frontière
    for S in (5, 6, 8, 10, 12):
        grid = rows[S]
        pushed = sorted([c for c, f in grid.items() if f >= 1.0], key=hand_percentile)
        folded = sorted([c for c, f in grid.items() if f <= 0.0], key=hand_percentile)
        strong = pushed[: max(5, len(pushed) // 3)]
        weak = folded[len(folded) // 2:]
        for cls, ans in ((rng.choice(strong), "shove"), (rng.choice(weak), "fold")):
            hc = cards_of(cls, rng)
            add("btn_push", f"À 3 joueurs, tu es au bouton avec {pretty(hc)}. Tapis : toi {S} BB, petite blinde {S} BB, grosse blinde {S} BB (tapis effectif {S} BB). "
                            f"Personne n'a parlé. Que fais-tu ? (sous 10 BB le bouton joue tapis ou jeter)\nHypothèse d'adversaire donnée au joueur : blindes à l'équilibre (paient les ranges Nash).",
                [ans] + (["minraise"] if ans == "shove" and S >= 8 else []), f"grille RangeMyHand (CC BY 4.0) à {S} BB : fréquence de tapis {grid[cls]:.0%}",
                "étalonnage : tapis/jeter bouton à 3", {"hand": cls, "S": S})
    # calls à 3 face au tapis du bouton : SB (BB derrière) et BB seule — point fixe du moteur, mains loin de la frontière
    from core.nash import sb_call_vs_btn_shove, bb_call_vs_btn_shove
    for S, pos in ((6, "SB"), (8, "BB"), (10, "SB"), (10, "BB"), (12, "SB"), (12, "BB"), (15, "BB"), (8, "SB")):
        fn = sb_call_vs_btn_shove if pos == "SB" else bb_call_vs_btn_shove
        calls = sorted([c for c in classes if fn(c, S) >= 1.0], key=hand_percentile)
        folds = sorted([c for c in classes if fn(c, S) <= 0.0], key=hand_percentile)
        strong, weak = calls[: max(4, len(calls) // 3)], folds[len(folds) // 2:]
        cls, ans = (rng.choice(strong), "call") if len(answers) % 2 == 0 else (rng.choice(weak), "fold")
        hc = cards_of(cls, rng)
        after = " La grosse blinde parle après toi." if pos == "SB" else " La petite blinde a jeté."
        add("call3", f"À 3 joueurs, tu es en {POS_FR[pos]} avec {pretty(hc)}. Le bouton fait tapis {S} BB. Tapis : bouton {S} BB, petite blinde {S} BB, grosse blinde {S} BB "
                     f"(tapis effectif {S} BB).{after} Que fais-tu ?\nHypothèse d'adversaire donnée au joueur : le bouton pousse la grille Nash (RangeMyHand), les autres jouent Nash.",
            [ans], f"calls à 3 (point fixe, bouton = grille RangeMyHand) : fréquence de call {fn(cls, S):.0%} ; vérifié loin de la frontière",
            "étalonnage : calls à 3", {"hand": cls, "S": S, "pos": pos})
    # sur-call à trois : BB face au tapis du bouton déjà payé par la SB (équité à 3 Monte Carlo indépendante)
    import eval7
    def eq3(hero_cls: str, range_a: set, range_b: set, deals: int = 6000) -> float:
        r = random.Random(hero_cls)
        deck = [str(c) for c in eval7.Deck().cards]
        ca = [cb for c in range_a for cb in _combos_of(c)]
        cb_ = [cb for c in range_b for cb in _combos_of(c)]
        hero = _combos_of(hero_cls)
        w = n = 0
        while n < deals:
            h = r.choice(hero); x = r.choice(ca); y = r.choice(cb_)
            used = {*h, *x, *y}
            if len(used) < 6:
                continue
            board = r.sample([c for c in deck if c not in used], 5)
            b = [eval7.Card(c) for c in board]
            vals = [eval7.evaluate([eval7.Card(c) for c in h] + b), eval7.evaluate([eval7.Card(c) for c in x] + b), eval7.evaluate([eval7.Card(c) for c in y] + b)]
            m = max(vals)
            w += (1.0 / vals.count(m)) if vals[0] == m else 0
            n += 1
        return w / deals
    btn_rng = {c for c, f in rows[8].items() if f >= 0.5}
    sb_rng = {c for c in classes if sb_call_vs_btn_shove(c, 8) >= 0.5}
    for cls, ans in (("AA", "call"), ("AKs", "call"), ("62o", "fold"), ("J3o", "fold"), ("QQ", "call")):
        e = eq3(cls, btn_rng, sb_rng)
        need = 7.0 / (3 * 8.0)   # payer 7 BB de plus (BB a posté 1) dans un pot final de 24 BB
        hc = cards_of(cls, rng)
        add("overcall", f"À 3 joueurs, tu es en grosse blinde avec {pretty(hc)}. Tapis : bouton 8 BB, petite blinde 8 BB, toi 8 BB. Le bouton fait tapis 8 BB, la petite blinde paie. "
                        f"Que fais-tu ?\nHypothèse d'adversaire donnée au joueur : le bouton pousse la grille Nash, la petite blinde paie sa range Nash.",
            [ans], f"équité à 3 (Monte Carlo indépendant) ≈ {e:.0%} contre {need:.0%} nécessaires (7 BB à payer pour un pot final de 24 BB)",
            "étalonnage : sur-call à trois", {"hand": cls, "S": 8})
    # mains de référence des bilans (V9) : réponse prouvée par les bilans du joueur (règles R1/R2/R3/R7 et EV)
    ref_specs = [
        ("4s2h 15/10 15h57", "5167682690379415553-10-1792072649", "flop", "shove", ["fold"], "R1 : deux paires bas (44) sur K-K-4 face à une relance >120 % d'un joueur à 22,5 BB → jeter (bilan 14, 6 violations coûteuses)"),
        ("99 20/10 16h46", "5179692724609089537-1-1792507606", "flop", "shove", ["fold"], "R1 : petite paire (99 sur J-J-8) face à un check-raise d'un joueur à 25 BB → jeter"),
        ("A2o 19/10 21h14", "5177890461842407425-3-1792437246", "flop", "shove", ["fold"], "R1 : top paire kicker 2 face à une relance pot d'un joueur à 23,5 BB → jeter"),
        ("AJo 19/10 21h52", "5177989542442958849-1-1792439545", "turn", "shove", ["fold"], "R1 : top paire face à une relance turn d'un joueur à 25 BB → jeter"),
        ("J8o 21/10 18h22", "5182345833282011137-5-1792599768", "turn", "call", ["fold"], "R1 : paire de valets sur K-K-J face à une relance 12 BB d'un limpeur à 47 BB (range montrée : 25 % d'équité) → jeter"),
        ("Ks2c 15/10 15h33", "5167628638215995393-14-1792071221", "river", "bet", ["check"], "R2 : rien en main à la river, adversaire 5,5 BB restant < pot 8 BB → pas de bluff, checker"),
        ("Qh8c 15/10 4h07", "5166675877030789121-8-1792030020", "river", "bet", ["check"], "R2 : petite paire à la river → check (bilan 8 : fuite −11/partie)"),
        ("K8o 21/10 16h23", "5182095763106168833-14-1792592614", "preflop", "call", ["fold"], "R3 : K8o hors grille de call face à un tapis de 12,5 BB (33+, A5s+, A7o+, KTs+, KJo+) → jeter"),
        ("K9 15/10 15h15", "5167596030824284161-15-1792070127", "flop", "shove", ["fold", "call"], "R7 : check-raise à tapis sans rien sur 8-7-A → interdit ; jeter (ou payer une petite mise) est juste"),
        ("J6o 21/10 21h32", "5182776313559121921-2-1792611167", "river", "call", ["fold"], "EV : deux paires bas face à un tapis river après une mise, population 26/31 ≥ deux paires → jeter"),
        ("QQ 20/10 15h45", "5179572293726109697-2-1792503910", "river", "shove", ["bet", "check"], "EV : overpaire à la river, tapis 19,6 BB dans 15,5 BB = sur-mise avec une paire (bilan) → mise moyenne ou check, pas tapis"),
        ("98s 20/10 15h25", "5179533115034435585-10-1792502723", "flop", "call", ["call"], "top paire 8 sur 8-5-2 face à un tapis HU à 24 BB (SPR ≈ 4, flop sec) : payer jugé correct dans les bilans"),
    ]
    conn = _connect(Path(a.db))
    from api.routes_trainer import _tags_for
    from core.trainer.table_state import table_state_from_hand
    from db.repository import load_hand
    for label, hid, street, action, accepted, proof in ref_specs:
        row = conn.execute("SELECT s.id, s.action_ord FROM spots s WHERE s.hand_id = ? AND s.street = ? AND s.action_taken = ? ORDER BY s.action_ord DESC LIMIT 1",
                           (hid, street, action)).fetchone()
        if not row:
            row = conn.execute("SELECT s.id, s.action_ord FROM spots s WHERE s.hand_id = ? AND s.street = ? ORDER BY s.action_ord DESC LIMIT 1", (hid, street)).fetchone()
        if not row:
            continue
        h = load_hand(conn, hid)
        state = table_state_from_hand(h, upto_ord=row["action_ord"], anonymize=True, tags=_tags_for(conn, h.tournament_id, h.hero))
        add("ref", render_real(state), accepted, proof, "étalonnage : mains de référence des bilans",
            {"label": label, "street": street, "spot_id": row["id"], "state_min": _state_min(state), "menu": [{"id": o, "amount_bb": None} for o in accepted]})
    cards = cards[:60]
    answers = answers[:60]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"meta": {"seed": a.seed, "n": len(cards)}, "cards": cards}, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(a.answers).write_text(json.dumps({"meta": {"seed": a.seed, "n": len(answers)}, "answers": answers}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(cards)} situations d'étalonnage ; par type : {Counter(x['calib_kind'] for x in answers)}")
    return 0


# ----------------------------------------------------------------------------------------------------------------
# aggregate
# ----------------------------------------------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n <= 0:
        return 0.0, 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(0.0, c - h), min(1.0, c + h)


GENERIC = {"fold": "fold", "check": "check", "call": "call", "limp": "call", "complete": "call", "bet": "bet", "raise": "raise",
           "allin": "allin", "shove": "allin", "all-in": "allin", "minraise": "raise", "iso": "raise", "3bet": "raise", "iso3": "raise"}


def map_judge_action(action: str, amount, menu: list[dict], state: dict | None, engine_options: list[str]) -> str:
    """Option du menu la plus proche d'une action libre du juge (même règle que l'entraîneur : core.trainer.menu)."""
    from core.trainer.menu import match_action
    act = GENERIC.get(str(action or "").strip().lower(), str(action or "").strip().lower())
    opts = [{"option": o["id"], "amount_bb": o.get("amount_bb")} for o in menu]
    ids = {o["option"] for o in opts}
    if state is None:
        state = {"pot_bb": 0, "to_call_bb": 0, "street": "preflop", "seats": [{"is_hero": True, "stack_bb": 0, "committed_bb": 0}]}
    # drills / préflop sans montant : correspondance directe par nom générique
    if act == "allin":
        for cand in ("shove", "iso_shove"):
            if cand in ids:
                return cand
        if "call" in ids and float(state.get("to_call_bb") or 0) >= float(next((s.get("stack_bb") for s in state.get("seats", []) if s.get("is_hero")), 0) or 0) - 1e-9:
            return "call"
    if act == "raise" and amount is None:
        for cand in ("minraise", "iso", "iso3", "3bet", "raise"):
            if cand in ids:
                return cand
    if act == "call":
        for cand in ("call", "limp", "complete"):
            if cand in ids:
                return cand
        if "check" in ids and float(state.get("to_call_bb") or 0) <= 0:
            return "check"
    if act == "check" and "check" not in ids:
        for cand in ("call", "limp", "complete"):
            if cand in ids and float(state.get("to_call_bb") or 0) <= 0.51:
                return cand
    try:
        oid, _note = match_action(act if act in ("fold", "check", "call", "bet", "raise", "allin") else "bet", amount, opts, state)
    except Exception:
        oid = "hors_menu"
    if oid == "hors_menu" and act == "raise":
        for cand in ("minraise", "iso", "iso3", "3bet", "raise", "shove"):
            if cand in ids:
                return cand
    if oid == "hors_menu" and act == "bet":
        for cand in ("bet_medium", "bet_small", "bet_big", "bet", "shove"):
            if cand in ids:
                return cand
    return oid


def _size_band(amount, pot) -> str | None:
    if amount is None or not pot:
        return None
    pct = 100.0 * float(amount) / float(pot)
    return "small" if pct < 45 else ("medium" if pct < 80 else "big")


def cmd_aggregate(a) -> int:
    cards = {c["id"]: c for c in json.loads(Path(a.cards).read_text(encoding="utf-8"))["cards"]}
    answers = {x["id"]: x for x in json.loads(Path(a.answers).read_text(encoding="utf-8"))["answers"]}
    judgments = defaultdict(dict)   # id → judge → judgment
    for p in a.judgments:
        for jpath in sorted(Path(p).glob("*.json")) if Path(p).is_dir() else [Path(p)]:
            data = json.loads(jpath.read_text(encoding="utf-8"))
            items = data.get("judgments") if isinstance(data, dict) else data
            judge = (data.get("judge") if isinstance(data, dict) else None) or jpath.stem.split("_")[0]
            for j in items or []:
                if j.get("id") in answers:
                    judgments[j["id"]][j.get("judge") or judge] = j
    rows = []
    for cid, ans in answers.items():
        js = judgments.get(cid, {})
        if len(js) < 2:
            rows.append({"id": cid, "status": "incomplete", "n_judges": len(js), "family": ans.get("family")})
            continue
        menu = ans.get("menu") or [{"id": o["option"], "amount_bb": None} for o in ans.get("options", [])]
        if not menu or ans.get("kind") == "calibration":
            # étalonnage : menu générique (toute action nommée doit pouvoir être comparée à la réponse attendue)
            menu = [{"id": o, "amount_bb": a} for o, a in (("fold", None), ("check", None), ("call", None), ("minraise", 2.0), ("raise", None),
                                                           ("shove", None), ("limp", 0.5), ("bet", None))]
        state = ans.get("state_min")
        engine = ans.get("engine_answer")
        accepted = set(ans.get("accepted") or ([engine] if engine else []))
        mapped, accepts, frontier_votes, confs = {}, {}, 0, []
        for judge, j in js.items():
            prim = map_judge_action(j.get("action"), j.get("amount_bb"), menu, state, [o["id"] for o in menu])
            acc = {prim}
            for alt in j.get("acceptable") or []:
                if isinstance(alt, dict):
                    acc.add(map_judge_action(alt.get("action"), alt.get("amount_bb"), menu, state, [o["id"] for o in menu]))
                else:
                    acc.add(map_judge_action(alt, None, menu, state, [o["id"] for o in menu]))
            mapped[judge] = prim
            accepts[judge] = acc
            frontier_votes += 1 if j.get("frontier") else 0
            confs.append(float(j.get("confidence") or 0))
        if ans.get("kind") == "calibration":
            # étalonnage : chaque juge est noté individuellement (réponse dans l'ensemble accepté)
            per_judge = {jg: (mapped[jg] in accepted) for jg in mapped}
            rows.append({"id": cid, "status": "calibration", "family": ans["family"], "calib_kind": ans.get("calib_kind"), "accepted": sorted(accepted),
                         "mapped": mapped, "per_judge_ok": per_judge, "raw": {jg: {"action": j.get("action"), "amount_bb": j.get("amount_bb")} for jg, j in js.items()}})
            continue
        votes = Counter(mapped.values())
        top, top_n = votes.most_common(1)[0]
        majority = top if top_n >= 2 else None
        n_accept = sum(1 for jg in accepts if engine in accepts[jg])
        fr = ans.get("frontier") or {}
        engine_frontier = bool(fr.get("ev_close") or fr.get("zone_edge") or fr.get("both_good") or fr.get("mixed"))
        judge_frontier = frontier_votes >= 2
        if majority == engine:
            status = "accord"
        elif n_accept >= 2:
            status = "acceptable"
        elif engine_frontier or judge_frontier:
            status = "frontière"
        else:
            status = "désaccord"
        size_ok = None
        if engine in ("bet_small", "bet_medium", "bet_big", "raise", "iso", "minraise", "3bet") and ans.get("engine_amount_bb") is not None:
            pot = (state or {}).get("pot_bb")
            eb = _size_band(ans.get("engine_amount_bb"), pot)
            jb = [_size_band(j.get("amount_bb"), pot) for jg, j in js.items() if mapped[jg] == engine and j.get("amount_bb") is not None]
            size_ok = (sum(1 for b in jb if b == eb) >= max(1, len(jb) // 2 + (len(jb) % 2))) if jb else None
        pedagogy_flag = status == "frontière" and (ans.get("verdict") or {}).get("verdict") == "mistake"
        rows.append({"id": cid, "status": status, "family": ans["family"], "kind": ans.get("kind"), "engine": engine, "engine_amount_bb": ans.get("engine_amount_bb"),
                     "majority": majority, "mapped": mapped, "accept_votes": n_accept, "frontier_engine": engine_frontier, "frontier_judges": judge_frontier,
                     "pedagogy_flag": pedagogy_flag, "size_ok": size_ok, "mean_confidence": round(sum(confs) / len(confs), 2) if confs else None,
                     "verdict": (ans.get("verdict") or {}).get("verdict"), "evidence": ((ans.get("verdict") or {}).get("evidence") or {}).get("level"),
                     "raw": {jg: {"action": j.get("action"), "amount_bb": j.get("amount_bb"), "confidence": j.get("confidence"), "why": j.get("justification"),
                                  "acceptable": j.get("acceptable")} for jg, j in js.items()}})
    judged = [r for r in rows if r["status"] in ("accord", "acceptable", "frontière", "désaccord")]
    calib = [r for r in rows if r["status"] == "calibration"]
    rep = {"n_judged": len(judged), "n_incomplete": sum(1 for r in rows if r["status"] == "incomplete")}
    if judged:
        ok = sum(1 for r in judged if r["status"] in ("accord", "acceptable", "frontière"))
        strict = sum(1 for r in judged if r["status"] in ("accord", "acceptable"))
        p, lo, hi = wilson(ok, len(judged))
        p2, lo2, hi2 = wilson(strict, len(judged) - sum(1 for r in judged if r["status"] == "frontière"))
        rep.update({"rate_ok": round(p, 4), "ci95": [round(lo, 4), round(hi, 4)], "accord": sum(1 for r in judged if r["status"] == "accord"),
                    "acceptable": sum(1 for r in judged if r["status"] == "acceptable"), "frontiere": sum(1 for r in judged if r["status"] == "frontière"),
                    "desaccord": sum(1 for r in judged if r["status"] == "désaccord"),
                    "rate_hors_frontiere": round(p2, 4), "ci95_hors_frontiere": [round(lo2, 4), round(hi2, 4)],
                    "pedagogy_flags": sum(1 for r in judged if r.get("pedagogy_flag")),
                    "size_ok": sum(1 for r in judged if r.get("size_ok") is True), "size_checked": sum(1 for r in judged if r.get("size_ok") is not None)})
        fam = {}
        for f in sorted({r["family"] for r in judged}):
            rs = [r for r in judged if r["family"] == f]
            k = sum(1 for r in rs if r["status"] != "désaccord")
            p, lo, hi = wilson(k, len(rs))
            fam[f] = {"n": len(rs), "accord": sum(1 for r in rs if r["status"] == "accord"), "acceptable": sum(1 for r in rs if r["status"] == "acceptable"),
                      "frontiere": sum(1 for r in rs if r["status"] == "frontière"), "desaccord": len(rs) - k, "rate": round(p, 3), "ci95": [round(lo, 3), round(hi, 3)]}
        rep["by_family"] = fam
        rep["disagreements"] = [r for r in judged if r["status"] == "désaccord"]
        rep["pedagogy"] = [r for r in judged if r.get("pedagogy_flag")]
    if calib:
        per = defaultdict(lambda: [0, 0])
        for r in calib:
            for jg, ok in r["per_judge_ok"].items():
                per[jg][1] += 1
                per[jg][0] += 1 if ok else 0
        rep["calibration"] = {jg: {"ok": v[0], "n": v[1], "rate": round(v[0] / v[1], 3)} for jg, v in per.items()}
        rep["calibration_errors"] = [{"id": r["id"], "kind": r["calib_kind"], "accepted": r["accepted"], "mapped": r["mapped"], "raw": r["raw"]} for r in calib if not all(r["per_judge_ok"].values())]
    rep["rows"] = rows
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    # résumé lisible
    lines = [f"jugés : {rep.get('n_judged', 0)} ; incomplets : {rep['n_incomplete']}"]
    if judged:
        lines.append(f"accord {rep['accord']} / acceptable {rep['acceptable']} / frontière {rep['frontiere']} / désaccord {rep['desaccord']} → "
                     f"taux (accord+acceptable+frontière) {rep['rate_ok']:.1%} IC95 [{rep['ci95'][0]:.1%} ; {rep['ci95'][1]:.1%}] ; "
                     f"hors frontière {rep['rate_hors_frontiere']:.1%} [{rep['ci95_hors_frontiere'][0]:.1%} ; {rep['ci95_hors_frontiere'][1]:.1%}]")
        for f, d in rep["by_family"].items():
            lines.append(f"  {f}: n={d['n']} accord {d['accord']} acceptable {d['acceptable']} frontière {d['frontiere']} désaccord {d['desaccord']} → {d['rate']:.0%} [{d['ci95'][0]:.0%};{d['ci95'][1]:.0%}]")
    if calib:
        lines.append("étalonnage : " + ", ".join(f"{jg} {v['ok']}/{v['n']}" for jg, v in rep["calibration"].items()))
    print("\n".join(lines))
    return 0


# ----------------------------------------------------------------------------------------------------------------
# drills : recalcul indépendant
# ----------------------------------------------------------------------------------------------------------------
def cmd_drills(a) -> int:
    import numpy as np
    conn = _connect(Path(a.db))
    rng = random.Random(a.seed)
    items = drill_items(conn)
    rng.shuffle(items)
    items = items[: a.n]
    classes = _classes()
    M = _load_matrix(classes)
    W = _removal_weights(classes)
    idx = {c: i for i, c in enumerate(classes)}
    cache = {}

    def hu(S):
        key = round(float(S) * 2) / 2
        if key not in cache:
            cache[key] = solve_hu_independent(float(key), M, W)
        return cache[key]
    import csv
    rmh = defaultdict(dict)
    with (ROOT / "knowledge" / "nash_btn_rangemyhand.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["table"] == "6max" and r["seat"] == "BTN" and int(r["players_behind"]) == 2:
                rmh[int(r["stack_bb"])][r["hand"]] = float(r["push_freq"])
    import yaml
    t3 = yaml.safe_load((ROOT / "knowledge" / "preflop_3max.yaml").read_text(encoding="utf-8"))
    open_list = _range_set(t3["spots"]["btn_open"]["blocks"][0]["range_raise"])
    r3_hi = _range_set(t3["guardrails"]["r3_call_vs_shove"]["bands"][0]["range"])
    r3_lo = _range_set(t3["guardrails"]["r3_call_vs_shove"]["bands"][1]["range"])
    from core.nash import sb_call_vs_btn_shove, bb_call_vs_btn_shove   # calls à 3 : pas de recalcul indépendant (point fixe à 3), comparé seulement
    out = []
    for it in items:
        q = it["question"]
        cls, S = q.get("hero_class"), float(q.get("eff_stack_bb") or 0)
        kind = it["kind"]
        base = kind
        if kind in ("transition", "unequal_stacks"):
            opts = set(q.get("options") or [])
            base = "btn_open" if "minraise" in opts else ({"SB": "hu_push", "BB": "hu_call", "BTN": "btn_push"}.get(q.get("position"), "hu_push"))
        engine = it["answer"]
        mixed = "@" in engine
        eng_action, eng_freq = (engine.split("@")[0], float(engine.split("@")[1])) if mixed else (engine, None)
        indep, note, frontier = None, "", False
        if base == "hu_push":
            push, call, evp, evc = hu(S)
            f = float(push[idx[cls]]); ev = float(evp[idx[cls]])
            indep = "shove" if f >= 0.5 else "fold"; note = f"push {f:.2f}, EV {ev:+.2f}"; frontier = abs(ev) < 0.3 or 0 < f < 1
        elif base == "hu_call":
            push, call, evp, evc = hu(S)
            f = float(call[idx[cls]]); ev = float(evc[idx[cls]])
            indep = "call" if f >= 0.5 else "fold"; note = f"call {f:.2f}, EV {ev:+.2f}"; frontier = abs(ev) < 0.3 or 0 < f < 1
        elif base == "btn_push":
            lo, hi = int(math.floor(S)), int(math.ceil(S))
            flo, fhi = rmh[max(1, min(25, lo))].get(cls, 0.0), rmh[max(1, min(25, hi))].get(cls, 0.0)
            f = flo if hi == lo else flo + (S - lo) * (fhi - flo)
            indep = "shove" if f >= 0.5 else "fold"; note = f"RMH {f:.2f}"; frontier = 0.2 <= f <= 0.8
        elif base == "btn_open":
            indep = "minraise" if cls in open_list else "fold"; note = "liste GTO Gecko 25 BB"
        elif base == "call_vs_shove_r3":
            vbb = float((q.get("stacks_bb") or {}).get("SB") or S)
            grid = r3_hi if vbb > 10 else (r3_lo if vbb >= 6 else None)
            if grid is None:
                push, call, evp, evc = hu(S)
                indep = "call" if call[idx[cls]] >= 0.5 else "fold"; note = "sous 6 BB : Nash"
            else:
                indep = "call" if cls in grid else "fold"; note = f"grille R3 ({'>10' if vbb > 10 else '6–10'} BB)"
        elif base == "call_vs_shove_nash":
            pos = q.get("position")
            if int(q.get("players") or 2) == 2:
                push, call, evp, evc = hu(S)
                f = float(call[idx[cls]]); indep = "call" if f >= 0.5 else "fold"; note = f"call Nash HU {f:.2f}"; frontier = 0 < f < 1 or abs(float(evc[idx[cls]])) < 0.3
            else:
                fn = sb_call_vs_btn_shove if pos == "SB" else bb_call_vs_btn_shove
                f = float(fn(cls, S)); indep = "call" if f >= 0.5 else "fold"; note = f"calls à 3 (moteur, non recalculé) {f:.2f}"; frontier = 0.2 <= f <= 0.8
        elif base == "iso_vs_limp":
            if S <= 10.5:
                push, call, evp, evc = hu(S)
                w = W[idx[cls]] / W[idx[cls]].sum()
                p_call = float((w * call).sum())
                eq = float((w * call * M[idx[cls]]).sum() / max(p_call, 1e-9))
                ev = (1 - p_call) * 2 + p_call * (eq * 2 * S - S)
                indep = "shove" if ev > 0 else "check"; note = f"tapis sur limp vs call Nash : EV {ev:+.2f}"; frontier = abs(ev) < 0.3
            else:
                eqr = float((W[idx[cls]] / W[idx[cls]].sum() * M[idx[cls]]).sum())
                ev_iso = 0.26 * 2 + 0.74 * (0.85 * eqr * 6 - 2)
                ev_chk = 0.85 * eqr * 2
                indep = "iso3" if ev_iso > ev_chk else "check"; note = f"iso {ev_iso:+.2f} vs check {ev_chk:+.2f} (formule du drill, équité vs main aléatoire {eqr:.2f})"
                frontier = abs(ev_iso - ev_chk) < 0.3
        ok = (indep == eng_action) if not mixed else (indep in (eng_action, [o for o in q.get("options", []) if o != eng_action][0] if len(q.get("options", [])) > 1 else eng_action))
        out.append({"item_id": it["item_id"], "kind": kind, "base": base, "hand": cls, "S": S, "engine": engine, "independent": indep, "ok": ok,
                    "frontier": frontier or mixed, "note": note})
    n = len(out)
    ok = sum(1 for o in out if o["ok"])
    bad = [o for o in out if not o["ok"] and not o["frontier"]]
    print(f"{ok}/{n} drills identiques ; hors frontière, désaccords : {len(bad)}")
    for o in bad:
        print("  ", o)
    if a.out:
        Path(a.out).write_text(json.dumps({"n": n, "ok": ok, "bad_non_frontier": bad, "rows": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if not bad else 1


# ----------------------------------------------------------------------------------------------------------------
# population : vérification des quiz
# ----------------------------------------------------------------------------------------------------------------
def cmd_population(a) -> int:
    conn = _connect(Path(a.db))
    rows = conn.execute("SELECT id, node_key, question_json, answer FROM training_items WHERE active = 1 AND source = 'population'").fetchall()
    bad = 0
    for r in rows:
        q = json.loads(r["question_json"])
        st = conn.execute("SELECT successes, trials FROM population_stats WHERE ABS(stake - ?) < 0.001 AND node_key = ? AND depth_band = ? AND villain_type = ? AND metric = ? AND window = 'cumul'",
                          (float(q["stake"]), r["node_key"], q["depth_band"], q["villain_type"], q["metric"])).fetchone()
        if not st:
            print("  ?", r["id"], "stat absente", q["metric"], r["node_key"])
            bad += 1
            continue
        p = st["successes"] / st["trials"]
        val = int(5 * round(p * 100 / 5))
        _, lo, hi = wilson(st["successes"], st["trials"])
        ok = (str(val) == str(r["answer"])) and int(st["trials"]) == int(q["n"]) and abs(q["measured_pct"] - p * 100) < 0.11 and [round(lo * 100), round(hi * 100)] == q["ci95_pct"]
        bad += 0 if ok else 1
        print(f"  {'OK' if ok else 'KO'} item {r['id']}: {q['metric']} {r['node_key']} {q['depth_band']} {q['villain_type']} : mesuré {p * 100:.1f} % (n = {int(st['trials'])}), réponse {r['answer']} (quiz : {q['measured_pct']} %, n = {q['n']}, IC {q['ci95_pct']})")
    print(f"{len(rows) - bad}/{len(rows)} quiz population exacts")
    return 0 if not bad else 1


# ----------------------------------------------------------------------------------------------------------------
# sessions : poids de service
# ----------------------------------------------------------------------------------------------------------------
def cmd_sessions(a) -> int:
    import os
    os.environ["SPINLAB_DB"] = str(Path(a.db))
    import api.main  # noqa: F401
    from api.routes_trainer import session
    conn = _connect(Path(a.db))
    fam = Counter()
    src = Counter()
    total = 0
    for seed in range(a.n):
        out = session(n=30, mode="normal", seed=seed, solid=1)
        for it in out["items"]:
            total += 1
            src[it.get("source")] += 1
            if it.get("source") == "mistake":
                sp = conn.execute("SELECT street, facing, hero_position, heads_up, players_in_hand FROM spots WHERE id = ?", (it.get("spot_id"),)).fetchone()
                fam[family_of(sp["street"], sp["facing"], sp["hero_position"], sp["heads_up"], sp["players_in_hand"]) if sp else "?"] += 1
            elif it.get("source") == "preflop":
                fam[DRILL_FAMILY.get((it.get("question") or {}).get("kind"), "drill")] += 1
            else:
                fam["quiz population"] += 1
    print(f"{a.n} séances, {total} items ; sources : {dict(src)}")
    for f, n in fam.most_common():
        print(f"  {n / total:6.1%}  {f}")
    return 0




# ----------------------------------------------------------------------------------------------------------------
# dossiers : vérification contradictoire des désaccords (situation + réponse du moteur avec EV et source + avis des juges)
# ----------------------------------------------------------------------------------------------------------------
def cmd_dossiers(a) -> int:
    cards = {c["id"]: c for c in json.loads(Path(a.cards).read_text(encoding="utf-8"))["cards"]}
    answers = {x["id"]: x for x in json.loads(Path(a.answers).read_text(encoding="utf-8"))["answers"]}
    rep = json.loads(Path(a.report).read_text(encoding="utf-8"))
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for r in rep.get("disagreements", []) + ([x for x in rep.get("pedagogy", [])] if a.include_pedagogy else []):
        cid = r["id"]
        ans = answers[cid]
        eng = {"answer": ans.get("engine_answer"), "amount_bb": ans.get("engine_amount_bb"),
               "options": [{k: o.get(k) for k in ("option", "ev_bb", "equity", "fold_equity_observed", "n_pop", "excluded", "size_bb", "source")} for o in ans.get("options", [])],
               "verdict": ans.get("verdict"), "explanation": ans.get("explanation"), "evidence": ((ans.get("verdict") or {}).get("evidence") or {}),
               "drill_kind": ans.get("drill_kind"), "source": ans.get("source"), "mixed_freq": ans.get("mixed_freq")}
        dossier = {"id": cid, "family": ans.get("family"), "status": r["status"], "situation": cards[cid]["text"], "engine": eng,
                   "judges": r.get("raw"), "judges_mapped": r.get("mapped"), "majority": r.get("majority")}
        (out_dir / f"{cid}.json").write_text(json.dumps(dossier, ensure_ascii=False, indent=1), encoding="utf-8")
        n += 1
    print(f"{n} dossiers écrits dans {out_dir}")
    return 0




# ----------------------------------------------------------------------------------------------------------------
# golden : constitution du jeu d'or (tests/golden/golden.json) à partir des réponses d'étalonnage / des jugements
# ----------------------------------------------------------------------------------------------------------------
DRILL_ACTIONS = {"shove": "shove", "fold": "fold", "call": "call", "limp": "limp", "check": "check", "minraise": "minraise", "iso3": "iso3"}


def _population_rows(conn, spot_id: int, stake: float) -> list:
    """Lignes de population_stats (cumul) du nœud du spot et de ses replis, pour rejouer dans les mêmes conditions."""
    row = conn.execute("SELECT node_key, depth_band FROM spots WHERE id = ?", (spot_id,)).fetchone()
    if not row:
        return []
    out = []
    for r in conn.execute("""SELECT node_key, depth_band, villain_type, metric, successes, trials FROM population_stats
                             WHERE ABS(stake - ?) < 0.001 AND window = 'cumul' AND node_key = ? AND metric NOT LIKE 'shown:%' AND metric NOT LIKE 'v_shown:%'""",
                          (stake, row["node_key"])):
        out.append([r["node_key"], r["depth_band"], r["villain_type"], r["metric"], round(r["successes"], 3), round(r["trials"], 3)])
    return out


def cmd_golden(a) -> int:
    from core.parser.serialize import hand_to_json
    from db.repository import load_hand
    conn = _connect(Path(a.db))
    answers = json.loads(Path(a.answers).read_text(encoding="utf-8"))["answers"]
    entries = []
    for x in answers:
        kind = x.get("calib_kind")
        if kind in ("hu_push", "hu_call", "btn_push"):
            acc = [DRILL_ACTIONS[o] for o in x["accepted"] if o in DRILL_ACTIONS]
            entries.append({"id": x["id"], "kind": "drill", "family": x["family"], "evidence": "calcule", "acceptable": acc, "confidence": 5,
                            "source": "étalonnage : " + x["proof"], "drill": {"kind": kind, "hand": x["hand"], "eff_stack_bb": x["S"]}})
        elif kind == "call3":
            entries.append({"id": x["id"], "kind": "drill", "family": x["family"], "evidence": "calcule", "acceptable": x["accepted"], "confidence": 5,
                            "source": "étalonnage : " + x["proof"],
                            "drill": {"kind": "call_vs_shove_nash", "hand": x["hand"], "eff_stack_bb": x["S"], "position": x["pos"], "players": 3, "reference": "nash", "villain_bb": x["S"]}})
        elif kind == "ref" and x.get("spot_id"):
            spot = conn.execute("SELECT s.*, t.stake FROM spots s JOIN tournaments t ON t.id = s.tournament_id WHERE s.id = ?", (x["spot_id"],)).fetchone()
            if not spot:
                continue
            hand = load_hand(conn, spot["hand_id"])
            vt = conn.execute("SELECT villain_type_used FROM verdicts WHERE spot_id = ?", (x["spot_id"],)).fetchone()
            ev = conn.execute("SELECT json_extract(slots_json, '$.evidence.level') FROM verdicts WHERE spot_id = ?", (x["spot_id"],)).fetchone()
            acc = [o for o in x["accepted"] if o != "bet"] + (["bet_small", "bet_medium"] if "bet" in x["accepted"] else [])
            entries.append({"id": x["id"], "kind": "real", "family": x["family"], "evidence": (ev[0] if ev else None) or "regle", "acceptable": acc,
                            "confidence": 4, "source": f"étalonnage ({x.get('label')}) : {x['proof']}", "stake": float(spot["stake"]),
                            "villain_type": (vt[0] if vt else None) or "rec", "action_ord": int(spot["action_ord"]), "hand": hand_to_json(hand),
                            "population": _population_rows(conn, x["spot_id"], float(spot["stake"]))})
    out = Path(a.out)
    existing = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"version": 1, "date": "2026-10-27", "entries": []}
    known = {e["id"] for e in existing.get("entries", [])}
    existing["entries"] += [e for e in entries if e["id"] not in known]
    existing["date"] = a.date or existing.get("date")
    out.write_text(json.dumps(existing, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(existing['entries'])} entrées dans {out} (+{len([e for e in entries if e['id'] not in known])})")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(ROOT / "data" / "spinlab.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample"); s.add_argument("--seed", type=int, default=1); s.add_argument("--per-family", type=int, default=30)
    s.add_argument("--drills", type=int, default=100); s.add_argument("--prefix", default="r1"); s.add_argument("--out", required=True); s.add_argument("--answers", required=True)
    c = sub.add_parser("calibration"); c.add_argument("--seed", type=int, default=1); c.add_argument("--out", required=True); c.add_argument("--answers", required=True)
    g = sub.add_parser("aggregate"); g.add_argument("--cards", required=True); g.add_argument("--answers", required=True); g.add_argument("--judgments", nargs="+", required=True); g.add_argument("--out", required=True)
    d = sub.add_parser("drills"); d.add_argument("--n", type=int, default=100); d.add_argument("--seed", type=int, default=1); d.add_argument("--out", default=None)
    sub.add_parser("nash")
    sub.add_parser("population")
    se = sub.add_parser("sessions"); se.add_argument("--n", type=int, default=20)
    do = sub.add_parser("dossiers"); do.add_argument("--cards", required=True); do.add_argument("--answers", required=True); do.add_argument("--report", required=True)
    do.add_argument("--out", required=True); do.add_argument("--include-pedagogy", action="store_true")
    go = sub.add_parser("golden"); go.add_argument("--answers", required=True); go.add_argument("--out", default=str(ROOT / "tests" / "golden" / "golden.json")); go.add_argument("--date", default=None)
    a = ap.parse_args(argv)
    return {"sample": cmd_sample, "calibration": cmd_calibration, "aggregate": cmd_aggregate, "drills": cmd_drills, "nash": cmd_nash,
            "population": cmd_population, "sessions": cmd_sessions, "dossiers": cmd_dossiers, "golden": cmd_golden}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())

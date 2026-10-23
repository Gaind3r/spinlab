"""Détecteurs de tilt (6.6) et respect des règles de séance (R8).

Deux blocs volontairement séparés :
- `tilt_report` : détecteurs **fondés sur la littérature** [SCIENCE] (Smith, Levere & Kurtzman 2009 ; Haaf et al. 2021 ;
  Eil & Lien 2014), le signal R9 et les proxies CEV × minute / tables / heure. Chaque détecteur porte son effectif et
  ne rend un verdict qu'à ≥ 100 occasions poolées ; seuls les écarts hors intervalle sont marqués « réel ».
- `r8_report` : les règles **personnelles** du joueur (`config/session.yaml`), note A/B/C par séance. Ce sont des règles
  personnelles, pas de la science, et elles sont affichées comme telles.

Tout est lu dans `spots` (colonnes `post_loss_window`, `session_minute`, `tables_open`, `after_midnight` déjà
remplies à l'import), `hands` (résultats, chance, tapis) et `tournaments`. Aucune IA : gabarits remplis de chiffres.
"""
from __future__ import annotations

import json
import math
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional, Sequence

import yaml

from core import CONFIG_DIR
from core.coach.sessions import PARIS, Session, build_sessions
from core.decision.rules import in_range, rules_cfg
from core.population.stats import wilson
from db import now_iso
from db.repository import parse_iso

MIN_POOLED = 100                      # occasions poolées pour rendre un verdict [SCIENCE]
MIN_GROUP = 30                        # en dessous : « peu fiable », jamais de verdict
SIGMA_CEV = 430.0                     # écart-type du CEV par partie (1.3)
SIGMA_NOTE = "avec σ ≈ 430 jetons par partie, le CEV d'une séance ne prouve rien (±270 à 10 parties, ±85 à 100)"
Z95 = 1.96

AGGRESSIVE_ACTIONS = ("bet", "raise", "minraise", "3bet", "iso", "shove", "checkraise", "donk")
VPIP_ACTIONS = ("call", "limp", "complete", "minraise", "raise", "3bet", "iso", "shove")
MINUTE_BANDS = ((0, 30, "0–30 min"), (30, 60, "30–60 min"), (60, 90, "60–90 min"), (90, 120, "90–120 min"), (120, 10 ** 6, "> 120 min"))
HOUR_BANDS = ((6, 12, "6 h–12 h"), (12, 18, "12 h–18 h"), (18, 24, "18 h–24 h"), (0, 6, "0 h–6 h"))

SOURCES = {
    "post_loss_window": "Smith, Levere & Kurtzman (2009), « Poker player behavior after big wins and big losses », Management Science 55(9) : après une grosse perte, les joueurs jouent plus de mains et plus agressivement",
    "post_loss_decision": "Haaf, Le Roux et al. (2021) : la qualité de la décision qui suit une main perdue se dégrade (fenêtre d'une main)",
    "session_state": "Eil & Lien (2014), « Staying ahead and getting even », Games and Economic Behavior 87 : en perte sur la séance, les joueurs prennent plus de risques et s'arrêtent moins ; en gain, ils s'arrêtent plus tôt",
    "r9": "bilan 9 [JOUEUR] : 0,45 tapis profonds hors liste / 100 mains en jeu normal (17/3 749), ≈ 2/100 le 15/10 au soir (11/563)",
    "proxies": "bilans 9 et 15 [JOUEUR] (CEV × tables, × durée, × heure) ; intervalles ±1,96 σ/√n, σ estimé sur les parties du groupe",
}


# ----------------------------------------------------------------------------------------------------------------
# utilitaires
# ----------------------------------------------------------------------------------------------------------------
def _fmt(x: Optional[float], d: int = 1, sign: bool = False) -> str:
    """Nombre en français (virgule) ; jamais « None »."""
    if x is None:
        return "—"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace(".", ",")


def _pct(p: Optional[float], d: int = 0) -> str:
    return "—" if p is None else f"{100 * p:.{d}f} %".replace(".", ",")


def two_prop_z(k1: float, n1: float, k2: float, n2: float) -> tuple[Optional[float], Optional[float]]:
    """(écart en points, z) entre deux proportions (test z à deux proportions, erreur-type poolée)."""
    if n1 <= 0 or n2 <= 0:
        return None, None
    p1, p2 = k1 / n1, k2 / n2
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)) if 0 < p < 1 else 0.0
    z = (p1 - p2) / se if se > 0 else (0.0 if p1 == p2 else math.inf)
    return round(100 * (p1 - p2), 1), round(z, 2)


def mean_ci(values: Sequence[float]) -> dict:
    """Moyenne, écart-type estimé, demi-largeur 95 % (±1,96 σ/√n), n."""
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "half": None, "ci95": None}
    m = sum(values) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1)) if n > 1 else 0.0
    half = Z95 * sd / math.sqrt(n) if n > 1 else None
    return {"n": n, "mean": round(m, 1), "sd": round(sd, 1), "half": None if half is None else round(half, 1),
            "ci95": None if half is None else [round(m - half, 1), round(m + half, 1)]}


def _prop(k: int, n: int) -> dict:
    p, lo, hi = wilson(k, n)
    return {"k": k, "n": n, "p": round(p, 4) if n else None, "ci95": [round(lo, 4), round(hi, 4)] if n else None}


def r9_rate(n_shoves: int, n_hands: int) -> float:
    """Tapis d'ouverture > 15 BB hors liste pour 100 mains : ratio brut arrondi à deux chiffres significatifs, comme
    le cahier des charges l'écrit (V11 : 11/563 → 2,0 ; 17/3 749 → 0,45)."""
    if n_hands <= 0 or n_shoves <= 0:
        return 0.0
    x = 100.0 * n_shoves / n_hands
    return round(x, 1 - int(math.floor(math.log10(x))))


@lru_cache(maxsize=1)
def session_cfg() -> dict:
    return yaml.safe_load((CONFIG_DIR / "session.yaml").read_text(encoding="utf-8"))


def _r9_cfg() -> dict:
    return rules_cfg()["rules"]["R9"]


def _scope(stake: Optional[float], since_iso: Optional[str], alias: str = "t") -> tuple[str, list]:
    conds = [f"{alias}.ignored = 0"]
    params: list = []
    if stake is not None:
        conds.append(f"ABS({alias}.stake - ?) < 0.001")
        params.append(stake)
    if since_iso:
        conds.append(f"{alias}.started_at >= ?")
        params.append(since_iso)
    return " AND ".join(conds), params


# ----------------------------------------------------------------------------------------------------------------
# chargement
# ----------------------------------------------------------------------------------------------------------------
def load_tournaments(conn: sqlite3.Connection, stake: Optional[float] = None, since_iso: Optional[str] = None) -> list[dict]:
    """Parties (hors `ignored`) avec CEV = Σ(hero_result_chips − luck_hero_called) des mains, dates en datetime UTC."""
    where, params = _scope(stake, since_iso)
    rows = conn.execute(f"""
        SELECT t.id, t.stake, t.started_at, t.ended_at, t.hero_result_eur, t.hero_place, t.hero_result_chips, t.excluded,
               t.hand_count,
               (SELECT SUM(h.hero_result_chips - h.luck_hero_called) FROM hands h WHERE h.tournament_id = t.id) AS cev,
               (SELECT COUNT(*) FROM hands h WHERE h.tournament_id = t.id) AS n_hands
        FROM tournaments t WHERE {where} ORDER BY t.started_at, t.id""", params).fetchall()
    out = []
    for r in rows:
        start = parse_iso(r["started_at"])
        end = parse_iso(r["ended_at"]) if r["ended_at"] else start
        out.append({"id": r["id"], "stake": r["stake"], "started_at": start, "ended_at": end,
                    "hero_result_eur": r["hero_result_eur"] or 0.0, "hero_place": r["hero_place"],
                    "won": r["hero_place"] == 1, "counted": not r["excluded"], "cev": float(r["cev"] or 0.0),
                    "n_hands": int(r["n_hands"] or 0)})
    return out


def _load_spots(conn: sqlite3.Connection, stake: Optional[float], since_iso: Optional[str]) -> list[sqlite3.Row]:
    where, params = _scope(stake, since_iso)
    return conn.execute(f"""
        SELECT s.id, s.hand_id, s.tournament_id, s.action_ord, s.street, s.facing, s.action_taken, s.eff_stack_bb,
               s.hero_hand_class, s.post_loss_window, s.session_minute, s.tables_open, s.after_midnight, s.hero_position,
               v.verdict, v.delta_ev_bb, h.idx, h.level_bb, h.hero_result_chips
        FROM spots s JOIN tournaments t ON t.id = s.tournament_id JOIN hands h ON h.id = s.hand_id
        LEFT JOIN verdicts v ON v.spot_id = s.id
        WHERE {where} ORDER BY s.tournament_id, h.idx, s.action_ord""", params).fetchall()


def _load_hands(conn: sqlite3.Connection, stake: Optional[float], since_iso: Optional[str]) -> list[sqlite3.Row]:
    where, params = _scope(stake, since_iso)
    return conn.execute(f"""
        SELECT h.id, h.tournament_id, h.idx, h.level_bb, h.hero_result_chips, h.played_at, h.allin, h.allin_equity, h.allin_won
        FROM hands h JOIN tournaments t ON t.id = h.tournament_id WHERE {where} ORDER BY h.tournament_id, h.idx""", params).fetchall()


def _sessions_of(tournaments: list[dict]) -> tuple[list[Session], dict[int, int]]:
    sessions = build_sessions(tournaments) if tournaments else []
    index = {tid: i for i, s in enumerate(sessions) for tid in s.tournament_ids}
    return sessions, index


# ----------------------------------------------------------------------------------------------------------------
# (a) fenêtre des 12 mains après une main perdue ≥ 20 BB
# ----------------------------------------------------------------------------------------------------------------
def _verdict_block(n_pooled: int, significant: Optional[bool], real_text: str, none_text: str, label: str = "",
                   detail: str = "") -> dict:
    if n_pooled < MIN_POOLED:
        txt = f"{label + ' : ' if label else ''}pas de verdict ({n_pooled} occasion(s) poolée(s) < {MIN_POOLED})"
        return {"status": "pas de verdict", "text": txt + (f" — {detail}" if detail else "")}
    if significant:
        return {"status": "réel", "text": real_text}
    return {"status": "rien à signaler", "text": none_text}


def post_loss_window_report(spots: Sequence[sqlite3.Row]) -> dict:
    """VPIP (par main), agression (part de bet/raise parmi les actions volontaires), taux de tapis d'ouverture :
    fenêtre post-perte vs reste, écart en points, test z à deux proportions, n des deux côtés."""
    hands_in: dict[str, bool] = {}
    hands_out: dict[str, bool] = {}
    counts = {"in": {"aggr": [0, 0], "open_shove": [0, 0]}, "out": {"aggr": [0, 0], "open_shove": [0, 0]}}
    for s in spots:
        grp = "in" if s["post_loss_window"] else "out"
        d = counts[grp]
        d["aggr"][1] += 1
        d["aggr"][0] += 1 if s["action_taken"] in AGGRESSIVE_ACTIONS else 0
        if s["street"] == "preflop":
            book = hands_in if grp == "in" else hands_out
            book[s["hand_id"]] = book.get(s["hand_id"], False) or (s["action_taken"] in VPIP_ACTIONS)
            if s["facing"] in ("nothing", "limp"):
                d["open_shove"][1] += 1
                d["open_shove"][0] += 1 if s["action_taken"] == "shove" else 0
    metrics = {}
    for key, label in (("vpip", "VPIP"), ("aggression", "agression (bet/raise parmi les actions volontaires)"),
                       ("open_shove", "taux de tapis d'ouverture")):
        if key == "vpip":
            k1, n1 = sum(hands_in.values()), len(hands_in)
            k2, n2 = sum(hands_out.values()), len(hands_out)
        else:
            ck = "aggr" if key == "aggression" else "open_shove"
            k1, n1 = counts["in"][ck]
            k2, n2 = counts["out"][ck]
        diff, z = two_prop_z(k1, n1, k2, n2)
        sig = z is not None and abs(z) > Z95
        m = {"label": label, "window": _prop(k1, n1), "base": _prop(k2, n2), "diff_points": diff, "z": z,
             "significant": bool(sig) if diff is not None else None}
        m["verdict"] = _verdict_block(
            n1, sig,
            f"{label} : {_pct(m['window']['p'])} dans la fenêtre (n = {n1}) contre {_pct(m['base']['p'])} hors fenêtre (n = {n2}) : "
            f"écart {_fmt(diff, 1, True)} points, z = {_fmt(z, 2)} — écart réel",
            f"{label} : {_pct(m['window']['p'])} dans la fenêtre (n = {n1}) contre {_pct(m['base']['p'])} hors fenêtre (n = {n2}) : "
            f"écart {_fmt(diff, 1, True)} points, z = {_fmt(z, 2)} — dans l'intervalle",
            label=label,
            detail=f"{_pct(m['window']['p'])} dans la fenêtre (n = {n1}) contre {_pct(m['base']['p'])} hors fenêtre (n = {n2})" if n1 else "aucune occasion")
        metrics[key] = m
    n_in = counts["in"]["aggr"][1]
    return {"label": "[SCIENCE] fenêtre des 12 mains après une main perdue ≥ 20 BB", "source": SOURCES["post_loss_window"],
            "n_window_spots": n_in, "n_window_hands": len(hands_in), "n_base_spots": counts["out"]["aggr"][1],
            "n_base_hands": len(hands_out), "metrics": metrics,
            "verdict_possible": n_in >= MIN_POOLED,
            "texts": [m["verdict"]["text"] for m in metrics.values()]}


# ----------------------------------------------------------------------------------------------------------------
# (b) décision suivant une main perdue > 1 BB
# ----------------------------------------------------------------------------------------------------------------
def post_loss_decision_report(spots: Sequence[sqlite3.Row], hands: Sequence[sqlite3.Row]) -> dict:
    """Première décision de la main qui suit une main perdue > 1 BB (même partie) vs première décision des autres
    mains : part d'erreurs (`mistake`) et delta_ev moyen, avec n des deux côtés."""
    result_bb = {(h["tournament_id"], h["idx"]): (h["hero_result_chips"] / h["level_bb"] if h["level_bb"] else 0.0) for h in hands}
    first: dict[str, sqlite3.Row] = {}
    for s in spots:
        if s["hand_id"] not in first:          # spots triés par (tournoi, idx, action_ord)
            first[s["hand_id"]] = s
    groups = {"after_loss": [], "other": []}
    for s in first.values():
        prev = result_bb.get((s["tournament_id"], s["idx"] - 1))
        key = "after_loss" if (prev is not None and prev < -1.0) else "other"
        groups[key].append(s)

    def stats(rows):
        with_v = [r for r in rows if r["verdict"] is not None]
        k = sum(1 for r in with_v if r["verdict"] == "mistake")
        dev = [float(r["delta_ev_bb"] or 0.0) for r in with_v]
        return {"n": len(with_v), "mistakes": _prop(k, len(with_v)), "delta_ev": mean_ci(dev) if dev else mean_ci([])}

    a, b = stats(groups["after_loss"]), stats(groups["other"])
    diff, z = two_prop_z(a["mistakes"]["k"], a["n"], b["mistakes"]["k"], b["n"])
    sig = z is not None and abs(z) > Z95
    dev_diff = None
    dev_sig = None
    if a["delta_ev"]["mean"] is not None and b["delta_ev"]["mean"] is not None and a["n"] > 1 and b["n"] > 1:
        dev_diff = round(a["delta_ev"]["mean"] - b["delta_ev"]["mean"], 3)
        se = math.sqrt((a["delta_ev"]["sd"] ** 2) / a["n"] + (b["delta_ev"]["sd"] ** 2) / b["n"])
        dev_sig = se > 0 and abs(dev_diff) > Z95 * se
    body = (f"{_pct(a['mistakes']['p'])} d'erreurs (n = {a['n']}) contre {_pct(b['mistakes']['p'])} (n = {b['n']}), "
            f"écart {_fmt(diff, 1, True)} points, z = {_fmt(z, 2)} ; delta_ev moyen {_fmt(a['delta_ev']['mean'], 2)} BB "
            f"contre {_fmt(b['delta_ev']['mean'], 2)} BB")
    verdict = _verdict_block(a["n"], bool(sig or dev_sig), f"après une main perdue > 1 BB : {body} — écart réel",
                             f"après une main perdue > 1 BB : {body} — dans l'intervalle",
                             label="décision après une main perdue > 1 BB", detail=body)
    return {"label": "[SCIENCE] décision suivant une main perdue > 1 BB", "source": SOURCES["post_loss_decision"],
            "after_loss": a, "other": b, "mistake_diff_points": diff, "z": z, "delta_ev_diff_bb": dev_diff,
            "delta_ev_significant": None if dev_sig is None else bool(dev_sig), "verdict": verdict,
            "verdict_possible": a["n"] >= MIN_POOLED, "texts": [verdict["text"]]}


# ----------------------------------------------------------------------------------------------------------------
# (c) état de séance en perte vs en gain ; arrêt après un gain / une perte
# ----------------------------------------------------------------------------------------------------------------
def session_state_report(tournaments: list[dict], sessions: list[Session]) -> dict:
    by_id = {t["id"]: t for t in tournaments}
    groups = {"en perte": [], "à zéro": [], "en gain": []}
    last_games = []
    for s in sessions:
        cum = 0.0
        ordered = sorted(s.tournament_ids, key=lambda i: (by_id[i]["started_at"], i))
        for tid in ordered:
            t = by_id[tid]
            if t["counted"]:
                key = "en perte" if cum < -1e-9 else ("en gain" if cum > 1e-9 else "à zéro")
                groups[key].append(t["cev"])
            cum += t["hero_result_eur"]
        last = by_id[ordered[-1]]
        if last["counted"] and last["hero_place"] is not None:
            last_games.append(last)
    stats = {k: mean_ci(v) for k, v in groups.items()}
    loss, gain = stats["en perte"], stats["en gain"]
    diff = sig = None
    if loss["mean"] is not None and gain["mean"] is not None and loss["n"] > 1 and gain["n"] > 1:
        diff = round(loss["mean"] - gain["mean"], 1)
        se = math.sqrt(loss["sd"] ** 2 / loss["n"] + gain["sd"] ** 2 / gain["n"])
        sig = se > 0 and abs(diff) > Z95 * se
    pooled = loss["n"] + gain["n"]
    both_ok = loss["n"] >= MIN_GROUP and gain["n"] >= MIN_GROUP
    state_body = (f"CEV {_fmt(loss['mean'], 0, True)} en perte sur la séance (n = {loss['n']}) contre {_fmt(gain['mean'], 0, True)} "
                  f"en gain (n = {gain['n']})")
    verdict = _verdict_block(
        pooled if both_ok else min(pooled, MIN_POOLED - 1), bool(sig),
        f"{state_body} : écart {_fmt(diff, 0, True)} jetons/partie hors intervalle — réel",
        f"{state_body} : écart {_fmt(diff, 0, True)} jetons/partie dans l'intervalle (±{_fmt(loss['half'], 0)} / ±{_fmt(gain['half'], 0)})",
        label="état de séance", detail=state_body)
    if not both_ok and pooled >= MIN_POOLED:
        verdict = {"status": "pas de verdict", "text": f"état de séance : pas de verdict, un des deux groupes a moins de {MIN_GROUP} parties "
                                                        f"({state_body})"}
    # arrêt après un gain / une perte
    n_stop = len(last_games)
    stop_win = sum(1 for t in last_games if t["won"])
    counted = [t for t in tournaments if t["counted"] and t["hero_place"] is not None]
    base_wins = sum(1 for t in counted if t["won"])
    stop = _prop(stop_win, n_stop)
    base = _prop(base_wins, len(counted))
    s_diff, s_z = two_prop_z(stop_win, n_stop, base_wins, len(counted))
    s_sig = s_z is not None and abs(s_z) > Z95
    stop_body = (f"dernière partie de la séance gagnée {_pct(stop['p'])} du temps (n = {n_stop} séances) contre {_pct(base['p'])} "
                 f"de victoires en général (n = {len(counted)}) : écart {_fmt(s_diff, 1, True)} points, z = {_fmt(s_z, 2)}")
    stop_verdict = _verdict_block(
        n_stop, s_sig,
        f"{stop_body} — réel ({'arrêt après un gain' if (s_diff or 0) > 0 else 'arrêt après une perte'} plus fréquent que le hasard)",
        f"{stop_body} — dans l'intervalle", label="arrêt après un gain / une perte", detail=stop_body)
    return {"label": "[SCIENCE] état de séance en perte vs en gain", "source": SOURCES["session_state"],
            "cev_by_state": stats, "loss_minus_gain": diff, "significant": None if sig is None else bool(sig),
            "verdict": verdict, "verdict_possible": both_ok and pooled >= MIN_POOLED,
            "stop": {"sessions": n_stop, "after_win": stop, "after_loss": _prop(n_stop - stop_win, n_stop), "base_win_rate": base,
                     "diff_points": s_diff, "z": s_z, "verdict": stop_verdict},
            "texts": [verdict["text"], stop_verdict["text"]]}


# ----------------------------------------------------------------------------------------------------------------
# (d) R9 : tapis d'ouverture > 15 BB hors liste
# ----------------------------------------------------------------------------------------------------------------
def is_r9_shove(street: str, facing: str, action_taken: str, eff_stack_bb: float, cls169: Optional[str],
                allowed: Optional[str] = None) -> bool:
    if street != "preflop" or facing not in ("nothing", "limp") or action_taken != "shove" or (eff_stack_bb or 0) <= 15:
        return False
    if not cls169:
        return False
    return not in_range(cls169, allowed or _r9_cfg()["allowed"])


def r9_report(conn: sqlite3.Connection, spots: Sequence[sqlite3.Row], tournaments: list[dict], sessions: list[Session],
              sess_index: dict[int, int]) -> dict:
    cfg = _r9_cfg()
    allowed = cfg["allowed"]
    normal, tilt = float(cfg["normal_rate_per_100"]), float(cfg["tilt_rate_per_100"])
    hands_by_t = {t["id"]: t["n_hands"] for t in tournaments}
    shoves_by_t: dict[int, int] = defaultdict(int)
    examples = []
    for s in spots:
        if is_r9_shove(s["street"], s["facing"], s["action_taken"], s["eff_stack_bb"], s["hero_hand_class"], allowed):
            shoves_by_t[s["tournament_id"]] += 1
            if len(examples) < 20:
                examples.append({"hand_id": s["hand_id"], "spot_id": s["id"], "hand": s["hero_hand_class"], "eff_bb": s["eff_stack_bb"]})
    n_shoves = sum(shoves_by_t.values())
    n_hands = sum(hands_by_t.values())
    rate = r9_rate(n_shoves, n_hands)
    per_session = []
    for i, s in enumerate(sessions):
        sh = sum(shoves_by_t.get(tid, 0) for tid in s.tournament_ids)
        hd = sum(hands_by_t.get(tid, 0) for tid in s.tournament_ids)
        r = r9_rate(sh, hd)
        per_session.append({"date": s.date_paris, "start_at": s.start.isoformat(), "shoves": sh, "hands": hd, "rate_per_100": r,
                            "signal": bool(hd >= MIN_POOLED and r >= tilt), "reliable": hd >= MIN_POOLED})
    # base : toute la base, toutes limites, toutes dates
    base_row = conn.execute("""
        SELECT s.street, s.facing, s.action_taken, s.eff_stack_bb, s.hero_hand_class FROM spots s
        WHERE s.street = 'preflop' AND s.facing IN ('nothing', 'limp') AND s.action_taken = 'shove' AND s.eff_stack_bb > 15""").fetchall()
    base_shoves = sum(1 for r in base_row if is_r9_shove(r["street"], r["facing"], r["action_taken"], r["eff_stack_bb"], r["hero_hand_class"], allowed))
    base_hands = conn.execute("SELECT COUNT(*) FROM hands h JOIN tournaments t ON t.id = h.tournament_id WHERE t.ignored = 0").fetchone()[0]
    base_rate = r9_rate(base_shoves, base_hands)
    flagged = [p for p in per_session if p["signal"]]
    status = "signal" if (n_hands >= MIN_POOLED and rate >= tilt) else ("normal" if n_hands >= MIN_POOLED else "effectif insuffisant")
    text = (f"R9 : {n_shoves} tapis d'ouverture > 15 BB hors liste ({allowed}) sur {n_hands} mains = {_fmt(rate, 2)} / 100 "
            f"(normal {_fmt(normal, 2)}, tilt {_fmt(tilt, 1)}) — {status} ; base complète {_fmt(base_rate, 2)} / 100 "
            f"({base_shoves} / {base_hands}) ; {len(flagged)} séance(s) ≥ {_fmt(tilt, 1)} / 100 sur ≥ {MIN_POOLED} mains")
    return {"label": "R9 : taux de tapis d'ouverture > 15 BB hors liste pour 100 mains (signal de tilt, bilan 9)",
            "source": SOURCES["r9"], "allowed": allowed, "normal_rate_per_100": normal, "tilt_rate_per_100": tilt,
            "overall": {"n_shoves": n_shoves, "n_hands": n_hands, "rate_per_100": rate, "status": status},
            "base": {"n_shoves": base_shoves, "n_hands": base_hands, "rate_per_100": base_rate},
            "per_session": per_session, "flagged_sessions": flagged, "examples": examples, "texts": [text]}


# ----------------------------------------------------------------------------------------------------------------
# (e) proxies : CEV par minute de séance, par nombre de tables, par heure de Paris
# ----------------------------------------------------------------------------------------------------------------
def _band(value: float, bands) -> str:
    for lo, hi, label in bands:
        if lo <= value < hi:
            return label
    return bands[-1][2]


def _bucket_table(buckets: dict[str, list[float]], order: Sequence[str], overall_mean: Optional[float]) -> list[dict]:
    out = []
    for label in order:
        vals = buckets.get(label, [])
        st = mean_ci(vals)
        real = False
        if st["ci95"] is not None and overall_mean is not None and st["n"] >= 10:
            real = not (st["ci95"][0] <= overall_mean <= st["ci95"][1])
        d = {"bucket": label, **st, "real": bool(real)}
        if st["n"] == 0:
            d["text"] = f"{label} : aucune partie"
        elif st["half"] is None:
            d["text"] = f"{label} : CEV {_fmt(st['mean'], 0, True)} (n = {st['n']}, pas d'intervalle)"
        else:
            d["text"] = (f"{label} : CEV {_fmt(st['mean'], 0, True)} ±{_fmt(st['half'], 0)} (n = {st['n']})"
                         + (" — écart réel" if real else " — dans l'intervalle"))
        out.append(d)
    return out


def proxies_report(tournaments: list[dict], sessions: list[Session], sess_index: dict[int, int],
                   tables_by_t: dict[int, int]) -> dict:
    counted = [t for t in tournaments if t["counted"]]
    overall = mean_ci([t["cev"] for t in counted])
    by_minute: dict[str, list[float]] = defaultdict(list)
    by_tables: dict[str, list[float]] = defaultdict(list)
    by_hour: dict[str, list[float]] = defaultdict(list)
    for t in counted:
        s = sessions[sess_index[t["id"]]] if t["id"] in sess_index else None
        minute = (t["started_at"] - s.start).total_seconds() / 60 if s else 0.0
        by_minute[_band(minute, MINUTE_BANDS)].append(t["cev"])
        nt = tables_by_t.get(t["id"], 1) or 1
        by_tables["1" if nt <= 1 else ("2" if nt == 2 else "3–4")].append(t["cev"])
        by_hour[_band(t["started_at"].astimezone(PARIS).hour, HOUR_BANDS)].append(t["cev"])
    minute_rows = _bucket_table(by_minute, [b[2] for b in MINUTE_BANDS], overall["mean"])
    tables_rows = _bucket_table(by_tables, ["1", "2", "3–4"], overall["mean"])
    hour_rows = _bucket_table(by_hour, [b[2] for b in HOUR_BANDS], overall["mean"])
    for r in tables_rows:
        r["bucket"] = f"{r['bucket']} table(s)"
        r["text"] = f"{r['bucket']} : " + r["text"].split(" : ", 1)[1]
    real = [r for r in minute_rows + tables_rows + hour_rows if r["real"]]
    return {"label": "proxies : CEV par minute de séance, par nombre de tables, par heure de Paris (±1,96 σ/√n, σ estimé)",
            "source": SOURCES["proxies"], "overall": overall, "session_minute": minute_rows, "tables": tables_rows,
            "hour": hour_rows, "real_gaps": [r["text"] for r in real], "sigma_note": SIGMA_NOTE,
            "texts": ([f"CEV moyen {_fmt(overall['mean'], 0, True)} ±{_fmt(overall['half'], 0)} (n = {overall['n']}) ; "
                       f"seuls les écarts hors intervalle sont marqués « réel »"] + [r["text"] for r in real]
                      + ([] if real else ["aucun écart hors intervalle"]) + [SIGMA_NOTE])}


# ----------------------------------------------------------------------------------------------------------------
# rapport complet
# ----------------------------------------------------------------------------------------------------------------
def tilt_report(conn: sqlite3.Connection, stake: Optional[float] = None, since_iso: Optional[str] = None) -> dict:
    """Détecteurs de tilt [SCIENCE] + R9 + proxies, séparés des règles personnelles (voir `r8_report`)."""
    tournaments = load_tournaments(conn, stake, since_iso)
    spots = _load_spots(conn, stake, since_iso)
    hands = _load_hands(conn, stake, since_iso)
    sessions, sess_index = _sessions_of(tournaments)
    tables_by_t: dict[int, int] = defaultdict(int)
    for s in spots:
        if s["tables_open"]:
            tables_by_t[s["tournament_id"]] = max(tables_by_t[s["tournament_id"]], int(s["tables_open"]))
    rep = {
        "label": "[SCIENCE] détecteurs de tilt fondés sur la littérature — affichés à part des règles personnelles (R8)",
        "min_pooled": MIN_POOLED,
        "sigma_note": SIGMA_NOTE,
        "scope": {"stake": stake, "since": since_iso, "games": sum(1 for t in tournaments if t["counted"]),
                  "hands": len(hands), "spots": len(spots), "sessions": len(sessions)},
        "post_loss_window": post_loss_window_report(spots),
        "post_loss_decision": post_loss_decision_report(spots, hands),
        "session_state": session_state_report(tournaments, sessions),
        "r9": r9_report(conn, spots, tournaments, sessions, sess_index),
        "proxies": proxies_report(tournaments, sessions, sess_index, tables_by_t),
        "computed_at": now_iso(),
    }
    texts = []
    for key in ("post_loss_window", "post_loss_decision", "session_state", "r9", "proxies"):
        texts.append(f"— {rep[key]['label']}")
        texts.extend(rep[key]["texts"])
    rep["texts"] = texts
    return rep


def tilt_summary(rep: dict) -> list[str]:
    """Résumé court pour le rapport hebdomadaire : un verdict par détecteur."""
    out = []
    plw = rep["post_loss_window"]
    for m in plw["metrics"].values():
        out.append(m["verdict"]["text"])
    out.append(rep["post_loss_decision"]["verdict"]["text"])
    out.append(rep["session_state"]["verdict"]["text"])
    out.append(rep["session_state"]["stop"]["verdict"]["text"])
    out.extend(rep["r9"]["texts"])
    out.extend(rep["proxies"]["real_gaps"] or ["proxies : aucun écart hors intervalle"])
    out.append(rep["sigma_note"])
    return out


# ================================================================================================================
# R8 — règles personnelles de séance (pas de la science)
# ================================================================================================================
R8_LABEL = "[COACH] règles personnelles de séance (R8) : règles personnelles, pas de la science"
RULES_FR = {
    "tables": "plus de {max} tables",
    "duration": "séance de plus de {max} min",
    "after_midnight": "partie(s) commencée(s) après minuit (heure de Paris)",
    "daily_loss": "perte du jour au-delà de {cap} €",
    "cooler_pause": "pas de pause de {pause} min après deux éliminations sur coolers en < {win} min",
}


def _cooler_bustouts(hands: Sequence[sqlite3.Row], tournaments: list[dict], equity_min: float = 0.60) -> dict[int, datetime]:
    """Parties perdues sur une élimination à tapis avec équité ≥ 60 % (`allin_equity`, `allin_won = 0`) : id → heure."""
    last_hand: dict[int, sqlite3.Row] = {}
    for h in hands:
        cur = last_hand.get(h["tournament_id"])
        if cur is None or h["idx"] > cur["idx"]:
            last_hand[h["tournament_id"]] = h
    out = {}
    for t in tournaments:
        if t["won"] or not t["counted"]:
            continue
        h = last_hand.get(t["id"])
        if h is None or not h["allin"] or h["allin_equity"] is None or h["allin_won"] is None:
            continue
        if h["allin_equity"] >= equity_min and h["allin_won"] == 0:
            out[t["id"]] = parse_iso(h["played_at"])
    return out


def r8_report(conn: sqlite3.Connection, since_iso: Optional[str] = None, stake: Optional[float] = None) -> dict:
    """Infractions R8 par séance après import, note A/B/C (A = aucune, B = une règle enfreinte, C = deux ou plus)."""
    cfg = session_cfg()
    rules = cfg["rules"]
    tmax, dmax = int(rules["tables_max"]), int(rules["duration_max_min"])
    cap = float(rules["daily_loss_cap_eur"])
    pause, win = int(rules["pause_after_two_cooler_bustouts_min"]), int(rules["cooler_window_min"])
    tournaments = load_tournaments(conn, stake, since_iso)
    spots = _load_spots(conn, stake, since_iso)
    hands = _load_hands(conn, stake, since_iso)
    sessions, sess_index = _sessions_of(tournaments)
    by_id = {t["id"]: t for t in tournaments}
    coolers = _cooler_bustouts(hands, tournaments)
    allowed = _r9_cfg()["allowed"]
    # signaux par séance (lecture seule des détecteurs : R9, fenêtre post-perte)
    r9_by_t: dict[int, int] = defaultdict(int)
    plw_by_t: dict[int, int] = defaultdict(int)
    for s in spots:
        if is_r9_shove(s["street"], s["facing"], s["action_taken"], s["eff_stack_bb"], s["hero_hand_class"], allowed):
            r9_by_t[s["tournament_id"]] += 1
        if s["post_loss_window"]:
            plw_by_t[s["tournament_id"]] += 1
    # perte du jour (date de Paris), parties comptées, ordre chronologique : la séance qui continue après le plafond est en infraction
    day_cum: dict[str, float] = defaultdict(float)
    breached_sessions: dict[int, float] = {}
    for t in sorted(tournaments, key=lambda x: (x["started_at"], x["id"])):
        if not t["counted"]:
            continue
        day = t["started_at"].astimezone(PARIS).strftime("%Y-%m-%d")
        if day_cum[day] < -cap and t["id"] in sess_index:
            breached_sessions.setdefault(sess_index[t["id"]], day_cum[day])
        day_cum[day] += t["hero_result_eur"]
    out_sessions = []
    grades = {"A": 0, "B": 0, "C": 0}
    by_rule: dict[str, int] = defaultdict(int)
    for i, s in enumerate(sessions):
        ordered = sorted(s.tournament_ids, key=lambda x: (by_id[x]["started_at"], x))
        infractions = []
        if s.tables_max > tmax:
            infractions.append({"rule": "tables", "text": RULES_FR["tables"].format(max=tmax) + f" ({s.tables_max} tables ouvertes)"})
        if s.duration_min > dmax:
            infractions.append({"rule": "duration", "text": RULES_FR["duration"].format(max=dmax) + f" ({s.duration_min} min)"})
        late = [tid for tid in ordered if 0 <= by_id[tid]["started_at"].astimezone(PARIS).hour < 6]
        if late:
            infractions.append({"rule": "after_midnight", "text": f"{len(late)} " + RULES_FR["after_midnight"]})
        day = s.date_paris
        day_total = day_cum.get(day, 0.0)
        if i in breached_sessions:
            infractions.append({"rule": "daily_loss", "text": RULES_FR["daily_loss"].format(cap=_fmt(cap, 0))
                                + f" : {_fmt(breached_sessions[i], 2)} € déjà perdus ce jour avant de relancer une partie"})
        # deux éliminations sur coolers en < 10 min puis reprise sans pause
        cool_times = sorted(coolers[tid] for tid in ordered if tid in coolers)
        cooler_hit = None
        for a, b in zip(cool_times, cool_times[1:]):
            if (b - a) <= timedelta(minutes=win):
                nxt = [by_id[tid]["started_at"] for tid in ordered if by_id[tid]["started_at"] > b]
                if nxt and (min(nxt) - b) < timedelta(minutes=pause):
                    cooler_hit = {"first": a.isoformat(), "second": b.isoformat(), "resumed_after_min": round((min(nxt) - b).total_seconds() / 60, 1)}
                    break
        if cooler_hit:
            infractions.append({"rule": "cooler_pause", "text": RULES_FR["cooler_pause"].format(pause=pause, win=win)
                                + f" (reprise {_fmt(cooler_hit['resumed_after_min'], 1)} min après la seconde)", **cooler_hit})
        rules_hit = sorted({x["rule"] for x in infractions})
        grade = "A" if not rules_hit else ("B" if len(rules_hit) == 1 else "C")
        grades[grade] += 1
        for r in rules_hit:
            by_rule[r] += 1
        n_hands = sum(by_id[tid]["n_hands"] for tid in ordered)
        r9_sh = sum(r9_by_t.get(tid, 0) for tid in ordered)
        counted_games = [by_id[tid] for tid in ordered if by_id[tid]["counted"]]
        cev_total = sum(t["cev"] for t in counted_games)
        signals = {"r9_shoves": r9_sh, "hands": n_hands, "r9_rate_per_100": r9_rate(r9_sh, n_hands),
                   "post_loss_window_spots": sum(plw_by_t.get(tid, 0) for tid in ordered),
                   "cooler_bustouts": len(cool_times), "cev_total": round(cev_total, 1),
                   "cev_per_game": round(cev_total / len(counted_games), 1) if counted_games else None,
                   "note": SIGMA_NOTE}
        out_sessions.append({
            "index": i, "date": day, "start_at": s.start.isoformat(), "end_at": s.end.isoformat(),
            "start_paris": s.start.astimezone(PARIS).strftime("%d/%m %Hh%M"), "end_paris": s.end.astimezone(PARIS).strftime("%d/%m %Hh%M"),
            "duration_min": s.duration_min, "tables_max": s.tables_max, "games": s.games, "counted_games": len(counted_games),
            "result_eur": round(sum(t["hero_result_eur"] for t in counted_games), 2), "cev": round(cev_total, 1),
            "day_result_eur": round(day_total, 2), "after_midnight_games": len(late), "infractions": infractions,
            "rules_hit": rules_hit, "grade": grade, "tilt_signals": signals, "tournament_ids": ordered,
            "text": f"{s.start.astimezone(PARIS).strftime('%d/%m %Hh%M')} → {s.end.astimezone(PARIS).strftime('%Hh%M')} : {s.games} parties, "
                    f"{s.tables_max} table(s), {s.duration_min} min, {_fmt(sum(t['hero_result_eur'] for t in counted_games), 2, True)} €, "
                    f"CEV {_fmt(cev_total, 0, True)} — note {grade}"
                    + (" : " + " ; ".join(x["text"] for x in infractions) if infractions else " : aucune infraction"),
        })
    n = len(out_sessions)
    summary = {"sessions": n, "grades": grades, "infractions_by_rule": dict(by_rule),
               "share_A": round(grades["A"] / n, 3) if n else None,
               "not_measurable": ["pas fatigué", "pause au premier signe de tilt"]}
    texts = [R8_LABEL,
             f"{n} séance(s) : {grades['A']} A, {grades['B']} B, {grades['C']} C"
             + (f" ({_pct(summary['share_A'])} sans infraction)" if n else ""),
             "règles non mesurables dans les historiques : « pas fatigué », « pause au premier signe de tilt »"]
    for rule, k in sorted(by_rule.items(), key=lambda kv: -kv[1]):
        texts.append(f"{k} séance(s) : " + RULES_FR[rule].format(max=tmax if rule == "tables" else dmax, cap=_fmt(cap, 0), pause=pause, win=win))
    return {"label": R8_LABEL, "config": {"rules": rules, "version": cfg.get("version"), "date": str(cfg.get("date")), "source": cfg.get("source")},
            "scope": {"since": since_iso, "stake": stake, "games": len(tournaments)}, "sessions": out_sessions, "summary": summary,
            "texts": texts, "computed_at": now_iso()}


def store_sessions(conn: sqlite3.Connection, report: dict) -> int:
    """Écrit les séances du rapport R8 dans `sessions` (clé : `start_at`) ; conserve `note` et `mental_json`."""
    n = 0
    with conn:
        for s in report["sessions"]:
            row = conn.execute("SELECT id FROM sessions WHERE start_at = ?", (s["start_at"],)).fetchone()
            rules_json = json.dumps({"infractions": s["infractions"], "rules_hit": s["rules_hit"], "label": R8_LABEL,
                                     "duration_min": s["duration_min"], "after_midnight_games": s["after_midnight_games"],
                                     "day_result_eur": s["day_result_eur"]}, ensure_ascii=False)
            signals = json.dumps(s["tilt_signals"], ensure_ascii=False)
            if row:
                conn.execute("""UPDATE sessions SET date = ?, end_at = ?, tables_max = ?, games = ?, result_eur = ?, cev = ?, rules_json = ?,
                                tilt_signals_json = ?, grade = ? WHERE id = ?""",
                             (s["date"], s["end_at"], s["tables_max"], s["games"], s["result_eur"], s["cev"], rules_json, signals, s["grade"], row["id"]))
            else:
                conn.execute("""INSERT INTO sessions(date, start_at, end_at, tables_max, games, result_eur, cev, rules_json, tilt_signals_json, grade)
                                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                             (s["date"], s["start_at"], s["end_at"], s["tables_max"], s["games"], s["result_eur"], s["cev"], rules_json, signals, s["grade"]))
            n += 1
    return n


def r8_summary(rep: dict, last: int = 5) -> list[str]:
    """Résumé court : bilan des notes + les dernières séances."""
    out = list(rep["texts"][:2])
    for s in rep["sessions"][-last:]:
        out.append(s["text"])
    return out

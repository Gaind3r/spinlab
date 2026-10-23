"""Rapport hebdomadaire (7.7, 6.10 point 10) : bilan de la semaine, fuites classées, thème et transfert du thème
précédent, audit de range, dérives de population, palier, signaux de tilt, R8, bloc « ce qui a changé depuis la
dernière fois » (diff avec le dernier rapport stocké), vue inchworm, trois questions à poser à un humain.

Aucun texte généré par IA : des gabarits remplis de chiffres, chaque pourcentage avec son effectif. Le rapport est un
dict JSON-sérialisable ; `save_weekly` l'écrit dans `weekly_reports` (clé : semaine ISO), `last_weekly` relit le dernier.
"""
from __future__ import annotations

import json
import math
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from core.coach.leaks import choose_theme, leak_table
from core.coach.sessions import PARIS
from core.coach.tilt import _fmt, _pct, mean_ci, r8_report, r8_summary, tilt_report, tilt_summary, Z95
from core.decision.audit import range_audit
from core.decision.families import FAMILIES_FR, family_label
from core.luck.report import period_report
from core.population.store import PopulationLookup
from db import get_setting, now_iso
from db.repository import parse_iso

PAIR_CLASSES_SQL = "('weak_pair','mid_pair','top_pair','overpair')"
NOTHING_SQL = "('nothing','draw')"
BIG_SIZES_SQL = "('80–120','>120','all-in')"

# Filtre de situation par famille (toutes les occasions du nœud, pas seulement les erreurs) : sert au transfert.
FAMILY_FILTERS: dict[str, str] = {
    "R1_pair_vs_deep_raise": f"s.street != 'preflop' AND s.facing IN ('raise_postflop','checkraise','shove','bet','donk') AND s.hero_hand_class IN {PAIR_CLASSES_SQL} AND s.villain_deep = 1",
    "river_bet_weak_pair": "s.street = 'river' AND s.facing = 'nothing' AND s.hero_hand_class IN ('weak_pair','mid_pair')",
    "river_hero_call": f"s.street = 'river' AND s.facing IN ('raise_postflop','shove','bet','donk') AND s.facing_size_band IN {BIG_SIZES_SQL}",
    "river_overbet_one_pair": f"s.street = 'river' AND s.facing = 'nothing' AND s.hero_hand_class IN {PAIR_CLASSES_SQL}",
    "call_shove_out_of_range": "s.street = 'preflop' AND s.facing = 'shove'",
    "allin_bluff": f"s.street != 'preflop' AND s.hero_hand_class IN {NOTHING_SQL}",
    "deep_open_shove": "s.street = 'preflop' AND s.facing IN ('nothing','limp') AND s.eff_stack_bb > 15",
    "sb_hu_overfold_push": "s.street = 'preflop' AND s.heads_up = 1 AND s.hero_position = 'SB' AND s.facing = 'nothing' AND s.eff_stack_bb <= 10",
    "sb_hu_no_limp_option": "s.street = 'preflop' AND s.heads_up = 1 AND s.hero_position = 'SB' AND s.facing = 'nothing' AND s.eff_stack_bb BETWEEN 8 AND 10",
    "bb_hu_no_iso": "s.street = 'preflop' AND s.heads_up = 1 AND s.hero_position = 'BB' AND s.facing = 'limp'",
    "river_no_bluff": f"s.street = 'river' AND s.facing = 'nothing' AND s.hero_hand_class IN {NOTHING_SQL}",
    "limp_btn": "s.street = 'preflop' AND s.heads_up = 0 AND s.hero_position = 'BTN' AND s.facing = 'nothing'",
    "call_minraise_bb_short": "s.street = 'preflop' AND s.hero_position = 'BB' AND s.facing = 'minraise' AND s.eff_stack_bb <= 15",
    "cbet_too_much_vs_reg": "s.street = 'flop' AND s.facing = 'nothing' AND v.villain_type_used = 'reg'",
    "overfold_vs_reg_cbet": "s.street = 'flop' AND s.facing = 'bet' AND v.villain_type_used = 'reg'",
    "overcall_vs_rec_cbet": "s.street = 'flop' AND s.facing = 'bet' AND v.villain_type_used = 'rec'",
    "multiway_bluff": f"s.street != 'preflop' AND s.players_in_hand >= 3 AND s.hero_hand_class IN {NOTHING_SQL}",
    "preflop_other": "s.street = 'preflop'",
    "postflop_other": "s.street != 'preflop'",
}
TRANSFER_BEFORE_DAYS = 56


# ----------------------------------------------------------------------------------------------------------------
# semaines ISO (heure de Paris)
# ----------------------------------------------------------------------------------------------------------------
def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def week_of(dt: datetime) -> str:
    y, w, _ = dt.astimezone(PARIS).isocalendar()
    return f"{y}-W{w:02d}"


def iso_week_bounds(week: str) -> tuple[datetime, datetime]:
    """Lundi 00:00:00 → dimanche 23:59:59, heure de Paris, rendus en UTC."""
    year, wk = week.upper().split("-W")
    monday = date.fromisocalendar(int(year), int(wk), 1)
    start = datetime(monday.year, monday.month, monday.day, 0, 0, 0, tzinfo=PARIS)
    end = start + timedelta(days=7) - timedelta(seconds=1)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def resolve_week(week: Optional[str] = None, now: Optional[datetime] = None) -> str:
    """None → dernière semaine complète ; « courante » / « current » / « en cours » → semaine en cours ; sinon `AAAA-Www`."""
    now = now or datetime.now(timezone.utc)
    if week is None:
        return week_of(now - timedelta(days=7))
    w = week.strip().lower()
    if w in ("current", "courante", "en cours", "now"):
        return week_of(now)
    return week.strip().upper()


# ----------------------------------------------------------------------------------------------------------------
# transfert d'un thème : le filtre de la famille sur les parties avant / depuis le début du thème
# ----------------------------------------------------------------------------------------------------------------
def _family_nodes(conn: sqlite3.Connection, family: str) -> list[str]:
    rows = conn.execute("SELECT DISTINCT s.node_key FROM verdicts v JOIN spots s ON s.id = v.spot_id WHERE v.leak_family = ?", (family,)).fetchall()
    return [r[0] for r in rows]


def _games_between(conn: sqlite3.Connection, since_iso: Optional[str], until_iso: Optional[str], stake: Optional[float]) -> int:
    conds, params = ["ignored = 0", "excluded = 0"], []
    if since_iso:
        conds.append("started_at >= ?")
        params.append(since_iso)
    if until_iso:
        conds.append("started_at <= ?")
        params.append(until_iso)
    if stake is not None:
        conds.append("ABS(stake - ?) < 0.001")
        params.append(stake)
    return conn.execute(f"SELECT COUNT(*) FROM tournaments WHERE {' AND '.join(conds)}", params).fetchone()[0]


def _transfer_period(conn, family: str, filt: str, filt_params: list, since_iso: Optional[str], until_iso: Optional[str],
                     stake: Optional[float]) -> dict:
    conds, params = ["t.ignored = 0", filt], list(filt_params)
    if since_iso:
        conds.append("t.started_at >= ?")
        params.append(since_iso)
    if until_iso:
        conds.append("t.started_at <= ?")
        params.append(until_iso)
    if stake is not None:
        conds.append("ABS(t.stake - ?) < 0.001")
        params.append(stake)
    rows = conn.execute(f"""
        SELECT v.verdict, v.delta_ev_bb, v.delta_ev_chips, v.leak_family FROM spots s JOIN tournaments t ON t.id = s.tournament_id
        LEFT JOIN verdicts v ON v.spot_id = s.id WHERE {' AND '.join(conds)}""", params).fetchall()
    games = _games_between(conn, since_iso, until_iso, stake)
    with_v = [r for r in rows if r["verdict"] is not None]
    dev = mean_ci([float(r["delta_ev_bb"] or 0.0) for r in with_v])
    errors = [r for r in with_v if r["verdict"] in ("mistake", "missed_value") and (r["leak_family"] == family or family in ("preflop_other", "postflop_other"))]
    cost = sum(float(r["delta_ev_chips"] or 0.0) for r in errors)
    g = max(1, games)
    return {"since": since_iso, "until": until_iso, "games": games, "occasions": len(with_v), "delta_ev_mean_bb": dev["mean"],
            "delta_ev_half": dev["half"], "errors": len(errors), "errors_per_100": round(100 * len(errors) / g, 1),
            "occasions_per_100": round(100 * len(with_v) / g, 1), "cost_chips_per_100": round(-100 * cost / g, 1)}


def transfer_report(conn: sqlite3.Connection, family: Optional[str], since_iso: Optional[str], stake: Optional[float] = None,
                    until_iso: Optional[str] = None, before_days: int = TRANSFER_BEFORE_DAYS) -> dict:
    """Transfert : le filtre de la famille appliqué aux parties des `before_days` jours avant `since_iso` et depuis
    `since_iso` : delta_ev moyen par occasion, erreurs de la famille pour 100 parties, avec n des deux côtés."""
    if not family:
        return {"family": None, "label": "aucun thème précédent", "text": "transfert : pas de thème précédent, rien à mesurer", "measurable": False}
    label = family_label(family)
    if not since_iso:
        since_iso = _iso(datetime.now(timezone.utc) - timedelta(days=7))
    filt = FAMILY_FILTERS.get(family)
    params: list = []
    if filt is None:
        nodes = _family_nodes(conn, family)
        if not nodes:
            return {"family": family, "label": label, "since": since_iso, "measurable": False,
                    "text": f"transfert « {label} » : aucun nœud connu pour cette famille, rien à mesurer"}
        filt = f"s.node_key IN ({','.join('?' * len(nodes))})"
        params = nodes
    start_before = _iso(parse_iso(since_iso) - timedelta(days=before_days))
    before = _transfer_period(conn, family, filt, params, start_before, _iso(parse_iso(since_iso) - timedelta(seconds=1)), stake)
    after = _transfer_period(conn, family, filt, params, since_iso, until_iso, stake)
    measurable = before["occasions"] >= 10 and after["occasions"] >= 10
    delta_err = round(after["errors_per_100"] - before["errors_per_100"], 1)
    delta_dev = (round(after["delta_ev_mean_bb"] - before["delta_ev_mean_bb"], 3)
                 if after["delta_ev_mean_bb"] is not None and before["delta_ev_mean_bb"] is not None else None)
    significant = None
    if delta_dev is not None and before["delta_ev_half"] and after["delta_ev_half"]:
        se = math.sqrt((before["delta_ev_half"] / Z95) ** 2 + (after["delta_ev_half"] / Z95) ** 2)
        significant = se > 0 and abs(delta_dev) > Z95 * se
    text = (f"transfert « {label} » depuis le {parse_iso(since_iso).astimezone(PARIS).strftime('%d/%m')} : "
            f"{_fmt(after['errors_per_100'], 1)} erreur(s)/100 parties (n = {after['errors']} sur {after['games']} parties, {after['occasions']} occasions) "
            f"contre {_fmt(before['errors_per_100'], 1)}/100 avant (n = {before['errors']} sur {before['games']} parties, {before['occasions']} occasions) ; "
            f"delta_ev moyen par occasion {_fmt(after['delta_ev_mean_bb'], 2)} BB contre {_fmt(before['delta_ev_mean_bb'], 2)} BB"
            + (" — écart réel" if significant else (" — dans l'intervalle" if significant is False else ""))
            + ("" if measurable else " — effectif insuffisant (< 10 occasions d'un côté)"))
    return {"family": family, "label": label, "since": since_iso, "before": before, "after": after, "delta_errors_per_100": delta_err,
            "delta_ev_mean_bb": delta_dev, "significant": None if significant is None else bool(significant), "measurable": measurable,
            "text": text}


# ----------------------------------------------------------------------------------------------------------------
# blocs auxiliaires
# ----------------------------------------------------------------------------------------------------------------
def population_label_shares(conn: sqlite3.Connection) -> dict:
    """Part rec / reg / unknown par cave sur toute la base (étiquettes de typage)."""
    out: dict[str, dict] = {}
    for r in conn.execute("""SELECT t.stake, l.label, COUNT(*) AS n FROM villain_labels l JOIN tournaments t ON t.id = l.tournament_id
                             WHERE t.ignored = 0 GROUP BY t.stake, l.label"""):
        d = out.setdefault(f"{r['stake']:g}", {"rec": 0, "reg": 0, "unknown": 0, "n": 0})
        d[r["label"] if r["label"] in d else "unknown"] += r["n"]
        d["n"] += r["n"]
    for d in out.values():
        for k in ("rec", "reg", "unknown"):
            d[k + "_share"] = round(d[k] / d["n"], 4) if d["n"] else None
    return out


def _main_stake(conn: sqlite3.Connection, since_iso: str, until_iso: str, stake: Optional[float]) -> Optional[float]:
    if stake is not None:
        return stake
    row = conn.execute("""SELECT stake, COUNT(*) AS n FROM tournaments WHERE ignored = 0 AND started_at >= ? AND started_at <= ?
                          GROUP BY stake ORDER BY n DESC LIMIT 1""", (since_iso, until_iso)).fetchone()
    if row is None:
        row = conn.execute("SELECT stake, COUNT(*) AS n FROM tournaments WHERE ignored = 0 GROUP BY stake ORDER BY n DESC LIMIT 1").fetchone()
    return float(row["stake"]) if row else None


def _theme_block(conn: sqlite3.Connection, stake: Optional[float], prev_report: Optional[dict]) -> tuple[dict, Optional[str], Optional[str]]:
    """Thème de la semaine (clé `theme_current` du pipeline si présente, sinon `choose_theme`) + thème précédent et sa date."""
    raw = get_setting(conn, "theme_current")
    current = json.loads(raw) if raw else None
    prev_family = prev_since = None
    if prev_report and prev_report.get("theme", {}).get("family"):
        prev_family = prev_report["theme"]["family"]
        prev_since = prev_report["theme"].get("since") or prev_report.get("created_at")
    if current and current.get("family"):
        theme = dict(current)
        if current.get("previous"):
            prev_family = current["previous"]
            prev_since = current.get("previous_since") or prev_since
        elif prev_family == theme["family"]:
            prev_family, prev_since = None, None
    else:
        theme = choose_theme(conn, stake=stake, previous=prev_family)
        if prev_family and theme.get("family") == prev_family:
            theme["since"] = prev_since
            prev_family, prev_since = None, None
        else:
            theme["since"] = now_iso()
    theme.setdefault("label", FAMILIES_FR.get(theme.get("family") or "", "pas assez de données"))
    theme["text"] = (f"thème de la semaine : « {theme['label']} »"
                     + (f" ({_fmt(theme['chips_per_100'], 1)} jetons/100 parties, n = {theme['n']})" if theme.get("n") is not None else "")
                     + (f" — {theme['reason']}" if theme.get("reason") else ""))
    return theme, prev_family, prev_since


def _ladder_block(conn: sqlite3.Connection, stake: Optional[float], tables_rows: list[dict]) -> dict:
    try:
        from core.ladder import progress_report
    except Exception as exc:  # module absent
        return {"available": False, "note": f"palier : module core.ladder indisponible ({exc!r})", "texts": []}
    if stake is None:
        return {"available": False, "note": "palier : aucune cave jouée", "texts": []}
    try:
        bankroll_raw = get_setting(conn, "bankroll_eur")
        bankroll = float(bankroll_raw) if bankroll_raw else None
        note = "" if bankroll is not None else "bankroll non renseignée (clé settings `bankroll_eur`) : 150 € supposés"
        bankroll = 150.0 if bankroll is None else bankroll
        stats_by_stake = {}
        for (st,) in conn.execute("SELECT DISTINCT stake FROM tournaments WHERE ignored = 0 AND excluded = 0"):
            ids = [r[0] for r in conn.execute("SELECT id FROM tournaments WHERE ignored = 0 AND excluded = 0 AND ABS(stake - ?) < 0.001 ORDER BY started_at DESC LIMIT 1000", (st,))]
            if not ids:
                continue
            first = conn.execute(f"SELECT MIN(started_at) FROM tournaments WHERE id IN ({','.join('?' * len(ids))})", ids).fetchone()[0]
            rep = period_report(conn, since=parse_iso(first), stake=st, n_boot=200)
            r1 = conn.execute(f"""SELECT COUNT(*) FROM verdicts v JOIN spots s ON s.id = v.spot_id
                                  WHERE s.tournament_id IN ({','.join('?' * len(ids))}) AND v.verdict = 'mistake'
                                  AND json_extract(v.slots_json, '$.guardrail') = 'R1'""", ids).fetchone()[0]
            stats_by_stake[f"{st:g}"] = {"games": rep.get("games", 0), "cev": rep.get("cev"), "cev_corrected": rep.get("cev_corrected"),
                                         "r1_violations": r1}
        stats_by_tables = {r["bucket"].split(" ")[0].replace("–", "-"): {"games": r["n"], "cev": r["mean"]} for r in tables_rows if r["n"]}
        prog = progress_report(bankroll, stake, stats_by_stake=stats_by_stake, stats_by_tables=stats_by_tables)
        texts = list(prog.get("texts", []))
        if note:
            texts.append(note)
        return {"available": True, "bankroll_eur": bankroll, "stats_by_stake": stats_by_stake, "stats_by_tables": stats_by_tables,
                "current": prog.get("current"), "next": prog.get("next"), "criteria": prog.get("criteria"),
                "ready_for_next": prog.get("ready_for_next"), "warnings": prog.get("warnings"), "texts": texts, "note": note}
    except Exception as exc:
        return {"available": False, "note": f"palier : calcul impossible ({exc!r})", "texts": []}


def inchworm_view(r8: dict, until_iso: str, days: int = 30, top: int = 3) -> dict:
    """Vue inchworm (Tendler) : les pires et les meilleures séances du mois en CEV, avec leurs infractions R8."""
    since_dt = parse_iso(until_iso) - timedelta(days=days)
    sessions = [s for s in r8["sessions"] if since_dt <= parse_iso(s["start_at"]) <= parse_iso(until_iso) and s["counted_games"] > 0]
    ranked = sorted(sessions, key=lambda s: s["cev"])

    def pub(s):
        return {"date": s["date"], "start_paris": s["start_paris"], "games": s["counted_games"], "cev": s["cev"],
                "cev_per_game": s["tilt_signals"]["cev_per_game"], "result_eur": s["result_eur"], "grade": s["grade"],
                "infractions": [x["text"] for x in s["infractions"]], "tables_max": s["tables_max"], "duration_min": s["duration_min"],
                "text": f"{s['start_paris']} : CEV {_fmt(s['cev'], 0, True)} sur {s['counted_games']} partie(s) "
                        f"({_fmt(s['tilt_signals']['cev_per_game'], 0, True)}/partie), {_fmt(s['result_eur'], 2, True)} €, note {s['grade']}"
                        + (" : " + " ; ".join(x["text"] for x in s["infractions"]) if s["infractions"] else "")}

    worst = [pub(s) for s in ranked[:top]]
    best = [pub(s) for s in reversed(ranked[-top:])] if ranked else []
    texts = [f"inchworm (Tendler) : le progrès se mesure en remontant les pires séances, pas en battant les meilleures ; "
             f"{len(sessions)} séance(s) sur {days} jours"]
    texts += ["pire : " + w["text"] for w in worst] + ["meilleure : " + b["text"] for b in best]
    spread = round(best[0]["cev_per_game"] - worst[0]["cev_per_game"], 1) if worst and best and worst[0]["cev_per_game"] is not None and best[0]["cev_per_game"] is not None else None
    if spread is not None:
        texts.append(f"écart pire → meilleure : {_fmt(spread, 0)} jetons/partie (le CEV d'une séance ne prouve rien : σ ≈ 430)")
    return {"days": days, "sessions": len(sessions), "worst": worst, "best": best, "spread_per_game": spread, "texts": texts}


def _changes(prev: Optional[dict], cur: dict) -> dict:
    """Bloc « ce qui a changé depuis la dernière fois » : diff fuites, étiquettes de population, CEV cumulé / fenêtre."""
    empty = {"previous_week": None, "previous_created_at": None, "leaks": {"appeared": [], "disappeared": [], "moved": []},
             "population": [], "cev": {}, "texts": [], "note": "premier rapport : rien à comparer"}
    if not prev:
        return empty
    out = dict(empty)
    out["note"] = ""
    out["previous_week"] = prev.get("week")
    out["previous_created_at"] = prev.get("created_at")
    texts = []
    pl = {d["family"]: d for d in (prev.get("leaks") or {}).get("leaks", [])}
    cl = {d["family"]: d for d in (cur.get("leaks") or {}).get("leaks", [])}
    appeared = [cl[f] for f in cl if f not in pl]
    disappeared = [pl[f] for f in pl if f not in cl]
    moved = []
    for f in cl:
        if f in pl:
            delta = round(cl[f]["chips_per_100"] - pl[f]["chips_per_100"], 1)
            moved.append({"family": f, "label": cl[f]["label"], "before": pl[f]["chips_per_100"], "after": cl[f]["chips_per_100"],
                          "delta": delta, "n_before": pl[f]["n"], "n_after": cl[f]["n"]})
    moved.sort(key=lambda m: m["delta"])
    out["leaks"] = {"appeared": [{"family": d["family"], "label": d["label"], "chips_per_100": d["chips_per_100"], "n": d["n"]} for d in appeared],
                    "disappeared": [{"family": d["family"], "label": d["label"], "chips_per_100": d["chips_per_100"], "n": d["n"]} for d in disappeared],
                    "moved": moved}
    for d in appeared:
        texts.append(f"fuite apparue : « {d['label']} » {_fmt(d['chips_per_100'], 1)} jetons/100 parties (n = {d['n']})")
    for d in disappeared:
        texts.append(f"fuite disparue : « {d['label']} » (était {_fmt(d['chips_per_100'], 1)} jetons/100, n = {d['n']})")
    for m in moved:
        if abs(m["delta"]) >= 0.5:
            texts.append(f"« {m['label']} » : {_fmt(m['before'], 1)} → {_fmt(m['after'], 1)} jetons/100 parties "
                         f"({_fmt(m['delta'], 1, True)}, n = {m['n_before']} → {m['n_after']})")
    pp = prev.get("population_labels") or {}
    cp = cur.get("population_labels") or {}
    pop = []
    for stake in sorted(set(pp) | set(cp), key=lambda s: float(s)):
        a, b = pp.get(stake, {}), cp.get(stake, {})
        row = {"stake": stake, "rec_before": a.get("rec_share"), "rec_after": b.get("rec_share"), "reg_before": a.get("reg_share"),
               "reg_after": b.get("reg_share"), "n_before": a.get("n", 0), "n_after": b.get("n", 0)}
        pop.append(row)
        if a.get("n") and b.get("n") and (a.get("rec_share") != b.get("rec_share") or a.get("reg_share") != b.get("reg_share")):
            texts.append(f"à {stake} € : rec {_pct(a.get('rec_share'))} → {_pct(b.get('rec_share'))}, reg {_pct(a.get('reg_share'))} → "
                         f"{_pct(b.get('reg_share'))} (n = {a.get('n')} → {b.get('n')})")
    out["population"] = pop
    cev = {}
    for key, label in (("cev_cumul", "CEV cumulé"), ("cev_window", "CEV fenêtre 60 j")):
        a, b = prev.get(key) or {}, cur.get(key) or {}
        if a.get("games") and b.get("games"):
            d = {"before": a.get("cev_corrected"), "after": b.get("cev_corrected"), "games_before": a.get("games"), "games_after": b.get("games"),
                 "delta": round((b.get("cev_corrected") or 0) - (a.get("cev_corrected") or 0), 1)}
            cev[key] = d
            texts.append(f"{label} corrigé : {_fmt(d['before'], 0, True)} → {_fmt(d['after'], 0, True)} jetons/partie "
                         f"({_fmt(d['delta'], 1, True)}, n = {d['games_before']} → {d['games_after']})"
                         + (f", fourchette 95 % {b.get('cev_corrected_ci95')}" if b.get("cev_corrected_ci95") else ""))
    out["cev"] = cev
    if not texts:
        texts.append(f"rien n'a changé depuis le rapport {prev.get('week')} (mêmes fuites, mêmes étiquettes, même CEV)")
    out["texts"] = texts
    return out


def human_questions(report: dict, conn: sqlite3.Connection, stake: Optional[float]) -> list[str]:
    """Trois questions à poser à un humain, par gabarit, chaque pourcentage avec son n."""
    qs: list[str] = []
    theme = report.get("theme") or {}
    fam = theme.get("family")
    if fam and stake is not None:
        nodes = _family_nodes(conn, fam)
        row = None
        if nodes:
            row = conn.execute(f"""SELECT metric, node_key, successes, trials FROM population_stats WHERE ABS(stake - ?) < 0.001 AND window = 'cumul'
                                   AND metric LIKE 'fold_to%' AND villain_type = 'all' AND trials >= 30 AND node_key IN ({','.join('?' * len(nodes))})
                                   ORDER BY trials DESC LIMIT 1""", [stake] + nodes).fetchone()
        if row is None:
            row = conn.execute("""SELECT metric, node_key, successes, trials FROM population_stats WHERE ABS(stake - ?) < 0.001 AND window = 'cumul'
                                  AND metric LIKE 'fold_to%' AND villain_type = 'all' AND trials >= 30 ORDER BY trials DESC LIMIT 1""", (stake,)).fetchone()
        if row is not None and row["trials"]:
            qs.append(f"Dans « {theme.get('label')} », la population jette {_pct(row['successes'] / row['trials'])} "
                      f"({row['metric']}, nœud {row['node_key']}, n = {int(row['trials'])}) : est-ce que je lis bien la taille adverse "
                      f"et le type de joueur avant d'agir ?")
    for a in report.get("audit") or []:
        if a.get("flag") and a.get("n"):
            qs.append(f"Sur « {a['description']} », je fais l'action {_pct(a['freq'])} du temps (n = {a['n']}) pour une cible de "
                      f"{_pct(a['target'])} ({a['flag']}) : qu'est-ce qui me retient ou me pousse dans ce nœud ?")
            break
    for d in report.get("drift") or []:
        qs.append(f"{d['text']} : la population a-t-elle changé ou est-ce ma taille de mise qui a changé ?")
        break
    inch = report.get("inchworm") or {}
    if inch.get("worst"):
        w = inch["worst"][0]
        qs.append(f"Ma pire séance du mois ({w['start_paris']}, CEV {_fmt(w['cev'], 0, True)}, n = {w['games']} partie(s), note {w['grade']}"
                  f"{', ' + str(len(w['infractions'])) + ' infraction(s) R8' if w['infractions'] else ''}) : "
                  f"qu'est-ce qui s'est passé avant la séance, et l'aurais-je vu venir ?")
    tables = ((report.get("tilt") or {}).get("tables") or [])
    by = {t["bucket"]: t for t in tables}
    t2, t34 = by.get("2 table(s)"), by.get("3–4 table(s)")
    if t2 and t34 and t2["n"] and t34["n"]:
        qs.append(f"À 3–4 tables je fais {_fmt(t34['mean'], 0, True)} jetons/partie (n = {t34['n']}) contre {_fmt(t2['mean'], 0, True)} à 2 tables "
                  f"(n = {t2['n']}) : est-ce le nombre de tables, l'heure ou la fatigue ?")
    leaks = (report.get("leaks") or {}).get("leaks") or []
    if leaks:
        d = leaks[0]
        qs.append(f"Ma fuite la plus chère de la semaine, « {d['label']} » ({_fmt(d['chips_per_100'], 1)} jetons/100 parties, n = {d['n']}) : "
                  f"quelle question dois-je me poser avant d'agir dans ce spot ?")
    games = (report.get("bilan") or {}).get("games", 0)
    qs.append(f"Avec {games} partie(s) cette semaine et {report.get('scope', {}).get('games_total', 0)} au total, "
              f"quel volume hebdomadaire un joueur plus fort me conseillerait-il avant de juger mon niveau ?")
    return qs[:3]


# ----------------------------------------------------------------------------------------------------------------
# rapport
# ----------------------------------------------------------------------------------------------------------------
def weekly_report(conn: sqlite3.Connection, week: Optional[str] = None, stake: Optional[float] = None) -> dict:
    week = resolve_week(week)
    since, until = iso_week_bounds(week)
    since_iso, until_iso = _iso(since), _iso(until)
    prev = last_weekly(conn)
    bilan = period_report(conn, since=since, until=until, stake=stake, n_boot=300)
    leaks = leak_table(conn, stake=stake, since_iso=since_iso, until_iso=until_iso)
    leaks_60 = leak_table(conn, stake=stake, since_iso=_iso(until - timedelta(days=60)), until_iso=until_iso)
    theme, prev_family, prev_since = _theme_block(conn, stake, prev)
    transfer = transfer_report(conn, prev_family, prev_since, stake=stake, until_iso=until_iso)
    main_stake = _main_stake(conn, since_iso, until_iso, stake)
    audit = range_audit(conn, stake=stake, since_iso=_iso(until - timedelta(days=56)))
    drift = PopulationLookup(conn, main_stake).drift_alerts() if main_stake is not None else []
    tilt_full = tilt_report(conn, stake=stake)
    r8_all = r8_report(conn, since_iso=_iso(until - timedelta(days=30)), stake=stake)
    r8_week = [s for s in r8_all["sessions"] if since <= parse_iso(s["start_at"]) <= until]
    grades = {g: sum(1 for s in r8_week if s["grade"] == g) for g in ("A", "B", "C")}
    r8_block = {"label": r8_all["label"], "sessions": r8_week, "grades": grades,
                "texts": [r8_all["label"], f"{len(r8_week)} séance(s) cette semaine : {grades['A']} A, {grades['B']} B, {grades['C']} C"]
                + [s["text"] for s in r8_week]}
    ladder = _ladder_block(conn, main_stake, tilt_full["proxies"]["tables"])
    inch = inchworm_view(r8_all, until_iso)
    pop_labels = population_label_shares(conn)
    cev_cumul = period_report(conn, stake=stake, n_boot=200)
    cev_window = period_report(conn, since=until - timedelta(days=60), until=until, stake=stake, n_boot=200)
    games_total = conn.execute("SELECT COUNT(*) FROM tournaments WHERE ignored = 0 AND excluded = 0").fetchone()[0]
    tilt_block = {"label": tilt_full["label"], "summary": tilt_summary(tilt_full), "scope": tilt_full["scope"],
                  "post_loss_window": {k: {"window": m["window"], "base": m["base"], "diff_points": m["diff_points"], "z": m["z"],
                                           "verdict": m["verdict"]} for k, m in tilt_full["post_loss_window"]["metrics"].items()},
                  "post_loss_decision": tilt_full["post_loss_decision"]["verdict"],
                  "session_state": tilt_full["session_state"]["verdict"], "stop": tilt_full["session_state"]["stop"]["verdict"],
                  "r9": tilt_full["r9"]["overall"], "r9_flagged_sessions": tilt_full["r9"]["flagged_sessions"],
                  "tables": tilt_full["proxies"]["tables"], "session_minute": tilt_full["proxies"]["session_minute"],
                  "hour": tilt_full["proxies"]["hour"], "real_gaps": tilt_full["proxies"]["real_gaps"], "sigma_note": tilt_full["sigma_note"]}
    rep = {
        "week": week, "since": since_iso, "until": until_iso, "stake": stake, "main_stake": main_stake,
        "scope": {"games_week": bilan.get("games", 0), "games_total": games_total},
        "bilan": bilan, "leaks": leaks, "leaks_60d": {"games": leaks_60["games"], "leaks": leaks_60["leaks"][:10]},
        "theme": theme, "transfer": transfer, "audit": audit, "drift": drift, "ladder": ladder,
        "tilt": tilt_block, "r8": r8_block, "inchworm": inch, "population_labels": pop_labels,
        "cev_cumul": {k: cev_cumul.get(k) for k in ("games", "cev", "cev_corrected", "cev_corrected_ci95", "real_eur")},
        "cev_window": {k: cev_window.get(k) for k in ("games", "cev", "cev_corrected", "cev_corrected_ci95", "real_eur")},
        "created_at": now_iso(),
    }
    rep["changes"] = _changes(prev, rep)
    rep["questions"] = human_questions(rep, conn, main_stake)
    rep["texts"] = _texts(rep)
    return rep


def _bilan_texts(b: dict) -> list[str]:
    if not b or not b.get("games"):
        return ["aucune partie comptée cette semaine"]
    return [f"{b['games']} parties : CEV {_fmt(b['cev'], 0, True)} (fourchette 95 % {_fmt(b['cev_ci95'][0], 0, True)} à {_fmt(b['cev_ci95'][1], 0, True)}), "
            f"corrigé des cartes {_fmt(b['cev_corrected'], 0, True)} ; méthode {b['method']}",
            f"résultat {_fmt(b['real_eur'], 2, True)} €, mérité {_fmt(b['merit_corrected_eur'], 2, True)} €, tapis {_fmt(b['allin_luck_eur'], 2, True)} €, "
            f"multiplicateurs {_fmt(b['multiplier_luck_eur'], 2, True)} €, cartes {_fmt(b['cards_luck_eur'], 2, True)} €",
            f"victoires {b['wins']} pour {_fmt(b['expected_wins'], 1)} attendues ; tapis gagnés {_fmt(b['allins_won'], 1)} / attendus {_fmt(b['allins_expected'], 1)} sur {b['allins']}"]


def _texts(rep: dict) -> list[str]:
    out = [f"Rapport de la semaine {rep['week']} ({parse_iso(rep['since']).astimezone(PARIS).strftime('%d/%m')} → "
           f"{parse_iso(rep['until']).astimezone(PARIS).strftime('%d/%m')})" + (f", cave {rep['stake']:g} €" if rep.get("stake") else ", toutes caves")]
    out.append("— Bilan")
    out += _bilan_texts(rep["bilan"])
    out.append("— Fuites classées (jetons/100 parties, contre la population)")
    leaks = rep["leaks"]["leaks"]
    out += [f"{d['label']} : {_fmt(d['chips_per_100'], 1)} jetons/100 parties (n = {d['n']}, {_fmt(d['freq_per_100'], 1)} occasions/100, "
            f"tendance 4 sem. {_fmt(d['trend_4w'], 1, True)})" for d in leaks[:8]] or ["aucune erreur classée cette semaine"]
    out.append("— Thème et transfert")
    out.append(rep["theme"]["text"])
    out.append(rep["transfer"]["text"])
    out.append("— Audit de range")
    flagged = [a for a in rep["audit"] if a.get("flag")]
    out += [f"{a['description']} : {_pct(a['freq'])} (n = {a['n']}, cible {_pct(a['target'])}) — {a['flag']}" for a in flagged] or ["aucun nœud hors cible (n ≥ 30)"]
    out.append("— Dérives de population")
    out += [d["text"] for d in rep["drift"]] or ["aucune dérive hors intervalles"]
    out.append("— Palier")
    out += rep["ladder"]["texts"] or [rep["ladder"].get("note") or "palier : indisponible"]
    out.append("— Signaux de tilt [SCIENCE], à part des règles personnelles")
    out += rep["tilt"]["summary"]
    out.append("— R8 (règles personnelles, pas de la science)")
    out += rep["r8"]["texts"]
    out.append("— Ce qui a changé depuis la dernière fois")
    out += rep["changes"]["texts"] or [rep["changes"].get("note") or ""]
    out.append("— Inchworm")
    out += rep["inchworm"]["texts"]
    out.append("— Trois questions à poser à un humain")
    out += rep["questions"]
    return [t for t in out if t]


def format_weekly(rep: dict) -> str:
    return "\n".join(rep["texts"])


# ----------------------------------------------------------------------------------------------------------------
# persistance
# ----------------------------------------------------------------------------------------------------------------
def save_weekly(conn: sqlite3.Connection, report: dict) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO weekly_reports(week, json, theme, created_at) VALUES (?,?,?,?)",
                     (report["week"], json.dumps(report, ensure_ascii=False, default=str), (report.get("theme") or {}).get("family"),
                      report.get("created_at") or now_iso()))


def last_weekly(conn: sqlite3.Connection, week: Optional[str] = None) -> Optional[dict]:
    """Dernier rapport stocké (par date de création), ou celui d'une semaine donnée."""
    if week:
        row = conn.execute("SELECT json FROM weekly_reports WHERE week = ?", (week,)).fetchone()
    else:
        row = conn.execute("SELECT json FROM weekly_reports ORDER BY created_at DESC, week DESC LIMIT 1").fetchone()
    return json.loads(row["json"]) if row else None


def list_weekly(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    rows = conn.execute("SELECT week, theme, created_at FROM weekly_reports ORDER BY week DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]

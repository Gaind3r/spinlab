"""Étapes du pipeline d'adaptation (6.10) enregistrées dans `POST_IMPORT_STEPS`, dans l'ordre :
spots → typage → population → décisions/verdicts → fuites/thème → entraînement → tilt → paliers → rapport.
Chaque étape est tolérante : un module absent (jalon suivant) est simplement sauté avec une note."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from core.adapt.pipeline import ImportReport, register_step
from core.coach.sessions import build_sessions, hand_context
from db.repository import load_tournament_hands, parse_iso


def _tournament_meta(conn: sqlite3.Connection, where: str = "ignored = 0", params: tuple = ()) -> list[dict]:
    rows = conn.execute(f"SELECT id, stake, started_at, ended_at, hero_result_eur, hero_result_chips FROM tournaments WHERE {where} ORDER BY started_at", params).fetchall()
    out = []
    for r in rows:
        out.append({"id": r["id"], "stake": r["stake"], "started_at": parse_iso(r["started_at"]),
                    "ended_at": parse_iso(r["ended_at"]) if r["ended_at"] else parse_iso(r["started_at"]),
                    "hero_result_eur": r["hero_result_eur"] or 0.0, "cev": 0.0})
    return out


@register_step("spots")
def step_spots(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Extrait et stocke les spots des tournois nouveaux (ou de tous si la table est vide), avec le contexte de séance."""
    from core.parser.spots import extract_spots
    existing = conn.execute("SELECT COUNT(*) FROM spots").fetchone()[0]
    metas = _tournament_meta(conn)
    by_id = {m["id"]: m for m in metas}
    sessions = build_sessions(metas)
    ids = rep.new_tournament_ids if existing else [m["id"] for m in metas]
    n = 0
    with conn:
        for tid in ids:
            if tid not in by_id:
                continue
            conn.execute("DELETE FROM spots WHERE tournament_id = ?", (tid,))
            hands = load_tournament_hands(conn, tid)
            prev: list[float] = []
            for h in hands:
                ctx = hand_context(h.played_at, tid, sessions, by_id, prev)
                for s in extract_spots(h, ctx):
                    row = s.to_row()
                    cols = ", ".join(row.keys())
                    conn.execute(f"INSERT OR REPLACE INTO spots({cols}) VALUES ({','.join('?' * len(row))})", list(row.values()))
                    n += 1
                prev.append(h.hero_result / h.bb if h.bb else 0.0)
    return {"tournaments": len(ids), "spots": n}


@register_step("typing")
def step_typing(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    try:
        from core.typing import type_tournaments
    except ImportError as exc:
        return {"skipped": f"module typing absent : {exc}"}
    existing = conn.execute("SELECT COUNT(*) FROM villain_labels").fetchone()[0]
    metas = _tournament_meta(conn)
    ids = rep.new_tournament_ids if existing else [m["id"] for m in metas]
    stake_by_id = {m["id"]: m["stake"] for m in metas}
    return type_tournaments(conn, [i for i in ids if i in stake_by_id], stake_by_id)


@register_step("population")
def step_population(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Recalcule les stats de population des limites touchées (toutes si la table est vide)."""
    from core.population.builder import build_occasions, aggregate
    from core.population.store import write_stats
    existing = conn.execute("SELECT COUNT(*) FROM population_stats").fetchone()[0]
    all_stakes = [r[0] for r in conn.execute("SELECT DISTINCT stake FROM tournaments WHERE ignored = 0")]
    stakes = rep.touched_stakes if (existing and rep.touched_stakes) else all_stakes
    labels = _labels(conn)

    def label_fn(tid: int, player: str) -> str:
        return labels.get((tid, player), "unknown")

    out = {}
    for stake in stakes:
        metas = _tournament_meta(conn, "ignored = 0 AND ABS(stake - ?) < 0.001", (stake,))
        occ = build_occasions(((m, load_tournament_hands(conn, m["id"])) for m in metas), label_fn)
        rows = aggregate(occ)
        write_stats(conn, rows, stake=stake)
        out[str(stake)] = {"occasions": len(occ), "rows": len(rows), "tournaments": len(metas)}
    return out


def _labels(conn: sqlite3.Connection) -> dict:
    try:
        rows = conn.execute("SELECT tournament_id, player, label, sublabels FROM villain_labels").fetchall()
    except sqlite3.OperationalError:
        return {}
    out = {}
    for r in rows:
        out[(r["tournament_id"], r["player"])] = r["label"]
    return out


@register_step("decisions")
def step_decisions(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Évalue les spots des nouveaux tournois et ré-évalue ceux des 1 000 dernières parties de chaque limite touchée
    (les priors ont bougé) ; tout si la table est vide."""
    from core.decision.evaluate_db import evaluate_tournaments
    existing = conn.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0]
    if not existing or (not rep.new_tournament_ids and not rep.touched_stakes):
        # première évaluation, ou recalcul complet demandé (import sans nouveauté = « recalcule tout »)
        ids = [r[0] for r in conn.execute("SELECT id FROM tournaments WHERE ignored = 0 ORDER BY started_at")]
    else:
        ids = list(rep.new_tournament_ids)
        for stake in rep.touched_stakes:
            recent = [r[0] for r in conn.execute("SELECT id FROM tournaments WHERE ignored = 0 AND ABS(stake - ?) < 0.001 ORDER BY started_at DESC LIMIT 1000", (stake,))]
            ids += recent
        ids = list(dict.fromkeys(ids))
    db_path = str(conn.execute("PRAGMA database_list").fetchone()[2])
    return evaluate_tournaments(conn, db_path, ids, log=lambda s: None)


def _stats_by_stake(conn: sqlite3.Connection) -> dict:
    """Chiffres des 1 000 dernières parties par limite : parties, CEV corrigé (fourchette), infractions R1."""
    from core.luck.report import period_report
    out = {}
    for (stake,) in conn.execute("SELECT DISTINCT stake FROM tournaments WHERE ignored = 0 AND excluded = 0"):
        ids = [r[0] for r in conn.execute("SELECT id FROM tournaments WHERE ignored = 0 AND excluded = 0 AND ABS(stake - ?) < 0.001 ORDER BY started_at DESC LIMIT 1000", (stake,))]
        if not ids:
            continue
        first = conn.execute("SELECT MIN(started_at) FROM tournaments WHERE id IN (%s)" % ",".join("?" * len(ids)), ids).fetchone()[0]
        rep = period_report(conn, since=parse_iso(first), stake=stake, n_boot=300)
        r1 = conn.execute(f"""SELECT COUNT(*) FROM verdicts v JOIN spots s ON s.id = v.spot_id
                              WHERE s.tournament_id IN ({','.join('?' * len(ids))}) AND v.verdict = 'mistake'
                              AND json_extract(v.slots_json, '$.guardrail') = 'R1'""", ids).fetchone()[0]
        out[str(stake)] = {"games": rep.get("games", 0), "cev": rep.get("cev"), "cev_corrected": rep.get("cev_corrected"),
                           "cev_ci95": rep.get("cev_corrected_ci95"), "cev_sd": rep.get("cev_sd"), "r1_violations": r1,
                           "real_eur": rep.get("real_eur")}
    return out


def _stats_by_tables(conn: sqlite3.Connection, stake: float) -> dict:
    rows = conn.execute("""SELECT CASE WHEN tables_open <= 1 THEN 1 WHEN tables_open = 2 THEN 2 ELSE 3 END AS t,
                                  COUNT(DISTINCT s.tournament_id) AS games
                           FROM spots s JOIN tournaments tr ON tr.id = s.tournament_id
                           WHERE ABS(tr.stake - ?) < 0.001 AND tables_open IS NOT NULL GROUP BY t""", (stake,)).fetchall()
    out = {}
    for r in rows:
        tids = [x[0] for x in conn.execute("""SELECT DISTINCT s.tournament_id FROM spots s JOIN tournaments tr ON tr.id = s.tournament_id
                     WHERE ABS(tr.stake - ?) < 0.001 AND (CASE WHEN tables_open <= 1 THEN 1 WHEN tables_open = 2 THEN 2 ELSE 3 END) = ?""", (stake, r["t"]))]
        if not tids:
            continue
        q = f"""SELECT t.hero_result_chips - (SELECT SUM(luck_hero_called) FROM hands h WHERE h.tournament_id = t.id) AS cev
                FROM tournaments t WHERE t.id IN ({','.join('?' * len(tids))}) AND t.excluded = 0"""
        cevs = [x[0] for x in conn.execute(q, tids) if x[0] is not None]
        if cevs:
            out[{1: "1", 2: "2", 3: "3-4"}[r["t"]]] = {"games": len(cevs), "cev": sum(cevs) / len(cevs)}
    return out


@register_step("leaks_theme")
def step_leaks_theme(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Re-classe les fuites et choisit le thème de la semaine (modifiable : clé `theme_override` dans settings)."""
    from core.coach.leaks import choose_theme
    from db import get_setting, set_setting
    stake_row = conn.execute("SELECT stake FROM tournaments WHERE ignored = 0 ORDER BY started_at DESC LIMIT 1").fetchone()
    stake = stake_row[0] if stake_row else None
    previous = json.loads(get_setting(conn, "theme_current", "null") or "null")
    prev_family = previous.get("family") if previous else None
    override = get_setting(conn, "theme_override")
    theme = choose_theme(conn, stake=stake, previous=None)
    if override:
        theme = {**theme, "family": override, "label": override, "reason": "thème choisi par le joueur"}
    if not previous or previous.get("family") != theme.get("family"):
        theme["since"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        theme["previous"] = prev_family
        theme["previous_since"] = previous.get("since") if previous else None
    else:
        theme["since"] = previous.get("since")
        theme["previous"] = previous.get("previous")
        theme["previous_since"] = previous.get("previous_since")
    theme["stake"] = stake
    set_setting(conn, "theme_current", json.dumps(theme, default=str))
    return {"theme": theme.get("family"), "stake": stake}


@register_step("training")
def step_training(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Régénère les items d'entraînement : erreurs → items ; spots re-classés → ré-étiquetés ; réserve de drills préflop."""
    from core.trainer.store import regenerate_from_verdicts, save_items, count_items
    from core.trainer.items import generate_preflop_drills
    rows = conn.execute("""SELECT s.*, v.verdict, v.best_option, v.delta_ev_bb, v.leak_family, v.explanation_text, v.slots_json,
                                  v.spot_id, v.villain_type_used, h.played_at
                           FROM spots s JOIN verdicts v ON v.spot_id = s.id JOIN hands h ON h.id = s.hand_id
                           WHERE v.verdict != 'error'""").fetchall()
    res = regenerate_from_verdicts(conn, rows)
    counts = count_items(conn)
    added = 0
    n_preflop = (counts.get("by_source") or {}).get("preflop", 0) if isinstance(counts, dict) else 0
    if n_preflop < 120:
        items = generate_preflop_drills(n=150, seed=42)
        save_items(conn, items)
        added = len(items)
    pop_added = _population_drills(conn)
    return {**res, "preflop_added": added, "population_added": pop_added, "counts": count_items(conn)}


def _population_drills(conn: sqlite3.Connection, target: int = 20) -> int:
    """Drills « face à ta mise ⅓ pot au flop, la population jette : 25 / 40 / 55 % ? » sur les stats les plus fournies
    (n ≥ 30) de la cave la plus jouée ; complète jusqu'à `target` items population actifs."""
    try:
        from core.trainer.items import from_population_freq
        from core.trainer.store import save_items
        from core.population.stats import Freq
    except ImportError:
        return 0
    existing = conn.execute("SELECT COUNT(*) FROM training_items WHERE source = 'population' AND active = 1").fetchone()[0]
    if existing >= target:
        return 0
    row = conn.execute("SELECT stake, COUNT(*) c FROM tournaments WHERE ignored = 0 GROUP BY stake ORDER BY c DESC LIMIT 1").fetchone()
    if not row:
        return 0
    stake = row["stake"]
    seen = {r[0] for r in conn.execute("SELECT node_key || '|' || COALESCE(json_extract(question_json, '$.metric'), '') FROM training_items WHERE source = 'population'")}
    rows = conn.execute("""SELECT node_key, depth_band, villain_type, metric, successes, trials FROM population_stats
                           WHERE ABS(stake - ?) < 0.001 AND window = 'cumul' AND villain_type = 'all' AND trials >= 30
                           AND metric NOT LIKE 'shown:%' AND metric NOT LIKE 'v_shown:%' AND metric NOT LIKE 'v_%'
                           ORDER BY trials DESC LIMIT 80""", (stake,)).fetchall()
    items = []
    for r in rows:
        if len(items) + existing >= target:
            break
        key = f"{r['node_key']}|{r['metric']}"
        if key in seen:
            continue
        try:
            it = from_population_freq(Freq(r["metric"], r["successes"], r["trials"]), r["node_key"], r["depth_band"], r["villain_type"], stake)
        except Exception:
            continue
        if it is None:
            continue
        seen.add(key)
        items.append(it)
    if items:
        save_items(conn, items)
    return len(items)


@register_step("ladder")
def step_ladder(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Recalcule le palier et le simulateur ; met à jour le planificateur Overdrive (stockés dans settings)."""
    from db import get_setting, set_setting
    try:
        from core.ladder.ladder import progress_report
        from core.ladder.simulator import simulate
        from core.ladder.overdrive import plan
    except ImportError as exc:
        return {"skipped": repr(exc)}
    bankroll = float(get_setting(conn, "bankroll_eur", "150") or 150)   # 150 € = départ du simulateur (config/ladder.yaml)
    last = conn.execute("SELECT stake FROM tournaments WHERE ignored = 0 ORDER BY started_at DESC LIMIT 1").fetchone()
    stake = float(last[0]) if last else 2.0
    stats = _stats_by_stake(conn)
    tables = _stats_by_tables(conn, stake)
    progress = progress_report(bankroll, stake, stats_by_stake=stats, stats_by_tables=tables)
    cev = (stats.get(str(stake)) or {}).get("cev_corrected") or 0.0
    sim = simulate(cev, start_eur=bankroll, start_stake=stake if stake in (1.0, 2.0) else 2.0, runs=2000)
    games_per_day = conn.execute("SELECT COUNT(*) * 1.0 / MAX(1, (julianday(MAX(started_at)) - julianday(MIN(started_at)) + 1)) FROM tournaments WHERE ignored = 0 AND started_at >= datetime('now', '-30 days')").fetchone()[0] or 0
    od = plan(games_per_day or 0, stake)
    payload = {"bankroll_eur": bankroll, "stake": stake, "stats_by_stake": stats, "stats_by_tables": tables, "progress": progress,
               "simulation": {k: v for k, v in sim.items() if k != "trajectories"}, "overdrive": od,
               "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    set_setting(conn, "ladder_progress", json.dumps(payload, default=str))
    return {"stake": stake, "bankroll": bankroll, "p_target": sim.get("p_target"), "step": (progress.get("current") or {}).get("label") if isinstance(progress.get("current"), dict) else None}


@register_step("tilt")
def step_tilt(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Détecteurs de tilt (littérature) + respect de R8 par séance + signal R9 ; séances stockées."""
    from core.coach.tilt import tilt_report, r8_report, store_sessions, tilt_summary, r8_summary
    from db import set_setting
    t = tilt_report(conn)
    r8 = r8_report(conn)
    n = store_sessions(conn, r8)
    set_setting(conn, "tilt_last", json.dumps({"summary": tilt_summary(t), "r8": r8_summary(r8),
                                              "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, default=str))
    return {"sessions_stored": n, "tilt": tilt_summary(t)[:3], "r8": r8_summary(r8)[:2]}


@register_step("weekly")
def step_weekly(conn: sqlite3.Connection, rep: ImportReport) -> dict:
    """Rapport de la semaine en cours (bloc « ce qui a changé » par diff avec le dernier rapport stocké)."""
    from core.coach.weekly import weekly_report, save_weekly
    r = weekly_report(conn, week="courante")
    save_weekly(conn, r)
    return {"week": r.get("week"), "theme": (r.get("theme") or {}).get("family") if isinstance(r.get("theme"), dict) else r.get("theme")}

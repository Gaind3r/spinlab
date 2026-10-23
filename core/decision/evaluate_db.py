"""Évaluation des spots en base : étape « décisions » du pipeline (6.10, points 5–6). Parallélisée par tournoi
(multiprocessing), écrit `evaluations` (une ligne par option × hypothèse) et `verdicts` (verdict, famille, texte)."""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import sqlite3
from datetime import datetime, timezone
from typing import Iterable, Optional

from db import connect, now_iso

_WORKER: dict = {}


def _init_worker(db_path: str):
    from core.population.store import PopulationLookup
    _WORKER["conn"] = connect(db_path)
    _WORKER["lookups"] = {}


def _lookup(stake: float):
    from core.population.store import PopulationLookup
    from core.decision.engine import Engine
    key = round(stake, 2)
    if key not in _WORKER["lookups"]:
        lk = PopulationLookup(_WORKER["conn"], stake)
        _WORKER["lookups"][key] = Engine(lk, stake)
    return _WORKER["lookups"][key]


def evaluate_tournament_rows(conn: sqlite3.Connection, engine, tid: int, labels: dict) -> list[dict]:
    """Évalue tous les spots d'un tournoi ; rend des dicts prêts à écrire."""
    from core.decision.engine import spot_from_row
    from core.explain import render_explanation
    from db.repository import load_tournament_hands
    hands = {h.id: h for h in load_tournament_hands(conn, tid)}
    rows = conn.execute("SELECT * FROM spots WHERE tournament_id = ? ORDER BY hand_id, action_ord", (tid,)).fetchall()
    out = []
    for r in rows:
        s = spot_from_row(r)
        h = hands.get(s.hand_id)
        if h is None or not h.hero_cards:
            continue
        lab = labels.get(s.villain) if s.villain else None
        vt = (lab or {}).get("effective_label") or (lab or {}).get("label") or "unknown"
        evidence = (lab or {}).get("evidence_fr") or ""
        try:
            ev = engine.evaluate(s, h, vt, evidence, spot_id=r["id"])
        except Exception as exc:  # noqa: BLE001 - un spot cassé n'arrête pas le pipeline
            out.append({"spot_id": r["id"], "error": repr(exc)[:300]})
            continue
        try:
            text = render_explanation(ev.situation, ev.slots)
        except Exception as exc:  # noqa: BLE001
            text = f"(explication indisponible : {exc!r})"
        out.append({"spot_id": r["id"], "situation": ev.situation, "villain_type": ev.villain_type_used, "n_pop": ev.n_pop,
                    "options": [o.as_dict() for o in ev.options], "options_eq": [o.as_dict() for o in ev.options_equilibrium],
                    "verdict": ev.verdict.as_dict(), "family": ev.family, "text": text,
                    "slots": {k: v for k, v in ev.slots.items() if k != "ev_table"}})
    return out


def _work(args):
    tid, stake, labels = args
    engine = _lookup(stake)
    return evaluate_tournament_rows(_WORKER["conn"], engine, tid, labels)


def labels_for(conn: sqlite3.Connection, tid: int) -> dict:
    out = {}
    try:
        rows = conn.execute("SELECT player, label, sublabels, confidence, evidence_json FROM villain_labels WHERE tournament_id = ?", (tid,)).fetchall()
    except sqlite3.OperationalError:
        return out
    stake = conn.execute("SELECT stake FROM tournaments WHERE id = ?", (tid,)).fetchone()
    stake = stake[0] if stake else 2.0
    for r in rows:
        label = r["label"]
        eff = label if label in ("rec", "reg") else ("rec" if stake < 10 else "unknown")
        subs = r["sublabels"] or ""
        ev = ""
        try:
            from core.typing import explain_label_fr, load_labels  # type: ignore
            full = load_labels(conn, tid)
            if r["player"] in full:
                ev = explain_label_fr(full[r["player"]])
                ev = ev.split("(", 1)[1].rstrip(")") if "(" in ev else ev
        except Exception:
            ev = subs.replace(",", ", ") if subs else ""
        out[r["player"]] = {"label": label, "effective_label": eff, "sublabels": subs, "evidence_fr": ev[:200]}
    return out


def write_results(conn: sqlite3.Connection, results: Iterable[dict]) -> tuple[int, int]:
    n = errs = 0
    now = now_iso()
    with conn:
        for res in results:
            sid = res["spot_id"]
            conn.execute("DELETE FROM evaluations WHERE spot_id = ?", (sid,))
            conn.execute("DELETE FROM verdicts WHERE spot_id = ?", (sid,))
            if "error" in res:
                errs += 1
                conn.execute("INSERT INTO verdicts(spot_id, verdict, explanation_text, computed_at) VALUES (?,?,?,?)",
                             (sid, "error", res["error"], now))
                continue
            for hyp, opts in (("population", res["options"]), ("equilibrium", res["options_eq"])):
                for o in opts:
                    conn.execute(
                        """INSERT OR REPLACE INTO evaluations(spot_id, option, ev_chips, ev_bb, equity, required_equity, fold_equity_needed,
                               fold_equity_observed, n_pop, prior_weight, villain_type_used, hypothesis, detail_json)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (sid, o["option"], None, o["ev_bb"], o.get("equity"), o.get("required_equity"), o.get("fold_equity_needed"),
                         o.get("fold_equity_observed"), o.get("n_pop"), o.get("prior_weight"), res["villain_type"], hyp,
                         json.dumps({k: v for k, v in o.items() if k not in ("option", "ev_bb")}, default=str)))
            v = res["verdict"]
            conn.execute(
                """INSERT OR REPLACE INTO verdicts(spot_id, verdict, best_option, delta_ev_bb, delta_ev_chips, cost_vs_actual_chips,
                       leak_family, rule_ids, confidence, villain_type_used, alt_best_equilibrium, alt_ev_equilibrium_bb,
                       explanation_text, slots_json, computed_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (sid, v["verdict"], v["best_option"], v["delta_ev_bb"], None, v.get("cost_vs_actual_bb"), res["family"],
                 ",".join(v.get("rules_triggered") or []), v["confidence"], res["villain_type"], v.get("alt_best_equilibrium"),
                 v.get("alt_ev_equilibrium_bb"), res["text"], json.dumps({**res["slots"], "situation": res["situation"],
                                                                           "taken": v["taken"], "ev_taken_bb": v["ev_taken_bb"],
                                                                           "ev_best_bb": v["ev_best_bb"], "guardrail": v.get("guardrail_violated"),
                                                                           "notes": v.get("notes")}, default=str), now))
            n += 1
    # jetons : delta en BB × BB du niveau
    with conn:
        conn.execute("""UPDATE verdicts SET delta_ev_chips = delta_ev_bb * (SELECT h.level_bb FROM spots s JOIN hands h ON h.id = s.hand_id WHERE s.id = verdicts.spot_id)
                        WHERE delta_ev_chips IS NULL AND delta_ev_bb IS NOT NULL""")
    return n, errs


def evaluate_tournaments(conn: sqlite3.Connection, db_path: str, tournament_ids: list[int], workers: Optional[int] = None,
                         log=lambda s: None) -> dict:
    if not tournament_ids:
        return {"spots": 0, "errors": 0}
    stakes = {r["id"]: r["stake"] for r in conn.execute(f"SELECT id, stake FROM tournaments WHERE id IN ({','.join('?' * len(tournament_ids))})", tournament_ids)}
    jobs = [(tid, stakes[tid], labels_for(conn, tid)) for tid in tournament_ids if tid in stakes]
    workers = workers or max(1, min(8, (os.cpu_count() or 2) - 1))
    total = errs = 0
    if workers <= 1 or len(jobs) < 4:
        _init_worker(db_path)
        for job in jobs:
            n, e = write_results(conn, _work(job))
            total += n
            errs += e
    else:
        ctx = mp.get_context("spawn") if os.name != "posix" else mp.get_context("fork")
        with ctx.Pool(workers, initializer=_init_worker, initargs=(db_path,)) as pool:
            done = 0
            for res in pool.imap_unordered(_work, jobs, chunksize=4):
                n, e = write_results(conn, res)
                total += n
                errs += e
                done += 1
                if done % 100 == 0:
                    log(f"  décisions : {done}/{len(jobs)} tournois")
    return {"spots": total, "errors": errs, "tournaments": len(jobs), "workers": workers}

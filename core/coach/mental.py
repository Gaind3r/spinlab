"""Coach de séance, volet mental (3.7, 7.6) : échauffement 2–3 min, carte « injection de logique » rédigée par le joueur,
cool-down avec mental hand history et note A/B/C. Scripts dans `knowledge/mental_scripts.yaml` (version, date,
étiquette [COACH]/[SCIENCE], sources). Textes en français simple ; aucune IA : des gabarits remplis de chiffres.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

import yaml

from core import KNOWLEDGE_DIR
from core.coach.leaks import choose_theme, leak_table
from core.coach.sessions import PARIS
from core.coach.tilt import session_cfg
from core.decision.families import FAMILIES_FR
from db import get_setting, now_iso, set_setting

SCRIPTS_PATH = KNOWLEDGE_DIR / "mental_scripts.yaml"
LOGIC_CARD_KEY = "logic_card"
GRADES = ("A", "B", "C")
RECALL_QUESTIONS = 10


@lru_cache(maxsize=1)
def scripts() -> dict:
    return yaml.safe_load(SCRIPTS_PATH.read_text(encoding="utf-8"))


def _meta() -> dict:
    s = scripts()
    return {"version": s.get("version"), "date": str(s.get("date")), "label": s.get("label", "[COACH]"), "sources": list(s.get("sources", []))}


# ----------------------------------------------------------------------------------------------------------------
# échauffement
# ----------------------------------------------------------------------------------------------------------------
def current_theme(conn: sqlite3.Connection) -> dict:
    raw = get_setting(conn, "theme_current")
    if raw:
        t = json.loads(raw)
        if t.get("family"):
            t.setdefault("label", FAMILIES_FR.get(t["family"], t["family"]))
            return t
    return choose_theme(conn)


def improving_families(conn: sqlite3.Connection, limit: int = 3) -> list[dict]:
    """Familles dont la tendance 4 semaines s'améliore (coût récent < coût des 4 semaines précédentes), avec n."""
    table = leak_table(conn)
    out = []
    for d in table["leaks"]:
        if d["prev_n"] > 0 and d["trend_4w"] > 0:
            out.append({"family": d["family"], "label": d["label"], "trend_4w": d["trend_4w"], "recent_n": d["recent_n"], "prev_n": d["prev_n"],
                        "text": f"{d['label']} ({_fmt(d['trend_4w'])} jetons/100 parties sur 4 semaines, n = {d['prev_n']} → {d['recent_n']})"})
    out.sort(key=lambda d: -d["trend_4w"])
    return out[:limit]


def recall_nodes(conn: sqlite3.Connection, limit: int = RECALL_QUESTIONS) -> list[dict]:
    """Familles / nœuds à réviser pour les 10 questions de rappel : items d'entraînement actifs par échéance (pas les
    items eux-mêmes), à défaut les nœuds des fuites les plus coûteuses."""
    rows = conn.execute("""SELECT category, node_key, COUNT(*) AS n, MIN(due_at) AS due FROM training_items WHERE active = 1
                           GROUP BY category, node_key ORDER BY due ASC, n DESC LIMIT ?""", (limit,)).fetchall()
    out = [{"category": r["category"], "node_key": r["node_key"], "items": r["n"], "due_at": r["due"], "source": "entraîneur"} for r in rows]
    if len(out) < limit:
        seen = {(o["category"], o["node_key"]) for o in out}
        for d in leak_table(conn)["leaks"]:
            if len(out) >= limit:
                break
            key = (d["family"], None)
            if key not in seen and d["n"] >= 3:
                seen.add(key)
                out.append({"category": d["family"], "node_key": None, "items": d["n"], "due_at": None, "source": "fuite",
                            "label": d["label"]})
    return out


def _rules_text() -> str:
    r = session_cfg()["rules"]
    return (f"{r['tables_max']} tables max, {r['duration_max_min']} min max, pas après minuit, plafond −{r['daily_loss_cap_eur']} €/jour, "
            f"pause {r['pause_after_two_cooler_bustouts_min']} min après deux éliminations sur coolers")


def _fmt(x: Optional[float], d: int = 1) -> str:
    return "—" if x is None else f"{x:+.{d}f}".replace(".", ",")


def warmup(conn: sqlite3.Connection) -> dict:
    """Script d'échauffement 2–3 min : respiration, téléphone, thème, fuites qui s'améliorent, rappel (familles/nœuds),
    carte de logique, règles de séance, objectif de process."""
    s = scripts()["warmup"]
    theme = current_theme(conn)
    fixed = improving_families(conn)
    recall = recall_nodes(conn)
    theme_txt = theme.get("label") or "pas assez de données"
    if theme.get("n") is not None and theme.get("chips_per_100") is not None:
        theme_txt += f" ({_fmt(theme['chips_per_100'])} jetons/100 parties, n = {theme['n']})"
    fixed_txt = " ; ".join(f["text"] for f in fixed) if fixed else "rien de mesurable encore (il faut deux fenêtres de 4 semaines)"
    recall_txt = ", ".join((r.get("label") or r["category"]) + (f" · {r['node_key']}" if r.get("node_key") else "") for r in recall) if recall else "aucun item en attente"
    fills = {"theme": theme_txt, "fixed_leaks": fixed_txt, "recall": recall_txt, "rules": _rules_text()}
    steps = []
    total = 0
    for st in s["steps"]:
        text = st["text"].format(**fills)
        steps.append({"key": st["key"], "seconds": int(st.get("seconds", 0)), "text": text, "done": False})
        total += int(st.get("seconds", 0))
    return {**_meta(), "duration_min": f"{s['duration_min'][0]}–{s['duration_min'][1]}", "total_seconds": total, "steps": steps,
            "theme": theme, "fixed_leaks": fixed, "recall": recall, "logic_card": logic_card(conn)["text"],
            "texts": [f"Échauffement ({s['duration_min'][0]}–{s['duration_min'][1]} min, {total} s au script)"] + [st["text"] for st in steps]}


# ----------------------------------------------------------------------------------------------------------------
# carte « injection de logique »
# ----------------------------------------------------------------------------------------------------------------
def logic_card(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT value, updated_at FROM settings WHERE key = ?", (LOGIC_CARD_KEY,)).fetchone()
    if row and row["value"].strip():
        return {"text": row["value"], "custom": True, "updated_at": row["updated_at"], "label": "[COACH] carte écrite par le joueur",
                "lines": [ln for ln in row["value"].splitlines() if ln.strip()]}
    default = scripts()["logic_card_default"].strip()
    return {"text": default, "custom": False, "updated_at": None, "label": "[COACH] carte par défaut (à réécrire avec tes mots)",
            "lines": [ln for ln in default.splitlines() if ln.strip()]}


def set_logic_card(conn: sqlite3.Connection, text: str) -> dict:
    text = (text or "").strip()
    if not text:
        with conn:
            conn.execute("DELETE FROM settings WHERE key = ?", (LOGIC_CARD_KEY,))
        return logic_card(conn)
    set_setting(conn, LOGIC_CARD_KEY, text)
    return logic_card(conn)


# ----------------------------------------------------------------------------------------------------------------
# cool-down : mental hand history + note A/B/C
# ----------------------------------------------------------------------------------------------------------------
def cooldown_template() -> dict:
    c = scripts()["cooldown"]
    return {**_meta(), "title": c["title"], "fields": [dict(f) for f in c["fields"]], "grades": dict(c["grades"]), "note": c["note"],
            "inchworm": scripts().get("inchworm", {}).get("text", ""),
            "texts": [c["title"]] + [f"{f['label']} : {f['prompt']}" for f in c["fields"]]
            + [f"Note {g} : {t}" for g, t in c["grades"].items()] + [c["note"]]}


def _session_for_date(conn: sqlite3.Connection, session_date: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM sessions WHERE date = ? ORDER BY start_at DESC LIMIT 1", (session_date,)).fetchone()


def save_cooldown(conn: sqlite3.Connection, session_date: str, answers: dict, grade: str, note: Optional[str] = None) -> dict:
    """Écrit le cool-down dans `sessions.mental_json` de la séance du jour (date de Paris `AAAA-MM-JJ`) ; crée la séance
    si elle n'existe pas encore (import pas encore fait). La note R8 (`grade`) n'est écrasée que si la séance est créée ici."""
    grade = (grade or "").strip().upper()
    if grade not in GRADES:
        raise ValueError(f"note invalide : {grade!r} (attendu A, B ou C)")
    try:
        datetime.strptime(session_date, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("date attendue au format AAAA-MM-JJ (heure de Paris)") from exc
    keys = [f["key"] for f in scripts()["cooldown"]["fields"]]
    clean = {k: str(answers.get(k, "") or "").strip() for k in keys}
    payload = {"answers": clean, "grade": grade, "saved_at": now_iso(), "label": "[COACH] mental hand history (Tendler)"}
    if note:
        payload["note"] = note
    row = _session_for_date(conn, session_date)
    with conn:
        if row:
            prev = json.loads(row["mental_json"]) if row["mental_json"] else {}
            history = prev.get("history", [])
            if prev.get("answers"):
                history.append({k: prev[k] for k in ("answers", "grade", "saved_at") if k in prev})
            payload["history"] = history[-20:]
            conn.execute("UPDATE sessions SET mental_json = ?, note = COALESCE(?, note) WHERE id = ?",
                         (json.dumps(payload, ensure_ascii=False), note, row["id"]))
            sid = row["id"]
        else:
            start = datetime.strptime(session_date, "%Y-%m-%d").replace(tzinfo=PARIS).astimezone(timezone.utc)
            iso = start.isoformat()
            cur = conn.execute("""INSERT INTO sessions(date, start_at, end_at, tables_max, games, result_eur, cev, rules_json, tilt_signals_json,
                                  grade, note, mental_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                               (session_date, iso, iso, None, 0, None, None, None, None, grade, note, json.dumps(payload, ensure_ascii=False)))
            sid = int(cur.lastrowid)
    return {"session_id": sid, "session_date": session_date, "created": row is None, **payload}


def load_cooldown(conn: sqlite3.Connection, session_date: str) -> Optional[dict]:
    row = _session_for_date(conn, session_date)
    if not row or not row["mental_json"]:
        return None
    return {"session_id": row["id"], "session_date": row["date"], "r8_grade": row["grade"], **json.loads(row["mental_json"])}


def recent_cooldowns(conn: sqlite3.Connection, limit: int = 10) -> list[dict]:
    rows = conn.execute("SELECT id, date, grade, mental_json FROM sessions WHERE mental_json IS NOT NULL ORDER BY date DESC, start_at DESC LIMIT ?", (limit,)).fetchall()
    return [{"session_id": r["id"], "session_date": r["date"], "r8_grade": r["grade"], **json.loads(r["mental_json"])} for r in rows]

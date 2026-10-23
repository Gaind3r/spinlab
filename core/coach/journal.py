"""Journal « hypothèse → drill → relance du filtre » (7.7) sur la table `journal`.

Genres : `hypothese` (ce que le joueur pense perdre et pourquoi), `drill` (ce qu'il a travaillé), `relance` (le filtre relancé
sur les vraies mains : chiffres de transfert), `mental` (cool-down, carte), `note`. `theme_timeline` aligne les entrées
d'un thème avec les chiffres de transfert calculés par `core.coach.weekly.transfer_report`.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.coach.sessions import PARIS
from core.decision.families import FAMILIES_FR
from db import get_setting, now_iso

KINDS = ("hypothese", "drill", "relance", "mental", "note")
KINDS_FR = {"hypothese": "hypothèse", "drill": "drill", "relance": "relance du filtre", "mental": "mental", "note": "note"}


def add_entry(conn: sqlite3.Connection, kind: str, text: str, theme: Optional[str] = None, data: Optional[dict] = None,
              created_at: Optional[str] = None) -> int:
    if kind not in KINDS:
        raise ValueError(f"genre inconnu : {kind!r} (attendu : {', '.join(KINDS)})")
    text = (text or "").strip()
    if not text:
        raise ValueError("texte vide")
    with conn:
        cur = conn.execute("INSERT INTO journal(created_at, kind, theme, text, data_json) VALUES (?,?,?,?,?)",
                           (created_at or now_iso(), kind, theme, text, json.dumps(data, ensure_ascii=False, default=str) if data else None))
    return int(cur.lastrowid)


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["data"] = json.loads(d.pop("data_json")) if d.get("data_json") else None
    d["kind_fr"] = KINDS_FR.get(d["kind"], d["kind"])
    d["theme_label"] = FAMILIES_FR.get(d["theme"], d["theme"]) if d.get("theme") else None
    try:
        d["created_paris"] = datetime.fromisoformat(d["created_at"].replace("Z", "+00:00")).astimezone(PARIS).strftime("%d/%m/%Y %Hh%M")
    except ValueError:
        d["created_paris"] = d["created_at"]
    return d


def list_entries(conn: sqlite3.Connection, limit: int = 100, kind: Optional[str] = None, theme: Optional[str] = None) -> list[dict]:
    conds, params = [], []
    if kind:
        conds.append("kind = ?")
        params.append(kind)
    if theme:
        conds.append("theme = ?")
        params.append(theme)
    where = f" WHERE {' AND '.join(conds)}" if conds else ""
    rows = conn.execute(f"SELECT * FROM journal{where} ORDER BY created_at DESC, id DESC LIMIT ?", params + [limit]).fetchall()
    return [_row(r) for r in rows]


def delete_entry(conn: sqlite3.Connection, entry_id: int) -> bool:
    with conn:
        cur = conn.execute("DELETE FROM journal WHERE id = ?", (entry_id,))
    return cur.rowcount > 0


def theme_start(conn: sqlite3.Connection, family: str, entries: Optional[list[dict]] = None) -> str:
    """Début du thème : clé `theme_current` du pipeline si c'est ce thème, sinon la première entrée du journal, sinon 28 j."""
    raw = get_setting(conn, "theme_current")
    if raw:
        cur = json.loads(raw)
        if cur.get("family") == family and cur.get("since"):
            return cur["since"]
        if cur.get("previous") == family and cur.get("previous_since"):
            return cur["previous_since"]
    entries = entries if entries is not None else list_entries(conn, limit=1000, theme=family)
    if entries:
        return min(e["created_at"] for e in entries)
    return (datetime.now(timezone.utc) - timedelta(days=28)).isoformat(timespec="seconds").replace("+00:00", "Z")


def theme_timeline(conn: sqlite3.Connection, family: str, stake: Optional[float] = None) -> dict:
    """Entrées du thème (chronologiques) + chiffres de transfert avant / depuis le début du thème."""
    from core.coach.weekly import transfer_report
    entries = list(reversed(list_entries(conn, limit=1000, theme=family)))
    since = theme_start(conn, family, entries)
    transfer = transfer_report(conn, family, since, stake=stake)
    steps = {k: [e for e in entries if e["kind"] == k] for k in KINDS}
    texts = [f"thème « {FAMILIES_FR.get(family, family)} » depuis le {datetime.fromisoformat(since.replace('Z', '+00:00')).astimezone(PARIS).strftime('%d/%m/%Y')} : "
             f"{len(steps['hypothese'])} hypothèse(s), {len(steps['drill'])} drill(s), {len(steps['relance'])} relance(s), {len(steps['mental'])} note(s) mentales"]
    for e in entries:
        texts.append(f"{e['created_paris']} — {e['kind_fr']} : {e['text']}")
    texts.append(transfer["text"])
    missing = [KINDS_FR[k] for k in ("hypothese", "drill", "relance") if not steps[k]]
    if missing:
        texts.append("étape(s) manquante(s) dans le cycle hypothèse → drill → relance : " + ", ".join(missing))
    return {"family": family, "label": FAMILIES_FR.get(family, family), "since": since, "entries": entries,
            "counts": {k: len(v) for k, v in steps.items()}, "transfer": transfer, "missing_steps": missing, "texts": texts}

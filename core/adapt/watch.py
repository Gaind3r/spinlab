"""Surveillance du dossier d'export Winamax. Règle dure : jamais pendant une séance. Le watcher refuse de tourner si
une main de moins de `min_minutes` minutes est détectée (horodatage de la dernière main ou modification de fichier)."""
from __future__ import annotations

import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from core.adapt.pipeline import ImportReport, run_import

_TS_RE = re.compile(r"- (\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) UTC")


def latest_hand_time(folder: Path) -> Optional[datetime]:
    latest: Optional[datetime] = None
    files = sorted(folder.rglob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)[:40]
    for p in files:
        if p.name.endswith("_summary.txt"):
            continue
        try:
            tail = p.read_bytes()[-4000:].decode("utf-8", errors="replace")
        except OSError:
            continue
        for m in _TS_RE.findall(tail):
            dt = datetime.strptime(m, "%Y/%m/%d %H:%M:%S").replace(tzinfo=timezone.utc)
            if latest is None or dt > latest:
                latest = dt
    return latest


def recent_activity(folder: Path, min_minutes: int = 10, now: Optional[datetime] = None) -> Optional[str]:
    """Rend un message si une activité de jeu récente est détectée (séance en cours), sinon None."""
    now = now or datetime.now(timezone.utc)
    folder = Path(folder)
    if not folder.exists():
        return None
    newest_mtime = 0.0
    for p in folder.rglob("*.txt"):
        newest_mtime = max(newest_mtime, p.stat().st_mtime)
    if newest_mtime and now.timestamp() - newest_mtime < min_minutes * 60:
        age = int((now.timestamp() - newest_mtime) / 60)
        return f"un fichier d'historique a été modifié il y a {age} min (< {min_minutes}) : séance en cours ? Import refusé."
    lh = latest_hand_time(folder)
    if lh and now - lh < timedelta(minutes=min_minutes):
        age = int((now - lh).total_seconds() / 60)
        return f"dernière main jouée il y a {age} min (< {min_minutes}) : séance en cours ? Import refusé."
    return None


def watch_folder(conn: sqlite3.Connection, folder: Path, log: Callable[[str], None] = print, min_minutes: int = 10,
                 loop_seconds: Optional[int] = None, max_loops: Optional[int] = None) -> list[ImportReport]:
    """Une passe (ou une boucle) : vérifie l'absence de séance, importe les nouveautés."""
    reports: list[ImportReport] = []
    loops = 0
    while True:
        msg = recent_activity(folder, min_minutes)
        if msg:
            log(f"watch : {msg}")
        else:
            rep = run_import(conn, folder, log=log)
            reports.append(rep)
        loops += 1
        if not loop_seconds or (max_loops and loops >= max_loops):
            break
        time.sleep(loop_seconds)
    return reports

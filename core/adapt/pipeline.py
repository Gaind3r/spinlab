"""Pipeline d'import et d'adaptation continue (6.10). M1 : étapes 1–2 (parser, dédoublonner, stocker, CEV/chance).
Les étapes suivantes (typage, population, verdicts, entraînement, tilt, paliers, rapport) s'enregistrent dans
`POST_IMPORT_STEPS` au fil des jalons : chaque étape reçoit (conn, report) et journalise dans `adapt_log`."""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from core.parser import load_source, load_exclusions
from db import now_iso
from db.repository import upsert_tournament

POST_IMPORT_STEPS: list[tuple[str, Callable[[sqlite3.Connection, "ImportReport"], Optional[dict]]]] = []


def register_step(name: str):
    def deco(fn):
        POST_IMPORT_STEPS.append((name, fn))
        return fn
    return deco


@dataclass
class ImportReport:
    source: str
    files: int = 0
    tournaments_seen: int = 0
    tournaments_new: int = 0
    hands_new: int = 0
    hands_duplicate: int = 0
    ignored: int = 0
    excluded: int = 0
    errors: list[str] = field(default_factory=list)
    new_tournament_ids: list[int] = field(default_factory=list)
    touched_stakes: list[float] = field(default_factory=list)
    steps: dict[str, dict] = field(default_factory=dict)
    duration_s: float = 0.0

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


def run_import(conn: sqlite3.Connection, source: Path | str, hero: Optional[str] = None,
               log: Callable[[str], None] = lambda s: None, run_steps: bool = True) -> ImportReport:
    t0 = time.time()
    source = Path(source)
    rep = ImportReport(source=str(source))
    exclusions = load_exclusions()
    tournaments = load_source(source, hero=hero, exclusions=exclusions, errors=rep.errors)
    rep.tournaments_seen = len(tournaments)
    stakes: set[float] = set()
    with conn:
        for t in tournaments:
            before = conn.execute("SELECT 1 FROM tournaments WHERE id = ?", (t.id,)).fetchone() is None
            new, dup = upsert_tournament(conn, t)
            rep.hands_new += new
            rep.hands_duplicate += dup
            if t.ignored:
                rep.ignored += 1
            elif t.excluded:
                rep.excluded += 1
            if before and not t.ignored:
                rep.tournaments_new += 1
                rep.new_tournament_ids.append(t.id)
                stakes.add(t.stake)
        rep.touched_stakes = sorted(stakes)
        conn.execute(
            "INSERT INTO imports(run_at, source, files, tournaments_new, hands_new, hands_duplicate, detail_json) VALUES (?,?,?,?,?,?,?)",
            (now_iso(), str(source), rep.tournaments_seen, rep.tournaments_new, rep.hands_new, rep.hands_duplicate,
             json.dumps({"errors": rep.errors[:50], "ignored": rep.ignored, "excluded": rep.excluded})),
        )
    log(f"import : {rep.tournaments_seen} tournois lus, {rep.tournaments_new} nouveaux, {rep.hands_new} mains nouvelles, "
        f"{rep.hands_duplicate} doublons ignorés, {rep.ignored} ignorés (freeroll/non Expresso), {rep.excluded} hors totaux")
    for e in rep.errors[:10]:
        log(f"  avertissement : {e}")
    if run_steps:
        for name, fn in POST_IMPORT_STEPS:
            ts = time.time()
            try:
                detail = fn(conn, rep) or {}
            except Exception as exc:  # une étape qui casse ne bloque pas l'import
                detail = {"error": repr(exc)}
                log(f"  étape {name} : erreur {exc!r}")
            rep.steps[name] = detail
            with conn:
                conn.execute("INSERT INTO adapt_log(run_at, step, detail_json, duration_ms) VALUES (?,?,?,?)",
                             (now_iso(), name, json.dumps(detail, default=str)[:20000], int((time.time() - ts) * 1000)))
            log(f"  étape {name} : {int((time.time() - ts) * 1000)} ms")
    rep.duration_s = round(time.time() - t0, 2)
    return rep

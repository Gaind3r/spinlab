"""Écriture / lecture des observables (`villain_events`) et des étiquettes (`villain_labels`) par tournoi."""
from __future__ import annotations

import json
import sqlite3

from core.typing.classifier import Label
from core.typing.events import VillainEvent


def store_labels(conn: sqlite3.Connection, tournament_id: int, labels: dict[str, Label],
                 events: list[VillainEvent]) -> None:
    """Remplace tout ce qui existe pour ce tournoi : observables puis étiquettes (evidence en JSON)."""
    conn.execute("DELETE FROM villain_events WHERE tournament_id = ?", (tournament_id,))
    conn.execute("DELETE FROM villain_labels WHERE tournament_id = ?", (tournament_id,))
    conn.executemany(
        "INSERT INTO villain_events(tournament_id, player, event, street, hand_id, weight, detail_json) "
        "VALUES (?,?,?,?,?,?,?)",
        [(tournament_id, e.player, e.event, e.street, e.hand_id, e.weight, json.dumps(e.detail, ensure_ascii=False))
         for e in events])
    conn.executemany(
        "INSERT INTO villain_labels(tournament_id, player, label, sublabels, confidence, score_rec, score_reg, "
        "evidence_json) VALUES (?,?,?,?,?,?,?,?)",
        [(tournament_id, p, lab.label, json.dumps(lab.sublabels, ensure_ascii=False), lab.confidence, lab.score_rec,
          lab.score_reg, json.dumps({"hands": lab.hands, "effective_label": lab.effective_label, "stake": lab.stake,
                                     "memory": lab.memory, "evidence": lab.evidence}, ensure_ascii=False))
         for p, lab in labels.items()])
    conn.commit()


def load_labels(conn: sqlite3.Connection, tournament_id: int) -> dict[str, Label]:
    out: dict[str, Label] = {}
    for r in conn.execute("SELECT * FROM villain_labels WHERE tournament_id = ? ORDER BY player", (tournament_id,)):
        extra = json.loads(r["evidence_json"]) if r["evidence_json"] else {}
        out[r["player"]] = Label(
            player=r["player"], label=r["label"], sublabels=json.loads(r["sublabels"]) if r["sublabels"] else [],
            confidence=r["confidence"] or 0.0, score_rec=r["score_rec"] or 0.0, score_reg=r["score_reg"] or 0.0,
            evidence=extra.get("evidence", []), hands=int(extra.get("hands", 0)),
            effective_label=extra.get("effective_label", r["label"]), stake=extra.get("stake"),
            memory=extra.get("memory"))
    return out


def load_events(conn: sqlite3.Connection, tournament_id: int) -> list[VillainEvent]:
    return [VillainEvent(tournament_id=r["tournament_id"], player=r["player"], event=r["event"], street=r["street"],
                         hand_id=r["hand_id"], weight=r["weight"],
                         detail=json.loads(r["detail_json"]) if r["detail_json"] else {})
            for r in conn.execute("SELECT * FROM villain_events WHERE tournament_id = ? ORDER BY id", (tournament_id,))]


def label_counts(conn: sqlite3.Connection, where: str = "", params: tuple = ()) -> dict:
    """Répartition rec / reg / unknown des étiquettes stockées (filtre SQL optionnel sur `villain_labels`)."""
    q = "SELECT label, COUNT(*) AS n FROM villain_labels" + (f" WHERE {where}" if where else "") + " GROUP BY label"
    counts = {r["label"]: r["n"] for r in conn.execute(q, params)}
    return {k: counts.get(k, 0) for k in ("rec", "reg", "unknown")}

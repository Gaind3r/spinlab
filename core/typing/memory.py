"""Mémoire par pseudo (`villain_memory`) : créée seulement à partir de `memory_min_hands` (100) mains cumulées.

Les étiquettes restent par partie ; la mémoire ne sert que de prior quand une partie ne montre rien (regs
récurrents, surtout ≥ 10 €). `label_history` = liste JSON des étiquettes par tournoi.
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from typing import Optional

from core.typing.classifier import Label, load_markers_cfg
from db import now_iso


def cumulative_hands(conn: sqlite3.Connection, player: str) -> tuple[int, int]:
    """(mains cumulées, tournois) du pseudo dans `hand_players`, héros exclu."""
    row = conn.execute(
        "SELECT COUNT(*) AS n, COUNT(DISTINCT h.tournament_id) AS t FROM hand_players hp "
        "JOIN hands h ON h.id = hp.hand_id WHERE hp.name = ? AND hp.is_hero = 0", (player,)).fetchone()
    return (int(row["n"]), int(row["t"])) if row else (0, 0)


def _history_entry(tournament_id: int, label: Label, n_hands: int) -> dict:
    return {"tournament_id": tournament_id, "label": label.label, "effective_label": label.effective_label,
            "sublabels": list(label.sublabels), "score_rec": label.score_rec, "score_reg": label.score_reg,
            "confidence": label.confidence, "hands": n_hands, "stake": label.stake}


def _stats(history: list[dict]) -> dict:
    labels = Counter(e["label"] for e in history)
    subs = Counter(s for e in history for s in e.get("sublabels", []))
    n = len(history)
    majority, share = (None, 0.0)
    if n:
        majority, cnt = labels.most_common(1)[0]
        share = cnt / n
    return {"rec": labels.get("rec", 0), "reg": labels.get("reg", 0), "unknown": labels.get("unknown", 0),
            "tournaments_labelled": n, "majority_label": majority, "majority_share": round(share, 3),
            "sublabels": dict(subs.most_common(6)), "last_label": history[-1]["label"] if history else None}


def update_memory(conn: sqlite3.Connection, tournament_id: int, labels: dict[str, Label],
                  n_hands_by_player: dict[str, int], min_hands: Optional[int] = None) -> list[str]:
    """Met à jour `villain_memory` pour les pseudos ayant ≥ `memory_min_hands` mains cumulées. Rend les pseudos
    mémorisés. Une entrée existante pour ce tournoi est remplacée (re-typage idempotent)."""
    threshold = int(min_hands if min_hands is not None else load_markers_cfg().get("memory_min_hands", 100))
    stored: list[str] = []
    for player, label in labels.items():
        hands, tournaments = cumulative_hands(conn, player)
        if hands < threshold:
            continue
        row = conn.execute("SELECT label_history FROM villain_memory WHERE player = ?", (player,)).fetchone()
        history = json.loads(row["label_history"]) if row and row["label_history"] else []
        history = [e for e in history if e.get("tournament_id") != tournament_id]
        history.append(_history_entry(tournament_id, label, int(n_hands_by_player.get(player, label.hands))))
        history.sort(key=lambda e: e["tournament_id"])
        conn.execute(
            "INSERT INTO villain_memory(player, hands, tournaments, label_history, stats_json, updated_at) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(player) DO UPDATE SET hands = excluded.hands, "
            "tournaments = excluded.tournaments, label_history = excluded.label_history, "
            "stats_json = excluded.stats_json, updated_at = excluded.updated_at",
            (player, hands, tournaments, json.dumps(history, ensure_ascii=False),
             json.dumps(_stats(history), ensure_ascii=False), now_iso()))
        stored.append(player)
    conn.commit()
    return stored


def recall(conn: sqlite3.Connection, player: str) -> Optional[dict]:
    """Mémoire d'un pseudo : {player, hands, tournaments, label_history, stats, majority_label, majority_share,
    updated_at} ou None s'il n'a pas atteint le seuil."""
    row = conn.execute("SELECT * FROM villain_memory WHERE player = ?", (player,)).fetchone()
    if not row:
        return None
    history = json.loads(row["label_history"]) if row["label_history"] else []
    stats = json.loads(row["stats_json"]) if row["stats_json"] else _stats(history)
    return {"player": row["player"], "hands": row["hands"], "tournaments": row["tournaments"],
            "label_history": history, "stats": stats, "majority_label": stats.get("majority_label"),
            "majority_share": stats.get("majority_share", 0.0), "updated_at": row["updated_at"]}


def recall_many(conn: sqlite3.Connection, players: list[str]) -> dict[str, dict]:
    out = {}
    for p in players:
        m = recall(conn, p)
        if m:
            out[p] = m
    return out

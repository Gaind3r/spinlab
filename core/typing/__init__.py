"""Typage des adversaires (6.9) : observables → marqueurs (`knowledge/markers.yaml`) → étiquettes par partie,
mémoire par pseudo à partir de 100 mains, stockage SQLite. Décisions dans `core/typing/NOTES_TYPING.md`."""
from __future__ import annotations

import sqlite3
from collections import Counter
from typing import Optional

from core.typing.classifier import (  # noqa: F401
    LABELS,
    Label,
    classify_player_events,
    classify_tournament,
    explain_label_fr,
    load_markers_cfg,
)
from core.typing.events import (  # noqa: F401
    HANDCLASS_SOURCE,
    NASH_SOURCE,
    VillainEvent,
    events_by_player,
    extract_villain_events,
    hand_events,
    hand_strength,
)
from core.typing.memory import cumulative_hands, recall, recall_many, update_memory  # noqa: F401
from core.typing.store import label_counts, load_events, load_labels, store_labels  # noqa: F401


def type_tournaments(conn: sqlite3.Connection, tournament_ids: list[int], stake_by_id: Optional[dict] = None,
                     use_memory: bool = True) -> dict:
    """Charge les mains de chaque tournoi, classe les adversaires, stocke, met à jour la mémoire. Rend des
    compteurs : tournois, joueurs, rec / reg / unknown (étiquettes brutes), effective_rec / effective_reg /
    effective_unknown (étiquettes appliquées), memorised (pseudos mis en mémoire)."""
    from db.repository import load_tournament_hands

    stake_by_id = dict(stake_by_id or {})
    counts: Counter = Counter()
    sub_counts: Counter = Counter()
    memorised: set[str] = set()
    for tid in tournament_ids:
        hands = load_tournament_hands(conn, tid)
        if not hands:
            continue
        stake = stake_by_id.get(tid)
        if stake is None:
            row = conn.execute("SELECT stake FROM tournaments WHERE id = ?", (tid,)).fetchone()
            stake = float(row["stake"]) if row else round(hands[0].buyin + hands[0].fee, 2)
        players = sorted({p.name for h in hands for p in h.players if p.name != h.hero})
        memory = recall_many(conn, players) if use_memory else {}
        labels = classify_tournament(hands, stake, memory=memory)
        events = extract_villain_events(hands)
        store_labels(conn, tid, labels, events)
        n_hands = {p: lab.hands for p, lab in labels.items()}
        memorised.update(update_memory(conn, tid, labels, n_hands))
        counts["tournaments"] += 1
        for lab in labels.values():
            counts["players"] += 1
            counts[lab.label] += 1
            counts["effective_" + lab.effective_label] += 1
            sub_counts.update(lab.sublabels)
    out = {k: counts.get(k, 0) for k in ("tournaments", "players", "rec", "reg", "unknown", "effective_rec",
                                          "effective_reg", "effective_unknown")}
    out["sublabels"] = dict(sub_counts.most_common())
    out["memorised"] = sorted(memorised)
    return out

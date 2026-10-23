"""Séances et contexte de main : regroupement des parties en séances (écart > 45 min = nouvelle séance), nombre de
tables ouvertes à l'instant d'une main, minute de séance, après minuit (Paris), fenêtre post-perte (12 mains après
une main perdue ≥ 20 BB, Smith, Levere & Kurtzman 2009)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Sequence
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
SESSION_GAP_MIN = 45
POST_LOSS_HANDS = 12
POST_LOSS_BB = 20


@dataclass
class Session:
    start: datetime
    end: datetime
    tournament_ids: list[int] = field(default_factory=list)
    tables_max: int = 1
    result_eur: float = 0.0
    cev: float = 0.0
    games: int = 0

    @property
    def date_paris(self) -> str:
        return self.start.astimezone(PARIS).strftime("%Y-%m-%d")

    @property
    def duration_min(self) -> int:
        return int((self.end - self.start).total_seconds() / 60)


def build_sessions(tournaments: Sequence[dict], gap_min: int = SESSION_GAP_MIN) -> list[Session]:
    """`tournaments` : dicts {id, started_at, ended_at, hero_result_eur, cev} triés par début."""
    sessions: list[Session] = []
    cur: Optional[Session] = None
    for t in sorted(tournaments, key=lambda x: x["started_at"]):
        start, end = t["started_at"], t.get("ended_at") or t["started_at"]
        if cur is None or start - cur.end > timedelta(minutes=gap_min):
            cur = Session(start=start, end=end)
            sessions.append(cur)
        cur.end = max(cur.end, end)
        cur.tournament_ids.append(t["id"])
        cur.result_eur += t.get("hero_result_eur") or 0.0
        cur.cev += t.get("cev") or 0.0
        cur.games += 1
    # tables ouvertes : maximum de tournois qui se chevauchent
    by_id = {t["id"]: t for t in tournaments}
    for s in sessions:
        s.tables_max = max((tables_open_at(by_id, s.tournament_ids, by_id[i]["started_at"] + timedelta(seconds=1)) for i in s.tournament_ids), default=1)
    return sessions


def tables_open_at(by_id: dict, ids: Sequence[int], when: datetime) -> int:
    n = 0
    for i in ids:
        t = by_id[i]
        end = t.get("ended_at") or t["started_at"]
        if t["started_at"] <= when <= end:
            n += 1
    return max(1, n)


def hand_context(hand_time: datetime, tournament_id: int, sessions: list[Session], by_id: dict,
                 prev_results_bb: Sequence[float]) -> dict:
    """Contexte d'un spot : tables ouvertes, minute de séance, après minuit, fenêtre post-perte."""
    sess = next((s for s in sessions if tournament_id in s.tournament_ids), None)
    ctx = {"tables_open": tables_open_at(by_id, sess.tournament_ids, hand_time) if sess else 1,
           "session_minute": int((hand_time - sess.start).total_seconds() / 60) if sess else 0,
           "after_midnight": 0 <= hand_time.astimezone(PARIS).hour < 6,
           "post_loss_window": any(r <= -POST_LOSS_BB for r in list(prev_results_bb)[-POST_LOSS_HANDS:])}
    return ctx

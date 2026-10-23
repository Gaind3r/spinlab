"""Bilan d'une période à partir de la base : CEV (deux méthodes), fourchettes, euros, chance des cartes (base =
parties avant la période, rétrécissement), zones, positions, tapis. Les objets rendus réutilisent `summarize()`."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from core.luck.aggregate import TournamentResult, summarize
from core.luck.cev import HandLuck
from db.repository import parse_iso

CARD_LUCK_SHRINK = 100   # occasions de prior vers la moyenne (choix d'ingénierie, voir NOTES.md)


@dataclass
class RowTournament:
    """Vue minimale d'un tournoi depuis la base, suffisante pour `summarize()`."""
    id: int
    stake: float
    started_at: datetime
    hero_place: Optional[int]
    hero_won_eur: float
    hero_result_eur: float
    multiplier: Optional[float]
    counted: bool
    excluded: bool
    has_summary: bool
    hero_result_chips: int
    hand_count: int


def _row_tournament(r: sqlite3.Row) -> RowTournament:
    return RowTournament(id=r["id"], stake=r["stake"], started_at=parse_iso(r["started_at"]), hero_place=r["hero_place"],
                         hero_won_eur=r["hero_won_eur"] or 0.0, hero_result_eur=r["hero_result_eur"] or 0.0,
                         multiplier=r["multiplier"], counted=not (r["excluded"] or r["ignored"]), excluded=bool(r["excluded"]),
                         has_summary=bool(r["has_summary"]), hero_result_chips=r["hero_result_chips"] or 0,
                         hand_count=r["hand_count"])


def _where(since: Optional[datetime], until: Optional[datetime], stake: Optional[float], counted_only: bool = True):
    conds = ["ignored = 0"]
    params: list = []
    if counted_only:
        conds.append("excluded = 0")
    if since:
        conds.append("started_at >= ?")
        params.append(since.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"))
    if until:
        conds.append("started_at <= ?")
        params.append(until.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"))
    if stake is not None:
        conds.append("ABS(stake - ?) < 0.001")
        params.append(stake)
    return " AND ".join(conds), params


def card_luck_table(conn: sqlite3.Connection, base_until: Optional[datetime], base_stake: Optional[float] = None,
                    shrink: int = CARD_LUCK_SHRINK) -> dict:
    """Moyennes de jetons (chance des tapis retirée) par (joueurs, décile) sur la base, rétrécies vers la moyenne."""
    where, params = _where(None, base_until, base_stake)
    q = f"""SELECT h.players_count AS n, h.hero_decile AS d, h.hero_result_chips - h.luck_hero_called AS adj
            FROM hands h JOIN tournaments t ON t.id = h.tournament_id
            WHERE {where} AND h.hero_decile IS NOT NULL"""
    if base_until:
        # strictement avant le début de la période
        q = q.replace("started_at <= ?", "started_at < ?")
    sums: dict = {}
    cnt: dict = {}
    tot: dict = {}
    totn: dict = {}
    for r in conn.execute(q, params):
        key = (min(r["n"], 3), r["d"])
        sums[key] = sums.get(key, 0.0) + r["adj"]
        cnt[key] = cnt.get(key, 0) + 1
        tot[key[0]] = tot.get(key[0], 0.0) + r["adj"]
        totn[key[0]] = totn.get(key[0], 0) + 1
    overall = {n: tot[n] / totn[n] for n in tot}
    means = {k: (sums[k] + shrink * overall[k[0]]) / (cnt[k] + shrink) for k in sums}
    return {"means": means, "overall": overall, "counts": cnt, "n_hands": sum(cnt.values()), "shrink": shrink}


def period_results(conn: sqlite3.Connection, since: Optional[datetime] = None, until: Optional[datetime] = None,
                   stake: Optional[float] = None, base_until: Optional[datetime] = None,
                   card_base_stake: Optional[float] = None) -> list[TournamentResult]:
    where, params = _where(since, until, stake)
    trows = conn.execute(f"SELECT * FROM tournaments WHERE {where} ORDER BY started_at", params).fetchall()
    if not trows:
        return []
    first_start = parse_iso(trows[0]["started_at"])
    table = card_luck_table(conn, base_until or since or first_start, card_base_stake)
    ids = [r["id"] for r in trows]
    hands_by_t: dict[int, list[sqlite3.Row]] = {i: [] for i in ids}
    for i in range(0, len(ids), 400):
        chunk = ids[i:i + 400]
        q = f"""SELECT tournament_id, hero_result_chips, luck_last_action, luck_hero_called, zone, position_zone,
                       hero_decile, players_count, allin_street, allin_equity, allin_won, luck_json
                FROM hands WHERE tournament_id IN ({','.join('?' * len(chunk))})"""
        for h in conn.execute(q, chunk):
            hands_by_t[h["tournament_id"]].append(h)
    out: list[TournamentResult] = []
    for tr in trows:
        rt = _row_tournament(tr)
        hs = hands_by_t[rt.id]
        luck = {"last_action": 0.0, "hero_called": 0.0}
        allins = {"last_action": [], "hero_called": []}
        zones = {"last_action": {}, "hero_called": {}}
        positions = {"last_action": {}, "hero_called": {}}
        per_hand = {"last_action": [], "hero_called": []}
        card = 0.0
        for h in hs:
            lj = json.loads(h["luck_json"]) if h["luck_json"] else {}
            for m in ("last_action", "hero_called"):
                lk = h["luck_last_action"] if m == "last_action" else h["luck_hero_called"]
                luck[m] += lk
                per_hand[m].append(lk)
                adj = h["hero_result_chips"] - lk
                zones[m][h["zone"]] = zones[m].get(h["zone"], 0.0) + adj
                positions[m][h["position_zone"]] = positions[m].get(h["position_zone"], 0.0) + adj
                info = lj.get(m, {})
                if info.get("allin"):
                    allins[m].append(HandLuck(allin=True, street=info.get("street"), equity=info.get("equity"),
                                              won=info.get("won"), expected_chips=info.get("expected", 0.0),
                                              actual_chips=info.get("actual", 0.0)))
            if h["hero_decile"] is not None:
                key = (min(h["players_count"], 3), h["hero_decile"])
                if key in table["means"]:
                    card += table["means"][key] - table["overall"][key[0]]
        res = TournamentResult(tournament=rt, chips_real=rt.hero_result_chips, luck=luck, allins=allins, zones=zones,
                               positions=positions, hand_luck=per_hand)
        res.card_luck_chips = card
        out.append(res)
    return out


def period_report(conn: sqlite3.Connection, since: Optional[datetime] = None, until: Optional[datetime] = None,
                  stake: Optional[float] = None, method: str = "hero_called", w_mode: str = "places",
                  base_until: Optional[datetime] = None, n_boot: int = 2000, clip_p: bool = True) -> dict:
    rs = period_results(conn, since, until, stake, base_until)
    rep = summarize(rs, method=method, w_mode=w_mode, n_boot=n_boot, clip_p=clip_p)
    rep["since"] = since.isoformat() if since else None
    rep["until"] = until.isoformat() if until else None
    rep["stake"] = stake
    rep["card_luck_base_hands"] = card_luck_table(conn, base_until or since or (rs[0].started_at if rs else None))["n_hands"] if rs else 0
    return rep

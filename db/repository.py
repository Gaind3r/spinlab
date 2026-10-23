"""Écriture et lecture des tournois / mains / actions dans SQLite, dédoublonnage par HandId, reconstruction des
objets `Hand` pour les moteurs qui en ont besoin (spots, replayer)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Iterable, Optional

from core.luck.cev import METHODS, hand_luck
from core.luck.aggregate import hand_decile, position_of_hero, zone_of_hand
from core.equity import hand_class
from core.models import Action, Hand, HandPlayer, Tournament
from db import now_iso


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# ----------------------------------------------------------------------------------------------------------------
# écriture
# ----------------------------------------------------------------------------------------------------------------
def existing_hand_ids(conn: sqlite3.Connection, ids: Iterable[str]) -> set[str]:
    ids = list(ids)
    out: set[str] = set()
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        q = f"SELECT id FROM hands WHERE id IN ({','.join('?' * len(chunk))})"
        out.update(r[0] for r in conn.execute(q, chunk))
    return out


def upsert_tournament(conn: sqlite3.Connection, t: Tournament) -> tuple[int, int]:
    """Insère le tournoi et ses mains nouvelles. Rend (mains nouvelles, doublons)."""
    s = t.summary
    chips_real = t.hero_result_chips
    conn.execute(
        """INSERT INTO tournaments(id, name, stake, buyin, fee, started_at, ended_at, multiplier, prize_pool, hero_place,
               hero_won_eur, hero_result_eur, hero_result_chips, hand_count, truncated, excluded, ignored, exclusion_reason,
               has_summary, levels_json, source_file, imported_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
               hand_count = MAX(hand_count, excluded.hand_count), truncated = excluded.truncated,
               excluded = excluded.excluded, ignored = excluded.ignored, exclusion_reason = excluded.exclusion_reason,
               has_summary = excluded.has_summary, hero_place = excluded.hero_place, hero_won_eur = excluded.hero_won_eur,
               hero_result_eur = excluded.hero_result_eur, hero_result_chips = excluded.hero_result_chips,
               multiplier = excluded.multiplier, prize_pool = excluded.prize_pool, levels_json = excluded.levels_json,
               ended_at = excluded.ended_at""",
        (t.id, t.name, t.stake, t.buyin, t.fee, _iso(t.started_at), _iso(t.ended_at) if t.ended_at else None,
         t.multiplier, s.prize_pool if s else None, t.hero_place, t.hero_won_eur, t.hero_result_eur, chips_real,
         t.hand_count, int(t.truncated), int(t.excluded), int(t.ignored), t.exclusion_reason, int(t.has_summary),
         json.dumps(s.levels) if s else None, t.source_file, now_iso()),
    )
    existing = existing_hand_ids(conn, (h.id for h in t.hands))
    new = 0
    for h in t.hands:
        if h.id in existing:
            continue
        insert_hand(conn, h)
        new += 1
    return new, len(existing)


def insert_hand(conn: sqlite3.Connection, h: Hand) -> None:
    hero = h.hero_player
    lucks = {m: hand_luck(h, m) for m in METHODS}
    hl = lucks["hero_called"]
    conn.execute(
        """INSERT INTO hands(id, tournament_id, idx, played_at, level, level_sb, level_bb, ante, button_seat, players_count,
               board, hero_cards, hero_position, hero_stack_start, hero_result_chips, pot_final, winners, went_to_showdown,
               allin, hero_decile, zone, position_zone, luck_last_action, luck_hero_called, allin_street, allin_equity,
               allin_won, luck_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (h.id, h.tournament_id, h.idx, _iso(h.played_at), h.level, h.sb, h.bb, h.ante, h.button_seat, h.n_players,
         " ".join(h.board) if h.board else None, h.hero_cards, hero.position, hero.stack_start, hero.result, h.total_pot,
         json.dumps([p for p, a, n in h.collected]), int(h.went_to_showdown), int(h.any_allin),
         hand_decile(hand_class(h.hero_cards)) if h.hero_cards else None, zone_of_hand(h), position_of_hero(h),
         lucks["last_action"].luck, hl.luck, hl.street, hl.equity, hl.won,
         json.dumps({m: {"allin": l.allin, "street": l.street, "equity": l.equity, "won": l.won, "layers": l.layers,
                         "expected": l.expected_chips, "actual": l.actual_chips, "note": l.note} for m, l in lucks.items()})),
    )
    conn.executemany(
        """INSERT INTO hand_players(hand_id, name, seat, stack_start_chips, stack_start_bb, position, shown_cards,
               result_chips, is_hero) VALUES (?,?,?,?,?,?,?,?,?)""",
        [(h.id, p.name, p.seat, p.stack_start, round(p.stack_start / h.bb, 2), p.position, p.cards, p.result, int(p.is_hero))
         for p in h.players],
    )
    conn.executemany(
        """INSERT INTO actions(hand_id, street, ord, player, type, amount, to_amount, amount_bb, pot_before, to_call,
               is_allin, stack_before) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(h.id, a.street, a.ord, a.player, a.type, a.amount, a.to_amount, round(a.amount / h.bb, 3), a.pot_before,
          a.to_call, int(a.is_allin), a.stack_before) for a in h.actions],
    )


# ----------------------------------------------------------------------------------------------------------------
# lecture
# ----------------------------------------------------------------------------------------------------------------
def load_hand(conn: sqlite3.Connection, hand_id: str) -> Optional[Hand]:
    row = conn.execute("SELECT h.*, t.name AS tname, t.buyin, t.fee FROM hands h JOIN tournaments t ON t.id = h.tournament_id WHERE h.id = ?", (hand_id,)).fetchone()
    if not row:
        return None
    return _hand_from_rows(conn, row)


def load_tournament_hands(conn: sqlite3.Connection, tournament_id: int) -> list[Hand]:
    rows = conn.execute(
        "SELECT h.*, t.name AS tname, t.buyin, t.fee FROM hands h JOIN tournaments t ON t.id = h.tournament_id "
        "WHERE h.tournament_id = ? ORDER BY h.idx", (tournament_id,)).fetchall()
    return [_hand_from_rows(conn, r) for r in rows]


def _hand_from_rows(conn: sqlite3.Connection, row: sqlite3.Row) -> Hand:
    hero_name = conn.execute("SELECT name FROM hand_players WHERE hand_id = ? AND is_hero = 1", (row["id"],)).fetchone()
    h = Hand(id=row["id"], tournament_id=row["tournament_id"], tournament_name=row["tname"], idx=row["idx"],
             played_at=parse_iso(row["played_at"]), level=row["level"] or 0, sb=row["level_sb"], bb=row["level_bb"],
             ante=row["ante"], button_seat=row["button_seat"], hero=hero_name["name"] if hero_name else "",
             hero_cards=row["hero_cards"], board=row["board"].split() if row["board"] else [], total_pot=row["pot_final"],
             went_to_showdown=bool(row["went_to_showdown"]), buyin=row["buyin"], fee=row["fee"])
    for p in conn.execute("SELECT * FROM hand_players WHERE hand_id = ? ORDER BY seat", (row["id"],)):
        h.players.append(HandPlayer(name=p["name"], seat=p["seat"], stack_start=p["stack_start_chips"], position=p["position"],
                                    cards=p["shown_cards"], is_hero=bool(p["is_hero"])))
    for a in conn.execute("SELECT * FROM actions WHERE hand_id = ? ORDER BY ord", (row["id"],)):
        act = Action(street=a["street"], ord=a["ord"], player=a["player"], type=a["type"], amount=a["amount"],
                     to_amount=a["to_amount"] or 0, pot_before=a["pot_before"], to_call=a["to_call"],
                     stack_before=a["stack_before"] or 0, is_allin=bool(a["is_allin"]))
        h.actions.append(act)
        pl = h.player(a["player"])
        pl.committed += a["amount"]
        if act.type == "fold":
            pl.folded_street = a["street"]
        if act.is_allin:
            pl.is_allin = True
    # ramassé : résultat + engagé
    for p in conn.execute("SELECT name, result_chips FROM hand_players WHERE hand_id = ?", (row["id"],)):
        pl = h.player(p["name"])
        pl.collected = p["result_chips"] + pl.committed
    for p in h.players:
        if p.cards:
            h.shown[p.name] = p.cards
    return h


def tournament_rows(conn: sqlite3.Connection, where: str = "", params: tuple = ()) -> list[sqlite3.Row]:
    q = "SELECT * FROM tournaments" + (f" WHERE {where}" if where else "") + " ORDER BY started_at"
    return conn.execute(q, params).fetchall()


def counts(conn: sqlite3.Connection) -> dict:
    t = conn.execute("SELECT COUNT(*) FROM tournaments WHERE ignored = 0").fetchone()[0]
    c = conn.execute("SELECT COUNT(*) FROM tournaments WHERE ignored = 0 AND excluded = 0").fetchone()[0]
    h = conn.execute("SELECT COUNT(*) FROM hands").fetchone()[0]
    return {"tournaments": t, "counted": c, "hands": h}

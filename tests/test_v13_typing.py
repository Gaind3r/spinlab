"""V13 — classifieur d'adversaire (6.9, section 8).

(a) partie de référence du 21/10 18h22 Paris : le joueur à 47 BB de la main J8o (4 limps SB sur 4) → rec, limpeur ;
(b) open-limp du bouton à 20 BB → rec fort (score ≥ 3) ; (c) zéro limp, 2 BB uniformes, open-shoves 8–12 BB, c-bets ⅓ pot
sur 12 mains → reg ; (d) sans événement → unknown traité en rec sous 10 € ; (e) fixtures : invariants ; (f) data/raw :
distribution plausible. Les mains synthétiques sont écrites en format Winamax et lues par `parse_history_text`.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from core.adapt import run_import
from core.parser import load_source, parse_history_text
from core.typing import (Label, classify_player_events, classify_tournament, explain_label_fr,
                         extract_villain_events, load_labels, load_markers_cfg, recall, store_labels,
                         type_tournaments, update_memory)
from db import connect

HERO = "Hero"
V13_TOURNAMENT = 1206608916          # Expresso du 21/10/2026 16:21 UTC (18h21 Paris) : main J8o à 16:22:48 UTC
V13_PLAYER = "venal_194885"


# ----------------------------------------------------------------------------------------------------------------
# mains synthétiques (format Winamax)
# ----------------------------------------------------------------------------------------------------------------
def _hand_text(idx: int, button_seat: int, seats: list[tuple[int, str, int]], sb: int, bb: int,
               lines: list[str], buyin: str = "0.93€ + 0.07€") -> str:
    head = (f'Winamax Poker - Tournament "Expresso" buyIn: {buyin} level: 1 - HandId: #7-{idx}-1 - '
            f"Holdem no limit ({sb}/{bb}) - 2026/10/21 16:{idx:02d}:00 UTC")
    out = [head, f"Table: 'Expresso(777)#0' 3-max (real money) Seat #{button_seat} is the button"]
    out += [f"Seat {s}: {n} ({st})" for s, n, st in seats]
    out.append("*** ANTE/BLINDS ***")
    out += lines
    out += ["*** SUMMARY ***", "Total pot 0 | No rake", ""]
    return "\n".join(out) + "\n"


def _parse(texts: list[str]):
    return parse_history_text("\n".join(texts), hero=HERO, source="synthetic.txt")


def _btn_limp_hand(idx: int) -> str:
    """3 joueurs, bouton « Limpy » à 20 BB (400/20) qui open-limpe, les deux autres à 25 BB."""
    return _hand_text(idx, 1, [(1, "Limpy", 400), (2, "Other", 500), (3, HERO, 500)], 10, 20, [
        "Other posts small blind 10", f"{HERO} posts big blind 20", f"Dealt to {HERO} [Ah 7d]", "*** PRE-FLOP *** ",
        "Limpy calls 20", "Other folds", f"{HERO} checks", "*** FLOP *** [Kc 8d 2s]", f"{HERO} checks", "Limpy checks",
        "*** TURN *** [Kc 8d 2s][5h]", f"{HERO} bets 30", "Limpy folds", f"{HERO} collected 80 from pot",
    ])


def _reg_hands() -> list[str]:
    """12 mains tête-à-tête contre « Regio » : ouvertures 2 BB + c-bet ⅓ pot quand il a le bouton à 25 BB, open-shoves
    à 10 BB, folds de BB face aux ouvertures du héros ; jamais de limp."""
    texts = []
    for i in range(1, 13):
        regio_btn = i % 2 == 1
        if i <= 6:
            sb, bb, regio_stack, hero_stack = 10, 20, 500, 500
        else:
            sb, bb, regio_stack, hero_stack = 25, 50, 500, 1000
        seats = [(1, "Regio", regio_stack), (3, HERO, hero_stack)]
        if regio_btn:
            lines = ["Regio posts small blind %d" % sb, f"{HERO} posts big blind {bb}", "*** PRE-FLOP *** "]
            if i <= 6:
                lines += [f"Regio raises {bb} to {2 * bb}", f"{HERO} calls {bb}", "*** FLOP *** [Qs 7h 2d]",
                          f"{HERO} checks", f"Regio bets {round(4 * bb / 3)}", f"{HERO} folds",
                          f"Regio collected {4 * bb} from pot"]
            else:
                lines += [f"Regio raises {regio_stack - sb} to {regio_stack} and is all-in", f"{HERO} folds",
                          f"Regio collected {sb + bb + sb} from pot"]
            texts.append(_hand_text(i, 1, seats, sb, bb, lines))
        else:
            lines = [f"{HERO} posts small blind {sb}", f"Regio posts big blind {bb}", "*** PRE-FLOP *** ",
                     f"{HERO} raises {bb} to {2 * bb}", "Regio folds", f"{HERO} collected {3 * bb} from pot"]
            texts.append(_hand_text(i, 3, seats, sb, bb, lines))
    return texts


def _walk_hand(idx: int, buyin: str) -> str:
    """3 joueurs : bouton et SB se couchent, « Ghost » (BB) n'agit jamais → aucun événement."""
    return _hand_text(idx, 1, [(1, HERO, 500), (2, "Folder", 500), (3, "Ghost", 500)], 10, 20, [
        "Folder posts small blind 10", "Ghost posts big blind 20", f"Dealt to {HERO} [7c 2d]", "*** PRE-FLOP *** ",
        f"{HERO} folds", "Folder folds", "Ghost collected 30 from pot",
    ], buyin=buyin)


# ----------------------------------------------------------------------------------------------------------------
# (a) partie de référence (données complètes)
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.fulldata
def test_v13a_reference_game_limper(raw_dir: Path):
    files = list(raw_dir.rglob(f"*Expresso({V13_TOURNAMENT})_real_holdem_no-limit.txt"))
    assert files, "historique de référence absent"
    t = load_source(files[0])[0]
    assert t.id == V13_TOURNAMENT and t.stake == 2.0
    # la main J8o : 16:22:48 UTC, adversaire à 47 BB
    j8 = next(h for h in t.hands if h.played_at.strftime("%H:%M:%S") == "16:22:48")
    assert sorted(j8.hero_cards.split()) == ["8d", "Jh"]
    villain = next(p for p in j8.players if p.name != HERO)
    assert villain.name == V13_PLAYER and round(villain.stack_start / j8.bb) == 47
    labels = classify_tournament(t.hands, t.stake)
    lab = labels[V13_PLAYER]
    assert lab.label == "rec" and lab.effective_label == "rec"
    assert "limper" in lab.sublabels
    limp_ev = [e for e in lab.evidence if e["marker"] == "sb_limp_only"]
    assert limp_ev and limp_ev[0]["detail"]["limps"] == 4 and limp_ev[0]["detail"]["entries"] == 4
    assert lab.score_rec >= 1 and 0 < lab.confidence <= 1
    txt = explain_label_fr(lab)
    assert txt.startswith("récréatif") and "limpeur" in txt and "4 limps SB sur 4" in txt


# ----------------------------------------------------------------------------------------------------------------
# (b) open-limp du bouton à 20 BB → rec fort
# ----------------------------------------------------------------------------------------------------------------
def test_v13b_button_open_limp_deep_is_strong_rec():
    t = _parse([_btn_limp_hand(1)])
    labels = classify_tournament(t.hands, 1.0)
    lab = labels["Limpy"]
    assert lab.label == "rec" and lab.score_rec >= 3
    assert lab.sublabels[0] == "limper"
    assert any(e["marker"] == "btn_open_limp_deep" and e["detail"]["eff_bb"] == 20.0 for e in lab.evidence)
    assert "open-limp au bouton à 20.0 BB" in explain_label_fr(lab)
    # l'autre adversaire n'a rien montré : inconnu, traité en récréatif à 1 €
    assert labels["Other"].label == "unknown" and labels["Other"].effective_label == "rec"


# ----------------------------------------------------------------------------------------------------------------
# (c) profil reg sur 12 mains
# ----------------------------------------------------------------------------------------------------------------
def test_v13c_reg_profile():
    t = _parse(_reg_hands())
    assert len(t.hands) == 12
    labels = classify_tournament(t.hands, 1.0)
    lab = labels["Regio"]
    assert lab.hands == 12
    assert lab.label == "reg" and lab.effective_label == "reg", (lab.label, lab.evidence)
    assert lab.score_reg >= load_markers_cfg()["label_threshold"]["reg"] and lab.score_rec == 0
    crit = next(e for e in lab.evidence if e["marker"] == "reg_profile")["detail"]["criteria"]
    assert crit["zero_limp"] == "met" and crit["uniform_opens"] == "met"
    assert crit["open_shoves"] == "met" and crit["cbet_size"] == "met"
    assert explain_label_fr(lab).startswith("régulier")
    # le même joueur vu sur 6 mains seulement ne peut pas être reg
    short = classify_tournament(t.hands[:6], 1.0)["Regio"]
    assert short.label == "unknown" and short.effective_label == "rec"


# ----------------------------------------------------------------------------------------------------------------
# (d) sans événement → unknown, rec sous 10 €
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("stake,expected", [(1.0, "rec"), (2.0, "rec"), (5.0, "rec"), (10.0, "unknown"), (25.0, "unknown")])
def test_v13d_unknown_is_rec_below_10(stake: float, expected: str):
    lab = classify_player_events([], stake, n_hands=3, player="Nobody")
    assert lab.label == "unknown" and lab.effective_label == expected
    assert lab.score_rec == 0 and lab.score_reg == 0 and lab.confidence == 0 and lab.evidence == []
    txt = explain_label_fr(lab)
    assert txt.startswith("inconnu") and (("récréatif" in txt) == (expected == "rec"))


def test_v13d_unknown_from_hands():
    for buyin, expected in (("0.93€ + 0.07€", "rec"), ("1.86€ + 0.14€", "rec"), ("9.30€ + 0.70€", "unknown")):
        t = _parse([_walk_hand(1, buyin), _walk_hand(2, buyin)])
        labels = classify_tournament(t.hands, t.stake)
        ghost = labels["Ghost"]
        assert ghost.label == "unknown" and ghost.effective_label == expected and ghost.hands == 2
        assert "Folder" in labels      # un fold de SB sans relance n'est pas un marqueur


# ----------------------------------------------------------------------------------------------------------------
# (e) fixtures : invariants
# ----------------------------------------------------------------------------------------------------------------
def test_v13e_fixtures_invariants(fixtures_dir: Path):
    tournaments = load_source(fixtures_dir)
    assert len(tournaments) == 3
    total = 0
    for t in tournaments:
        labels = classify_tournament(t.hands, t.stake)
        opponents = {p.name for h in t.hands for p in h.players if p.name != t.hero}
        assert set(labels) == opponents
        for name, lab in labels.items():
            total += 1
            assert isinstance(lab, Label) and lab.player == name
            assert lab.label in ("rec", "reg", "unknown")
            assert lab.score_rec >= 0 and lab.score_reg >= 0 and 0 <= lab.confidence <= 1
            assert lab.hands == sum(1 for h in t.hands if any(p.name == name for p in h.players))
            if lab.score_rec + lab.score_reg > 0:
                assert lab.evidence, name
                assert all({"marker", "hand_id", "street", "detail"} <= set(e) for e in lab.evidence)
            if lab.label == "reg":
                assert lab.score_rec == 0 and lab.hands >= load_markers_cfg()["reg_requires_min_hands"]
            if lab.label == "unknown":
                assert lab.effective_label == ("rec" if t.stake < 10 else "unknown")
            assert explain_label_fr(lab)
        events = extract_villain_events(t.hands)
        assert events and all(e.player != t.hero for e in events)
        assert all(e.tournament_id == t.id and e.hand_id for e in events)
    assert total >= 6


def test_no_hard_coded_weights_markers_from_yaml():
    cfg = load_markers_cfg()
    ids = {m["id"] for m in cfg["markers"]}
    assert {"btn_open_limp_deep", "sb_limp_short_often", "station_call_down", "reg_profile"} <= ids
    assert all("source" in m and "weight" in m for m in cfg["markers"])
    # un poids modifié dans la configuration change le score (aucune valeur codée en dur)
    custom = {**cfg, "markers": [dict(m, weight=7) if m["id"] == "btn_open_limp_deep" else m for m in cfg["markers"]]}
    t = _parse([_btn_limp_hand(1)])
    assert classify_tournament(t.hands, 1.0, markers_cfg=custom)["Limpy"].score_rec == 7


def test_big_open_becomes_sizing_tell_when_repeated():
    """2,5 BB seule ne pèse rien ; 3 BB une fois → big_baller ; deux fois de suite → sizing_tell."""
    def open_hand(idx: int, size: int) -> str:
        return _hand_text(idx, 1, [(1, "Baller", 500), (2, "Other", 500), (3, HERO, 500)], 10, 20, [
            "Other posts small blind 10", f"{HERO} posts big blind 20", "*** PRE-FLOP *** ",
            f"Baller raises {size - 20} to {size}", "Other folds", f"{HERO} folds", f"Baller collected {size + 30} from pot",
        ])
    neutral = classify_tournament(_parse([open_hand(1, 50)]).hands, 1.0)["Baller"]
    assert neutral.label == "unknown" and neutral.score_rec == 0
    once = classify_tournament(_parse([open_hand(1, 60)]).hands, 1.0)["Baller"]
    assert once.label == "rec" and once.sublabels == ["big_baller"]
    twice = classify_tournament(_parse([open_hand(1, 60), open_hand(2, 70)]).hands, 1.0)["Baller"]
    assert "sizing_tell" in twice.sublabels and "big_baller" not in twice.sublabels


# ----------------------------------------------------------------------------------------------------------------
# stockage et mémoire
# ----------------------------------------------------------------------------------------------------------------
def test_store_and_memory_roundtrip(fixtures_dir: Path, tmp_db):
    conn = connect(tmp_db)
    run_import(conn, fixtures_dir, run_steps=False)
    ids = [r["id"] for r in conn.execute("SELECT id FROM tournaments ORDER BY started_at")]
    stakes = {r["id"]: r["stake"] for r in conn.execute("SELECT id, stake FROM tournaments")}
    rep = type_tournaments(conn, ids, stakes)
    assert rep["tournaments"] == 3 and rep["players"] == rep["rec"] + rep["reg"] + rep["unknown"]
    assert rep["effective_unknown"] == 0            # tout est sous 10 €
    assert conn.execute("SELECT COUNT(*) FROM villain_events").fetchone()[0] > 0
    for tid in ids:
        stored = load_labels(conn, tid)
        fresh = classify_tournament(__import__("db.repository", fromlist=["x"]).load_tournament_hands(conn, tid), stakes[tid])
        assert set(stored) == set(fresh)
        for p in stored:
            assert stored[p].label == fresh[p].label and stored[p].sublabels == fresh[p].sublabels
            assert stored[p].hands == fresh[p].hands and stored[p].effective_label == fresh[p].effective_label
    # re-typer remplace (pas de doublon)
    n_ev = conn.execute("SELECT COUNT(*) FROM villain_events").fetchone()[0]
    type_tournaments(conn, ids, stakes)
    assert conn.execute("SELECT COUNT(*) FROM villain_events").fetchone()[0] == n_ev
    assert conn.execute("SELECT COUNT(*) FROM villain_labels").fetchone()[0] == rep["players"]
    # mémoire : personne n'a 100 mains sur trois fixtures
    assert rep["memorised"] == [] and conn.execute("SELECT COUNT(*) FROM villain_memory").fetchone()[0] == 0
    # avec un seuil abaissé, la mémoire se crée et se relit
    labels = load_labels(conn, ids[0])
    stored = update_memory(conn, ids[0], labels, {p: l.hands for p, l in labels.items()}, min_hands=1)
    assert sorted(stored) == sorted(labels)
    mem = recall(conn, stored[0])
    assert mem and mem["label_history"][0]["tournament_id"] == ids[0] and mem["majority_label"] in ("rec", "reg", "unknown")
    update_memory(conn, ids[0], labels, {p: l.hands for p, l in labels.items()}, min_hands=1)
    assert len(recall(conn, stored[0])["label_history"]) == 1        # idempotent par tournoi
    assert recall(conn, "personne") is None


def test_memory_prior_applies_only_when_unknown():
    memory = {"Ghost": {"majority_label": "reg", "majority_share": 0.8, "tournaments": 5, "hands": 150}}
    t = _parse([_walk_hand(1, "0.93€ + 0.07€")])
    lab = classify_tournament(t.hands, 1.0, memory=memory)["Ghost"]
    assert lab.label == "unknown" and lab.effective_label == "reg" and lab.memory["label"] == "reg"
    assert "mémoire" in explain_label_fr(lab)
    # un marqueur observé dans la partie prime sur la mémoire
    t2 = _parse([_btn_limp_hand(1)])
    lab2 = classify_tournament(t2.hands, 1.0, memory={"Limpy": memory["Ghost"]})["Limpy"]
    assert lab2.label == "rec" and lab2.effective_label == "rec"


# ----------------------------------------------------------------------------------------------------------------
# (f) distribution sur data/raw
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.fulldata
def test_v13f_distribution_full_data():
    from db.repository import load_tournament_hands

    conn = connect()
    rows = conn.execute("SELECT id, stake FROM tournaments WHERE ignored = 0 ORDER BY started_at").fetchall()
    assert len(rows) >= 860
    raw: Counter = Counter()
    eff: Counter = Counter()
    subs: Counter = Counter()
    per_stake: dict[float, Counter] = {}
    for r in rows:
        labels = classify_tournament(load_tournament_hands(conn, r["id"]), r["stake"])
        for lab in labels.values():
            raw[lab.label] += 1
            eff[lab.effective_label] += 1
            subs.update(lab.sublabels)
            per_stake.setdefault(float(r["stake"]), Counter())[lab.label] += 1
    n = sum(raw.values())
    print(f"\nV13 (f) — {len(rows)} parties, {n} adversaires typés")
    print("  brut     : " + ", ".join(f"{k} {raw[k]} ({raw[k] / n:.1%})" for k in ("rec", "reg", "unknown")))
    print("  appliqué : " + ", ".join(f"{k} {eff[k]} ({eff[k] / n:.1%})" for k in ("rec", "reg", "unknown")))
    for s, c in sorted(per_stake.items()):
        m = sum(c.values())
        print(f"  {s:>5.2f} € : " + ", ".join(f"{k} {c[k]} ({c[k] / m:.1%})" for k in ("rec", "reg", "unknown")))
    print("  sous-étiquettes : " + ", ".join(f"{k} {v}" for k, v in subs.most_common()))
    low = Counter()
    for s in (1.0, 2.0):
        low.update(per_stake.get(s, Counter()))
    m = sum(low.values())
    assert m > 1000
    assert low["rec"] / m >= 0.60, dict(low)
    assert low["reg"] / m < 0.15, dict(low)
    assert eff["unknown"] == 0 or all(s >= 10 for s in per_stake if per_stake[s]["unknown"])

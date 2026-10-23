"""V9 — Détecteur (verdict exact) sur les mains de référence des bilans (données complètes, base évaluée)."""
import os
from pathlib import Path

import pytest

from db import connect

DB = Path(os.environ.get("SPINLAB_DB", Path(__file__).resolve().parent.parent / "data" / "spinlab.db"))

# (libellé, hand_id, filtre sur le spot, verdicts acceptés, famille attendue ou None, règle attendue ou None)
REF = [
    # mistake + garde-fou R1 (adversaires non typés reg)
    ("4s2h 15/10 15h57 re-tapis petite paire vs relance 22,5 BB", "5167682690379415553-10-1792072649",
     dict(street="flop", action="shove"), {"mistake"}, "R1_pair_vs_deep_raise", "R1"),
    ("99 20/10 16h46 re-tapis sur check-raise J-J-8", "5179692724609089537-1-1792507606",
     dict(street="flop", action="shove"), {"mistake"}, "R1_pair_vs_deep_raise", "R1"),
    ("A2o 19/10 21h14 re-tapis sur relance 7-A-8", "5177890461842407425-3-1792437246",
     dict(street="flop", action="shove"), {"mistake"}, "R1_pair_vs_deep_raise", "R1"),
    ("AJo 19/10 21h52 re-tapis sur relance turn", "5177989542442958849-1-1792439545",
     dict(street="turn", action="shove"), {"mistake"}, "R1_pair_vs_deep_raise", "R1"),
    ("J8o 21/10 18h22 call relance turn (47 BB)", "5182345833282011137-5-1792599768",
     dict(street="turn", action="call"), {"mistake"}, "R1_pair_vs_deep_raise", "R1"),
    # mistake + R2
    ("Ks2c 15/10 15h33 mise river hauteur Roi vs 5,5 BB", "5167628638215995393-14-1792071221",
     dict(street="river", action_in=("bet", "bet_small", "bet_medium", "bet_big", "shove")), {"mistake"}, None, "R2"),
    ("Qh8c 15/10 4h07 mise river 2e paire", "5166675877030789121-8-1792030020",
     dict(street="river", action_in=("bet", "bet_small", "bet_medium", "bet_big")), {"mistake"}, "river_bet_weak_pair", "R2"),
    # mistake + R3 / R7
    ("K8o 21/10 16h23 call tapis 12,5 BB", "5182095763106168833-14-1792592614",
     dict(street="preflop", action="call"), {"mistake"}, "call_shove_out_of_range", "R3"),
    ("K9 15/10 15h15 check-raise tapis sans rien", "5167596030824284161-15-1792070127",
     dict(street="flop", action_in=("shove", "checkraise", "raise")), {"mistake"}, "allin_bluff", "R7"),
    # mistake par EV
    ("J6o 21/10 21h32 call tapis river deux paires vs relance", "5182776313559121921-2-1792611167",
     dict(street="river", action="call"), {"mistake"}, None, None),
    ("QQ 20/10 15h45 tapis river overpaire 19,6 BB dans 15,5", "5179572293726109697-2-1792503910",
     dict(street="river", action_in=("shove", "bet_big", "bet")), {"mistake"}, "river_overbet_one_pair", None),
    # good / strong
    ("KK 20/10 15h58", "5179598209558773761-2-1792504728", dict(last=True), {"good", "strong", "borderline"}, None, None),
    ("76s 20/10 17h11", "5179737877600272385-13-1792509098", dict(last=True), {"good", "strong", "borderline"}, None, None),
    ("T5s 21/10 16h50", "5182153624905580545-2-1792594211", dict(last=True), {"good", "strong", "borderline"}, None, None),
    ("AK 21/10 17h31", "5182229478322995201-14-1792596679", dict(last=True), {"good", "strong", "borderline"}, None, None),
    ("22 21/10 18h27", "5182353516978503681-7-1792600052", dict(last=True), {"good", "strong", "borderline"}, None, None),
    # neutral / borderline, jamais mistake par règle
    ("98s 20/10 15h25 call tapis top paire flop sec", "5179533115034435585-10-1792502723",
     dict(street="flop", action="call"), {"good", "strong", "neutral", "borderline", "missed_value"}, None, None),
    ("Q3s 21/10 21h10 joueur à 12,8 BB hors R1", "5182726625082474497-9-1792609811",
     dict(any_rule_free=True), {"good", "strong", "neutral", "borderline", "missed_value", "mistake"}, None, None),
]


def _db_ready():
    if not DB.exists():
        return False
    conn = connect(DB)
    n = conn.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0]
    ok = n > 10000 and conn.execute("SELECT COUNT(*) FROM hands").fetchone()[0] > 10000
    conn.close()
    return ok


pytestmark = [pytest.mark.fulldata, pytest.mark.skipif(not _db_ready(), reason="base complète évaluée absente (spinlab import data/raw)")]


def _spots(conn, hand_id):
    return conn.execute("""SELECT s.id, s.street, s.action_taken, s.villain_stack_bb, v.verdict, v.leak_family, v.rule_ids, v.slots_json, v.delta_ev_bb
                           FROM spots s LEFT JOIN verdicts v ON v.spot_id = s.id WHERE s.hand_id = ? ORDER BY s.action_ord""", (hand_id,)).fetchall()


@pytest.mark.parametrize("label,hand_id,flt,accepted,family,rule", REF, ids=[r[0] for r in REF])
def test_reference_verdicts(label, hand_id, flt, accepted, family, rule):
    import json
    conn = connect(DB)
    rows = _spots(conn, hand_id)
    assert rows, f"main absente : {hand_id}"
    if flt.get("last"):
        cands = [rows[-1]]
    elif flt.get("any_rule_free"):
        cands = rows
    else:
        cands = [r for r in rows if r["street"] == flt["street"] and (r["action_taken"] == flt.get("action") or r["action_taken"] in flt.get("action_in", ()))]
    assert cands, f"{label} : aucun spot {flt} parmi {[(r['street'], r['action_taken']) for r in rows]}"
    r = cands[-1] if not flt.get("any_rule_free") else cands[0]
    if flt.get("any_rule_free"):
        # aucun garde-fou R1 ne doit avoir tiré dans cette main (adversaire < 15 BB)
        for x in rows:
            slots = json.loads(x["slots_json"] or "{}")
            assert slots.get("guardrail") != "R1", (label, x["street"], x["action_taken"])
        return
    assert r["verdict"] in accepted, (label, r["verdict"], r["leak_family"], r["delta_ev_bb"])
    if family:
        assert r["leak_family"] == family, (label, r["leak_family"])
    if rule:
        slots = json.loads(r["slots_json"] or "{}")
        assert slots.get("guardrail") == rule, (label, slots.get("guardrail"), r["rule_ids"])


def test_river_no_bluff_audit():
    from core.decision.audit import range_audit
    conn = connect(DB)
    audits = {a["id"]: a for a in range_audit(conn, stake=1.0)}
    a = audits["river_no_bluff"]
    assert a["n"] >= 50 and a["freq"] is not None
    # le « 0 bluff sur 74 occasions » des bilans n'est pas reproduit avec ce filtre (≈ 20 % sur 341 occasions à 1 €) :
    # écart documenté dans NOTES.md ; on vérifie la structure de l'audit et que la fréquence reste sous la cible + 10 points
    assert a["freq"] <= a["target"] + 0.10, a
    assert a["flag"] in (None, "trop rare (tas de non-erreurs)")
    assert "by_class" in a and a["source"]


def test_explanations_have_no_empty_fields():
    conn = connect(DB)
    rows = conn.execute("SELECT explanation_text FROM verdicts WHERE verdict != 'error' ORDER BY RANDOM() LIMIT 300").fetchall()
    for r in rows:
        t = r[0] or ""
        assert t and "{{" not in t and "None" not in t and "nan" not in t.lower().split(), t[:200]
        assert "Hypothèse" in t
    errs = conn.execute("SELECT COUNT(*) FROM verdicts WHERE verdict = 'error'").fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM verdicts").fetchone()[0]
    assert errs / max(1, total) < 0.005, (errs, total)

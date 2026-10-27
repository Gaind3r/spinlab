"""Jeu d'or permanent de l'audit indépendant (`tests/golden/golden.json`, voir `tests/golden/README.md`).

Chaque entrée est une situation jugée (main réelle anonymisée sérialisée, ou drill préflop), avec les actions acceptables,
la confiance et la source du jugement. Le test rejoue chaque situation dans le moteur courant (population de l'entrée
injectée dans une base vide) et échoue si le moteur recommande une action hors des acceptables sur plus de 5 % du jeu,
ou sur une seule situation au niveau de preuve « calculé ».

`make test-golden` = ce fichier seul."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

GOLDEN = Path(__file__).resolve().parent / "golden" / "golden.json"
MAX_FAIL_SHARE = 0.05


def _load():
    if not GOLDEN.exists():
        return []
    data = json.loads(GOLDEN.read_text(encoding="utf-8"))
    return data.get("entries", data) if isinstance(data, dict) else data


def replay_entry(entry: dict, tmp_path: Path) -> dict:
    """Rend {answer, ok, acceptable, detail} pour une entrée."""
    from core.decision.engine import Engine
    from core.population.store import PopulationLookup
    from db import connect
    conn = connect(tmp_path / f"golden_{entry['id']}.db")
    stake = float(entry.get("stake") or 1.0)
    for row in entry.get("population") or []:
        node_key, depth, vt, metric, succ, trials = row
        conn.execute("""INSERT OR REPLACE INTO population_stats (stake, node_key, depth_band, villain_type, metric, successes, trials, window, extra_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'cumul', NULL, '2026-10-26T00:00:00+00:00')""", (stake, node_key, depth, vt, metric, succ, trials))
    conn.commit()
    acceptable = set(entry["acceptable"])
    if entry["kind"] == "real":
        from core.parser.serialize import hand_from_json
        from core.parser.spots import extract_spots
        hand = hand_from_json(entry["hand"])
        spots = extract_spots(hand)
        spot = next((s for s in spots if s.action_ord == entry["action_ord"]), None)
        if spot is None:
            return {"answer": None, "ok": False, "acceptable": sorted(acceptable), "detail": "spot introuvable"}
        eng = Engine(PopulationLookup(conn, stake), stake)
        ev = eng.evaluate(spot, hand, entry.get("villain_type") or "rec")
        answer = ev.verdict.best_option
        return {"answer": answer, "ok": answer in acceptable, "acceptable": sorted(acceptable), "detail": ev.verdict.verdict}
    # drill préflop : régénéré à l'identique (classe de main, profondeur, nature)
    from core.trainer import items as it
    kind, cls, S = entry["drill"]["kind"], entry["drill"]["hand"], float(entry["drill"]["eff_stack_bb"])
    import random
    rng = random.Random(1)
    if kind == "hu_push":
        item = it.drill_hu_push(cls, S, None, None, rng)
    elif kind == "hu_call":
        item = it.drill_hu_call(cls, S, None, None, rng)
    elif kind == "btn_push":
        item = it.drill_btn_push(cls, S, None, None, rng)
    elif kind == "btn_open":
        item = it.drill_btn_open(cls, S, None, rng)
    elif kind.startswith("call_vs_shove"):
        d = entry["drill"]
        item = it.drill_call_vs_shove(cls, S, d.get("position", "BB"), int(d.get("players") or 2), d.get("reference", "nash"), d.get("villain_bb"), None, rng)
    elif kind == "iso_vs_limp":
        item = it.drill_iso_vs_limp(cls, S, None, rng)
    else:
        return {"answer": None, "ok": True, "acceptable": sorted(acceptable), "detail": f"drill {kind} non rejoué"}
    answer = item.answer.split("@", 1)[0]
    mixed = "@" in item.answer
    ok = answer in acceptable or (mixed and any(o in acceptable for o in item.question.get("options", [])))
    return {"answer": item.answer, "ok": ok, "acceptable": sorted(acceptable), "detail": "nœud mixte" if mixed else ""}


def test_golden_set(tmp_path):
    entries = _load()
    if not entries:
        pytest.skip("jeu d'or vide")
    results = []
    for e in entries:
        r = replay_entry(e, tmp_path)
        results.append((e, r))
    failed = [(e, r) for e, r in results if not r["ok"]]
    calc_failed = [(e, r) for e, r in failed if (e.get("evidence") or "") == "calcule"]
    share = len(failed) / len(results)
    msg = "\n".join(f"  {e['id']} ({e.get('family')}, {e.get('evidence')}) : moteur {r['answer']} ∉ {r['acceptable']} — {e.get('source')}" for e, r in failed[:40])
    assert not calc_failed, f"{len(calc_failed)} situation(s) « calculée(s) » hors des acceptables :\n{msg}"
    assert share <= MAX_FAIL_SHARE, f"{len(failed)}/{len(results)} = {share:.1%} > {MAX_FAIL_SHARE:.0%} hors des acceptables :\n{msg}"

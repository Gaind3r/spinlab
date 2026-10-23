"""V12 — Adaptation : import incrémental = recalcul complet au niveau du pipeline (spots, typage, population, verdicts,
items) ; dérive injectée → alerte ; items d'entraînement régénérés."""
import shutil
from pathlib import Path

from core.adapt import run_import
from core.population.store import PopulationLookup, StatRow, write_stats
from db import connect


def _counts(conn) -> dict:
    return {
        "spots": conn.execute("SELECT COUNT(*) FROM spots").fetchone()[0],
        "labels": conn.execute("SELECT COUNT(*) FROM villain_labels").fetchone()[0],
        "verdicts": conn.execute("SELECT verdict, COUNT(*) FROM verdicts GROUP BY verdict ORDER BY verdict").fetchall(),
        "pop_rows": conn.execute("SELECT COUNT(*) FROM population_stats").fetchone()[0],
        "pop_sum": round(conn.execute("SELECT SUM(successes) + SUM(trials) FROM population_stats").fetchone()[0] or 0, 3),
        "items_mistake": conn.execute("SELECT COUNT(*) FROM training_items WHERE source = 'mistake'").fetchone()[0],
    }


def test_incremental_pipeline_equals_full(fixtures_dir: Path, tmp_path):
    full = connect(tmp_path / "full.db")
    rep = run_import(full, fixtures_dir, run_steps=True)
    assert "spots" in rep.steps and "population" in rep.steps and "decisions" in rep.steps
    a = _counts(full)
    assert a["spots"] > 50 and a["labels"] >= 6 and a["pop_rows"] > 0
    assert sum(n for _, n in a["verdicts"]) == a["spots"]
    inc = connect(tmp_path / "inc.db")
    p1, p2 = tmp_path / "p1", tmp_path / "p2"
    p1.mkdir()
    p2.mkdir()
    hist = sorted(fixtures_dir.glob("*_real_holdem_no-limit.txt"))
    for i, h in enumerate(hist):
        dst = p1 if i == 0 else p2
        shutil.copy(h, dst / h.name)
        s = h.with_name(h.name.replace(".txt", "_summary.txt"))
        shutil.copy(s, dst / s.name)
    run_import(inc, p1, run_steps=True)
    run_import(inc, p2, run_steps=True)
    b = _counts(inc)
    assert [tuple(r) for r in a["verdicts"]] == [tuple(r) for r in b["verdicts"]], (a["verdicts"], b["verdicts"])
    assert a["spots"] == b["spots"] and a["labels"] == b["labels"]
    assert a["pop_rows"] == b["pop_rows"] and abs(a["pop_sum"] - b["pop_sum"]) < 1e-6
    assert a["items_mistake"] == b["items_mistake"]


def test_drift_alert_fires(tmp_path):
    conn = connect(tmp_path / "d.db")
    rows = [StatRow(1.0, "flop|2|SB|nothing|13–17|-", "13–17", "all", "fold_to_bet@45–80", 124, 310, "cumul"),
            StatRow(1.0, "flop|2|SB|nothing|13–17|-", "13–17", "all", "fold_to_bet@45–80", 37.5, 150, "60j"),
            StatRow(1.0, "flop|2|SB|nothing|8–12|-", "8–12", "all", "fold_to_bet@45–80", 80, 200, "cumul"),
            StatRow(1.0, "flop|2|SB|nothing|8–12|-", "8–12", "all", "fold_to_bet@45–80", 44, 110, "60j")]
    write_stats(conn, rows, stake=1.0)
    alerts = PopulationLookup(conn, 1.0).drift_alerts()
    assert len(alerts) == 1
    assert "40 %" in alerts[0]["text"] and "25 %" in alerts[0]["text"] and "n = 150" in alerts[0]["text"]


def test_stake_change_resets_window_and_items_regenerate(fixtures_dir: Path, tmp_path):
    conn = connect(tmp_path / "s.db")
    run_import(conn, fixtures_dir, run_steps=True)
    # trois caves distinctes dans les fixtures : chaque limite a sa propre fenêtre (lignes 60j par cave)
    stakes = [r[0] for r in conn.execute("SELECT DISTINCT stake FROM population_stats ORDER BY stake")]
    assert stakes == [0.5, 1.0, 2.0]
    for s in stakes:
        assert conn.execute("SELECT COUNT(*) FROM population_stats WHERE ABS(stake - ?) < 0.001 AND window = '60j'", (s,)).fetchone()[0] > 0
    n_items = conn.execute("SELECT COUNT(*) FROM training_items WHERE active = 1").fetchone()[0]
    assert n_items > 0
    # un nouvel import sans nouveauté ne duplique rien
    run_import(conn, fixtures_dir, run_steps=True)
    assert conn.execute("SELECT COUNT(*) FROM training_items WHERE active = 1").fetchone()[0] == n_items

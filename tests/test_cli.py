"""CLI : import, bilan, leaks, theme, validate sur une base construite depuis les fixtures."""
import json
from pathlib import Path

from cli.main import main, parse_date


def test_parse_date_paris():
    d = parse_date("21/10 18h29", end=True)
    assert d.isoformat().startswith("2026-10-21T16:29:59")      # heure de Paris → UTC
    assert parse_date("08/10").isoformat().startswith("2026-10-07T22:00:00")
    assert parse_date("2026-10-08").hour == 22


def test_cli_roundtrip(fixtures_dir: Path, tmp_path, capsys):
    db = str(tmp_path / "cli.db")
    assert main(["--db", db, "import", str(fixtures_dir)]) == 0
    out = capsys.readouterr().out
    assert "3 nouveaux" in out and "60 mains nouvelles" in out
    assert main(["--db", db, "bilan", "--boot", "50"]) == 0
    out = capsys.readouterr().out
    assert "Bilan : 3 parties" in out and "CEV" in out
    assert main(["--db", db, "bilan", "--json", "--boot", "50"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["games"] == 3
    assert main(["--db", db, "leaks"]) == 0
    assert "Fuites" in capsys.readouterr().out
    assert main(["--db", db, "theme"]) == 0
    capsys.readouterr()
    assert main(["--db", db, "validate", "--groups", "V7,V11"]) == 0
    out = capsys.readouterr().out
    assert "contrôles dans la tolérance" in out
    assert main(["--db", db, "weekly", "--week", "courante"]) == 0
    assert capsys.readouterr().out.strip()

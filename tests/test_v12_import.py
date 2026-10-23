"""V12 (import) : import deux fois du même zip → 0 doublon ; import incrémental = recalcul complet (mêmes chiffres) ;
le watcher refuse de tourner pendant une séance."""
import shutil
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.adapt import run_import, recent_activity, watch_folder
from core.luck.report import period_report
from db import connect
from db.repository import counts


def _fixture_pairs(fixtures_dir: Path):
    return sorted(p for p in fixtures_dir.glob("*_real_holdem_no-limit.txt"))


def test_import_twice_no_duplicates(fixtures_dir: Path, tmp_db):
    conn = connect(tmp_db)
    r1 = run_import(conn, fixtures_dir, run_steps=False)
    assert r1.tournaments_new == 3 and r1.hands_new == 60 and r1.hands_duplicate == 0
    r2 = run_import(conn, fixtures_dir, run_steps=False)
    assert r2.tournaments_new == 0 and r2.hands_new == 0 and r2.hands_duplicate == 60
    c = counts(conn)
    assert c == {"tournaments": 3, "counted": 3, "hands": 60}
    assert conn.execute("SELECT COUNT(*) FROM imports").fetchone()[0] == 2


def test_import_zip_equals_folder(fixtures_dir: Path, tmp_path, monkeypatch):
    z = tmp_path / "export.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for p in fixtures_dir.glob("*.txt"):
            zf.write(p, arcname=f"history/{p.name}")
    monkeypatch.setenv("SPINLAB_DB", str(tmp_path / "a.db"))
    conn = connect(tmp_path / "a.db")
    r = run_import(conn, z, run_steps=False)
    assert r.tournaments_new == 3 and r.hands_new == 60


def test_incremental_equals_full(fixtures_dir: Path, tmp_path):
    # import complet
    full = connect(tmp_path / "full.db")
    run_import(full, fixtures_dir, run_steps=False)
    # import incrémental : un tournoi puis les deux autres
    inc = connect(tmp_path / "inc.db")
    part1 = tmp_path / "p1"
    part2 = tmp_path / "p2"
    part1.mkdir()
    part2.mkdir()
    hist = _fixture_pairs(fixtures_dir)
    for i, h in enumerate(hist):
        dst = part1 if i == 0 else part2
        shutil.copy(h, dst / h.name)
        shutil.copy(h.with_name(h.name.replace(".txt", "_summary.txt")), dst / h.name.replace(".txt", "_summary.txt"))
    r1 = run_import(inc, part1, run_steps=False)
    r2 = run_import(inc, part2, run_steps=False)
    assert r1.tournaments_new == 1 and r2.tournaments_new == 2
    a = period_report(full, n_boot=50)
    b = period_report(inc, n_boot=50)
    for k in ("games", "cev", "cev_corrected", "real_eur", "merit_eur", "wins", "expected_wins", "allins", "allins_expected", "zones", "positions"):
        assert a[k] == b[k], k


def test_watch_refuses_during_session(fixtures_dir: Path, tmp_path):
    import os
    import re
    folder = tmp_path / "export"
    shutil.copytree(fixtures_dir, folder)
    for p in folder.glob("*.txt"):
        os.utime(p, None)          # copytree conserve les dates : on simule des fichiers tout juste écrits
    # (a) fichiers tout juste modifiés → refus (mtime)
    msg = recent_activity(folder, min_minutes=10)
    assert msg and "refusé" in msg
    conn = connect(tmp_path / "w.db")
    assert watch_folder(conn, folder, log=lambda s: None, min_minutes=10) == []
    # (b) fichiers anciens mais dernière main « il y a 3 minutes » → refus (horodatage)
    last = sorted(folder.glob("*no-limit.txt"))[-1]
    txt = last.read_text(encoding="utf-8")
    stamps = re.findall(r"- (\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) UTC", txt)
    recent = (datetime.now(timezone.utc) - timedelta(minutes=3)).strftime("%Y/%m/%d %H:%M:%S")
    last.write_text(txt.replace(stamps[-1], recent), encoding="utf-8")
    old = (datetime.now(timezone.utc) - timedelta(hours=5)).timestamp()
    for p in folder.glob("*.txt"):
        os.utime(p, (old, old))
    msg = recent_activity(folder, min_minutes=10)
    assert msg and "dernière main" in msg
    assert watch_folder(conn, folder, log=lambda s: None, min_minutes=10) == []
    # (c) loin de toute séance → import accepté
    last.write_text(txt, encoding="utf-8")
    os.utime(last, (old, old))
    assert recent_activity(folder, min_minutes=10) is None
    reports = watch_folder(conn, folder, log=lambda s: None, min_minutes=10)
    assert len(reports) == 1 and reports[0].tournaments_new == 3

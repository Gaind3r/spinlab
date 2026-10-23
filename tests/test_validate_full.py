"""Section 8 sur les historiques complets : `validate_all` doit être dans la tolérance (écarts documentés tolérés)."""
import pytest

from core.adapt import run_import
from core.validate import validate_all
from db import connect


@pytest.mark.fulldata
def test_validate_all_full_data(raw_dir, tmp_path):
    conn = connect(tmp_path / "full.db")
    rep = run_import(conn, raw_dir, run_steps=False)
    assert rep.tournaments_new >= 860
    checks = validate_all(conn, n_boot=100)
    assert len(checks) >= 50
    failed = [c.line() for c in checks if not c.ok]
    assert not failed, "\n".join(failed)
    waived = [c.line() for c in checks if c.waived and not c.within]
    # écarts documentés : pas plus de 5
    assert len(waived) <= 5, "\n".join(waived)

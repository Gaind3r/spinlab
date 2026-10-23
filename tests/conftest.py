import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
RAW = ROOT / "data" / "raw"


def has_full_data() -> bool:
    return RAW.exists() and any(RAW.rglob("*Expresso*_real_holdem_no-limit.txt"))


def pytest_collection_modifyitems(config, items):
    skip_full = pytest.mark.skip(reason="historiques complets absents de data/raw")
    for item in items:
        if "fulldata" in item.keywords and not has_full_data():
            item.add_marker(skip_full)


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture(scope="session")
def raw_dir() -> Path:
    return RAW


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    p = tmp_path / "test.db"
    monkeypatch.setenv("SPINLAB_DB", str(p))
    return p

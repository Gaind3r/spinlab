import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_lancer_command_syntax():
    r = subprocess.run(["bash", "-n", str(ROOT / "lancer.command")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    text = (ROOT / "lancer.command").read_text(encoding="utf-8")
    assert "python3.12" in text and "node" in text and "8765" in text and "cli.main import" in text
    assert "jamais pendant une séance" in text.lower() or "jamais pendant" in text.lower()

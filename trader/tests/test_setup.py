"""Box-replacement resilience (2026-11-30 retro): the venv was wiped mid-session and rebuilt without pytest."""
import os, subprocess
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_requirements_cover_runtime_imports():
    req = open(os.path.join(HERE, "requirements.txt")).read().lower()
    for pkg in ("pandas", "numpy", "yfinance", "requests", "pytest"):
        assert pkg in req, pkg


def test_setup_check_reports_missing_venv_without_installing(tmp_path):
    venv = tmp_path / "novenv"
    r = subprocess.run(["bash", os.path.join(HERE, "setup_venv.sh"), "--check"], capture_output=True, text=True,
                       env={**os.environ, "TRADER_VENV": str(venv)}, timeout=30)
    assert r.returncode == 1 and '"venv_ok": false' in r.stdout
    assert not venv.exists()  # --check never creates anything


def test_setup_check_ok_on_live_venv():
    r = subprocess.run(["bash", os.path.join(HERE, "setup_venv.sh"), "--check"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and '"venv_ok": true' in r.stdout


def test_run_sh_self_heals_venv():
    s = open(os.path.join(HERE, "run.sh")).read()
    assert "setup_venv.sh --check" in s and "setup_venv.sh;" in s

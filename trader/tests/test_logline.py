"""logline.py: safe one-line appends to log.md (2026-12-01 retro, $13B shell-expansion bug)."""
import os, sys, subprocess
import pytest
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import logline as LL


def test_append_keeps_dollars_and_one_line(tmp_path):
    p = tmp_path / "log.md"
    p.write_text("- old line")          # no trailing newline
    LL.append("2026-12-01 10:29 ET (regular): Amazon taps $13B convertible; `x` \"q\"\nsecond", path=str(p))
    lines = p.read_text().splitlines()
    assert lines == ["- old line", "- 2026-12-01 10:29 ET (regular): Amazon taps $13B convertible; `x` \"q\" second"]


def test_empty_rejected(tmp_path):
    with pytest.raises(ValueError):
        LL.append("  \n ", path=str(tmp_path / "log.md"))


def test_cli_quoted_heredoc(tmp_path):
    p = tmp_path / "log.md"
    script = f"""cd {tmp_path} && {sys.executable} -c 'import sys; sys.path.insert(0, "{HERE}"); import logline; logline.append(sys.stdin.read(), path="{p}")' <<'EOF'
- 2026-12-01 10:30 ET (regular): $13B and $(date) stay literal
EOF"""
    subprocess.run(["bash", "-c", script], check=True)
    assert p.read_text() == "- 2026-12-01 10:30 ET (regular): $13B and $(date) stay literal\n"


def test_tidy_raw_six_decimal_floats():
    import logline
    out = logline.normalize("QQQ 663.890000/663.910000, bid 42.970000, qty 0.680201, 0.397456 sh, fill 52.762700, 1.000000 sh, $13B, id 6b10839f")
    assert "663.89/663.91" in out and "bid 42.97," in out and "52.7627" in out and "1.00 sh" in out
    assert "0.680201" in out and "0.397456" in out and "$13B" in out and "6b10839f" in out
    assert logline.normalize("price 666.24 and 52.265") == "- price 666.24 and 52.265"

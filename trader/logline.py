#!/usr/bin/env python3
"""Append ONE line to log.md safely (2026-12-01 retro: a run wrote its line with printf "..." and the shell
expanded "$13B" -> "3B" and pasted the command itself into log.md at 10:29 ET).
Usage (quoted heredoc, so the shell never expands $, backticks or quotes):
    /workspace/venv/bin/python /workspace/trader/logline.py <<'EOF'
    - 2026-12-01 10:29 ET (regular): flat ... Amazon taps $13B convertible ...
    EOF
Text may also be passed as a single argument. Newlines are joined with spaces; a leading "- " is added if missing."""
import os, re, sys

BASE = os.path.dirname(os.path.abspath(__file__))


_RAW6 = re.compile(r"(?<![\w.])(\d+\.\d\d)(\d{0,3}?)0+(?![\w.])")


def tidy_floats(line):
    """Raw 6-decimal API floats like 663.890000 / 42.970000 -> 663.89 / 42.97 (retro 2026-12-02: 11:17-11:40 ET lines).
    Only trailing zeros of numbers with exactly 6 decimals are trimmed (never below 2 decimals);
    real quantities such as 0.680201 or 0.397456 and ids are left alone."""
    def fix(m):
        whole = m.group(0)
        if len(whole.split(".")[1]) != 6:
            return whole
        return m.group(1) + m.group(2)
    return _RAW6.sub(fix, line)


def normalize(text):
    line = " ".join(part.strip() for part in text.splitlines() if part.strip())
    line = tidy_floats(line)
    if not line:
        raise ValueError("empty log line")
    return line if line.startswith("- ") else "- " + line


def append(text, path=os.path.join(BASE, "log.md")):
    line = normalize(text)
    with open(path, "a+", encoding="utf-8") as f:
        f.seek(0, os.SEEK_END)
        if f.tell() > 0:
            f.seek(f.tell() - 1)
            if f.read(1) != "\n":
                f.write("\n")
        f.write(line + "\n")
    return line


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else sys.stdin.read()
    print(append(text))

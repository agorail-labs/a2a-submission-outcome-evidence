#!/usr/bin/env python3
"""Run the preserved baseline fixture and check its output against the
frozen expected results (expected_results.json, copied unchanged from
the original A2A-02 run of 2026-12-22).

Exit 0 iff the fixture's output matches the frozen results exactly.
Standard library only. Run:  python3 run_and_check.py
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    proc = subprocess.run(
        [sys.executable, str(HERE / "fixture.py")],
        capture_output=True, text=True, check=True,
    )
    observed = json.loads(proc.stdout)
    expected = json.loads((HERE / "expected_results.json").read_text())
    if observed == expected:
        print("BASELINE OK: fixture output matches the frozen A2A-02 results "
              f"({len(expected)} scenario entries).")
        return 0
    print("BASELINE MISMATCH between fixture output and frozen results:")
    for key in sorted(set(expected) | set(observed)):
        if expected.get(key) != observed.get(key):
            print(f"  {key}:\n    expected: {expected.get(key)}\n"
                  f"    observed: {observed.get(key)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())

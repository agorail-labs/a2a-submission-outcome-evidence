#!/usr/bin/env python3
"""Check the extension model against the frozen expected results, and
verify that each deliberately incorrect mutant is caught.

Frozen expectations: EXPECTATIONS.md + expected_results.json
(SHA-256 in EXPECTATIONS.sha256), written before outcome_cases.py.

Exit 0 iff (a) the correct model's output matches the frozen results
exactly, and (b) every mutant's output differs from the frozen results
in at least its designated scenario:
  M1 (state-deriver)        -> X3
  M2 (attribution-confuser) -> X4
  M3 (principal-ignorer)    -> X7

Also writes observed_results.json (the correct model's raw output).
Standard library only. Run:  python3 run_and_check.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from outcome_cases import run_scenarios  # noqa: E402

MUTANT_CATCHES = {"M1": "X3", "M2": "X4", "M3": "X7"}


def main() -> int:
    expected = json.loads((HERE / "expected_results.json").read_text())

    observed = run_scenarios()
    (HERE / "observed_results.json").write_text(
        json.dumps(observed, indent=1, sort_keys=True) + "\n")

    ok = True
    if observed == expected:
        print(f"EXTENSION OK: correct model matches the frozen results "
              f"({len(expected)} scenarios).")
    else:
        ok = False
        print("EXTENSION MISMATCH between model output and frozen results:")
        for key in sorted(set(expected) | set(observed)):
            if expected.get(key) != observed.get(key):
                print(f"  {key}:\n    expected: {expected.get(key)}\n"
                      f"    observed: {observed.get(key)}")

    for mutant, designated in MUTANT_CATCHES.items():
        mres = run_scenarios(mutant=mutant)
        diffs = [k for k in expected if mres.get(k) != expected[k]]
        if designated in diffs:
            print(f"MUTANT {mutant} CAUGHT at {designated} "
                  f"(differs in: {', '.join(diffs)}).")
        else:
            ok = False
            print(f"MUTANT {mutant} NOT CAUGHT at {designated} "
                  f"(differs in: {', '.join(diffs) or 'none'}).")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

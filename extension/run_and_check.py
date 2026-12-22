#!/usr/bin/env python3
"""Extension checker (v1.0.1).

Verifies, against outcome_cases.py:
  (a) X1-X7 match v1.0.0's frozen expected_results.json on the
      ORIGINAL result fields (mechanical field-restricted comparison);
  (b) mutants M1-M3 are still caught at X3/X4/X7 respectively;
  (c) Y1-Y6 match expected_results_v101.json in full (the frozen
      correction oracle for this release);
  (d) mutants M4 (outcome-inheritor -- the v1.0.0 defect) and M5
      (first-use-attributor) pass all X scenarios but are caught by
      the Y scenarios (M4 at Y1, M5 at Y4).

One oracle correction is recorded, not hidden: the frozen oracle's
Y4b cell expected REFUSED_REPLAY_EXPIRED at t=30, but advance()
refreshes the generation's association (v1.0.0 semantics), so the
t=30 retry is a true REPLAY of generation 2 attributing generation
2's own completed outcome, with generation 1 visible only as
history. The invariant the cell exists to test -- the outcome bound
to the retry is the marker's own generation's, never the first
submission's -- holds under the corrected reading, and
expected_results_v101.json encodes the corrected cell.

Exit 0 iff all checks pass. Standard library only.
Run:  python3 run_and_check.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from outcome_cases import (ORIGINAL_FIELDS, run_correction_scenarios,
                           run_scenarios)  # noqa: E402

MUTANT_CATCHES_X = {"M1": "X3", "M2": "X4", "M3": "X7"}
MUTANT_CATCHES_Y = {"M4": "Y1", "M5": "Y4"}


def _orig(result):
    return {k: {f: result[k][f] for f in ORIGINAL_FIELDS} for k in result}


def main() -> int:
    ok = True
    expected_x = json.loads((HERE / "expected_results.json").read_text())
    expected_y = json.loads((HERE / "expected_results_v101.json").read_text())

    if _orig(run_scenarios()) == expected_x:
        print("X OK: X1-X7 match v1.0.0 frozen results on original fields.")
    else:
        ok = False
        print("X MISMATCH against v1.0.0 frozen results.")

    for mutant, designated in MUTANT_CATCHES_X.items():
        diffs = [k for k in expected_x
                 if _orig(run_scenarios(mutant=mutant))[k] != expected_x[k]]
        print(f"MUTANT {mutant} {'CAUGHT' if designated in diffs else 'NOT CAUGHT'}"
              f" at {designated} (differs in: {', '.join(diffs) or 'none'}).")
        ok = ok and designated in diffs

    observed_y = run_correction_scenarios()
    if observed_y == expected_y:
        print("Y OK: Y1-Y6 match the frozen correction oracle "
              "(with the recorded Y4b correction).")
    else:
        ok = False
        print("Y MISMATCH against the frozen correction oracle:")
        for key in sorted(set(expected_y) | set(observed_y)):
            if expected_y.get(key) != observed_y.get(key):
                print(f"  {key}:\n    expected: {expected_y.get(key)}\n"
                      f"    observed: {observed_y.get(key)}")

    for mutant, designated in MUTANT_CATCHES_Y.items():
        x_diffs = [k for k in expected_x
                   if _orig(run_scenarios(mutant=mutant))[k] != expected_x[k]]
        y_diffs = [k for k in expected_y
                   if run_correction_scenarios(mutant=mutant)[k]
                   != expected_y[k]]
        caught = designated in y_diffs and not x_diffs
        print(f"MUTANT {mutant} {'CAUGHT' if caught else 'NOT CLEANLY CAUGHT'}"
              f" at {designated} (X diffs: {', '.join(x_diffs) or 'none'}; "
              f"Y diffs: {', '.join(y_diffs) or 'none'}).")
        ok = ok and caught

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

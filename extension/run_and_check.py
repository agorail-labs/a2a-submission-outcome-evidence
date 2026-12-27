#!/usr/bin/env python3
"""Extension checker (v1.0.2).

Verifies, against outcome_cases.py:
  (a) X1-X7 match v1.0.0's frozen expected_results.json on the
      ORIGINAL result fields (mechanical field-restricted comparison);
  (b) mutants M1-M3 are still caught at X3/X4/X7 respectively;
  (c) Y1-Y6 match expected_results_v101.json in full (the frozen
      v1.0.1 correction oracle);
  (d) mutants M4 (outcome-inheritor -- the v1.0.0 defect) and M5
      (first-use-attributor) pass all X scenarios but are caught by
      the Y scenarios (M4 at Y1, M5 at Y4);
  (e) Z1-Z12 match expected_results_v102.json in full (the frozen
      v1.0.2 correction oracle; expectations frozen in
      EXPECTATIONS_V102.md before the v1.0.2 implementation);
  (f) mutants M6 (task-identity-substitutor -- the v1.0.1 defect),
      M7 (history-dropper) and M8 (history-attributor) are caught at
      Z1; M9 (update-blocker) is caught at Y4b and Z3; M10
      (expiry-extender) is caught at Z1 (the t=31 cell).

One oracle correction is recorded, not hidden (inherited from
v1.0.1): the frozen v1.0.1 oracle's Y4b cell expected
REFUSED_REPLAY_EXPIRED at t=30, but advance() refreshes the
generation's association (v1.0.0 semantics), so the t=30 retry is a
true REPLAY of generation 2 attributing generation 2's own completed
outcome, with generation 1 visible only as history. The invariant
the cell exists to test -- the outcome bound to the retry is the
marker's own generation's, never the first submission's -- holds
under the corrected reading, and expected_results_v101.json encodes
the corrected cell. v1.0.2 preserves that reading: its update rule
is exactly what makes Y4b an update of generation 2 rather than a
new submission.

Exit 0 iff all checks pass. Standard library only.
Run:  python3 run_and_check.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from outcome_cases import (ORIGINAL_FIELDS, run_correction_scenarios,
                           run_correction2_scenarios,
                           run_scenarios)  # noqa: E402

MUTANT_CATCHES_X = {"M1": "X3", "M2": "X4", "M3": "X7"}
MUTANT_CATCHES_Y = {"M4": "Y1", "M5": "Y4"}
MUTANT_CATCHES_Z = {"M6": "Z1", "M7": "Z1", "M8": "Z1", "M10": "Z1"}


def _orig(result):
    return {k: {f: result[k][f] for f in ORIGINAL_FIELDS} for k in result}


def main() -> int:
    ok = True
    expected_x = json.loads((HERE / "expected_results.json").read_text())
    expected_y = json.loads((HERE / "expected_results_v101.json").read_text())
    expected_z = json.loads((HERE / "expected_results_v102.json").read_text())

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

    observed_z = run_correction2_scenarios()
    if observed_z == expected_z:
        print("Z OK: Z1-Z12 match the frozen v1.0.2 correction oracle.")
    else:
        ok = False
        print("Z MISMATCH against the frozen v1.0.2 correction oracle:")
        for key in sorted(set(expected_z) | set(observed_z)):
            if expected_z.get(key) != observed_z.get(key):
                print(f"  {key}:\n    expected: {expected_z.get(key)}\n"
                      f"    observed: {observed_z.get(key)}")

    for mutant, designated in MUTANT_CATCHES_Z.items():
        z_diffs = [k for k in expected_z
                   if run_correction2_scenarios(mutant=mutant)[k]
                   != expected_z[k]]
        caught = designated in z_diffs
        print(f"MUTANT {mutant} {'CAUGHT' if caught else 'NOT CAUGHT'}"
              f" at {designated} (Z diffs: {', '.join(z_diffs) or 'none'}).")
        ok = ok and caught

    m9_y = [k for k in expected_y
            if run_correction_scenarios(mutant="M9")[k] != expected_y[k]]
    m9_z = [k for k in expected_z
            if run_correction2_scenarios(mutant="M9")[k] != expected_z[k]]
    m9_caught = "Y4b" in m9_y and "Z3" in m9_z
    print(f"MUTANT M9 {'CAUGHT' if m9_caught else 'NOT CAUGHT'} at Y4b/Z3 "
          f"(Y diffs: {', '.join(m9_y) or 'none'}; "
          f"Z diffs: {', '.join(m9_z) or 'none'}).")
    ok = ok and m9_caught

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

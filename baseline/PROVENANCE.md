# Baseline provenance

The files in this directory are the original companion fixture,
developed independently on 2026-12-22 as part of the A2A-02
investigation of A2A issue #1987, and preserved here unchanged:

| File | Origin |
|---|---|
| `EXPECTATIONS.md` | Frozen before the fixture was implemented. SHA-256 `9710343fc2900c9e57a8a01587400f1641ecc27ba3d0be1f8d97c65c817b1548` (see `FREEZE.sha256`). |
| `FREEZE.sha256` | The freeze record written at freeze time. |
| `fixture.py` | The three-retention-clock model (`extension.py` in the original working record), copied byte-for-byte. |
| `expected_results.json` | The original run's raw output (`extension_results.json`), copied byte-for-byte. |
| `run_and_check.py` | Added for this repository: re-runs `fixture.py` and compares its output to the frozen results. It changes no expectation. |

The baseline's expectations were written before its implementation,
and its results were reported in the A2A #1987 discussion
([comment 7934211362](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7934211362))
before this repository existed. The scenarios in `../extension/` are a
separate, later experiment with their own frozen expectations; they do
not modify, extend or reinterpret the baseline's results.

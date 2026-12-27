# Changelog

## v1.0.2 — 2026-12-27

Extension correction: submission identity on existing tasks.

- **Defect.** In the extension fixture, `advance()` derived the
  submission ID from `task_gen[task]` — the submission that created
  the task. A new instruction on the same still-open task, presented
  under a scoped key after that key's suppression marker expired,
  therefore collided with the earlier submission under the same key:
  recording the new outcome overwrote the earlier submission's
  outcome record in place instead of archiving it to history, and
  the earlier outcome was silently lost before its own expiry.
  Counterexample by **Staceymoe** on A2A #1987
  ([comment 8127041211](https://github.com/a2aproject/A2A/issues/1987#issuecomment-8127041211),
  2026-12-27), reproduced unmodified against v1.0.1 before any fix.
- **Correction.** Submission identity now derives from the admission
  event: every admission mints a fresh model-local submission ID,
  except a legitimate update — an `advance()` targeting the scoped
  key's currently live generation (live association, same task, same
  binding) — which continues that generation in place. Recording a
  distinct submission's outcome archives the displaced outcome to
  `outcome_history` under its own ID and recording time.
- **Coverage.** New scenarios Z1–Z12 with expectations frozen before
  implementation (`extension/EXPECTATIONS_V102.md`,
  SHA-256 in `extension/EXPECTATIONS_V102.sha256`), and new mutants
  M6 (the v1.0.1 defect itself), M7 (history-dropper), M8
  (history-attributor), M9 (update-blocker), M10 (expiry-extender),
  each caught at its designated scenario.
- **Compatibility.** Backward-compatible: baseline unchanged;
  X1–X7 unchanged on the original fields; Y1–Y6 match the frozen
  v1.0.1 oracle in full. Releases v1.0.0 and v1.0.1 are preserved
  exactly.

## v1.0.1 — 2026-12-22

Extension correction: outcome inheritance across key reuse. At
t=20–29 on the X4 timeline, a resend admitted as a new submission
inherited the earlier submission's outcome as its own attributable
outcome, for edited and unchanged payloads alike. Generation-based
model; new scenarios Y1–Y6 and mutants M4/M5. Counterexample
identified by Takao Sato (Poke-nushi) and independently reproduced
by Tomohiro Iida (suirindo) on A2A #1987. Baseline unchanged;
X1–X7 unchanged on the original fields.

## v1.0.0 — 2026-12-22

Initial public release: baseline three-clock fixture (preserved
byte-for-byte, frozen expectations) plus extension scenarios X1–X7
with mutants M1–M3, as a companion to the A2A #1987 idempotency
discussion.

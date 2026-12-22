# Extension scenarios — FROZEN EXPECTATIONS

Frozen: 2026-12-22, **before** `outcome_cases.py` was implemented.
SHA-256 of this file and of `expected_results.json` is recorded in
`EXPECTATIONS.sha256` alongside. If a result contradicts an expectation,
the expectation is NOT edited; the divergence is reported.

## What this extension is

A second, separate experiment built after the baseline fixture
(`../baseline/`) was published in the A2A #1987 discussion. It tests the
seven cases the discussion turned on after suirindo proposed
outcome-evidence language (his comment of 2026-12-22,
https://github.com/a2aproject/A2A/issues/1987#issuecomment-7935835573).
It does not modify, extend or reinterpret the baseline's frozen results.

## Model sketch (implemented after this freeze)

Serial, tick-based, in-memory, standard library only, synthetic data.
Records are scoped by (principal, key) — a submission identity is only
meaningful inside its principal's scope. Per scoped key, three records
with independent TTLs, mirroring the baseline: marker (duplicate
suppression, TTL D=20), association (binding + taskId, TTL R=10),
outcome (per-submission disposition, TTL varies per scenario).

For a presented resend, the model answers:

- `admission` — REPLAY (binding verified, return original task),
  CONFLICT (binding retained, content differs), REFUSED_REPLAY_EXPIRED
  (marker only: refuse re-execution), or ADMITTED_AS_NEW.
- `association` — the original submission's task, if resolvable.
- `outcome_original` — the original submission's own recorded
  disposition; `UNKNOWN` if a record exists but holds acceptance
  without a final outcome; `UNAVAILABLE` if no outcome record survives
  (or none exists in this principal's scope).
- `outcome_attributable_to_presented` — the outcome the server can
  *establish* as belonging to the presented request. This equals
  `outcome_original` only when the binding was verified (the presented
  request is established to be the original submission). In the marker
  window the binding cannot be verified, so the value is
  `NOT_ESTABLISHED` even when the outcome itself is available, labelled
  as the first submission's.
- `carried_outcome` / `carried_outcome_label` — on a marker-window
  refusal, the outcome record MAY be carried, labelled exactly
  "first submission accepted under this key" (suirindo's clause).
- `task_state` — the current state of the original task, when the task
  is identifiable. Reported separately; it is never a substitute for
  `outcome_original`.

Dispositions: a submission that executed and drove its task terminal
records `{"executed": true, "completing": true, "terminal": "completed"}`;
one that executed without completing records
`{"executed": true, "completing": false, "terminal": null}`.

## Frozen expectations

| # | Scenario | admission | association | outcome_original | attributable to presented | Notes |
|---|---|---|---|---|---|---|
| X1 | Association expires, outcome survives (outcome TTL 30; resend at t=15) | REFUSED_REPLAY_EXPIRED | — | recorded disposition (executed, completing, completed) | NOT_ESTABLISHED | Outcome carried, labelled as the first submission's; task not nameable |
| X2 | Association survives, outcome record holds acceptance only (resend at t=9) | REPLAY → T1 | T1 | UNKNOWN | UNKNOWN | Retention of a record is not knowledge of an outcome |
| X3 | Later instructions advance the task (A creates, B advances, C completes; resend of A at t=9) | REPLAY → T1 | T1 | A's own: executed, NOT completing | A's own disposition | `task_state` is "completed" — C's doing, not A's; outcome ≠ state |
| X4 | Edited resend after binding expiry (amount changed; resend at t=15, outcome TTL 30) | REFUSED_REPLAY_EXPIRED | — | first submission's recorded disposition | **NOT_ESTABLISHED** | The historical outcome must NOT be attributed to the edited request; it may only be carried, labelled as the first submission's |
| X5 | Identical retry during retention (resend at t=5) | REPLAY → T1 | T1 | recorded disposition | the same disposition | Binding verified, so attribution is established |
| X6 | Outcome evidence expires first (outcome TTL 5; resend at t=7) | REPLAY → T1 | T1 | UNAVAILABLE | UNAVAILABLE | Association and suppression survive; outcome does not. `task_state` ("completed") must NOT be used to reconstruct it |
| X7 | Cross-principal presentation (P2 presents P1's key at t=5) | ADMITTED_AS_NEW (new task) | — | UNAVAILABLE | UNAVAILABLE | No disclosure of P1's task or outcome; the key is meaningless outside P1's scope |

## Mutants (deliberately incorrect implementations)

The checker also runs three mutants. Each MUST be caught — i.e. its
output must differ from these frozen expectations in at least the
designated scenario — or the test suite is not evidence for the
distinction it claims to test.

| Mutant | Defect | Must be caught at |
|---|---|---|
| M1 state-deriver | Answers `outcome_original` from the task's current state | X3 (claims A completed the task) |
| M2 attribution-confuser | Reports a carried outcome as the outcome of the presented request | X4 (attributes the first submission's outcome to the edited resend) |
| M3 principal-ignorer | Looks records up by key alone, ignoring principal scope | X7 (returns P1's task/outcome to P2) |

## What would falsify this extension's claims

If the correct model cannot produce the X1/X4 separation (outcome
available but not attributable) without the third record class, or if
any mutant passes all seven scenarios, the distinctions claimed here
are not mechanically supported and must be reported as such.

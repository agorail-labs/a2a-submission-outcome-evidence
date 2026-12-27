# Extension correction scenarios Z1–Z12 — FROZEN EXPECTATIONS (v1.0.2)

Frozen: 2026-12-27T21:35Z, **before** any v1.0.2 implementation change.
SHA-256 of this file and of `expected_results_v102.json` is recorded in
`EXPECTATIONS_V102.sha256` alongside. If a result contradicts an
expectation, the expectation is NOT edited; the divergence is reported.

## Origin

Staceymoe's counterexample on A2A #1987 (comment 8127041211,
2026-12-27T18:09:32Z), reproduced unmodified against pristine v1.0.1:
a new instruction on the same still-open task, presented under a scoped
key whose suppression marker (set at t=1) expired at t=21, overwrites
the earlier submission's outcome record, because `advance()` derives
the submission ID from `task_gen[task]` — the ID of the submission
that created the task — instead of from the admission event itself.

## Identity distinctions the correction must preserve

- **Task** — created by an admission; many submissions may act on it.
- **Submission** — one admission event (`send()`, `advance()`, or a
  `present()` that admits as new). Each has its own model-local ID.
- **Retry** — a `present()` whose binding is verified against a live
  association: the *same* submission, not a new one.
- **Instruction** — an `advance()`: a distinct submission acting on an
  existing task. It is never the task-creating submission.
- **Outcome record** — belongs to a submission, carries that
  submission's own recording time, and expires on its own clock.
- **Update of an existing submission** — an `advance()` that targets
  the scoped key's *currently live* generation (live association,
  same task, same binding) continues that generation: same submission
  ID, outcome updated in place, no history entry. This is the Y4b
  behaviour and it MUST survive the correction.

## Correction rule (the only semantics these expectations assume)

1. Every admission event mints a fresh submission ID from a dedicated
   submission counter, except a legitimate update (above), which
   reuses the live generation's ID.
2. When an outcome is recorded for a submission whose ID differs from
   the scoped key's current outcome slot, the displaced outcome moves
   to `outcome_history` with its own ID and recording time — it is
   never silently overwritten.
3. History entries expire on the outcome clock from their *original*
   recording time.
4. A surviving historical outcome is reported as history only: never
   as the presented submission's attributable outcome, and never
   carried under another generation's label.

Dispositions: NC = `{"executed": true, "completing": false,
"terminal": null}`; C = `{"executed": true, "completing": true,
"terminal": "completed"}`. Result fields are the v1.0.1 ten fields.

## Frozen expectations

| # | Scenario | Frozen finding |
|---|---|---|
| Z1 | Staceymoe core: draft at t=1 under K on T1; distinct finish at t=22 under K on the *same* task; present at t=23/30/31, with and without the draft | With draft: REPLAY of the finish submission (its own new ID), finish outcome C attributable; the draft's NC outcome present in `outcome_history` at t=23 and t=30, gone at t=31 (its own expiry: recorded t=1, TTL 30). With/without-draft full objects DIFFER at every t (history before t=31, presented submission ID at all t) |
| Z2 | Same as Z1 but the finish targets the *other* task | Draft outcome in history at t=23/30, gone at t=31; finish attributable C on T2 (control: this already worked in v1.0.1, IDs aside) |
| Z3 | Same-submission update: generation 2 admitted at t=20 (present path), then a live `advance()` on the same key/task/binding completes it at t=22; retry at t=30 | Identical to Y4b: REPLAY attributing generation 2's *own* completed outcome; generation 1 visible only as history; no extra history entry for generation 2's pre-update outcome |
| Z4 | New instruction on the same task under a *fresh* key while the original key is live | Each scope resolves to its own submission ID and its own outcome; the original key's presentation is unchanged (REPLAY, NC, working) |
| Z5 | Same-key retry within retention after an advance (draft at t=1, present at t=5) | REPLAY of the draft submission itself, its NC outcome attributable, no history |
| Z6 | Prior outcome survives association expiry (draft at t=1, present at t=15: association gone, marker live) | REFUSED_REPLAY_EXPIRED; draft outcome carried, labelled as the first submission accepted under this key (it is); NOT attributable to the presented request |
| Z7 | Edited request after suppression expiry (present path, t=25) | As Y1: ADMITTED_AS_NEW, historical C outcome in history only, attributable NOT_ESTABLISHED |
| Z8 | Identical request after suppression expiry (present path, t=25) | Object identical to Z7: even a byte-identical resend admitted as new gets NO attribution to the historical outcome |
| Z9 | Outcome expiry boundary (single completing send at t=0, TTL 30; present at t=29 vs t=30) | t=29: historical outcome survives in history, attributable NOT_ESTABLISHED. t=30: outcome record expired — history empty, outcome_original and attributable UNAVAILABLE |
| Z10 | Several submissions on one task; a later instruction completes it (X3 timeline, presenting the first and the completing keys at t=9) | First submission's outcome stays NC even though `task_state` is "completed"; the completing submission's outcome is C; each presented under its own ID |
| Z11 | Separate principals, same key | P2's advance under K records under P2's scope only (own ID, NC); P1's presentation under K is unchanged (C attributable); no cross-principal history or disclosure |
| Z12 | Same-key reuse after expiry, then a second present within the new retention (Staceymoe prior timeline; present at t=23 and again at t=25 on one model) | The second present returns the identical object to the first: REPLAY of the finish submission, draft in history — no re-admission, no identity shift |

## Mutants (deliberately incorrect implementations)

Each MUST be caught — its output must differ from these frozen
expectations (or, for M9, from the frozen Y oracle) in at least the
designated scenario — or the suite is not evidence for the distinction.

| Mutant | Defect | Must be caught at |
|---|---|---|
| M6 task-identity-substitutor | `advance()` derives the submission ID from `task_gen[task]` (the v1.0.1 defect itself) | Z1 |
| M7 history-dropper | Recording a new outcome silently discards the displaced one (no history entry) | Z1 |
| M8 history-attributor | A REPLAY attributes the oldest historical outcome to the presented submission | Z1 |
| M9 update-blocker | `advance()` always mints a new ID, so a legitimate live-generation update is lost (the updated outcome becomes a separate submission and the pre-update outcome pollutes history) | Y4b (and Z3) |
| M10 expiry-extender | History entries are retained past their outcome-clock expiry | Z1 at t=31 |

## Regression requirement

Baseline (frozen A2A-02), X1–X7 (v1.0.0 frozen, original fields),
Y1–Y6 (v1.0.1 frozen oracle, full objects) and mutants M1–M5 must all
continue to pass unchanged. Historical releases v1.0.0/v1.0.1 are not
modified.

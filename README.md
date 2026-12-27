# A2A Submission Outcome Evidence

*An exploratory reference implementation. This repository is not part of
the A2A project, is not affiliated with or endorsed by the A2A project
or the Linux Foundation, and states no A2A conformance requirements.
Everything here is a deterministic, synthetic model of what retained
evidence makes decidable — not a description of any deployed server.*

Author: Arjun Garg, [Agorail Labs](https://agorail.org)

## The problem

When a client retries a message submission after losing the response,
an A2A agent that deduplicates has to answer three different questions:

1. **Duplicate suppression** — has this submission identity been used
   before, so a second execution can be refused?
2. **Submission association** — which task did the original submission
   create or advance?
3. **Outcome evidence** — how did *that submission* end: did it
   execute, did it drive its task to a terminal state, with what
   result?

The first two questions have a developing vocabulary in the A2A
idempotency discussion. The third is usually left implicit — folded
into the second, on the assumption that recovering the task answers it.
It does not. A task's current state is a function of *every* instruction
it has received since, not of the submission being asked about. After a
later instruction advances or completes the task, its current state
affirmatively misdescribes the earlier submission's outcome.

This repository is a small, runnable demonstration that the third
guarantee is mechanically independent of the first two: it expires and
fails separately, in both directions, and no combination of suppression
and association records substitutes for it.

## Where this comes from

The work arose in the A2A issue
[#1987, "Idempotency & safe retries"](https://github.com/a2aproject/A2A/issues/1987):

- Arjun Garg's earlier independent reproduction of lost-response retry
  behaviour ([comment, 2026-09-27](https://github.com/a2aproject/A2A/issues/1987#issuecomment-5854815822)).
- Suirindo's independent two-window model — distinguishing a guaranteed
  *replay* window R from a potentially longer *duplicate-suppression*
  window D, with a proposed REPLAY_EXPIRED outcome for the
  marker-only state — published with a 144-case experimental kit
  ([comment, 2026-12-21](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7929934132)).
  The two-window distinction and REPLAY_EXPIRED are suirindo's.
- Garg's independent reproduction of both of suirindo's models (exact
  on the workload model; 144/144 on the kit) and the outcome-evidence
  finding ([comment, 2026-12-22](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7934211362)).
- Suirindo's response proposing outcome-evidence language for the
  profile — outcome evidence as its own expectation, *without* a third
  standardized retention window — and his explicit request for this
  companion fixture, to be shared "as is, as a separate companion" so
  its expectations stay independent of his kit
  ([comment, 2026-12-22](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7935835573)).

Suirindo's own models are **not** redistributed here; they are linked
above. His experimental and AI-assistance qualifications, stated in his
comments, apply to his material. This repository contains only Garg's
original fixture and its extension.

## What is established, and by what

Two separate experiments live here, each with expectations frozen
*before* its implementation:

**`baseline/`** — the original three-clock fixture, preserved unchanged
(see `baseline/PROVENANCE.md`; frozen expectations SHA-256
`9710343f…7b1548`). It establishes:

- Outcome evidence can **outlive the association**: a server can
  establish that the original submission executed, and with what
  disposition, while no longer able to name its task (EXT-1) — a state
  a two-record model cannot represent.
- Outcome evidence can be **absent while the association survives**: the
  task reference is returned, yet the submission's disposition is
  genuinely *unknown*, because acceptance was recorded and the
  execution outcome never was (EXT-2). Retention of a record is not
  knowledge of an outcome.
- **Current task state does not substitute** for the earlier
  submission's outcome (EXT-3, below), verified with a deliberately
  incorrect "state-deriving" answerer that the frozen records catch.
- Task history is a recovery side-channel with its own retention clock,
  not a suppression or outcome mechanism (EXT-4/4b).

**`extension/`** — a later, separate experiment (its own frozen
`EXPECTATIONS.md`), testing the cases the proposal discussion turned
on, including three deliberately incorrect implementations (mutants)
that the frozen expectations must catch:

| Case | Frozen finding |
|---|---|
| X1 Association expires, outcome survives | Historical disposition remains available, labelled as the first submission's |
| X2 Association survives, no final outcome recorded | Outcome is UNKNOWN |
| X3 Later instruction advances the task | Current task state cannot substitute for the earlier submission's outcome (mutant M1 caught here) |
| X4 Edited resend after binding expiry | The historical outcome is NOT attributable to the edited submission; it may only be carried, labelled as the first submission's (mutant M2 caught here) |
| X5 Identical retry during retention | Correct submission association; attribution established |
| X6 Outcome evidence expires first | Suppression and association alone cannot establish the outcome |
| X7 Cross-principal presentation | No disclosure of another principal's task or historical outcome (mutant M3 caught here) |

**`extension/` corrections** — two later defects in the extension
model itself, each found from the #1987 discussion, each corrected
with expectations frozen before the fix, and each preserving every
earlier frozen result:

| Release | Defect and correction |
|---|---|
| v1.0.1 (Y1–Y6, mutants M4–M5) | A resend admitted as a new submission after suppression expiry inherited the earlier submission's outcome as its own. The model became generation-based: a surviving earlier outcome is reported as history, never as the presented submission's outcome |
| v1.0.2 (Z1–Z12, mutants M6–M10) | A new instruction on the *same* task, under a scoped key after that key's marker expired, overwrote the earlier submission's outcome, because submission identity was derived from the task's creating submission. Identity now derives from the admission event, with a live-generation update (same key, task and binding) still continuing its own submission in place |

## The worked multi-turn example (X3 / EXT-3)

Three instructions land on one task:

- **A** (t=0): "book" — creates task T1, executes, does not complete it.
- **B** (t=3): "quote" — advances T1.
- **C** (t=5): "pay" — completes T1.

At t=9, A's client retries A, having lost the original response. The
association resolves A → T1, and T1's current state is `completed`. If
the retry's answer derives A's outcome from that state, it reports
"A completed the task." That is wrong: C completed it. The
per-submission outcome record is the only evidence that separates the
two — A's record says *executed, did not complete*; C's says
*executed, completing, terminal: completed*. Any design that answers
outcome questions from current task state will make this error, and
will make it silently.

## How to run

Python 3, standard library only. No network, no files written except
the extension's observed-results record.

```sh
python3 baseline/run_and_check.py    # re-runs the frozen baseline fixture
python3 extension/run_and_check.py   # X1-X7, Y1-Y6, Z1-Z12 plus mutant checks M1-M10
```

Each checker exits 0 only if the model's output matches the frozen
expected results exactly — and, for the extension, only if every mutant
is caught in its designated scenario. To verify reproducibility from a
fresh checkout:

```sh
git clone https://github.com/agorail-labs/a2a-submission-outcome-evidence
cd a2a-submission-outcome-evidence
python3 baseline/run_and_check.py && python3 extension/run_and_check.py
```

## Mapping to the discussion

| Result | Discussion anchor |
|---|---|
| Baseline EXT-1, EXT-2, EXT-3 | Garg's verification comment, 2026-12-22 ([#1987, comment 7934211362](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7934211362)) |
| Outcome evidence as an expectation without a third window; REPLAY_EXPIRED carrying a labelled historical outcome | Suirindo's proposed text, 2026-12-22 ([#1987, comment 7935835573](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7935835573)) |
| Extension X1–X7 (incl. edited-resend attribution, X4) | Built in response to that proposal and his fixture request in the same comment |
| Extension correction Y1–Y6 (v1.0.1) | Outcome-inheritance counterexample by Poke-nushi, reproduced by suirindo ([#1987, comments 7944001562 / 7957371472](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7944001562)) |
| Extension correction Z1–Z12 (v1.0.2) | Same-task outcome-overwrite counterexample by Staceymoe ([#1987, comment 8127041211](https://github.com/a2aproject/A2A/issues/1987#issuecomment-8127041211)) |
| Two windows R/D and REPLAY_EXPIRED themselves | Suirindo's kit and proposal ([#1987, comment 7929934132](https://github.com/a2aproject/A2A/issues/1987#issuecomment-7929934132)) — his contribution, not this repository's |

## Limitations

- The models are serial and synthetic, like the kit they accompany: no
  concurrency, no live SDK, no external side effects. They establish
  what retained evidence makes *decidable*, nothing about any deployed
  server's behaviour.
- No mandatory third retention window is proposed. Whether outcome
  evidence is stated as its own expectation (suirindo's draft) or
  bounded explicitly by task retention and history is a specification
  decision for the A2A project; this repository's claim is only that
  leaving it *implicit* in the association is not supported by the
  evidence.
- The current A2A specification (§3.3.1) makes duplicate detection a
  MAY. Nothing here is a conformance requirement, and no result should
  be cited as one.

## Changelog

See `CHANGELOG.md` for the v1.0.1 and v1.0.2 extension corrections
and their credits.

## Licensing

See `LICENSING.md`. In short: code and fixtures under Apache-2.0,
prose under CC BY 4.0, following the Agorail Labs research-notes
convention. Copyright © 2026 Arjun Garg / Agorail Labs.

## Citation

See `CITATION.cff` — Arjun Garg (Agorail Labs),
ORCID [0009-0003-3474-0840](https://orcid.org/0009-0003-3474-0840).

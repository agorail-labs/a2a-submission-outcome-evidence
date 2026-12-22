# A2A-02 Extension — FROZEN EXPECTATIONS (written before any extension code)

Frozen: 2026-12-22, before implementing `extension.py`. SHA-256 of this file
is recorded in `FREEZE.sha256` alongside it. If a result contradicts an
expectation, the expectation is NOT edited; the divergence is reported.

## Hypothesis under test

Suirindo's two windows distinguish (1) duplicate-suppression retention
(marker, until D) from (2) submission-association retention (binding + task
reference, until R). The hypothesis is that a third, independent retention
exists: (3) **outcome-evidence retention** — how long the original
submission's own disposition (executed? did it drive the task terminal?
with what result?) remains recoverable, as distinct from (a) the task's
current state and (b) the submission→task binding.

Coverage check before claiming anything: suirindo's kit retains exactly two
record classes per key (ledger binding+task; responses = task references
only, README: "The response table models task references only", "This does
not recover original response bytes"). His proposal §4 scopes REPLAY_EXPIRED
"without implying payload equality, success or failure". His kit assumes T1
stays open; it never models the original task completing, failing or being
canceled, nor a per-submission disposition distinct from the task reference.
So (3) is at most implicitly and partially covered: within R, returning the
task reference lets the client fetch the task's CURRENT state — which is a
function of all later instructions, not of this submission. The scenarios
below test whether (3) separates mechanically.

## Model sketch (to be implemented after this freeze)

Serial, tick-based, in-memory. Per submission key K, three records with
independent TTLs: marker[K] (key + first-accept tick), assoc[K] (binding +
taskId), outcome[K] (per-submission disposition). Baseline TTLs mirror
suirindo's: assoc R=10, marker D=20; outcome TTL varies per scenario as
stated. Four queries are answered for a delayed retry of submission A at
the scenario's query tick:

- ADM: is the retry admitted as a new execution, refused (suppressed), or
  replayed to the original task?
- ASSOC: can K be resolved to its original task from retained evidence?
- OUTCOME: can A's own disposition be established (executed? completing?
  terminal result attributable to A?) — "UNKNOWN" if the retained record
  itself records acceptance without an execution outcome.
- STATE: can the original task's current state be retrieved (taskId known
  via assoc or supplied)? (Expected YES whenever the task is retained;
  the question is whether STATE answers OUTCOME — predicted NO in EXT-3.)

## Frozen expectations

| # | Scenario (query tick, retained at query) | ADM | ASSOC | OUTCOME | Notes |
|---|---|---|---|---|---|
| CTL-1 | Index analogue: marker+assoc+outcome all retained (t=9) | REPLAY→T1 | YES | YES (executed, task open) | Positive control; mirrors suirindo index/retry-9 |
| CTL-2 | Marker analogue: marker only (t=15; assoc+outcome expired at 10) | REFUSED (REPLAY_EXPIRED-class) | NO | NO | Positive control; mirrors suirindo marker |
| CTL-3 | Nothing retained (t=15) | ADMITTED (duplicate task T3) | NO | NO | Negative control; mirrors suirindo cache |
| EXT-1 | Outcome outlives association: marker ✓, outcome ✓ (TTL 30), assoc ✗ (t=15) | REFUSED | NO | **YES** (executed; disposition recorded) | The case the two-window model cannot express: REPLAY_EXPIRED says "no success/failure implied", yet outcome evidence survives independently |
| EXT-2 | Association outlives outcome knowledge: marker ✓, assoc ✓, outcome record = ACCEPTED/OUTCOME-UNKNOWN (executor never reported) (t=9) | REPLAY→T1 | YES | **UNKNOWN** (acceptance only) | Retention ≠ knowledge: outcome evidence has a content dimension, not only a TTL |
| EXT-3 | Multi-instruction task: A creates T1, B advances T1, C completes T1; all records retained; retry of A at t=9 | REPLAY→T1 (current state = completed) | YES | **A: executed, NOT completing; C: completing/completed** | STATE (T1 completed) does NOT establish OUTCOME(A). Mutant check: an outcome-from-current-state answerer claims "A completed" and MUST be caught as wrong |
| EXT-4 | History-only: marker ✗, assoc ✗, outcome ✗; task T1 retained with full history incl. messageIds (t=15) | ADMITTED (history does not suppress) | QUALIFIED YES (reconstructible from full history only) | NO (history shows messages, not per-submission disposition) | History is a recovery side-channel, not a suppression mechanism |
| EXT-4b | History-only, history truncated to last message (A's message no longer in retained history) | ADMITTED | NO | NO | History-based association has its own, fourth clock (history retention/truncation) |
| CTL-4 | Fresh ID, identical text, at every retention state (incl. marker-only and nothing-retained) | ADMITTED as new | n/a | n/a | Negative control vs over-suppression; mirrors suirindo 'new' |
| CTL-5 | Fresh ID + explicit task reference to T1 (continuation) | ADMITTED, continues T1, no new task | n/a | n/a | Mirrors suirindo 'continue' |

## Predictions about the key question

Retrieving a task's current state (STATE) establishes what happened to a
particular earlier instruction within it ONLY in the degenerate single-
instruction, still-open case (CTL-1). In EXT-3 it affirmatively misleads
(the task's terminal state was caused by C, not A). Per-submission outcome
recovery requires the third record class; neither the marker (CTL-2) nor
the association (EXT-2) nor task history (EXT-4) supplies it.

## What would falsify the incremental claim

If every EXT outcome above is already producible by suirindo's kit or
proposal text with no additional record class — in particular if
REPLAY_EXPIRED's semantics already encompass EXT-1's "outcome establishable
while association is not" — the three-guarantee distinction collapses into
his two and must be reported as covered, not as a contribution.

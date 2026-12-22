"""Extension scenarios X1-X7: submission-outcome evidence, tested.

Written AFTER extension/EXPECTATIONS.md and extension/expected_results.json
were frozen (SHA-256 in EXPECTATIONS.sha256). Serial, tick-based,
in-memory, standard library only, synthetic data. No network, no files.

Model: records scoped by (principal, key). Per scoped key, three records
with independent TTLs, mirroring the baseline fixture: marker (duplicate
suppression, TTL D=20), association (binding + taskId, TTL R=10), outcome
(per-submission disposition, TTL per scenario).

The module also implements three deliberately incorrect variants
(mutants), selected by the `mutant` constructor argument:

  M1 "state-deriver"        answers outcome_original from the task's
                            current state (must be caught at X3)
  M2 "attribution-confuser" reports a carried outcome as the outcome of
                            the presented request (must be caught at X4)
  M3 "principal-ignorer"    looks records up by key alone, ignoring the
                            principal scope (must be caught at X7)

run_and_check.py verifies the correct model against the frozen expected
results and verifies that every mutant is caught.
"""
import json

R_ASSOC = 10
D_MARKER = 20
CARRIED_LABEL = "first submission accepted under this key"


class Model:
    def __init__(self, outcome_ttl=None, outcome_mode="recorded", mutant=None):
        self.marker = {}    # (principal, key) -> t0
        self.assoc = {}     # (principal, key) -> (binding, taskId, t0)
        self.outcome = {}   # (principal, key) -> (disposition, t0)
        self.outcome_ttl = outcome_ttl
        self.outcome_mode = outcome_mode  # "recorded" | "accepted_unknown"
        self.mutant = mutant
        self.tasks = {}     # taskId -> {"state": str}
        self.task_seq = 0

    # -- record scoping -------------------------------------------------
    def _scope(self, principal, key):
        # M3 defect: ignore the principal entirely.
        return (None, key) if self.mutant == "M3" else (principal, key)

    def _purge(self, t):
        self.marker = {k: t0 for k, t0 in self.marker.items()
                       if t0 + D_MARKER > t}
        self.assoc = {k: v for k, v in self.assoc.items()
                      if v[2] + R_ASSOC > t}
        if self.outcome_ttl is not None:
            self.outcome = {k: v for k, v in self.outcome.items()
                            if v[1] + self.outcome_ttl > t}

    # -- operations -----------------------------------------------------
    def send(self, t, principal, key, binding, completes=False):
        """Admit a NEW submission under (principal, key). Returns taskId."""
        self._purge(t)
        self.task_seq += 1
        task = "T%d" % self.task_seq
        self.tasks[task] = {"state": "completed" if completes else "working"}
        scope = self._scope(principal, key)
        self.marker[scope] = t
        self.assoc[scope] = (binding, task, t)
        if self.outcome_mode == "accepted_unknown":
            disp = "ACCEPTED_ONLY"
        else:
            disp = {"executed": True, "completing": bool(completes),
                    "terminal": "completed" if completes else None}
        self.outcome[scope] = (disp, t)
        return task

    def advance(self, t, principal, key, binding, task, completes=False):
        """A later, distinct submission on an existing task."""
        self._purge(t)
        if completes:
            self.tasks[task]["state"] = "completed"
        scope = self._scope(principal, key)
        self.marker[scope] = t
        self.assoc[scope] = (binding, task, t)
        disp = {"executed": True, "completing": bool(completes),
                "terminal": "completed" if completes else None}
        self.outcome[scope] = (disp, t)
        return task

    def present(self, t, principal, key, binding):
        """Present a (re)send under (principal, key) and answer the frozen
        queries. Returns the result dict frozen in expected_results.json."""
        self._purge(t)
        scope = self._scope(principal, key)
        assoc = self.assoc.get(scope)
        has_marker = scope in self.marker

        outcome_original = self._outcome_of(scope)
        carried, carried_label = None, None
        task_state = None

        if assoc is not None and assoc[0] == binding:
            admission, task = "REPLAY", assoc[1]
            association = assoc[1]
            attributable = outcome_original
            task_state = self.tasks[assoc[1]]["state"]
        elif assoc is not None:
            admission, task = "CONFLICT", None
            association = assoc[1]
            attributable = "NOT_ESTABLISHED"
            task_state = self.tasks[assoc[1]]["state"]
        elif has_marker:
            admission, task = "REFUSED_REPLAY_EXPIRED", None
            association = None
            attributable = "NOT_ESTABLISHED"
            if isinstance(outcome_original, dict):
                carried, carried_label = outcome_original, CARRIED_LABEL
        else:
            # Nothing in this scope: admit as a new submission.
            self.task_seq += 1
            task = "T%d" % self.task_seq
            self.tasks[task] = {"state": "working"}
            admission, association = "ADMITTED_AS_NEW", None
            attributable = outcome_original  # UNAVAILABLE in this scope

        # M1 defect: derive the original submission's outcome from the
        # task's current state whenever a state is visible.
        if self.mutant == "M1" and task_state is not None:
            outcome_original = {
                "executed": True,
                "completing": task_state == "completed",
                "terminal": task_state if task_state == "completed" else None,
            }
            if admission == "REPLAY":
                attributable = outcome_original
        # M2 defect: present a carried outcome as the presented request's
        # own outcome.
        if self.mutant == "M2" and carried is not None:
            attributable = carried

        return {
            "admission": admission,
            "task": task,
            "association": association,
            "outcome_original": outcome_original,
            "outcome_attributable_to_presented": attributable,
            "carried_outcome": carried,
            "carried_outcome_label": carried_label,
            "task_state": task_state,
        }

    def _outcome_of(self, scope):
        rec = self.outcome.get(scope)
        if rec is None:
            return "UNAVAILABLE"
        disp = rec[0]
        return "UNKNOWN" if disp == "ACCEPTED_ONLY" else disp


def run_scenarios(mutant=None):
    """Run X1-X7 against a fresh model per scenario. Returns results dict."""
    res = {}

    # X1: association expires, outcome survives (outcome TTL 30, t=15)
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P", "K1", "book", completes=True)
    res["X1"] = m.present(15, "P", "K1", "book")

    # X2: association survives, outcome record holds acceptance only (t=9)
    m = Model(outcome_mode="accepted_unknown", mutant=mutant)
    m.send(0, "P", "K2", "book")
    res["X2"] = m.present(9, "P", "K2", "book")

    # X3: A creates T1, B advances, C completes; resend of A at t=9
    m = Model(mutant=mutant)
    t1 = m.send(0, "P", "K3a", "book")
    m.advance(3, "P", "K3b", "quote", t1)
    m.advance(5, "P", "K3c", "pay", t1, completes=True)
    res["X3"] = m.present(9, "P", "K3a", "book")

    # X4: edited resend after binding expiry (t=15, outcome TTL 30)
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P", "K4", "pay 100 to X", completes=True)
    res["X4"] = m.present(15, "P", "K4", "pay 200 to X")

    # X5: identical retry during retention (t=5)
    m = Model(mutant=mutant)
    m.send(0, "P", "K5", "book")
    res["X5"] = m.present(5, "P", "K5", "book")

    # X6: outcome evidence expires first (outcome TTL 5, resend at t=7)
    m = Model(outcome_ttl=5, mutant=mutant)
    m.send(0, "P", "K6", "book", completes=True)
    res["X6"] = m.present(7, "P", "K6", "book")

    # X7: cross-principal presentation (P2 presents P1's key at t=5)
    m = Model(mutant=mutant)
    m.send(0, "P1", "K7", "book", completes=True)
    res["X7"] = m.present(5, "P2", "K7", "book")

    return res


if __name__ == "__main__":
    print(json.dumps(run_scenarios(), indent=1, sort_keys=True))

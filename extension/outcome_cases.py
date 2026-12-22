"""Extension scenarios X1-X7 + correction scenarios Y1-Y6 (candidate).

CANDIDATE for a v1.0.1 correction of the v1.0.0 extension fixture.
NOT the released v1.0.0 module: that release is preserved unchanged.

What the correction changes, and why
-------------------------------------
v1.0.0 defect (found by Takao Sato / Poke-nushi, A2A #1987 comment
7944001562; reproduced and reported by Tomohiro Iida / suirindo,
comment 7957371472): in present(), when the association (TTL 10) and
the marker (TTL 20) had both expired but the outcome record (TTL 30)
survived, a resend was admitted as a new submission AND inherited the
earlier submission's outcome as its own attributable outcome. At
t=20-29 on the X4 timeline, an edited or identical resend was
reported as "completed" on the strength of the first submission's
record.

The correction is generation-based. Every admission under a scope is
a distinct submission with a model-local submission ID (S1, S2, ...)
-- a fixture device, NOT a proposed A2A wire format. Outcome records
belong to a generation:

  * a surviving earlier outcome is reported as HISTORY
    (outcome_history), explicitly labelled with its submission ID;
  * it is never the presented submission's attributable outcome
    (NOT_ESTABLISHED when history survives in scope, UNAVAILABLE
    when nothing survives, preserving the X7 distinction);
  * a carried outcome is the outcome of the generation that set the
    current marker, and its label names that generation: the frozen
    v1.0.0 label is used only when the carried outcome really is the
    first submission's.

present() on the no-association/no-marker path is a real (mutating)
admission: v1.0.0 already created the new task there; the correction
also persists the new generation's marker, association and outcome
record, so sequential reuse of a key is modelled by the same path a
second present() observes. send() remains the explicit admission
entry point and shares the same admission code.

X1-X7 outputs on the original result fields are unchanged (verified
mechanically against v1.0.0's frozen expected_results.json by
run_and_check.py). New result fields (presented_submission_id,
outcome_history) are strictly additive.

Mutants M1-M3 are the v1.0.0 mutants, unchanged. Two more encode
this correction's failure modes:
  M4 "outcome-inheritor"    the v1.0.0 defect itself (caught at Y1)
  M5 "first-use-attributor" carries the earliest surviving outcome
                            under the first-submission label instead
                            of the marker's generation (caught at Y4)
"""
import json

R_ASSOC = 10
D_MARKER = 20
CARRIED_LABEL = "first submission accepted under this key"


def _carried_label(sid, first_sid):
    if sid == first_sid:
        return CARRIED_LABEL
    return ("outcome of submission %s accepted under this key "
            "(not the first submission)" % sid)


class Model:
    def __init__(self, outcome_ttl=None, outcome_mode="recorded", mutant=None):
        self.marker = {}       # scope -> (t0, sid)
        self.assoc = {}        # scope -> (binding, taskId, t0, sid)
        self.outcome = {}      # scope -> (disposition, t0, sid) current gen
        self.history = {}      # scope -> [(sid, disposition, t0), ...]
        self.first_sid = {}    # scope -> first sid recorded in the scope
        self.task_gen = {}     # taskId -> sid
        self.outcome_ttl = outcome_ttl
        self.outcome_mode = outcome_mode  # "recorded" | "accepted_unknown"
        self.mutant = mutant
        self.tasks = {}        # taskId -> {"state": str}
        self.task_seq = 0

    # -- record scoping -------------------------------------------------
    def _scope(self, principal, key):
        # M3 defect: ignore the principal entirely.
        return (None, key) if self.mutant == "M3" else (principal, key)

    def _purge(self, t):
        self.marker = {k: v for k, v in self.marker.items()
                       if v[0] + D_MARKER > t}
        self.assoc = {k: v for k, v in self.assoc.items()
                      if v[2] + R_ASSOC > t}
        if self.outcome_ttl is not None:
            self.outcome = {k: v for k, v in self.outcome.items()
                            if v[1] + self.outcome_ttl > t}
            self.history = {
                k: [e for e in es if e[2] + self.outcome_ttl > t]
                for k, es in self.history.items()}

    # -- helpers --------------------------------------------------------
    @staticmethod
    def _disp_value(disp):
        return "UNKNOWN" if disp == "ACCEPTED_ONLY" else disp

    def _record_outcome(self, scope, disp, t, sid):
        old = self.outcome.get(scope)
        if old is not None and old[2] != sid:
            self.history.setdefault(scope, []).append(
                (old[2], old[0], old[1]))
        self.outcome[scope] = (disp, t, sid)
        self.first_sid.setdefault(scope, sid)

    def _history_view(self, scope):
        return [{"submission_id": sid, "outcome": self._disp_value(disp)}
                for sid, disp, _t0 in self.history.get(scope, [])]

    def _admit(self, t, scope, binding, completes=False):
        """Persist a full admission of a NEW generation. Returns (task, sid)."""
        self.task_seq += 1
        task = "T%d" % self.task_seq
        sid = "S%d" % self.task_seq
        self.tasks[task] = {"state": "completed" if completes else "working"}
        self.task_gen[task] = sid
        self.marker[scope] = (t, sid)
        self.assoc[scope] = (binding, task, t, sid)
        if self.outcome_mode == "accepted_unknown":
            disp = "ACCEPTED_ONLY"
        else:
            disp = {"executed": True, "completing": bool(completes),
                    "terminal": "completed" if completes else None}
        self._record_outcome(scope, disp, t, sid)
        return task, sid

    # -- operations -----------------------------------------------------
    def send(self, t, principal, key, binding, completes=False):
        """Admit a NEW submission under (principal, key). Returns taskId."""
        self._purge(t)
        task, _sid = self._admit(t, self._scope(principal, key),
                                  binding, completes)
        return task

    def advance(self, t, principal, key, binding, task, completes=False):
        """A later, distinct submission on an existing task."""
        self._purge(t)
        if completes:
            self.tasks[task]["state"] = "completed"
        scope = self._scope(principal, key)
        sid = self.task_gen[task]
        self.marker[scope] = (t, sid)
        self.assoc[scope] = (binding, task, t, sid)
        disp = {"executed": True, "completing": bool(completes),
                "terminal": "completed" if completes else None}
        self._record_outcome(scope, disp, t, sid)
        return task

    def present(self, t, principal, key, binding):
        """Present a (re)send under (principal, key) and answer the frozen
        queries. Returns the result dict (original fields plus the
        additive presented_submission_id and outcome_history)."""
        self._purge(t)
        scope = self._scope(principal, key)
        assoc = self.assoc.get(scope)
        marker = self.marker.get(scope)
        slot = self.outcome.get(scope)

        outcome_original = self._outcome_of(scope)
        carried, carried_label = None, None
        task_state = None

        if assoc is not None and assoc[0] == binding:
            admission, task = "REPLAY", assoc[1]
            association = assoc[1]
            presented_sid = assoc[3]
            # Attributable only if the surviving outcome record is
            # this generation's own. No surviving record at all is
            # the frozen X6 case: UNAVAILABLE, not NOT_ESTABLISHED.
            if slot is None:
                attributable = "UNAVAILABLE"
            elif slot[2] == assoc[3]:
                attributable = outcome_original
            else:
                attributable = "NOT_ESTABLISHED"
            task_state = self.tasks[assoc[1]]["state"]
        elif assoc is not None:
            admission, task = "CONFLICT", None
            association = assoc[1]
            presented_sid = assoc[3]
            attributable = "NOT_ESTABLISHED"
            task_state = self.tasks[assoc[1]]["state"]
        elif marker is not None:
            admission, task = "REFUSED_REPLAY_EXPIRED", None
            association = None
            presented_sid = marker[1]
            attributable = "NOT_ESTABLISHED"
            if self.mutant == "M5":
                # M5 defect: carry the earliest surviving outcome,
                # under the first-submission label, whatever
                # generation set the current marker.
                hist = self.history.get(scope, [])
                if hist:
                    carried = self._disp_value(hist[0][1])
                    carried_label = CARRIED_LABEL
                elif slot is not None:
                    carried = self._disp_value(slot[0])
                    carried_label = CARRIED_LABEL
            elif slot is not None and slot[2] == marker[1]:
                carried = self._disp_value(slot[0])
                carried_label = _carried_label(
                    slot[2], self.first_sid.get(scope))
        else:
            # Nothing binds this presentation: admit as a NEW
            # submission (a real admission -- the task, marker,
            # association and outcome record are all persisted).
            # _admit moves any surviving earlier outcome record into
            # history, where the result reports it exactly once.
            task, presented_sid = self._admit(t, scope, binding)
            admission, association = "ADMITTED_AS_NEW", None
            if self.mutant == "M4":
                # M4 defect: the v1.0.0 behaviour -- inherit the
                # surviving earlier outcome as attributable.
                attributable = outcome_original
            elif slot is not None:
                # Historical evidence survives in scope but does not
                # bind the presented submission.
                attributable = "NOT_ESTABLISHED"
            else:
                attributable = "UNAVAILABLE"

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
            "presented_submission_id": presented_sid,
            "outcome_history": self._history_view(scope),
        }

    def _outcome_of(self, scope):
        rec = self.outcome.get(scope)
        if rec is None:
            return "UNAVAILABLE"
        return self._disp_value(rec[0])


ORIGINAL_FIELDS = ("admission", "task", "association", "outcome_original",
                   "outcome_attributable_to_presented", "carried_outcome",
                   "carried_outcome_label", "task_state")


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


def run_correction_scenarios(mutant=None):
    """Run Y1-Y6 (the frozen correction oracle). Fresh models per run."""
    res = {}

    # Y1: edited resend at t=25 (X4 timeline extended past the marker)
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P", "K4", "pay 100 to X", completes=True)
    res["Y1"] = m.present(25, "P", "K4", "pay 200 to X")

    # Y2: unchanged resend at t=25
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P", "K4", "pay 100 to X", completes=True)
    res["Y2"] = m.present(25, "P", "K4", "pay 100 to X")

    # Y3: boundary sweep, edited + identical, fresh fixture per cell
    sweep = {}
    for variant, binding in (("edited", "pay 200 to X"),
                             ("identical", "pay 100 to X")):
        for t in (19, 20, 25, 29, 30):
            m = Model(outcome_ttl=30, mutant=mutant)
            m.send(0, "P", "K4", "pay 100 to X", completes=True)
            sweep["%s_t%d" % (variant, t)] = m.present(t, "P", "K4", binding)
    res["Y3"] = sweep

    # Y4: successive generations, retention 40
    m = Model(outcome_ttl=40, mutant=mutant)
    m.send(0, "P", "K8", "book", completes=True)
    res["Y4"] = {"admit_t20": m.present(20, "P", "K8", "book"),
                 "retry_t30": m.present(30, "P", "K8", "book")}

    # Y4b: generation 2 completes before the t=30 retry
    m = Model(outcome_ttl=40, mutant=mutant)
    m.send(0, "P", "K8", "book", completes=True)
    admit = m.present(20, "P", "K8", "book")
    m.advance(22, "P", "K8", "book", admit["task"], completes=True)
    res["Y4b"] = {"admit_t20": admit,
                  "retry_t30": m.present(30, "P", "K8", "book")}

    # Y4c: generation 2 recorded as acceptance-only
    m = Model(outcome_ttl=40, mutant=mutant)
    m.send(0, "P", "K8", "book", completes=True)
    m.outcome_mode = "accepted_unknown"  # S2's admission records no outcome
    admit = m.present(20, "P", "K8", "book")
    res["Y4c"] = {"admit_t20": admit,
                  "retry_t30": m.present(30, "P", "K8", "book")}

    # Y5: cross-principal presentation at t=25
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P1", "K9", "book", completes=True)
    res["Y5"] = m.present(25, "P2", "K9", "book")

    # Y6: conflict inside generation 2's association window
    m = Model(outcome_ttl=40, mutant=mutant)
    m.send(0, "P", "K8", "book", completes=True)
    m.present(20, "P", "K8", "book")
    res["Y6"] = m.present(25, "P", "K8", "quote")

    return res


if __name__ == "__main__":
    print(json.dumps({"X": run_scenarios(), "Y": run_correction_scenarios()},
                     indent=1, sort_keys=True))

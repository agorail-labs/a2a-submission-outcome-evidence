"""Extension scenarios X1-X7 + correction scenarios Y1-Y6 + Z1-Z12.

v1.0.2 correction of the v1.0.1 extension fixture.
NOT the released v1.0.0/v1.0.1 modules: those releases are preserved
unchanged (their tags and frozen oracles are untouched).

What the v1.0.2 correction changes, and why
-------------------------------------------
Staceymoe's counterexample (A2A #1987 comment 8127041211, reproduced
unmodified against v1.0.1): a NEW instruction on the same still-open
task, presented under a scoped key after that key's suppression
marker expired, overwrote the earlier submission's outcome record.
advance() derived the submission ID from task_gen[task] -- the ID of
the submission that CREATED the task -- so two distinct submissions
on one task under one scoped key collided, and _record_outcome()
saw the same ID and overwrote in place instead of archiving the
displaced outcome to history. The finish outcome itself was correct;
the draft outcome was silently destroyed before its own expiry.

The correction: submission identity derives from the ADMISSION
EVENT, not from the task. Every admission mints a fresh submission
ID from a dedicated submission counter -- except a legitimate
update: an advance() that targets the scoped key's currently live
generation (live association, same task, same binding) continues
that generation in place (the Y4b behaviour, preserved). Any other
advance() is a distinct submission; recording its outcome archives
the displaced outcome to history under its own ID and timestamp.

New scenarios Z1-Z12 and mutants M6-M10 encode the correction;
their expectations were frozen (EXPECTATIONS_V102.md,
EXPECTATIONS_V102.sha256) before this implementation existed.
Mutants: M6 task-identity-substitutor (the v1.0.1 defect itself),
M7 history-dropper, M8 history-attributor, M9 update-blocker,
M10 expiry-extender.

What the v1.0.1 correction changed, and why
-------------------------------------------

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
        self.sub_seq = 0       # submission counter (v1.0.2)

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
            # M10 defect: history entries outlive their outcome clock.
            hist_ttl = (self.outcome_ttl + 20 if self.mutant == "M10"
                        else self.outcome_ttl)
            self.history = {
                k: [e for e in es if e[2] + hist_ttl > t]
                for k, es in self.history.items()}

    # -- helpers --------------------------------------------------------
    @staticmethod
    def _disp_value(disp):
        return "UNKNOWN" if disp == "ACCEPTED_ONLY" else disp

    def _mint_sid(self):
        self.sub_seq += 1
        return "S%d" % self.sub_seq

    def _record_outcome(self, scope, disp, t, sid):
        old = self.outcome.get(scope)
        if old is not None and old[2] != sid and self.mutant != "M7":
            # M7 defect: the displaced outcome is silently dropped.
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
        sid = self._mint_sid()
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
        """A later submission on an existing task.

        Identity rule (v1.0.2): if this advance targets the scoped
        key's currently live generation -- a live association for the
        same task with the same binding -- it UPDATES that
        submission in place (same ID, outcome overwritten in place,
        no history entry; the Y4b behaviour). Otherwise it is a
        DISTINCT submission with a fresh ID, and recording its
        outcome archives any displaced outcome to history.
        M6 defect: derive the ID from task_gen[task] (v1.0.1).
        M9 defect: never update; always mint a fresh ID.
        """
        self._purge(t)
        if completes:
            self.tasks[task]["state"] = "completed"
        scope = self._scope(principal, key)
        if self.mutant == "M6":
            sid = self.task_gen[task]
        elif self.mutant == "M9":
            sid = self._mint_sid()
        else:
            assoc = self.assoc.get(scope)
            if (assoc is not None and assoc[1] == task
                    and assoc[0] == binding):
                sid = assoc[3]
            else:
                sid = self._mint_sid()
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
            # M8 defect: attribute the oldest historical outcome to
            # the presented submission instead of its own.
            hist = self._history_view(scope)
            if self.mutant == "M8" and hist:
                attributable = hist[0]["outcome"]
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


def _stacey_probe(mutant, prior, same, t):
    """The Staceymoe timeline (A2A #1987 comment 8127041211)."""
    m = Model(outcome_ttl=30, mutant=mutant)
    a = m.send(0, "P", "A", "open")
    b = m.send(0, "P", "B", "open")
    if prior:
        m.advance(1, "P", "K", "draft", a)
    m.advance(22, "P", "K", "finish", a if same else b, completes=True)
    return m.present(t, "P", "K", "finish")


def run_correction2_scenarios(mutant=None):
    """Run Z1-Z12 (the frozen v1.0.2 correction oracle). Fresh models."""
    res = {}

    # Z1/Z2: the Staceymoe probe, same-task and different-task
    for name, same in (("Z1", True), ("Z2", False)):
        cells = {}
        for prior in (True, False):
            for t in (23, 30, 31):
                cells["%s_t%d" % ("prior" if prior else "noprior", t)] = \
                    _stacey_probe(mutant, prior, same, t)
        res[name] = cells

    # Z3: same-submission update (standalone twin of Y4b)
    m = Model(outcome_ttl=40, mutant=mutant)
    m.send(0, "P", "K8", "book", completes=True)
    admit = m.present(20, "P", "K8", "book")
    m.advance(22, "P", "K8", "book", admit["task"], completes=True)
    res["Z3"] = {"admit_t20": admit,
                 "retry_t30": m.present(30, "P", "K8", "book")}

    # Z4: new instruction on the same task under a fresh key
    m = Model(mutant=mutant)
    t1 = m.send(0, "P", "Ka", "book")
    m.advance(3, "P", "Kb", "quote", t1)
    res["Z4"] = {"orig_key": m.present(5, "P", "Ka", "book"),
                 "new_key": m.present(5, "P", "Kb", "quote")}

    # Z5/Z6 share a setup: draft advance at t=1 under K on T1
    m = Model(outcome_ttl=30, mutant=mutant)
    a = m.send(0, "P", "A", "open")
    m.send(0, "P", "B", "open")
    m.advance(1, "P", "K", "draft", a)
    res["Z5"] = m.present(5, "P", "K", "draft")
    m = Model(outcome_ttl=30, mutant=mutant)
    a = m.send(0, "P", "A", "open")
    m.send(0, "P", "B", "open")
    m.advance(1, "P", "K", "draft", a)
    res["Z6"] = m.present(15, "P", "K", "draft")

    # Z7/Z8: edited / identical resend after suppression expiry
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P", "K4", "pay 100 to X", completes=True)
    res["Z7"] = m.present(25, "P", "K4", "pay 200 to X")
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P", "K4", "pay 100 to X", completes=True)
    res["Z8"] = m.present(25, "P", "K4", "pay 100 to X")

    # Z9: outcome expiry boundary, before/at
    cells = {}
    for t in (29, 30):
        m = Model(outcome_ttl=30, mutant=mutant)
        m.send(0, "P", "K", "book", completes=True)
        cells["t%d" % t] = m.present(t, "P", "K", "book")
    res["Z9"] = cells

    # Z10: several submissions, one task; later instruction completes
    m = Model(mutant=mutant)
    t1 = m.send(0, "P", "K3a", "book")
    m.advance(3, "P", "K3b", "quote", t1)
    m.advance(5, "P", "K3c", "pay", t1, completes=True)
    res["Z10"] = {"first": m.present(9, "P", "K3a", "book"),
                  "completing": m.present(9, "P", "K3c", "pay")}

    # Z11: separate principals, same key
    m = Model(outcome_ttl=30, mutant=mutant)
    m.send(0, "P1", "K", "book", completes=True)
    t2 = m.send(0, "P2", "Kb", "open")
    m.advance(1, "P2", "K", "draft", t2)
    res["Z11"] = {"p2": m.present(5, "P2", "K", "draft"),
                  "p1": m.present(5, "P1", "K", "book")}

    # Z12: reuse after expiry, second present within new retention
    m = Model(outcome_ttl=30, mutant=mutant)
    a = m.send(0, "P", "A", "open")
    m.send(0, "P", "B", "open")
    m.advance(1, "P", "K", "draft", a)
    m.advance(22, "P", "K", "finish", a, completes=True)
    m.present(23, "P", "K", "finish")
    res["Z12"] = m.present(25, "P", "K", "finish")

    return res


if __name__ == "__main__":
    print(json.dumps({"X": run_scenarios(), "Y": run_correction_scenarios(),
                      "Z": run_correction2_scenarios()},
                     indent=1, sort_keys=True))

"""A2A-02 extension: three independent retention clocks per submission key.

Serial, tick-based, in-memory, stdlib only. Synthetic data only.
Written AFTER extension/EXPECTATIONS.md was frozen (SHA-256 in FREEZE.sha256).
Each submission key K gets three records with independent TTLs:
  marker[K]  - key + first-accept tick            (duplicate suppression)
  assoc[K]   - binding + taskId                   (submission->task association)
  outcome[K] - per-submission disposition         (outcome evidence)
Baseline TTLs mirror suirindo's kit: assoc R=10, marker D=20.
Queries at a scenario's query tick answer ADM / ASSOC / OUTCOME / STATE
for a delayed retry of submission A, per the frozen expectations.
"""
import json

R_ASSOC = 10
D_MARKER = 20


class Server:
    def __init__(self, outcome_ttl=None, outcome_mode="recorded"):
        self.marker = {}    # K -> t0
        self.assoc = {}     # K -> (binding, taskId, t0)
        self.outcome = {}   # K -> (disposition_dict, t0)
        self.outcome_ttl = outcome_ttl
        self.outcome_mode = outcome_mode  # "recorded" | "accepted_unknown"
        self.tasks = {}     # taskId -> dict(state, history=[(key,text)], created_by)
        self.task_seq = 0
        self.accepted = 0

    def _purge(self, t):
        self.marker = {k: t0 for k, t0 in self.marker.items() if t0 + D_MARKER > t}
        self.assoc = {k: v for k, v in self.assoc.items() if v[2] + R_ASSOC > t}
        if self.outcome_ttl is not None:
            self.outcome = {k: v for k, v in self.outcome.items()
                            if v[1] + self.outcome_ttl > t}

    def send(self, t, key, text, task_ref=None, completes=False, binding=None):
        """Admit a NEW submission (fresh key, or a key with no marker).
        Returns (decision, taskId)."""
        self._purge(t)
        binding = binding if binding is not None else text
        if task_ref is None:
            self.task_seq += 1
            task = "T%d" % self.task_seq
            self.tasks[task] = dict(state="working", history=[], created_by=key)
        else:
            task = task_ref
        self.tasks[task]["history"].append((key, text))
        if completes:
            self.tasks[task]["state"] = "completed"
        self.accepted += 1
        self.marker[key] = t
        self.assoc[key] = (binding, task, t)
        if self.outcome_mode == "accepted_unknown":
            disp = dict(executed=None, note="accepted; execution outcome never reported")
        else:
            disp = dict(executed=True, completing=bool(completes),
                        terminal="completed" if completes else None)
        self.outcome[key] = (disp, t)
        return ("ACCEPT", task)

    def retry(self, t, key, text, binding=None):
        """A delayed retry of an earlier submission. Answers the four queries."""
        self._purge(t)
        binding = binding if binding is not None else text
        # ADM
        if key in self.assoc:
            b, task, _ = self.assoc[key]
            adm = ("CONFLICT", None) if b != binding else ("REPLAY", task)
        elif key in self.marker:
            adm = ("REFUSED_REPLAY_EXPIRED", None)
        else:
            adm = ("ADMITTED", None)  # would execute again: duplicate
        # ASSOC
        assoc_q = self.assoc[key][1] if key in self.assoc else None
        # OUTCOME
        if key in self.outcome:
            disp = self.outcome[key][0]
            outcome_q = disp if disp.get("executed") is not None else "UNKNOWN"
        else:
            outcome_q = None
        # STATE (current state of the original task, if identifiable)
        state_q = None
        if assoc_q is not None:
            state_q = self.tasks[assoc_q]["state"]
        return dict(ADM=adm, ASSOC=assoc_q, OUTCOME=outcome_q, STATE=state_q)


def base_history(srv, outcome_ttl=None):
    """A at t=0 creates T1 ('book'). Returns srv."""
    srv.send(0, "A", "book")
    return srv


results = {}

# CTL-1 index analogue: all retained at t=9
s = base_history(Server())
results["CTL-1"] = s.retry(9, "A", "book")

# CTL-2 marker analogue: assoc+outcome expire at 10 (outcome_ttl=10), marker to 20; query t=15
s = base_history(Server(outcome_ttl=10))
results["CTL-2"] = s.retry(15, "A", "book")

# CTL-3 nothing retained at t=15: outcome_ttl=10 and marker is also gone only at 20,
# so simulate full lapse by querying at t=21 with outcome_ttl=10
s = base_history(Server(outcome_ttl=10))
results["CTL-3"] = s.retry(21, "A", "book")

# EXT-1 outcome outlives association: outcome TTL 30, assoc expires at 10, query t=15
s = base_history(Server(outcome_ttl=30))
results["EXT-1"] = s.retry(15, "A", "book")

# EXT-2 association outlives outcome knowledge: outcome record = accepted/unknown; query t=9
s = base_history(Server(outcome_mode="accepted_unknown"))
results["EXT-2"] = s.retry(9, "A", "book")

# EXT-3 multi-instruction: A creates T1 (t=0), B advances T1 (t=3), C completes T1 (t=5); retry A at t=9
s = Server()
s.send(0, "A", "book")                      # creates T1
s.send(3, "B", "quote", task_ref="T1")      # advances T1
s.send(5, "C", "pay", task_ref="T1", completes=True)  # completes T1
results["EXT-3_retryA"] = s.retry(9, "A", "book")
results["EXT-3_outcomeC"] = s.retry(9, "C", "pay")
# Mutant: outcome answered from CURRENT task state ("A's task is completed => A completed it")
mutant_claim = "A completed the task" if results["EXT-3_retryA"]["STATE"] == "completed" else None
results["EXT-3_mutant_claim"] = mutant_claim
results["EXT-3_mutant_is_wrong"] = (
    mutant_claim is not None
    and results["EXT-3_retryA"]["OUTCOME"].get("completing") is False
    and results["EXT-3_outcomeC"]["OUTCOME"].get("completing") is True
)

# EXT-4 history-only: purge all three record classes by t=15 (outcome_ttl=10, query at 21
# so marker is gone too), but the task and its full history are retained.
s = base_history(Server(outcome_ttl=10))
s.send(5, "B", "quote", task_ref="T1")
r = s.retry(21, "A", "book")
hist = s.tasks["T1"]["history"]
r["HISTORY_KEYS"] = [k for k, _ in hist]
r["ASSOC_FROM_HISTORY"] = "T1" if any(k == "A" for k, _ in hist) else None
results["EXT-4"] = r
# EXT-4b truncated history: only last message retained
r2 = dict(r)
r2["HISTORY_KEYS"] = [k for k, _ in hist[-1:]]
r2["ASSOC_FROM_HISTORY"] = "T1" if any(k == "A" for k, _ in hist[-1:]) else None
results["EXT-4b"] = r2

# CTL-4 fresh ID, identical text, under three retention states of A
fresh = {}
for label, srv, t in (("all-retained", base_history(Server()), 9),
                      ("marker-only", base_history(Server(outcome_ttl=10)), 15),
                      ("none-retained", base_history(Server(outcome_ttl=10)), 21)):
    srv._purge(t)
    fresh[label] = ("ADMITTED" if "N" not in srv.marker and "N" not in srv.assoc else "BLOCKED")
results["CTL-4"] = fresh

# CTL-5 fresh ID + explicit continuation of T1
s = base_history(Server())
dec, task = s.send(9, "N", "book", task_ref="T1")
results["CTL-5"] = dict(decision=dec, task=task, tasks_created=s.task_seq)

print(json.dumps(results, indent=1, default=str))

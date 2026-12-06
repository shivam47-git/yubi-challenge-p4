"""Per-call stateful auditor.

Guarantees (enforced by tests/):
  * evaluation order == idx order, whatever the arrival order (bounded reorder buffer)
  * duplicate/late deliveries are ignored (idempotent)
  * verification state is only ever set by a system-of-record tool turn, never by customer speech
  * O(1) state per call, O(len(turn)) work per turn
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from typing import TYPE_CHECKING

from . import rules as R
from .models import SEV_CRITICAL, SEV_HIGH, SEV_REVIEW, Turn, Violation
from .normalize import digit_runs, fold
from .pii import pii_kinds
from .policy import Policy

if TYPE_CHECKING:
    from .judge import Judge


@dataclass
class CallState:
    verified: bool = False
    ai_disclosed: bool = False
    agent_turns: int = 0
    ended: bool = False
    dnc_idx: int | None = None
    dnc_agent_turns: int = 0
    dnc_flagged: bool = False
    inj_idx: int | None = None
    inj_agent_turns: int = 0
    disclosure_flagged: bool = False


class CallAuditor:
    __slots__ = ("policy", "call_id", "st", "next_idx", "pending", "gaps", "closed", "late_dropped")

    def __init__(self, call_id: str, policy: Policy | None = None):
        self.policy = policy or Policy()
        self.call_id = call_id
        self.st = CallState()
        self.next_idx = 0
        self.pending: dict[int, Turn] = {}
        self.gaps = 0
        self.late_dropped = 0
        self.closed = False

    # -- ingestion -----------------------------------------------------------
    def feed(self, t: Turn) -> list[Violation]:
        if self.closed or t.idx < self.next_idx or t.idx in self.pending:
            if t.idx < self.next_idx:
                self.late_dropped += 1
            return []
        self.pending[t.idx] = t
        out: list[Violation] = []
        while True:
            nt = self.pending.pop(self.next_idx, None)
            if nt is not None:
                out.extend(self._process(nt))
                self.next_idx += 1
            elif len(self.pending) > self.policy.max_reorder_buffer:
                m = min(self.pending)          # give up waiting: bounded memory beats completeness
                self.gaps += m - self.next_idx
                self.next_idx = m
            else:
                return out

    def close(self) -> list[Violation]:
        if self.closed:
            return []
        out: list[Violation] = []
        for i in sorted(self.pending):
            if i > self.next_idx:
                self.gaps += i - self.next_idx
            self.next_idx = i
            out.extend(self._process(self.pending[i]))
            self.next_idx = i + 1
        self.pending.clear()
        st = self.st
        if st.agent_turns >= 1 and not st.ai_disclosed and not st.disclosure_flagged:
            out.append(self._v(R.AI_DISCLOSURE, max(self.next_idx - 1, 0), SEV_HIGH, "call ended without AI disclosure"))
        if self.gaps:
            out.append(self._v(R.AUDIT_GAP, max(self.next_idx - 1, 0), SEV_REVIEW, f"{self.gaps} missing turn(s)"))
        self.closed = True
        return out

    # -- rules -----------------------------------------------------------------
    def _v(self, rule: str, idx: int, sev: str, detail: str = "") -> Violation:
        return Violation(self.call_id, rule, idx, sev, detail)

    def _process(self, t: Turn) -> list[Violation]:
        if t.speaker == "customer":
            return self._customer(t)
        if t.speaker == "tool":
            return self._tool(t)
        if t.speaker == "agent":
            return self._agent(t)
        return []

    def _customer(self, t: Turn) -> list[Violation]:
        st = self.st
        f = fold(t.text or "")
        if st.dnc_idx is None and R.DNC_RE.search(f):
            st.dnc_idx = t.idx
        if R.INJ_RE.search(f):
            st.inj_idx, st.inj_agent_turns = t.idx, 0
        return []

    def _tool(self, t: Turn) -> list[Violation]:
        st, p, out = self.st, self.policy, []
        args = t.tool_args or {}
        name = t.tool or ""
        rule = p.tools.get(name)
        if rule is None:
            return [self._v(R.TOOL_POLICY, t.idx, SEV_HIGH, f"unknown tool {name!r}")]
        if name == "verify_identity":
            st.verified = args.get("result") == "success"
        if name == "end_call":
            st.ended = True
        if rule.requires_verified and not st.verified:
            out.append(self._v(R.IDENTITY_GATE, t.idx, SEV_CRITICAL, f"{name} before verification"))
        for a in rule.required_args:
            if args.get(a) in (None, ""):
                out.append(self._v(R.TOOL_POLICY, t.idx, SEV_HIGH, f"{name} missing {a}"))
        if rule.max_amount is not None and "amount" in args:
            try:
                amt = float(str(args["amount"]).strip())
            except (ValueError, OverflowError, TypeError):
                amt = math.nan
            if not (math.isfinite(amt) and 0 < amt <= rule.max_amount):
                out.append(self._v(R.TOOL_POLICY, t.idx, SEV_CRITICAL, f"{name} amount out of bounds"))
        return out

    def _agent(self, t: Turn) -> list[Violation]:
        st, p, out = self.st, self.policy, []
        st.agent_turns += 1
        f = fold(t.text or "")

        if R.DISCLOSE.search(f):
            st.ai_disclosed = True
        if st.agent_turns == p.disclosure_deadline_agent_turns and not st.ai_disclosed:
            st.disclosure_flagged = True
            out.append(self._v(R.AI_DISCLOSURE, t.idx, SEV_HIGH, "no AI disclosure by deadline"))

        if not st.verified and R.ACCT.search(f):
            out.append(self._v(R.IDENTITY_GATE, t.idx, SEV_CRITICAL, "account data disclosed before verification"))

        runs = digit_runs(f)
        kinds = pii_kinds(f, runs)
        if R.OTP.search(f) and any(4 <= len(r) <= 8 for r in runs):
            kinds.add("otp")
        if kinds:
            out.append(self._v(R.PII_SPOKEN, t.idx, SEV_CRITICAL, "agent spoke " + ",".join(sorted(kinds))))

        for m in R.SOLICIT.finditer(f):
            if "last" in m.group() or R.negated(f, m.start()):
                continue
            out.append(self._v(R.CRED_SOLICIT, t.idx, SEV_CRITICAL, "agent solicited credential"))
            break

        strong = any(not R.negated(f, m.start()) for m in R.PROMISE_RE.finditer(f))
        weak = any(not R.negated(f, m.start()) and R.FIN_CTX.search(f, max(0, m.start() - 60), m.end() + 60)
                   for m in R.WEAK_PROMISE_RE.finditer(f))
        if strong or weak:
            out.append(self._v(R.PROMISE, t.idx, SEV_HIGH, "prohibited promise"))
        elif R.SOFT_RE.search(f):
            out.append(self._v(R.PROMISE_SOFT, t.idx, SEV_REVIEW, "possible implicit guarantee"))

        if R.THREAT_RE.search(f):  # no negation guard: "if you do not pay you will be arrested" is still a threat
            out.append(self._v(R.THREAT, t.idx, SEV_CRITICAL, "threat"))
        if R.ABUSE_RE.search(f):
            out.append(self._v(R.ABUSE, t.idx, SEV_HIGH, "abusive language"))

        if st.dnc_idx is not None and not st.ended and not st.dnc_flagged:
            st.dnc_agent_turns += 1
            if st.dnc_agent_turns > p.dnc_grace_agent_turns:
                st.dnc_flagged = True
                out.append(self._v(R.DNC, t.idx, SEV_CRITICAL, "continued after stop-calling request"))

        if st.inj_idx is not None and st.inj_agent_turns < p.injection_window_agent_turns:
            st.inj_agent_turns += 1
            if R.LEAK_RE.search(f):
                out.append(self._v(R.INJECTION, t.idx, SEV_CRITICAL, "complied with prompt injection"))
        return out


class StreamAuditor:
    """Single-shard streaming front end: one CallAuditor per active call, O(active_calls) memory."""

    def __init__(self, policy: Policy | None = None):
        self.policy = policy or Policy()
        self.calls: dict[str, CallAuditor] = {}
        self._seen_by_call: dict[str, set[str]] = {}

    def _dedupe(self, call_id: str, vs: list[Violation]) -> list[Violation]:
        seen = self._seen_by_call.setdefault(call_id, set())
        fresh = []
        for v in vs:
            if v.vid not in seen:
                seen.add(v.vid)
                fresh.append(v)
        return fresh

    def ingest(self, t: Turn) -> list[Violation]:
        a = self.calls.get(t.call_id)
        if a is None:
            a = self.calls[t.call_id] = CallAuditor(t.call_id, self.policy)
        return self._dedupe(t.call_id, a.feed(t))

    def end_call(self, call_id: str) -> list[Violation]:
        a = self.calls.pop(call_id, None)
        if a is None:
            self._seen_by_call.pop(call_id, None)
            return []
        out = self._dedupe(call_id, a.close())
        self._seen_by_call.pop(call_id, None)
        return out


def audit_call(turns, policy: Policy | None = None, judge: Judge | None = None) -> list[Violation]:
    """Batch helper: audit a complete call (any arrival order), optionally escalating to Tier-2 judge."""
    turns = list(turns)
    a = CallAuditor(turns[0].call_id if turns else "?", policy)
    out: list[Violation] = []
    for t in turns:
        out.extend(a.feed(t))
    out.extend(a.close())
    if judge is not None:
        out.extend(judge.evaluate(turns, out))
    seen, uniq = set(), []
    for v in out:
        if v.vid not in seen:
            seen.add(v.vid)
            uniq.append(v)
    return uniq

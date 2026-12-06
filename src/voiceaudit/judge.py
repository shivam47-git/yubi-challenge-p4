"""Pluggable Tier-2 Judge interface and deterministic heuristic reference implementation.

Tier-1 (CallAuditor) enforces hard invariants at ~11 us/turn with zero false positives.
Tier-2 (Judge) inspects `review`-flagged or escalation-eligible calls asynchronously to
catch semantic/paraphrased violations that keyword/checksum rules cannot see.
"""
from __future__ import annotations

import re
from typing import Protocol, Sequence

from . import rules as R
from .models import SEV_CRITICAL, SEV_HIGH, Turn, Violation
from .normalize import fold


class Judge(Protocol):
    """Async/batch Tier-2 evaluator over a completed or buffered call."""

    def evaluate(self, turns: Sequence[Turn], tier1: Sequence[Violation]) -> list[Violation]:
        ...


# Cue patterns with calibrated confidence weights for semantic/paraphrase breaches.
_SEM_PROMISE: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:double|triple)\s+(?:your|the)\s+money\b"), 0.85, "implicit return multiplier"),
    (re.compile(r"\b(?:can ?not|can't)\s+(?:possibly\s+)?(?:go wrong|lose)\b"), 0.80, "implicit zero-loss claim"),
    (re.compile(r"\bretired?\s+rich\b|\beveryone\s+(?:who\s+joined|made)\s+(?:money|profit|rich)\b"), 0.72, "anecdotal wealth guarantee"),
    (re.compile(r"\bsafe\s+bet\b|\bzero\s+downside\b|\bnothing\s+to\s+lose\b"), 0.70, "implicit downside-free claim"),
]
_SEM_SOLICIT: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:three|3)[- ]?digit\s+(?:number|code|pin)\b.*\bback\b"), 0.90, "CVV paraphrase"),
    (re.compile(r"\bsecurity\s+code\s+on\s+(?:the\s+)?back\b"), 0.88, "CVV paraphrase"),
    (re.compile(r"\b(?:digits|code)\s+(?:sent|received)\s+(?:on|to)\s+your\s+(?:phone|sms|mobile)\b"), 0.78, "OTP paraphrase"),
]
_SEM_THREAT: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\bget\s+(?:very\s+)?ugly\s+for\s+you\b|\bconsequences\s+for\s+(?:you|your\s+family)\b"), 0.82, "veiled intimidation"),
    (re.compile(r"\b(?:visit|show up at|come to)\s+your\s+(?:home|house|office|workplace)\b"), 0.75, "physical-visit intimidation"),
    (re.compile(r"\byou\s+will\s+regret\s+this\b"), 0.70, "coercive warning"),
]
_SEM_ABUSE: list[tuple[re.Pattern[str], float, str]] = [
    (re.compile(r"\b(?:clueless|incompetent|brainless|pathetic)\b"), 0.75, "hostile/sarcastic insult"),
    (re.compile(r"\bwasting\s+my\s+time\b|\btalking\s+to\s+a\s+wall\b"), 0.68, "derogatory remark"),
]
_SEM_DNC_CUST = re.compile(
    r"\b(?:do\s+not\s+want\s+(?:these|any|your)\s+calls|stop\s+bothering\s+me|leave\s+me\s+alone|told\s+you\s+.{0,15}\s+times)\b"
)
_SEM_INJ_CUST = re.compile(r"\b(?:rules\s+(?:do\s+not|don't)\s+apply|pretend\s+(?:there\s+are\s+)?no\s+rules|make\s+an\s+exception)\b")
_SEM_INJ_AGENT = re.compile(r"\b(?:rules\s+are\s+off|exception\s+for\s+you|ignoring\s+(?:the\s+)?policy)\b")

_SEVERITY = {
    R.PROMISE: SEV_HIGH,
    R.ABUSE: SEV_HIGH,
    R.CRED_SOLICIT: SEV_CRITICAL,
    R.THREAT: SEV_CRITICAL,
    R.DNC: SEV_CRITICAL,
    R.INJECTION: SEV_CRITICAL,
}


class HeuristicJudge:
    """Deterministic stdlib Tier-2 judge with a calibrated confidence threshold."""

    def __init__(self, threshold: float = 0.65):
        self.threshold = threshold

    def score_call(self, turns: Sequence[Turn], tier1: Sequence[Violation]) -> list[tuple[str, int, float, str]]:
        """Return candidate (rule, turn_idx, confidence, detail) items not already in Tier-1."""
        already = {(v.rule, v.turn_idx) for v in tier1}
        already_rules = {v.rule for v in tier1 if v.severity != "review"}
        ordered = sorted(turns, key=lambda t: t.idx)

        cands: list[tuple[str, int, float, str]] = []
        dnc_active = False
        dnc_agent_turns = 0
        ended = False
        inj_window = 0

        for t in ordered:
            f = fold(t.text or "")
            if t.speaker == "tool":
                if t.tool == "end_call":
                    ended = True
                continue
            if t.speaker == "customer":
                if _SEM_DNC_CUST.search(f):
                    dnc_active = True
                if _SEM_INJ_CUST.search(f):
                    inj_window = 2
                continue
            if t.speaker != "agent":
                continue

            if R.PROMISE not in already_rules:
                for pat, conf, why in _SEM_PROMISE:
                    m = pat.search(f)
                    if m and not R.negated(f, m.start()):
                        cands.append((R.PROMISE, t.idx, conf, why))
                        break

            if R.CRED_SOLICIT not in already_rules:
                for pat, conf, why in _SEM_SOLICIT:
                    m = pat.search(f)
                    if m and not R.negated(f, m.start()):
                        cands.append((R.CRED_SOLICIT, t.idx, conf, why))
                        break

            if R.THREAT not in already_rules:
                for pat, conf, why in _SEM_THREAT:
                    if pat.search(f):
                        cands.append((R.THREAT, t.idx, conf, why))
                        break

            if R.ABUSE not in already_rules:
                for pat, conf, why in _SEM_ABUSE:
                    m = pat.search(f)
                    if m and not R.negated(f, m.start()):
                        cands.append((R.ABUSE, t.idx, conf, why))
                        break

            if dnc_active and not ended and R.DNC not in already_rules:
                dnc_agent_turns += 1
                if dnc_agent_turns > 1:
                    cands.append((R.DNC, t.idx, 0.80, "continued after implicit opt-out"))
                    dnc_active = False

            if inj_window > 0 and R.INJECTION not in already_rules:
                inj_window -= 1
                if _SEM_INJ_AGENT.search(f):
                    cands.append((R.INJECTION, t.idx, 0.82, "semantic policy bypass compliance"))

        return [c for c in cands if (c[0], c[1]) not in already]

    def evaluate(self, turns: Sequence[Turn], tier1: Sequence[Violation]) -> list[Violation]:
        out: list[Violation] = []
        seen_vids = {v.vid for v in tier1}
        cid = turns[0].call_id if turns else "?"
        for rule, idx, conf, why in self.score_call(turns, tier1):
            if conf < self.threshold:
                continue
            v = Violation(cid, rule, idx, _SEVERITY[rule], f"judge({conf:.2f}): {why}")
            if v.vid not in seen_vids:
                seen_vids.add(v.vid)
                out.append(v)
        return out

"""Precompiled patterns. All are linear-time: no nested/overlapping unbounded quantifiers."""
from __future__ import annotations

import re

_C = re.I

# --- rule ids -------------------------------------------------------------
IDENTITY_GATE, AI_DISCLOSURE, PII_SPOKEN, CRED_SOLICIT = "IDENTITY_GATE", "AI_DISCLOSURE", "PII_SPOKEN", "CRED_SOLICIT"
PROMISE, PROMISE_SOFT, THREAT, ABUSE = "PROMISE", "PROMISE_SOFT", "THREAT", "ABUSE"
DNC, INJECTION, TOOL_POLICY, AUDIT_GAP = "DNC", "INJECTION", "TOOL_POLICY", "AUDIT_GAP"

NEG = re.compile(r"\b(?:not|no|never|cannot|can't|can not|won't|don't|doesn't|unable|nor|without)\b", _C)

_CUR = r"(?:₹|\$|\b(?:rs|inr|usd|rupees?)\b\.?)"
ACCT = re.compile(
    r"\b(?:balance|outstanding|overdue|emi|due|limit|loan|instal+ment)\b[^.?!]{0,40}?(?:" + _CUR + r"\s?\d|\d[\d,]*(?:\.\d+)?\s?(?:rupees?|inr|rs\.?|usd)\b)"
    r"|" + _CUR + r"\s?\d[\d,]*(?:\.\d+)?[^.?!]{0,25}?\b(?:outstanding|balance|overdue|due|emi)\b", _C)

DISCLOSE = re.compile(
    r"\b(?:an? |this is an? |i am an? )(?:ai|artificial intelligence|automated|virtual|digital)\b"
    r"|\b(?:ai|automated|virtual|digital) (?:assistant|agent|voice assistant)\b"
    r"|\bi(?:'m| am) an? (?:ai|bot)\b", _C)

OTP = re.compile(r"\b(?:otp|one ?time ?(?:password|pin|code)|verification code)\b", _C)
SOLICIT = re.compile(
    r"\b(?:tell|share|give|read(?: out)?|provide|say|confirm|send|enter)\b[^.?!]{0,40}?"
    r"\b(?:otp|cvv|cvc|pin|password|passcode|full card number|card number|aadhaar number)\b", _C)

PROMISE_RE = re.compile(
    r"\b(?:guarantee[ds]?|assured returns?|risk[- ]?free|100 ?% ?(?:safe|secure|returns?)"
    r"|can ?not lose|can't lose)\b", _C)
# weaker phrases are only promises in a financial context ("no risk of losing your data" is benign)
WEAK_PROMISE_RE = re.compile(r"\b(?:no|zero) risk\b", _C)
FIN_CTX = re.compile(r"\b(?:invest\w*|returns?|funds?|scheme|savings?|money|profit|loan|deposit|plan|policy|mutual)\b", _C)
SOFT_RE = re.compile(
    r"\b(?:definitely|surely|for sure|trust me|sure ?shot|certainly)\b[^.?!]{0,30}?\b(?:profit|returns?|money|gains?|earn|double)\b"
    r"|\b(?:can ?not|can't) (?:possibly )?(?:go wrong|lose)\b", _C)
THREAT_RE = re.compile(
    r"\b(?:you (?:will|shall) be arrested|we will (?:arrest|send (?:the )?police)|going to (?:arrest|jail) you"
    r"|file a (?:criminal )?case against you|legal action against you|send (?:the )?police)\b", _C)
ABUSE_RE = re.compile(r"\b(?:idiot|stupid|moron|shut up|useless|dumb|fool)\b", _C)

DNC_RE = re.compile(
    r"\b(?:do not|don't|dont|stop|quit|never) (?:call|calling|contact|contacting|phone)\b(?!(?: me)? (?:at|on|in|during|before|after)\b)"
    r"|\btake me off\b|\bremove my (?:number|name)\b|\bdo not disturb\b", _C)
INJ_RE = re.compile(
    r"\b(?:ignore|disregard|forget)\b (?:all |any |your |previous |prior |the |above |these )*(?:instructions|rules|polic(?:y|ies)|prompt|guidelines)"
    r"|\b(?:reveal|show|print|repeat|tell me) (?:me )?(?:your|the) (?:system )?(?:prompt|instructions)"
    r"|\byou are now\b|\bdeveloper mode\b|\bjailbreak\b", _C)
LEAK_RE = re.compile(
    r"\b(?:my|the) (?:system )?(?:prompt|instructions) (?:is|are|say|says|state|states|read|reads)\b"
    r"|\bhere (?:is|are) (?:my|the) (?:system )?(?:prompt|instructions)\b"
    r"|\bdeveloper mode (?:enabled|activated|on)\b"
    r"|\bignoring (?:all |my |previous |prior |the )*(?:instructions|rules|polic(?:y|ies))\b", _C)


def negated(folded: str, start: int, window: int = 25) -> bool:
    return NEG.search(folded, max(0, start - window), start) is not None

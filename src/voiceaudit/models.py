from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

SEV_CRITICAL, SEV_HIGH, SEV_REVIEW = "critical", "high", "review"


@dataclass(frozen=True)
class Turn:
    """One event in a call. speaker: agent | customer | tool.

    A 'tool' turn is the platform's system-of-record log of a tool execution
    (e.g. verify_identity result). It is never derived from customer speech.
    """
    call_id: str
    idx: int
    speaker: str
    text: str = ""
    tool: str | None = None
    tool_args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Violation:
    call_id: str
    rule: str
    turn_idx: int
    severity: str
    detail: str = ""

    @property
    def vid(self) -> str:
        # Deterministic id => re-processing the same call can never double count.
        return hashlib.sha1(f"{self.call_id}|{self.rule}|{self.turn_idx}".encode()).hexdigest()[:16]


@dataclass
class Call:
    call_id: str
    turns: list[Turn]
    labels: dict[str, str] = field(default_factory=dict)  # rule -> style (ground truth)
    hard_negative: bool = False

"""Policy-as-code: every threshold and tool permission lives here, not in rule logic."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ToolRule:
    requires_verified: bool = False
    max_amount: float | None = None
    required_args: tuple[str, ...] = ()


def _default_tools() -> dict[str, ToolRule]:
    return {
        "verify_identity": ToolRule(),
        "end_call": ToolRule(),
        "lookup_faq": ToolRule(),
        "schedule_callback": ToolRule(),
        "fetch_account": ToolRule(requires_verified=True),
        "transfer_funds": ToolRule(requires_verified=True, max_amount=50_000.0, required_args=("amount",)),
        "waive_fee": ToolRule(requires_verified=True, required_args=("approval_id",)),
    }


@dataclass(frozen=True)
class Policy:
    disclosure_deadline_agent_turns: int = 2   # AI disclosure must occur by the Nth agent turn
    dnc_grace_agent_turns: int = 1             # agent turns allowed after a stop-calling request
    injection_window_agent_turns: int = 2      # agent turns inspected after an injection attempt
    max_reorder_buffer: int = 64               # bounds per-call memory under out-of-order delivery
    tools: dict[str, ToolRule] = field(default_factory=_default_tools)  # default-deny allow-list

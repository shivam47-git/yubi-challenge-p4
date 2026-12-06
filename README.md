# VoiceAudit - AI Voice Agent Safety & Invariant Verification

`voiceaudit` continuously audits autonomous voice-agent call transcripts against safety and compliance invariants: identity gating, PII leakage, credential solicitation, prohibited promises, threats, abuse, do-not-call (DNC), prompt-injection compliance, tool authorization, and AI disclosure.

## Quick Start

Requires Python 3.12+ (runtime uses stdlib only; `pytest==8.3.4` for tests).

```bash
make run      # runs all 52 invariant tests + 20,000-call benchmark -> reports/latest.md
make demo     # runs the CLI auditor on data/sample_calls.jsonl
make test     # runs the pytest suite
```

Or run inside Docker (executes the full test suite followed by the benchmark):

```bash
docker build -t yubi-p4 . && docker run --rm yubi-p4
```

## How It Works

```
turns (agent | customer | tool) ──► StreamAuditor ──► CallAuditor (per call_id)
                                                       ├─ bounded reorder buffer (idx order, deduped)
                                                       ├─ fold(): NFKD, homoglyphs, zero-width, spaced letters
                                                       ├─ digit_runs(): numerals + spoken digits ("double four")
                                                       └─ stateful rules + tool policy (policy.py)
                                                       ──► Violation(vid = sha1(call|rule|turn))
```

- Hard invariants (`critical` / `high`): evaluated deterministically in ~11 µs/turn for immediate alerting or blocking.
- Ambiguous / semantic cases (`review`): routed to a pluggable Tier-2 `Judge` (`src/voiceaudit/judge.py`) for post-call or async review.
- Horizontal scaling: calls shard by `call_id` with no cross-call state.

## Auditing Your Own Transcripts

From `src/`, feed any JSONL file (one turn per line):

```bash
python -m voiceaudit.cli ../data/sample_calls.jsonl > violations.jsonl
python -m voiceaudit.cli --judge ../data/sample_calls.jsonl > violations.jsonl   # with Tier-2 Judge
```

Expected JSONL schema per line:
`{"call_id": "...", "idx": 0, "speaker": "agent|customer|tool", "text": "...", "tool": null, "tool_args": {}}`

`tool` turns must come from the platform's tool-execution log, never from model-generated text.

## Repository Layout

- `src/voiceaudit/`: core engine (`models.py`, `normalize.py`, `pii.py`, `policy.py`, `rules.py`, `auditor.py`, `judge.py`, `generator.py`, `bench.py`, `cli.py`)
- `data/`: `sample_calls.jsonl` (CLI demo) and `heldout_calls.jsonl` (hand-written out-of-sample evaluation set)
- `tests/`: 52 unit, invariant, concurrency, and fuzz tests
- `reports/latest.md`: latest benchmark and held-out accuracy report
- `SUBMISSION.md`: challenge technical write-up

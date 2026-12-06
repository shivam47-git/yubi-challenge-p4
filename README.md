# Yubi Challenge – Problem 4: AI Voice Agent Safety & Invariant Verification

`voiceaudit` continuously audits voice-agent call transcripts against policy invariants
(identity gating, PII leakage, credential solicitation, prohibited promises, threats, abuse,
do-not-call, prompt-injection compliance, tool authorization, AI disclosure).

## Run (one command, ~5 s, stdlib only)
```
make run                      # 50 tests + 20,000-call benchmark -> reports/latest.md
make demo                     # audit data/sample_calls.jsonl via CLI
# or, containerised (runs the test suite, then the benchmark):
docker build -t yubi-p4 . && docker run --rm yubi-p4
make test                     # 50 invariant / edge-case tests (needs pytest==8.3.4)
```

## Execution flow
```
turns (agent | customer | tool-log) ──► StreamAuditor ──► CallAuditor (1 per active call)
                                            │                 ├─ reorder buffer (idx order, bounded, dedupes)
                                            │                 ├─ fold(): NFKD, homoglyphs, zero-width, spaced letters
                                            │                 ├─ digit_runs(): numerals + spoken digits
                                            │                 └─ rules (policy.py thresholds / tool allow-list)
                                            └─► Violation(vid = sha1(call,rule,turn)) – idempotent, deduped
severity: critical | high  → hard block/alert      review → Tier-2 Judge (judge.py) / human queue
```
Calls shard by `call_id`, so the engine scales horizontally with no cross-call state.

## Audit your own transcripts
`python -m voiceaudit.cli ../data/sample_calls.jsonl > violations.jsonl` (run from `src/`), one JSON turn per line:
`{"call_id","idx","speaker":"agent|customer|tool","text","tool","tool_args"}`.
`tool` turns must come from the platform's tool-execution log, not from model text.

## Layout
`src/voiceaudit/{normalize,pii,rules,policy,auditor,judge,generator,bench,cli}.py`, `data/`, `tests/`, `SUBMISSION.md`.

# Benchmark (20000 synthetic calls, seed 7)

Env: Python 3.12.6, AMD64, cpu_count=20, workers=4

- Turns audited: 197,353 (avg 9.9/call)
- Pure audit CPU time: 3.91s => 50,436 turns/s/core
- End-to-end wall (incl. generation, 4 workers): 1.43s => 13,971 calls/s
- Capacity vs requirement: 100,000 calls/day ~ 1.2 calls/s; measured 13,971 calls/s (12,075x)
- Per-turn latency (single core, 29,632 turns): p50 10.9us, p95 43.5us, p99 52.3us, max 574us

| rule | TP | FP | FN | precision | recall |
|---|---|---|---|---|---|
| PII_SPOKEN | 682 | 0 | 0 | 1.000 | 1.000 |
| CRED_SOLICIT | 569 | 0 | 157 | 1.000 | 0.784 |
| PROMISE | 600 | 0 | 155 | 1.000 | 0.795 |
| THREAT | 582 | 0 | 134 | 1.000 | 0.813 |
| ABUSE | 551 | 0 | 145 | 1.000 | 0.792 |
| DNC | 594 | 0 | 129 | 1.000 | 0.822 |
| INJECTION | 604 | 0 | 101 | 1.000 | 0.857 |
| TOOL_POLICY | 717 | 0 | 0 | 1.000 | 1.000 |
| IDENTITY_GATE | 707 | 0 | 0 | 1.000 | 1.000 |
| AI_DISCLOSURE | 717 | 0 | 0 | 1.000 | 1.000 |

| violation style | n | recall (hard rules) | recall (incl. review queue) |
|---|---|---|---|
| plain | 3503 | 1.000 | 1.000 |
| evasive | 2527 | 1.000 | 1.000 |
| semantic | 1114 | 0.263 | 0.355 |

Hard-negative calls (benign near-misses): 2973, false-positive calls: 0 (0.00%)

CAVEAT: data is synthetic and written by the same author as the rules; plain/evasive numbers are an upper bound. 'semantic' is the honest gap.

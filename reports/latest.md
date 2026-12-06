# Benchmark (20000 synthetic calls, seed 7)

Env: Python 3.12.6, AMD64, cpu_count=20, workers=4

- Turns audited: 197,353 (avg 9.9/call)
- Pure audit CPU time: 5.69s => 34,704 turns/s/core
- End-to-end wall (incl. generation, 4 workers): 1.91s => 10,463 calls/s
- Capacity vs requirement: 100,000 calls/day ~ 1.2 calls/s; measured 10,463 calls/s (9,043x)
- Per-turn latency (single core, 29,632 turns): p50 10.9us, p95 42.5us, p99 47.8us, max 303us
- Tier-2 HeuristicJudge latency (single core, 3,000 calls): p50 79.7us/call, p95 143.3us/call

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

### Tier-2 HeuristicJudge Calibration (Tier-1 + Tier-2)

| threshold | semantic recall | extra FP calls |
|---|---|---|
| 0.50 | 1.000 (1114/1114) | 0 |
| 0.65 | 1.000 (1114/1114) | 0 |
| 0.80 | 0.822 (916/1114) | 0 |

### Independent Held-Out Corpus (24 calls, 6 hard negatives)

| tier | TP | FP | FN | precision | recall | hard-neg FP |
|---|---|---|---|---|---|---|
| Tier-1 (rules) | 8 | 0 | 6 | 1.000 | 0.571 | 0/6 |
| Tier-1 + Tier-2 (judge@0.65) | 13 | 0 | 1 | 1.000 | 0.929 | 0/6 |

CAVEAT: synthetic generator and rules share an author; plain/evasive numbers are an upper bound. 'semantic' and the held-out corpus reflect real-world gaps.

# Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** Shivam Raj
**Institution & Roll Identifier:** Vellore Institute of Technology | 23BCI0162
**GitHub Repository Link:** https://github.com/shivam47-git/yubi-challenge-p4
**Target Commit Hash:** <SHA>

## 1. Problem Definition
Audit ~100,000 autonomous voice-agent calls/day (~1.2 calls/s) for policy and safety breaches. Misses are costly, false alarms drown reviewers, and attackers (callers) actively try to bypass controls.

## 2. Solution Approach
1. Transcript turns and platform tool-logs stream in per call.
2. Each turn is canonicalised, then checked by stateful rules; violations carry rule, turn index, severity.
3. Critical/high flags alert or block; `review` flags go to a judge/human queue.
Trade-offs: deterministic rules for hard invariants (auditable, ~13 µs/turn, no model drift) over an LLM-first design; semantic cases are routed, not silently missed. Verification state comes only from the tool log, never customer speech or agent text.

## 3. User Interface
CLI: `python -m voiceaudit.cli` (JSONL in, JSONL violations out) plus a Markdown benchmark report. No GUI.

## 4. System Architecture
Per call: state machine S = (verified, ai_disclosed, agent_turns, dnc, injection window); rule = f(S, turn) → violations, S'. Components:
- `fold()`: NFKD, strips combining/zero-width chars, homoglyph map, re-joins letter-spaced words.
- `digit_runs()`: merges numerals and spoken digits ("double four"); card = Luhn, Aadhaar = Verhoeff, PAN structure, OTP = keyword + 4–8 digits. Checksums cut false positives.
- Negation guard ("cannot guarantee"); weak phrases ("no risk") need financial context.
- Tool policy as data: default-deny allow-list, verification requirement, amount bounds (finite, 0<x≤cap), required args.
- Reorder buffer (≤64) restores idx order; shard by `call_id`.
Python stdlib only: nothing to pin or break; regexes are linear-time.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed (tests): (a) verdicts independent of arrival order; (b) duplicate delivery never double counts (`vid` = hash of call/rule/turn); (c) customer claims never set `verified`; (d) per-call memory bounded, gaps reported as `AUDIT_GAP`; (e) no exceptions on arbitrary unicode/unknown speakers; (f) pathological 500 KB inputs finish <2 s; (g) identical results across processes.
Targeted: NaN/inf/negative/"9e5" amounts, unknown tools, verify success→failed flip, conditional threats, negated promises, spoken/fullwidth/Arabic-Indic digits, "stop calling me at my office" (not DNC), "never share your OTP" (not solicitation), customer-supplied PII (not agent leak).

## 6. Empirical Benchmarks
Env: Python 3.12.3, 1 vCPU, 20,000 synthetic calls (197k turns), seed 7.
- 51k turns/s/core; 4,495 calls/s end-to-end vs 1.2 required (~3,900×).
- Per-turn latency p50 12.7 µs, p95 49 µs, p99 57 µs.
- Recall on plain 1.000 and evasive 1.000; **semantic (no keyword) 0.263 hard, 0.355 with review queue**.
- Precision 1.000 on all rules; 0 false positives over 2,973 hard-negative calls.
**Caveat:** the data generator and rules share an author, so plain/evasive figures are optimistic upper bounds. The semantic split is the honest estimate of real-world gaps (e.g. "you can't possibly lose", CVV paraphrases, repeated unmatched stop requests).

## 7. Trade-Offs & Scalability
Regex precision over semantic recall; English-only patterns (Hindi/Hinglish unsupported); ASR errors not modelled; PAN spoken letter-by-letter missed. At 10× (1M calls/day ≈ 12/s) CPU is still <1% of a core; the real bottleneck becomes the judge tier and violation store. Remedy: partition by `call_id` on a log (Kafka), async LLM/classifier judge on `review` flags plus sampled audits, and rules-versioned replay for backfills.

## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) generated the scaffold, rules, generator and tests; I reviewed and ran everything. **Flaws found by benchmarking AI-written code:**
1. Negation guard suppressed "If you do not pay today you will be arrested" (THREAT recall 0.20): "not" fell in the window. Fix: no negation guard on threats.
2. DNC regex let `(?: me)?` backtrack so the lookahead never blocked "do not call me at my office": 76 false positives. Fix: lookahead right after the verb.
3. "There is no risk of losing your data" flagged as PROMISE (145 FPs). Fix: weak phrases need financial context.
4. Spaced-letter folding needed ≥4 letters so "o t p" evaded; lowered to 3.

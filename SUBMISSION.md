# Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** Shivam Raj
**Institution & Roll Identifier:** Vellore Institute of Technology | 23BCI0162
**GitHub Repository Link:** https://github.com/shivam47-git/yubi-challenge-p4
**Target Commit Hash:** <SHA>

## 1. Problem Definition
Continuously audit ~100,000 autonomous voice-agent calls/day (~1.2 calls/s) for policy and safety breaches. False negatives create regulatory and financial risk, false positives drown reviewers, and callers actively probe guardrails via obfuscation or prompt injection.

## 2. Solution Approach & Use Case
1. Transcript turns and platform tool logs stream into `StreamAuditor` keyed by `call_id`.
2. Tier-1 (`CallAuditor`) canonicalises each turn and checks stateful invariants, emitting violations with rule ID, turn index, and severity.
3. `critical`/`high` flags alert or block immediately; `review` flags and borderline calls escalate to a pluggable Tier-2 `Judge` (`HeuristicJudge` reference).

**Trade-off:** I chose deterministic rules over an LLM-first pipeline for Tier-1 so hard invariants stay auditable, drift-free, and fast (~13 µs/turn), while routing semantic edge cases to Tier-2 instead of silently missing them. `verified` state comes *only* from the tool log, never caller claims or agent text.

## 3. User Interface Design
`voiceaudit` provides a JSONL CLI (`python -m voiceaudit.cli`) that reads call turns and outputs deduplicated violations, plus a Markdown report (`reports/latest.md`). No GUI.

## 4. System Architecture & Technical Approach
Each call runs an O(1) state machine `S = (verified, ai_disclosed, agent_turns, dnc, injection_window)` via `rule(S, turn) -> (violations, S')`:
- **`fold()`:** NFKD normalization, strips combining/zero-width chars, maps homoglyphs, re-joins letter-spaced words (>= 3 letters).
- **`digit_runs()` + checksums:** merges numerals and spoken digits (`"double four"`), validating exact-length runs via Luhn (cards), Verhoeff (Aadhaar), PAN regex, and OTP proximity to avoid ~10% random-window false positives.
- **Context guards:** negation window (`"cannot guarantee"`) and financial-context gating for weak phrases (`"no risk"`).
- **Tool policy:** default-deny allow-list (`policy.py`) enforcing verification gates, required args, and finite bounds (`0 < x <= cap`).
- **Streaming & Tier-2:** bounded reorder buffer (`<= 64`) restores `idx` order; `HeuristicJudge` scores semantic cues above a calibrated threshold. Stdlib-only runtime; linear-time regexes.

## 5. Invariants, Concurrency & Edge Conditions
Verified by 50 tests: (a) order-independent verdicts within the reorder buffer; (b) idempotent `vid` (SHA-1 of `call_id|rule|turn_idx`); (c) customer claims never set `verified`; (d) bounded per-call memory with `AUDIT_GAP` on missing turns; (e) no crashes on arbitrary Unicode, `null` JSON fields, or 500 KB inputs (<2 s); (f) deterministic across `fork`/`spawn` processes.

Targeted cases: `NaN`/`inf`/negative/`"9e5"`/`10**400` amounts, unknown tools, `verify_identity` `success -> failed` flips, conditional threats, negated promises, Arabic-Indic/fullwidth/spoken digits, `"rupees"` phrasing, `"do not call me at my office"` (not DNC), `"never share your OTP"` (not solicitation), and customer-supplied PII.

## 6. Empirical Benchmarks & Performance Metrics
Env: Python 3.12.6, AMD64, 20-core host (4 workers), 20,000 synthetic calls (197,353 turns), seed 7.
- **Throughput:** 26,992 turns/s/core; 7,970 calls/s end-to-end vs ~1.2/s required (~6,888x).
- **Latency (single core, 29,632 turns):** p50 13.3 µs, p95 69.6 µs, p99 106.7 µs.
- **Tier-1 accuracy:** plain 1.000, evasive 1.000, semantic 0.263 hard / 0.355 with review queue; precision 1.000, 0 FPs over 2,973 hard-negative calls.
- **Tier-2 `HeuristicJudge` sweep:** semantic recall 1.000 at 0.50/0.65 and 0.822 at 0.80 (0 extra FP calls).
- **Held-out corpus (24 hand-written calls, 6 hard negatives):** Tier-1 precision 1.000 / recall 0.571 (`0/6` hard-neg FP); Tier-1 + Tier-2 (`0.65`) precision 1.000 / recall 0.929 (`0/6` hard-neg FP; 1 miss on a Hinglish spoken-amount call).

**Caveat:** the synthetic generator and Tier-1 rules share an author, so plain/evasive scores are optimistic upper bounds; semantic and held-out splits reflect real-world gaps.

## 7. Trade-Off Analysis & Scalability Limits
I prioritized low false positives over broad semantic recall. Gaps: English-only patterns (Hinglish unsupported), partial ASR noise coverage, and spoken-word amounts or letter-by-letter PANs. At 10x (1M calls/day, ~12/s), Tier-1 CPU stays <1% of a core; the bottleneck shifts to the Tier-2 judge queue and violation store. Remedy: partition by `call_id` in Kafka, run an async LLM/classifier judge on `review` + sampled calls, and use rules-versioned replay for backfills.

## 8. AI Assistance Audit Log
I used Claude (Anthropic) for the initial scaffold, rules, generator, and tests, and Antigravity (Gemini) for edge-case hardening, the Tier-2 `Judge`, the held-out dataset, and CI. I reviewed and ran all code myself. **Bugs fixed:**
1. Negation guard suppressed `"If you do not pay today you will be arrested"` (THREAT recall 0.20): `"not"` fell in the window. Fix: removed negation guard on threats.
2. DNC regex let `(?: me)?` backtrack, breaking the lookahead on `"do not call me at my office"` (76 FPs). Fix: anchored lookahead after the verb.
3. `"There is no risk of losing your data"` triggered PROMISE (145 FPs). Fix: gated weak phrases on financial context.
4. `bench.py`/tests hardcoded `mp.get_context("fork")` (crashed on Windows) and `_tool` missed `OverflowError` on `10**400`. Fix: `fork`/`spawn` fallback + `(ValueError, OverflowError, TypeError)` guard.

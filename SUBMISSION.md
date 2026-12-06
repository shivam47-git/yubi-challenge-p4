# Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** Shivam Raj
**Institution & Roll Identifier:** Vellore Institute of Technology | 23BCI0162
**GitHub Repository Link:** https://github.com/shivam47-git/yubi-challenge-p4
**Target Commit Hash:** <SHA>

## 1. Problem Definition
Audit ~100,000 autonomous voice-agent calls/day (~1.2 calls/s) for policy and safety breaches. Misses are costly, false alarms drown reviewers, and callers actively probe controls via obfuscation or prompt injection.

## 2. Solution Approach & Use Case
1. Transcript turns and platform tool-logs stream in per call.
2. Tier-1 canonicalises each turn and checks stateful invariants; violations carry rule, turn index, and severity.
3. `critical`/`high` flags alert or block; `review` flags and borderline calls escalate to a pluggable Tier-2 `Judge` (`HeuristicJudge` reference).
Trade-offs: deterministic Tier-1 rules for hard invariants (auditable, ~13 µs/turn, zero model drift) over an LLM-first design; semantic gaps are routed to Tier-2 rather than silently missed. Verification state comes only from the tool log, never customer speech or agent text.

## 3. User Interface Design
CLI: `python -m voiceaudit.cli` (JSONL in, JSONL violations out) plus a Markdown benchmark report (`reports/latest.md`). No GUI.

## 4. System Architecture & Technical Approach
Per call: state machine $S = (\text{verified}, \text{ai\_disclosed}, \text{agent\_turns}, \text{dnc}, \text{injection\_window})$; $\text{rule} = f(S, \text{turn}) \to (\text{violations}, S')$. Components:
- `fold()`: NFKD, strips combining/zero-width chars, homoglyph map, re-joins letter-spaced words ($\ge 3$ letters).
- `digit_runs()`: merges numerals and spoken digits ("double four"); card = Luhn, Aadhaar = Verhoeff, PAN structure, OTP = keyword + 4–8 digits. Exact-length runs + checksums cut false positives.
- Negation guard ("cannot guarantee"); weak phrases ("no risk") require financial context.
- Tool policy as data: default-deny allow-list, verification gate, amount bounds (finite, $0 < x \le \text{cap}$), required args.
- Reorder buffer ($\le 64$) restores `idx` order; shard by `call_id`. Tier-2 `Judge` protocol (`HeuristicJudge`) scores semantic/paraphrase cues above a calibrated confidence threshold.
Python 3.12 stdlib only at runtime; linear-time regexes.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed by 50 tests: (a) verdicts independent of arrival order; (b) duplicate delivery never double-counts (`vid` = SHA-1 of call/rule/turn); (c) customer claims never set `verified`; (d) per-call memory bounded, gaps emitted as `AUDIT_GAP`; (e) no exceptions on arbitrary unicode, `null` JSON fields, or unknown speakers; (f) pathological 500 KB inputs finish <2 s; (g) identical results across processes (`fork`/`spawn`).
Targeted edge cases: `NaN`/`inf`/negative/`"9e5"`/`10**400` amounts, unknown tools, verify `success`$\to$`failed` flip, conditional threats, negated promises, spoken/fullwidth/Arabic-Indic digits, `"rupees"` phrasing, `"do not call me at my office"` (not DNC), `"never share your OTP"` (not solicitation), customer-supplied PII (not agent leak).

## 6. Empirical Benchmarks & Performance Metrics
Env: Python 3.12.6, AMD64, 20-core host (4 workers), 20,000 synthetic calls (197,353 turns), seed 7.
- 26,992 turns/s/core; 7,970 calls/s end-to-end vs ~1.2 required (~6,888×).
- Per-turn latency (single core, 29,632 turns): p50 13.3 µs, p95 69.6 µs, p99 106.7 µs.
- Tier-1 recall: plain 1.000, evasive 1.000, semantic 0.263 hard / 0.355 with review queue; precision 1.000, 0 FPs over 2,973 hard-negative calls.
- Tier-2 `HeuristicJudge` calibration: semantic recall 1.000 at threshold 0.50/0.65 and 0.822 at 0.80 (0 extra FP calls).
- Independent held-out corpus (24 calls, 6 hard negatives): Tier-1 precision 1.000 / recall 0.571 (`0/6` hard-neg FP); Tier-1 + Tier-2@0.65 precision 1.000 / recall 0.929 (`0/6` hard-neg FP; 1 FN is Hinglish spoken-amount call).
**Caveat:** synthetic generator and rules share an author, so plain/evasive numbers are optimistic upper bounds; semantic and held-out splits reflect real-world gaps.

## 7. Trade-Off Analysis & Scalability Limits
Regex precision over semantic recall; English-only patterns (Hindi/Hinglish unsupported); ASR errors partially tested; PAN spoken letter-by-letter and spoken-word amounts missed. At 10× (1M calls/day $\approx$ 12/s) Tier-1 CPU is <1% of one core; the real bottleneck is the Tier-2 judge queue and violation store. Remedy: partition by `call_id` on Kafka, async LLM/classifier judge on `review` flags plus sampled audits, and rules-versioned replay for backfills.

## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) generated the initial scaffold, rules, generator, and tests; Antigravity (Gemini) assisted with Phase 1–3 hardening, Tier-2 `Judge`, held-out corpus, and CI; I reviewed and ran all code. **Flaws diagnosed and fixed:**
1. Negation guard suppressed `"If you do not pay today you will be arrested"` (THREAT recall 0.20): `"not"` fell in the window. Fix: removed negation guard on threats.
2. DNC regex let `(?: me)?` backtrack so lookahead failed on `"do not call me at my office"` (76 FPs). Fix: lookahead directly after the verb.
3. `"There is no risk of losing your data"` flagged as PROMISE (145 FPs). Fix: weak phrases require financial context.
4. `bench.py`/tests hardcoded `mp.get_context("fork")` (crashed on Windows) and `CallAuditor._tool` missed `OverflowError` on `10**400`. Fix: cross-platform `fork`/`spawn` + `(ValueError, OverflowError, TypeError)` guard.

"""Audit a JSONL transcript stream: python -m voiceaudit.cli [--judge] calls.jsonl > violations.jsonl
Each line: {"call_id","idx","speaker","text","tool","tool_args"}. Calls are closed at EOF."""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections import defaultdict

from .auditor import StreamAuditor
from .judge import HeuristicJudge, Judge
from .models import Turn


def _emit(vs, out, seen: set[str]) -> int:
    n = 0
    for v in vs:
        if v.vid not in seen:
            seen.add(v.vid)
            out.write(json.dumps({**dataclasses.asdict(v), "vid": v.vid}) + "\n")
            n += 1
    return n


def run(lines, out, judge: Judge | None = None):
    s = StreamAuditor()
    n = 0
    seen: set[str] = set()
    by_call_turns: dict[str, list[Turn]] = defaultdict(list)
    by_call_t1: dict[str, list] = defaultdict(list)
    for line in lines:
        if not line.strip():
            continue
        d = json.loads(line)
        t = Turn(d["call_id"], int(d["idx"]), d["speaker"], d.get("text") or "", d.get("tool"), d.get("tool_args") or {})
        vs = s.ingest(t)
        if judge is not None:
            by_call_turns[t.call_id].append(t)
            by_call_t1[t.call_id].extend(vs)
        n += _emit(vs, out, seen)
    for cid in list(s.calls):
        vs = s.end_call(cid)
        n += _emit(vs, out, seen)
        if judge is not None:
            by_call_t1[cid].extend(vs)
            n += _emit(judge.evaluate(by_call_turns.pop(cid, []), by_call_t1.pop(cid, [])), out, seen)
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Audit JSONL voice-agent transcripts.")
    ap.add_argument("input", nargs="?", help="Input JSONL path (defaults to stdin)")
    ap.add_argument("--judge", action="store_true", help="Enable Tier-2 HeuristicJudge")
    ap.add_argument("--threshold", type=float, default=0.65, help="Tier-2 confidence threshold")
    a = ap.parse_args()
    judge = HeuristicJudge(threshold=a.threshold) if a.judge else None
    with (open(a.input, encoding="utf-8") if a.input else sys.stdin) as src:
        run(src, sys.stdout, judge=judge)

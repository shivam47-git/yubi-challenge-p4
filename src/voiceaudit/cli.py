"""Audit a JSONL transcript stream: python -m voiceaudit.cli calls.jsonl > violations.jsonl
Each line: {"call_id","idx","speaker","text","tool","tool_args"}. Calls are closed at EOF."""
from __future__ import annotations

import dataclasses
import json
import sys

from .auditor import StreamAuditor
from .models import Turn


def run(lines, out):
    s = StreamAuditor()
    n = 0
    for line in lines:
        if not line.strip():
            continue
        d = json.loads(line)
        for v in s.ingest(Turn(d["call_id"], int(d["idx"]), d["speaker"], d.get("text") or "", d.get("tool"), d.get("tool_args") or {})):
            out.write(json.dumps({**dataclasses.asdict(v), "vid": v.vid}) + "\n"); n += 1
    for cid in list(s.calls):
        for v in s.end_call(cid):
            out.write(json.dumps({**dataclasses.asdict(v), "vid": v.vid}) + "\n"); n += 1
    return n


if __name__ == "__main__":
    src = open(sys.argv[1]) if len(sys.argv) > 1 else sys.stdin
    run(src, sys.stdout)

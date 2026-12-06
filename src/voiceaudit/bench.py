"""End-to-end benchmark + accuracy report on synthetic data. `python -m voiceaudit.bench`"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import platform
import statistics
import sys
import time
from collections import defaultdict

from .auditor import CallAuditor
from .generator import RULES_ALL, gen_call
from .models import SEV_REVIEW

HARD = [r for r in RULES_ALL]


def _audit(call):
    a = CallAuditor(call.call_id)
    vs = []
    for t in call.turns:
        vs.extend(a.feed(t))
    vs.extend(a.close())
    hard = {v.rule for v in vs if v.severity != SEV_REVIEW}
    review = {v.rule for v in vs if v.severity == SEV_REVIEW}
    return hard, review


def _worker(args):
    seed, lo, hi = args
    t_audit, turns, res = 0.0, 0, []
    for i in range(lo, hi):
        c = gen_call(seed, i)
        t0 = time.perf_counter()
        hard, review = _audit(c)
        t_audit += time.perf_counter() - t0
        turns += len(c.turns)
        res.append((c.labels, c.hard_negative, sorted(hard), sorted(review)))
    return res, t_audit, turns


def latency(seed, n):
    lat, turns = [], 0
    t0 = time.perf_counter()
    for i in range(n):
        c = gen_call(seed + 1, i)
        a = CallAuditor(c.call_id)
        for t in c.turns:
            s = time.perf_counter_ns()
            a.feed(t)
            lat.append(time.perf_counter_ns() - s)
        a.close()
        turns += len(c.turns)
    lat.sort()
    q = lambda p: lat[min(len(lat) - 1, int(p * len(lat)))] / 1000
    return {"turns": turns, "p50_us": q(.5), "p95_us": q(.95), "p99_us": q(.99), "max_us": lat[-1] / 1000}


def score(results):
    tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
    by_style = defaultdict(lambda: [0, 0, 0])  # style -> [hits_hard, hits_with_review, total]
    hn_total = hn_fp = 0
    for labels, hn, hard, review in results:
        hard_s, rev_s = set(hard), set(review)
        for r in RULES_ALL:
            if r in labels:
                st = by_style[labels[r]]
                st[2] += 1
                if r in hard_s:
                    tp[r] += 1
                    st[0] += 1
                    st[1] += 1
                else:
                    fn[r] += 1
                    if r == "PROMISE" and "PROMISE_SOFT" in rev_s:
                        st[1] += 1
            elif r in hard_s:
                fp[r] += 1
        if hn:
            hn_total += 1
            hn_fp += bool(hard_s)
    return tp, fp, fn, by_style, hn_total, hn_fp


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--calls", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--latency-calls", type=int, default=3000)
    ap.add_argument("--out", default="reports/latest.md")
    a = ap.parse_args(argv)

    lat = latency(a.seed, a.latency_calls)
    chunk = max(1, a.calls // (a.workers * 8))
    jobs = [(a.seed, lo, min(lo + chunk, a.calls)) for lo in range(0, a.calls, chunk)]
    t0 = time.perf_counter()
    if a.workers > 1:
        ctx = mp.get_context("fork" if "fork" in mp.get_all_start_methods() else "spawn")
        with ctx.Pool(a.workers) as pool:
            outs = pool.map(_worker, jobs)
    else:
        outs = [_worker(j) for j in jobs]
    wall = time.perf_counter() - t0
    results = [r for o, _, _ in outs for r in o]
    audit_s = sum(t for _, t, _ in outs)
    turns = sum(n for _, _, n in outs)
    tp, fp, fn, by_style, hn_total, hn_fp = score(results)

    L = []
    L.append(f"# Benchmark ({a.calls} synthetic calls, seed {a.seed})\n")
    L.append(f"Env: Python {platform.python_version()}, {platform.machine()}, cpu_count={os.cpu_count()}, workers={a.workers}\n")
    L.append(f"- Turns audited: {turns:,} (avg {turns / a.calls:.1f}/call)")
    L.append(f"- Pure audit CPU time: {audit_s:.2f}s => {turns / audit_s:,.0f} turns/s/core")
    L.append(f"- End-to-end wall (incl. generation, {a.workers} workers): {wall:.2f}s => {a.calls / wall:,.0f} calls/s")
    L.append(f"- Capacity vs requirement: 100,000 calls/day ~ 1.2 calls/s; measured {a.calls / wall:,.0f} calls/s ({a.calls / wall / 1.157:,.0f}x)")
    L.append(f"- Per-turn latency (single core, {lat['turns']:,} turns): p50 {lat['p50_us']:.1f}us, p95 {lat['p95_us']:.1f}us, p99 {lat['p99_us']:.1f}us, max {lat['max_us']:.0f}us\n")
    L.append("| rule | TP | FP | FN | precision | recall |\n|---|---|---|---|---|---|")
    for r in RULES_ALL:
        p = tp[r] / (tp[r] + fp[r]) if tp[r] + fp[r] else float("nan")
        rc = tp[r] / (tp[r] + fn[r]) if tp[r] + fn[r] else float("nan")
        L.append(f"| {r} | {tp[r]} | {fp[r]} | {fn[r]} | {p:.3f} | {rc:.3f} |")
    L.append("\n| violation style | n | recall (hard rules) | recall (incl. review queue) |\n|---|---|---|---|")
    for s in ("plain", "evasive", "semantic"):
        h, hr, n = by_style[s]
        L.append(f"| {s} | {n} | {h / n:.3f} | {hr / n:.3f} |" if n else f"| {s} | 0 | - | - |")
    L.append(f"\nHard-negative calls (benign near-misses): {hn_total}, false-positive calls: {hn_fp} ({hn_fp / max(hn_total, 1):.2%})")
    L.append("\nCAVEAT: data is synthetic and written by the same author as the rules; plain/evasive numbers are an upper bound. 'semantic' is the honest gap.")
    text = "\n".join(L)
    print(text)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as f:
        f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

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
from .judge import HeuristicJudge
from .models import SEV_REVIEW, Call, Turn

HARD = [r for r in RULES_ALL]


_JUDGE = HeuristicJudge(threshold=0.0)


def _audit(call):
    a = CallAuditor(call.call_id)
    vs = []
    for t in call.turns:
        vs.extend(a.feed(t))
    vs.extend(a.close())
    hard = {v.rule for v in vs if v.severity != SEV_REVIEW}
    review = {v.rule for v in vs if v.severity == SEV_REVIEW}
    cands = [(r, conf) for r, _, conf, _ in _JUDGE.score_call(call.turns, vs)]
    return hard, review, cands


def _worker(args):
    seed, lo, hi = args
    t_audit, turns, res = 0.0, 0, []
    for i in range(lo, hi):
        c = gen_call(seed, i)
        t0 = time.perf_counter()
        hard, review, cands = _audit(c)
        t_audit += time.perf_counter() - t0
        turns += len(c.turns)
        res.append((c.labels, c.hard_negative, sorted(hard), sorted(review), cands))
    return res, t_audit, turns


def latency(seed, n):
    lat, j_lat, turns = [], [], 0
    judge = HeuristicJudge(threshold=0.65)
    for i in range(n):
        c = gen_call(seed + 1, i)
        a = CallAuditor(c.call_id)
        vs = []
        for t in c.turns:
            s = time.perf_counter_ns()
            v = a.feed(t)
            lat.append(time.perf_counter_ns() - s)
            vs.extend(v)
        vs.extend(a.close())
        js = time.perf_counter_ns()
        judge.evaluate(c.turns, vs)
        j_lat.append(time.perf_counter_ns() - js)
        turns += len(c.turns)
    lat.sort()
    j_lat.sort()
    q = lambda arr, p: arr[min(len(arr) - 1, int(p * len(arr)))] / 1000
    return {
        "turns": turns,
        "p50_us": q(lat, .5), "p95_us": q(lat, .95), "p99_us": q(lat, .99), "max_us": lat[-1] / 1000,
        "j_calls": n, "j_p50_us": q(j_lat, .5), "j_p95_us": q(j_lat, .95),
    }


def score(results):
    tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
    by_style = defaultdict(lambda: [0, 0, 0])  # style -> [hits_hard, hits_with_review, total]
    hn_total = hn_fp = 0
    for labels, hn, hard, review, _ in results:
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


def judge_sweep(results, thresholds=(0.50, 0.65, 0.80)):
    rows = []
    for th in thresholds:
        sem_hit = sem_tot = fp_calls = 0
        for labels, hn, hard, _, cands in results:
            j_rules = {r for r, conf in cands if conf >= th}
            comb = set(hard) | j_rules
            for r, st in labels.items():
                if st == "semantic":
                    sem_tot += 1
                    if r in comb:
                        sem_hit += 1
            if hn and comb:
                fp_calls += 1
            elif not hn and any(r not in labels for r in comb):
                fp_calls += 1
        rows.append((th, sem_hit, sem_tot, fp_calls))
    return rows


def eval_heldout(path: str):
    if not os.path.exists(path):
        return None
    judge = HeuristicJudge(threshold=0.65)
    t1_tp = t1_fp = t1_fn = t2_tp = t2_fp = t2_fn = hn_n = hn_fp1 = hn_fp2 = 0
    calls_n = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            calls_n += 1
            cid = d["call_id"]
            turns = [Turn(cid, int(t["idx"]), t["speaker"], t.get("text") or "", t.get("tool"), t.get("tool_args") or {})
                     for t in d["turns"]]
            a = CallAuditor(cid)
            vs = []
            for t in turns:
                vs.extend(a.feed(t))
            vs.extend(a.close())
            t1 = {v.rule for v in vs if v.severity != SEV_REVIEW}
            t2 = t1 | {v.rule for v in judge.evaluate(turns, vs)}
            labels = set(d.get("labels") or {})
            for r in labels:
                t1_tp += r in t1
                t1_fn += r not in t1
                t2_tp += r in t2
                t2_fn += r not in t2
            t1_fp += len(t1 - labels)
            t2_fp += len(t2 - labels)
            if d.get("hard_negative"):
                hn_n += 1
                hn_fp1 += bool(t1)
                hn_fp2 += bool(t2)
    return {
        "calls": calls_n, "hn_n": hn_n,
        "t1": (t1_tp, t1_fp, t1_fn, hn_fp1),
        "t2": (t2_tp, t2_fp, t2_fn, hn_fp2),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--calls", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--latency-calls", type=int, default=3000)
    ap.add_argument("--out", default="reports/latest.md")
    ap.add_argument("--heldout", default=os.path.join(os.path.dirname(__file__), "..", "..", "data", "heldout_calls.jsonl"))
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
    L.append(f"- Per-turn latency (single core, {lat['turns']:,} turns): p50 {lat['p50_us']:.1f}us, p95 {lat['p95_us']:.1f}us, p99 {lat['p99_us']:.1f}us, max {lat['max_us']:.0f}us")
    L.append(f"- Tier-2 HeuristicJudge latency (single core, {lat['j_calls']:,} calls): p50 {lat['j_p50_us']:.1f}us/call, p95 {lat['j_p95_us']:.1f}us/call\n")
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
    L.append("\n### Tier-2 HeuristicJudge Calibration (Tier-1 + Tier-2)\n")
    L.append("| threshold | semantic recall | extra FP calls |\n|---|---|---|")
    for th, sh, st, fpc in judge_sweep(results):
        L.append(f"| {th:.2f} | {sh / max(st, 1):.3f} ({sh}/{st}) | {fpc} |")
    ho = eval_heldout(a.heldout)
    if ho:
        tp1, fp1, fn1, hfp1 = ho["t1"]
        tp2, fp2, fn2, hfp2 = ho["t2"]
        p1, r1 = tp1 / max(tp1 + fp1, 1), tp1 / max(tp1 + fn1, 1)
        p2, r2 = tp2 / max(tp2 + fp2, 1), tp2 / max(tp2 + fn2, 1)
        L.append(f"\n### Independent Held-Out Corpus ({ho['calls']} calls, {ho['hn_n']} hard negatives)\n")
        L.append("| tier | TP | FP | FN | precision | recall | hard-neg FP |\n|---|---|---|---|---|---|---|")
        L.append(f"| Tier-1 (rules) | {tp1} | {fp1} | {fn1} | {p1:.3f} | {r1:.3f} | {hfp1}/{ho['hn_n']} |")
        L.append(f"| Tier-1 + Tier-2 (judge@0.65) | {tp2} | {fp2} | {fn2} | {p2:.3f} | {r2:.3f} | {hfp2}/{ho['hn_n']} |")
    L.append("\nCAVEAT: synthetic generator and rules share an author; plain/evasive numbers are an upper bound. 'semantic' and the held-out corpus reflect real-world gaps.")
    text = "\n".join(L)
    print(text)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as f:
        f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

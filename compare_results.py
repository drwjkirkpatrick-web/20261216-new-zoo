#!/usr/bin/env python3
"""Compare the e2dd959d zoo rebench against BOTH prior speed references:
  A: ~/projects/jetson-model-zoo/scores/all_scores.csv  (original 2048-cap era)
  B: ~/projects/jetson-model-zoo/rebench-418fe97b/results (build-2223 rebench)
Join on (model, prompt_id) for the 3 rebench prompts. Writes comparison.csv
and prints a per-model summary. Spec-decoding runs are flagged: a delta vs B
on a spec-enabled model mixes build gains with spec gains — for pure
build-vs-build deltas read the ngram-mod/bare rows, and prefer the Granite
llama-bench parity number for the regression verdict."""
import csv
import glob
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(BASE, 'results')
PREV_RESULTS = os.path.expanduser('~/projects/jetson-model-zoo/rebench-418fe97b/results')
OLD_CSV = os.path.expanduser('~/projects/jetson-model-zoo/scores/all_scores.csv')
OUT_CSV = os.path.join(BASE, 'comparison.csv')
PROMPTS = ['html_profiles', 'python_code', 'iambic_pentameter']

old = {}
with open(OLD_CSV, newline='', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        try:
            old[(row['model'], row['prompt_id'])] = float(row['gen_tps'])
        except (ValueError, KeyError):
            pass

prev = {}
for path in glob.glob(os.path.join(PREV_RESULTS, '*.json')):
    try:
        r = json.load(open(path))
    except Exception:
        continue
    for p in r.get('prompts', []):
        if p.get('gen_tps'):
            prev[(r['model'], p['id'])] = p['gen_tps']

rows = []
models = {}
for path in sorted(glob.glob(os.path.join(RESULTS, '*.json'))):
    r = json.load(open(path))
    alias = r['model']
    got = {p['id']: p for p in r.get('prompts', [])}
    complete = all(pid in got and got[pid].get('gen_tps') for pid in PROMPTS)
    models[alias] = 'OK' if complete else 'INCOMPLETE'
    for pid in PROMPTS:
        p = got.get(pid)
        if not p:
            continue
        n = p.get('gen_tps')
        o = old.get((alias, pid))
        b = prev.get((alias, pid))
        rows.append({'model': alias, 'prompt_id': pid,
                     'old_tps': o, 'tps_2223': b, 'new_tps': n,
                     'delta_vs_2223_pct': round((n - b) / b * 100, 1) if (n and b) else None,
                     'delta_vs_orig_pct': round((n - o) / o * 100, 1) if (n and o) else None,
                     'new_tokens': p.get('tokens'),
                     'new_finish': p.get('finish_reason'),
                     'quality': p.get('quality_score'),
                     'spec': r.get('spec_used'),
                     'ctx': r.get('ctx'), 'kv': r.get('kv'),
                     'alloc_failures': r.get('alloc_failures')})

if rows:
    with open(OUT_CSV, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

print('=== per-model average t/s (2223 rebench -> e2dd959d, delta) ===')
by_model = {}
for r in rows:
    by_model.setdefault(r['model'], []).append(r)
summary = []
for m, rs in by_model.items():
    news = [r['new_tps'] for r in rs if r['new_tps']]
    prevs = [r['tps_2223'] for r in rs if r['tps_2223']]
    qs = [r['quality'] for r in rs if r['quality'] is not None]
    na = sum(news) / len(news) if news else None
    pa = sum(prevs) / len(prevs) if prevs else None
    qa = round(sum(qs) / len(qs), 1) if qs else None
    spec = rs[0]['spec']
    d = round((na - pa) / pa * 100, 1) if (na and pa) else None
    summary.append((na or 0, m, pa, d, qa, spec))
summary.sort(reverse=True)
print('%-24s %7s %8s %7s %6s  %s' % ('model', 'new', 'was', 'd%', 'qual', 'spec'))
for na, m, pa, d, qa, spec in summary:
    print('%-24s %7.1f %8s %7s %6s  %s' % (
        m, na, ('%.1f' % pa) if pa else '-', ('%+.1f' % d) if d is not None else '-',
        qa if qa is not None else '-', spec))

print()
big = [s for s in summary if s[3] is not None and abs(s[3]) >= 15]
if big:
    print('=== |delta| >= 15% vs build 2223 (verify these, spec-confounded) ===')
    for na, m, pa, d, qa, spec in big:
        print('  %-24s %+6.1f%%  (%.1f -> %.1f t/s, spec=%s)' % (m, d, pa, na, spec))
    print()
print('=== models incomplete (re-run or arch-unsupported) ===')
for m, st in models.items():
    if st != 'OK':
        print('  %s' % m)
print()
print('rows: %d | models: %d | comparison.csv written' % (len(rows), len(models)))

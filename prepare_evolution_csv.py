#!/usr/bin/env python3
"""prepare_evolution_csv.py — join per-model t/s across llama.cpp eras into
data/build_evolution.csv for render_build_evolution.py.
Sources: ~/projects/jetson-model-zoo/scores/all_scores.csv (orig ~1626),
data/tps_per_model.csv (2223 + 3030 honest/spec from ab_classify)."""
import csv
import os

BASE = os.path.dirname(os.path.abspath(__file__))
ORIG = os.path.expanduser('~/projects/jetson-model-zoo/scores/all_scores.csv')
MAIN = os.path.join(BASE, 'data', 'tps_per_model.csv')
OUT = os.path.join(BASE, 'data', 'build_evolution.csv')

orig = {}
with open(ORIG, newline='', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        try:
            orig.setdefault(row['model'], []).append(float(row['gen_tps']))
        except (ValueError, KeyError):
            pass
orig = {m: round(sum(v) / len(v), 2) for m, v in orig.items() if v}

rows = []
with open(MAIN, newline='') as f:
    for r in csv.DictReader(f):
        if not r['honest_tps'] or not r['tps_2223']:
            continue
        rows.append({'model': r['model'], 'bucket': r['bucket'],
                     'tps_orig': orig.get(r['model'], ''),
                     'tps_2223': r['tps_2223'],
                     'tps_3030': r['honest_tps'],
                     'tps_3030_spec': r['spec_tps']})

with open(OUT, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['model', 'bucket', 'tps_orig', 'tps_2223',
                                      'tps_3030', 'tps_3030_spec'])
    w.writeheader()
    w.writerows(rows)
have3 = sum(1 for r in rows if r['tps_orig'] != '')
print('wrote %s: %d models, %d with 3-era data' % (OUT, len(rows), have3))

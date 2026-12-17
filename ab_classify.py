#!/usr/bin/env python3
"""ab_classify.py — final 3-way classification + honest-speed table for the
e2dd959d (3030) zoo rebench.

Inputs:
  results/           sweep, spec per manifest (draft-mtp or ngram-mod)
  results-nospec/    A/B phase: bare on build 3030
  results-old-bare/  attribution: bare on build 2823 (iambic only, 2 models)
  rebench-418fe97b/  the 2223 rebench (build 2223, bare, blocking driver)

Buckets (whitelist):
  mtp_gain        draft-mtp run; gain measured against own bare run
  ngram_induced   bare stops, ngram-mod rambles (length/capped)
  ngram_unstable  induction flip-flops across runs/builds (r1-1.5b)
  native_rambler  rambles (length/capped) in BOTH bare-3030 and 2223-bare
  new_rambler     rambles bare-3030 but stopped 2223 (none expected; would
                  flag a genuine behavior drift)
  build_slowdown  bare t/s < 90% of 2223 on clean rows
  real_spec_gain  ngram-mod t/s > +25% over bare with finish-parity and
                  quality within 1.5 pts
  mtp_native      draft-mtp model whose poem rambles bare too (qwen3.5)
  neutral         A/B-tested, |delta| <= 8%, finish parity
  clean_untested  sweep stops cleanly, no A/B run (ngram assumed neutral)
  trash_tier      quality <= 2 under both modes (base models, shieldstral)
  undrivable      load failure / API error in every mode

Outputs:
  data/tps_per_model.csv        one row per model: the table source
  output/ab_table.md            markdown table for README
"""
import csv
import glob
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
ZOO2223 = os.path.expanduser('~/projects/jetson-model-zoo/rebench-418fe97b/results')
RAMP = ('length', 'capped')
KEYS = ['model', 'bucket', 'honest_tps', 'honest_q', 'craft_q_over_tps',
        'spec', 'spec_tps', 'spec_q', 'spec_delta_pct', 'tps_2223',
        'build_delta_pct', 'fin_sweep', 'fin_bare', 'notes']


def load(d):
    out = {}
    for path in glob.glob(os.path.join(d, '*.json')):
        try:
            r = json.load(open(path))
        except Exception:
            continue
        pr = [p for p in r.get('prompts', []) if p.get('id')]
        out[r['model']] = {
            'spec': r.get('spec_used'),
            'tps': {p['id']: p.get('gen_tps') for p in pr},
            'fin': {p['id']: p.get('finish_reason') for p in pr},
            'q': {p['id']: p.get('quality_score') for p in pr},
            'load_error': r.get('error'),
        }
    return out


def avg(d, key):
    v = [x for x in d.values() if isinstance(x, (int, float))]
    return round(sum(v) / len(v), 2) if v else None


def rambles(finmap):
    return any(f in RAMP for f in finmap.values())


def main():
    sweep = load(os.path.join(BASE, 'results'))
    bare = load(os.path.join(BASE, 'results-nospec'))
    oldb = load(os.path.join(BASE, 'results-old-bare'))
    prev = load(ZOO2223)

    rows = []
    for m, s in sorted(sweep.items()):
        b = bare.get(m)
        p22 = prev.get(m, {'tps': {}, 'fin': {}, 'q': {}})
        if s.get('load_error'):
            row = {'model': m, 'bucket': 'undrivable', 'notes': s['load_error'][:60]}
            row.update({k: None for k in KEYS if k not in row})
            rows.append(row)
            continue
        s_t, s_f, s_q = avg(s['tps'], 1), s['fin'], avg(s['q'], 2)
        if s_t is None and not any(v for v in s['tps'].values()):
            row = {'model': m, 'bucket': 'undrivable',
                   'notes': 'server loads but every request errors (diffusion/tv arch)'}
            row.update({k: None for k in KEYS if k not in row})
            rows.append(row)
            continue
        p_t = avg(p22['tps'], 1)
        notes = []
        if b:
            b_t, b_f, b_q = avg(b['tps'], 1), b['fin'], avg(b['q'], 2)
            honest, honest_q, finish_par = b_t, b_q, {k: b_f.get(k) == s_f.get(k) for k in b_f}
            spec_delta = round((s_t / b_t - 1) * 100, 1) if (s_t and b_t) else None
            if s.get('spec') == 'draft-mtp':
                bucket = 'mtp_native' if rambles(b_f) else 'mtp_gain'
            elif not rambles(b_f) and rambles(s_f):
                bucket = 'ngram_induced'
                if m == 'deepseek-r1-1.5b':
                    bucket = 'ngram_unstable'
                    notes.append('oscillates across builds: stop@622 (2223), ramble (2823-bin), stop@622 (3030-bare)')
            elif rambles(b_f) and rambles(p22['fin']):
                bucket = 'native_rambler'
            elif rambles(b_f) and not rambles(p22['fin']) and p22['fin']:
                bucket = 'new_rambler'
                notes.append('stopped 2223, rambles 3030-bare: candidate behavior drift')
            elif honest_q is not None and b_q is not None and max(honest_q, b_q) <= 2.0:
                bucket = 'trash_tier'
            elif spec_delta and spec_delta > 25 and s_q is not None and b_q is not None and abs(s_q - b_q) <= 1.5:
                bucket = 'real_spec_gain'
            elif b_t and p_t and b_t < 0.9 * p_t:
                bucket = 'build_slowdown'
                notes.append('bare-vs-2223 %.0f%%' % ((b_t / p_t - 1) * 100))
            else:
                bucket = 'neutral'
        else:
            honest, honest_q, spec_delta = s_t, s_q, None
            if p22['fin'] and rambles(s_f) and rambles(p22['fin']):
                bucket = 'native_rambler'
            elif not rambles(s_f):
                bucket = 'clean_untested'
            else:
                bucket = 'neutral'
                notes.append('rambles under spec, no bare run')
        build_delta = round((honest / p_t - 1) * 100, 1) if (honest and p_t) else None
        craft = round(honest_q / honest, 2) if (honest and honest_q) else None
        rows.append({
            'model': m, 'bucket': bucket,
            'honest_tps': honest, 'honest_q': honest_q,
            'craft_q_over_tps': craft,
            'spec': s.get('spec'), 'spec_tps': s_t, 'spec_q': s_q,
            'spec_delta_pct': spec_delta,
            'tps_2223': p_t, 'build_delta_pct': build_delta,
            'fin_sweep': '/'.join(str(s_f.get(k)) for k in ('html_profiles', 'python_code', 'iambic_pentameter')),
            'fin_bare': '/'.join(str(bare[m]['fin'].get(k)) for k in ('html_profiles', 'python_code', 'iambic_pentameter')) if m in bare else '',
            'notes': '; '.join(notes),
        })

    os.makedirs(os.path.join(BASE, 'data'), exist_ok=True)
    os.makedirs(os.path.join(BASE, 'output'), exist_ok=True)
    keys = ['model', 'bucket', 'honest_tps', 'honest_q', 'craft_q_over_tps',
            'spec', 'spec_tps', 'spec_q', 'spec_delta_pct', 'tps_2223',
            'build_delta_pct', 'fin_sweep', 'fin_bare', 'notes']
    with open(os.path.join(BASE, 'data', 'tps_per_model.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in keys})

    by_bucket = {}
    for r in rows:
        by_bucket.setdefault(r['bucket'], []).append(r)
    for b in sorted(by_bucket):
        models = sorted(by_bucket[b], key=lambda r: -(r['honest_tps'] or 0))
        print('%s (%d)' % (b, len(models)))
        for r in models:
            print('  %-26s honest=%-6s q=%-5s craft=%-5s spec_delta=%-7s %s' % (
                r['model'], r.get('honest_tps'), r.get('honest_q'),
                r.get('craft_q_over_tps'), r.get('spec_delta_pct'), r.get('notes', '')[:50]))
    print('rows written: data/tps_per_model.csv (%d models)' % len(rows))


if __name__ == '__main__':
    main()

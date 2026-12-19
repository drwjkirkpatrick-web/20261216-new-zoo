#!/usr/bin/env python3
"""Render build-vs-build t/s evolution bars (curated rows).

2026-12-18 UI refresh: only the rows that carry the story — top-10 by
current (3030) speed, every model with |2223→3030 bare delta| ≥ 10%, plus
headline spec-gain models — with 12.5pt model names, 10.5pt deltas and a
capped x-axis (off-scale ◆ drawn at the right edge with its value).
The full 57-model table stays in the CSV.
CSV columns: model,bucket,tps_orig,tps_2223,tps_3030,tps_3030_spec
Rows with tps_orig get 3 bars, others 2 (2223 + 3030). Sorted by 3030 desc.
Run under /usr/bin/python3.10 (matplotlib 3.5.1, Agg)."""
import csv
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TOP_SPEED = 10                          # include the N fastest 3030 models
DELTA_IN = 10.0                         # include every |bare delta %| ≥ this
EXTRA = {'gemma4-e2b', 'ministral-3b'}  # headline spec-gain models
XCAP_F = 1.16                           # x-axis cap factor over widest bar
FS_NAME, FS_DELTA = 12.5, 10.5
FS_TITLE, FS_SUB, FS_AXIS, FS_TICK, FS_FOOT = 21, 13, 14, 12, 9.5

DROP_SPEC = {'ngram_induced', 'ngram_unstable', 'native_rambler', 'mtp_native',
             'new_rambler'}  # spec numbers here only accelerate ramble loops

C_ORIG = '#d0d0d0'
C_2223 = '#9db8d6'
C_3030 = '#2e6fb0'
C_SPEC = '#ff8c00'


def load(path):
    rows, bad = [], 0
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            try:
                row = {'model': r['model'], 'bucket': r.get('bucket', ''),
                       'orig': float(r['tps_orig']) if r['tps_orig'] else None,
                       'b22': float(r['tps_2223']) if r['tps_2223'] else None,
                       'b30': float(r['tps_3030']),
                       'spec': float(r['tps_3030_spec']) if r['tps_3030_spec'] else None}
            except (TypeError, ValueError, KeyError):
                bad += 1
                print('skip row: %s' % r, file=sys.stderr)
                continue
            if row['b22'] is None:
                bad += 1
                print('skip row (no 2223 anchor): %s' % row['model'], file=sys.stderr)
                continue
            rows.append(row)
    print('loaded %d rows (%d skipped)' % (len(rows), bad), file=sys.stderr)
    return rows


def curate(rows):
    sel = {r['model'] for r in sorted(rows, key=lambda r: -r['b30'])[:TOP_SPEED]}
    for r in rows:
        if abs((r['b30'] / r['b22'] - 1) * 100) >= DELTA_IN:
            sel.add(r['model'])
    sel |= EXTRA
    return sorted((r for r in rows if r['model'] in sel), key=lambda r: -r['b30'])


def render(all_rows, out_png):
    rows = curate(all_rows)
    n = len(rows)
    fig, ax = plt.subplots(figsize=(15, 0.62 * n + 2.6), dpi=150)
    fig.subplots_adjust(left=0.155, right=0.965, top=0.945, bottom=0.07)
    ax.set_yticks(range(n))
    ax.set_yticklabels([r['model'] for r in rows], fontsize=FS_NAME)
    ax.tick_params(axis='x', labelsize=FS_TICK)
    ax.invert_yaxis()
    bar_h = 0.30
    xmax = XCAP_F * max(max(r['b30'], r['b22'], r['orig'] or 0) for r in rows)
    offscale = []
    for i, r in enumerate(rows):
        if r['orig'] is not None:
            ax.barh(i - 0.33, r['orig'], height=bar_h, color=C_ORIG, zorder=2)
            ax.barh(i, r['b22'], height=bar_h, color=C_2223, zorder=2)
            y30 = i + 0.33
        else:
            ax.barh(i - 0.165, r['b22'], height=bar_h, color=C_2223, zorder=2)
            y30 = i + 0.165
        ax.barh(y30, r['b30'], height=bar_h, color=C_3030, zorder=3)
        show_spec = r['spec'] if (r['spec'] is not None and r['bucket'] not in DROP_SPEC) else None
        if show_spec is not None:
            if show_spec > 0.96 * xmax:
                offscale.append((r['model'], show_spec))
                ax.plot(0.958 * xmax, y30, marker='D', ms=6.5, mfc=C_SPEC,
                        mec='white', ls='none', zorder=4)
                ax.text(0.948 * xmax, y30, '→ %.1f' % show_spec, ha='right',
                        va='center', fontsize=FS_DELTA, color=C_SPEC,
                        fontweight='bold', zorder=4)
            else:
                ax.plot(show_spec, y30, marker='D', ms=6.5, mfc=C_SPEC,
                        mec='white', ls='none', zorder=4)
        d = (r['b30'] / r['b22'] - 1) * 100
        ax.text(max(r['b30'], r['b22'], r['orig'] or 0) + 0.35, i,
                '%+.0f%%' % d, va='center', fontsize=FS_DELTA,
                color='#2e7d32' if d >= 0 else '#b71c1c')
    ax.set_xlim(0, xmax)
    ax.set_xlabel('tokens/sec (avg of 3 prompts)', fontsize=FS_AXIS)
    fig.text(0.155, 0.988, 'llama.cpp build evolution on the Jetson zoo (Orin Nano 8 GB)',
             fontsize=FS_TITLE, fontweight='bold', va='top')
    fig.text(0.155, 0.957,
             'light gray = original batch (~build 1626) · light blue = build 2223 · '
             'bold blue = build 3030 honest (bare) · ◆ = real spec-decoding speed',
             fontsize=FS_SUB, va='top')
    fig.text(0.02, 0.026,
             '◆ withheld where spec only accelerates ramble loops (rwkv7, starcoder2, vibethinker, '
             'deepseek-r1 family, qwen3.5 poems, …) — those numbers are loop inflation, not speed',
             fontsize=FS_FOOT, color='dimgray', va='bottom')
    fig.text(0.02, 0.010,
             'showing %d of %d models — top-%d by 3030 speed ∪ |Δ| ≥ %.0f%% vs 2223 ∪ headline '
             'spec models · off-scale ◆ drawn at the right edge · full table: data/build_evolution.csv'
             % (n, len(all_rows), TOP_SPEED, DELTA_IN),
             fontsize=FS_FOOT, color='dimgray', va='bottom')
    ax.grid(axis='x', alpha=0.25, zorder=0)
    fig.savefig(out_png)
    if offscale:
        print('off-scale spec markers at right edge: %s'
              % ', '.join('%s %.1f' % t for t in offscale))
    print('wrote %s (%d of %d models)' % (out_png, n, len(all_rows)))


if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, 'data', 'build_evolution.csv')
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE, 'output', 'build_evolution.png')
    render(load(src), out)

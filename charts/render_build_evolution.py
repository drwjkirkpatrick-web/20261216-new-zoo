#!/usr/bin/env python3
"""Render build-vs-build t/s evolution bars.

CSV columns: model,bucket,tps_orig,tps_2223,tps_3030,tps_3030_spec
Rows with tps_orig get 3 bars, others 2 (2223 + 3030). Sorted by 3030 desc.
3030 bar colored craft-agnostic blue; spec marker (diamond) where a spec run
exists; delta% annotated at the bar end. Run under /usr/bin/python3.10."""
import csv
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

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


def render(rows, out_png):
    rows = sorted(rows, key=lambda r: r['b30'], reverse=True)
    n = len(rows)
    fig, ax = plt.subplots(figsize=(14, max(9, 0.42 * n + 2.5)), dpi=150)
    fig.subplots_adjust(left=0.15, right=0.86, top=0.965, bottom=0.05)
    labels = [r['model'] for r in rows]
    ax.set_yticks(range(n))
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    for i, r in enumerate(rows):
        if r['orig'] is not None:
            ax.barh(i - 0.27, r['orig'], height=0.24, color=C_ORIG, zorder=2)
        ax.barh(i - 0.135 if r['orig'] is not None else i - 0.15,
                r['b22'], height=0.24, color=C_2223, zorder=2)
        y30 = i + 0.135 if r['orig'] is not None else i + 0.15
        ax.barh(y30, r['b30'], height=0.24, color=C_3030, zorder=3)
        show_spec = r['spec'] if (r['spec'] is not None and r['bucket'] not in DROP_SPEC) else None
        if show_spec is not None:
            ax.plot(r['spec'], y30, marker='D', ms=4.5, mfc=C_SPEC,
                    mec='white', ls='none', zorder=4)
        d = (r['b30'] / r['b22'] - 1) * 100
        ax.text(max(r['b30'], r['b22'], r['orig'] or 0, show_spec or 0) + 0.3, i,
                '%+.0f%%' % d, va='center', fontsize=7,
                color='#2e7d32' if d >= 0 else '#b71c1c')
    xmax = max(max(r['b30'], r['b22'], r['orig'] or 0,
                   (r['spec'] or 0) if r['bucket'] not in DROP_SPEC else 0) for r in rows) * 1.15
    ax.set_xlim(0, xmax)
    ax.set_xlabel('tokens/sec (avg of 3 prompts)', fontsize=11)
    fig.text(0.15, 0.975, 'llama.cpp build evolution on the Jetson zoo',
             fontsize=13, fontweight='bold', va='top')
    fig.text(0.15, 0.945,
             'light gray = original batch (~build 1626) · light blue = build 2223 · '
             'bold blue = build 3030 honest (bare) · ◆ = real spec-decoding speed',
             fontsize=10, va='top')
    fig.text(0.06, 0.008,
             '◆ withheld where spec only accelerates ramble loops (rwkv7, starcoder2, vibethinker, deepseek-r1 family, qwen3.5 poems, …) — those numbers are loop inflation, not speed « data: build_evolution.csv',
             fontsize=7.5, color='dimgray', va='bottom')
    ax.grid(axis='x', alpha=0.25, zorder=0)
    fig.savefig(out_png)
    print('wrote %s (%d models)' % (out_png, n))


if __name__ == '__main__':
    src = sys.argv[1]
    out = sys.argv[2]
    render(load(src), out)

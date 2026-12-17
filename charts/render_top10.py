#!/usr/bin/env python3
"""Render the top-10 leaderboard card: name, params, quant, quality, t/s, strength.
Run under /usr/bin/python3.10 (matplotlib 3.5.1, Agg)."""
import csv
import os
import sys
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def load(path):
    rows, bad = [], 0
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            try:
                rows.append({'rank': int(r['rank']), 'model': r['model'],
                             'params': r['params'], 'quant': r['quant'],
                             'q': float(r['quality']), 'tps': float(r['honest_tps']),
                             'strength': r['strength']})
            except (ValueError, KeyError):
                bad += 1
                print('skip row: %r' % r, file=sys.stderr)
    rows.sort(key=lambda r: r['rank'])
    print('loaded %d rows (%d skipped)' % (len(rows), bad), file=sys.stderr)
    return rows


def q_color(q):
    if q >= 9.5:
        return '#1a7f37'
    if q >= 9.0:
        return '#4cae4c'
    return '#9ec96e'


def render(rows, out_png, title, subtitle):
    n = len(rows)
    fig, ax = plt.subplots(figsize=(17, 0.92 * n + 1.6), dpi=150)
    fig.subplots_adjust(left=0.005, right=0.995, top=0.90, bottom=0.02)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.1, n)
    ax.invert_yaxis()
    ax.axis('off')
    fig.text(0.005, 0.972, title, fontsize=15, fontweight='bold', va='top')
    fig.text(0.005, 0.928, subtitle, fontsize=9.5, va='top', color='dimgray')

    for i, r in enumerate(rows):
        band = '#f6f8fa' if i % 2 == 0 else 'white'
        ax.add_patch(plt.Rectangle((0, i - 0.06), 1, 0.96, color=band, zorder=0))
        ax.text(0.006, i + 0.16, '%d. %s' % (r['rank'], r['model']),
                fontsize=12, fontweight='bold', va='center')
        ax.text(0.006, i + 0.62, '%s · %s' % (r['params'], r['quant']),
                fontsize=9, color='#555', va='center')
        x0, x1 = 0.235, 0.47
        ax.add_patch(plt.Rectangle((x0, i + 0.18), x1 - x0, 0.3, color='#e5e7eb', zorder=1))
        ax.add_patch(plt.Rectangle((x0, i + 0.18), (x1 - x0) * r['q'] / 10.0, 0.3,
                                   color=q_color(r['q']), zorder=2))
        ax.text(x0 + (x1 - x0) * min(r['q'] / 10.0, 1.0) + 0.006, i + 0.33,
                '%.2f' % r['q'], fontsize=10, fontweight='bold', va='center', zorder=3)
        ax.text(x0, i + 0.70, '%.1f t/s · craft %.2f' % (r['tps'], r['q'] / r['tps']),
                fontsize=9, color='#333', va='center')
        wrapped = textwrap.wrap(r['strength'], width=66)
        for k, line in enumerate(wrapped[:2]):
            ax.text(0.505, i + 0.24 + 0.34 * k, line, fontsize=8.5, va='center',
                    color='#222')
    fig.text(0.005, 0.008,
             'quality = avg 0-10 programmatic score across html/python/pentameter prompts · t/s = honest no-spec decode on llama.cpp e2dd959d (3030) · craft = quality ÷ t/s',
             fontsize=8, color='dimgray', va='bottom')
    fig.savefig(out_png)
    print('wrote %s (%d rows)' % (out_png, n))


if __name__ == '__main__':
    src = sys.argv[1]
    out = sys.argv[2]
    render(load(src), out,
           'Jetson Zoo Top 10 — llama.cpp e2dd959d (build 3030) honest rebench',
           'ranked by average programmatic quality, speed tie-break · green bars = quality 0-10 · strengths from vendor pages (sourced)')

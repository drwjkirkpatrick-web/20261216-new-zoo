#!/usr/bin/env python3
"""Render the top-10 leaderboard card (blue theme): name, params, quant,
quality, t/s, strength.

2026-12-18 UI refresh: bigger type (13.5pt model names, 10pt meta/strength,
9.5pt chrome) and a fixed header stack — the rule now sits BELOW the column
labels (it used to cut through them: va='bottom' text extends UP from y).
Run under /usr/bin/python3.10 (matplotlib 3.5.1, Agg)."""
import csv
import sys
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

NAVY = '#0b2e59'
BLUE_STRONG = '#1565c0'
BLUE_MID = '#2f86d6'
BLUE_LIGHT = '#7fb4e3'
STEEL = '#40597a'
SLATE = '#4a6076'
ICE = '#eef4fa'
RULE = '#b9cfe6'

FS_TITLE, FS_SUB, FS_HEAD = 17, 10.5, 10
FS_RANK, FS_META, FS_QNUM = 13.5, 10, 11.5
FS_TPS, FS_CRAFT, FS_STRENGTH, FS_FOOT = 11, 9.5, 10, 9.5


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
        return BLUE_STRONG
    if q >= 9.0:
        return BLUE_MID
    return BLUE_LIGHT


def render(rows, out_png, title, subtitle):
    n = len(rows)
    fig, ax = plt.subplots(figsize=(17, 0.95 * n + 1.7), dpi=150)
    fig.subplots_adjust(left=0.005, right=0.995, top=0.875, bottom=0.035)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.1, n)
    ax.invert_yaxis()
    ax.axis('off')

    # header stack: title → subtitle → column labels → rule → rows
    fig.text(0.012, 0.972, title, fontsize=FS_TITLE, fontweight='bold', va='top',
             color=NAVY)
    fig.text(0.012, 0.941, subtitle, fontsize=FS_SUB, va='top', color=STEEL)
    fig.text(0.235, 0.905, 'quality (0–10)', fontsize=FS_HEAD, color=STEEL,
             va='bottom')
    fig.text(0.505, 0.905, 'strength (vendor sources)', fontsize=FS_HEAD,
             color=STEEL, va='bottom')
    fig.patches.append(plt.Rectangle((0.005, 0.900), 0.99, 0.0025,
                                     transform=fig.transFigure, color=RULE,
                                     linewidth=0))

    for i, r in enumerate(rows):
        band = ICE if i % 2 == 0 else 'white'
        ax.add_patch(plt.Rectangle((0, i - 0.06), 1, 0.94, color=band, zorder=0))
        ax.text(0.012, i + 0.30, '%d.' % r['rank'], fontsize=FS_RANK,
                fontweight='bold', color=NAVY, va='center')
        ax.text(0.038, i + 0.30, r['model'], fontsize=FS_RANK, fontweight='bold',
                va='center', color=NAVY)
        ax.text(0.038, i + 0.72, '%s · %s' % (r['params'], r['quant']),
                fontsize=FS_META, color=STEEL, va='center')

        x0, x1 = 0.235, 0.44
        ax.add_patch(plt.Rectangle((x0, i + 0.14), x1 - x0, 0.28,
                                   color='#dbe7f3', zorder=1))
        ax.add_patch(plt.Rectangle((x0, i + 0.14),
                                   (x1 - x0) * r['q'] / 10.0, 0.28,
                                   color=q_color(r['q']), zorder=2))
        ax.text(x0 + (x1 - x0) * min(r['q'] / 10.0, 1.0) + 0.006, i + 0.28,
                '%.2f' % r['q'], fontsize=FS_QNUM, fontweight='bold',
                va='center', color=NAVY, zorder=3)
        ax.text(x0, i + 0.72, '%.1f t/s' % r['tps'], fontsize=FS_TPS,
                fontweight='bold', color=BLUE_STRONG, va='center')
        ax.text(x0 + 0.098, i + 0.72, '· craft %.2f' % (r['q'] / r['tps']),
                fontsize=FS_CRAFT, color=STEEL, va='center')

        wrapped = textwrap.wrap(r['strength'], width=68)
        for k, line in enumerate(wrapped[:2]):
            ax.text(0.505, i + 0.22 + 0.36 * k, line, fontsize=FS_STRENGTH,
                    va='center', color=SLATE)
        if len(wrapped) > 2 and len(wrapped[1]) > 3:
            ax.texts[-1].set_text(wrapped[1][:-2] + '…')

    fig.patches.append(plt.Rectangle((0.005, 0.030), 0.99, 0.0022,
                                     transform=fig.transFigure, color=RULE,
                                     linewidth=0))
    fig.text(0.012, 0.015,
             'quality = avg 0–10 programmatic score across html/python/pentameter · '
             't/s = honest no-spec decode, llama.cpp e2dd959d (3030) · craft = quality ÷ t/s',
             fontsize=FS_FOOT, color=STEEL, va='bottom')
    fig.savefig(out_png)
    print('wrote %s (%d rows)' % (out_png, n))


if __name__ == '__main__':
    src = sys.argv[1]
    out = sys.argv[2]
    render(load(src), out,
           'Jetson Zoo Top 10 (Orin Nano 8 GB) — llama.cpp e2dd959d (build 3030) honest rebench',
           'ranked by average programmatic quality, speed tie-break · blue bars = quality 0–10 · '
           'strengths from vendor pages (sourced)')

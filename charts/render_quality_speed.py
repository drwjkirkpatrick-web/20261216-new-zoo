#!/usr/bin/env python3
"""Render quality-vs-speed scatter for the zoo rebench.

Reads data CSV (model,bucket,honest_tps,honest_q,...), writes output PNG.
Run under /usr/bin/python3.10 (matplotlib 3.5.1, Agg)."""
import csv
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PALETTE = {
    'mtp_gain': '#2ca02c',      # green — MTP models, clean wins
    'mtp_native': '#8c9e1d',    # olive — MTP but poem rambles natively
    'real_spec_gain': '#17becf',  # teal — legit ngram acceleration
    'ngram_induced': '#d62728',  # red — ngram broke behavior
    'ngram_unstable': '#ff7f0e',  # orange — flip-flops across builds
    'native_rambler': '#9467bd',  # purple — rambles everywhere
    'build_slowdown': '#8c564b',  # brown — bare slower vs 2223
    'neutral': '#7f7f7f',       # gray
    'clean_untested': '#4c72b0',  # blue — clean stops, no A/B
    'trash_tier': '#c7c7c7',    # light gray
    'new_rambler': '#e377c2',   # pink — drift candidate
    'undrivable': '#bdbdbd',
}
OFFS = [(6, 4), (6, -10), (-6, 4), (-6, -10), (6, 9), (-6, 9),
        (10, 0), (-10, 0), (0, 10), (0, -14)]


def load(path):
    rows, bad = [], 0
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            b = (r.get('bucket') or '').strip()
            try:
                x, y = float(r['honest_tps']), float(r['honest_q'])
            except (TypeError, ValueError):
                bad += 1
                print('skip row (no numeric x/y): %s' % r.get('model'), file=sys.stderr)
                continue
            if b not in PALETTE:
                print('skip row (bucket %r not whitelisted): %s' % (b, r.get('model')),
                      file=sys.stderr)
                bad += 1
                continue
            rows.append({'model': r['model'], 'bucket': b, 'x': x, 'y': y,
                         'craft': r.get('craft_q_over_tps', ''),
                         'notes': r.get('notes', '')})
    print('loaded %d rows (%d skipped)' % (len(rows), bad), file=sys.stderr)
    return rows


def place_labels(ax, pts, texts, renderer):
    """Greedy label placement: for each point try OFFS candidates, keep the
    position with least bbox overlap against existing labels + all points."""
    fig = ax.figure
    placed = []
    placed_boxes = []
    point_xy = [(p[0], p[1]) for p in pts]
    for (x, y), text in zip(pts, texts):
        best, best_bad = None, None
        for dx, dy in OFFS:
            t = ax.annotate(text, (x, y), xytext=(dx, dy), textcoords='offset points',
                            fontsize=6.5, alpha=0.9)
            fig.canvas.draw()
            box = t.get_window_extent(renderer=renderer)
            bad = 0
            for ob in placed_boxes:
                if box.overlaps(ob):
                    bad += box.width * box.height / 1e6
            px0, py0 = ax.transData.transform((x, y))
            for (x2, y2) in point_xy:
                if (x2, y2) == (x, y):
                    continue
                px, py = ax.transData.transform((x2, y2))
                r = plt.matplotlib.transforms.Bbox(
                    [[px - 3, py - 3], [px + 3, py + 3]])
                if box.overlaps(r):
                    bad += 30
            if best is None or bad < best_bad:
                if best is not None:
                    best.remove()
                best, best_bad = t, bad
            else:
                t.remove()
            if best_bad == 0:
                break
        placed.append(best)
        placed_boxes.append(best.get_window_extent(renderer=renderer))
    return placed


def resolve_overlaps(placed, renderer):
    """Deterministic pass: for any pair of label bboxes that overlap, nudge
    the later label downward in 12px steps until clear (max 8 steps)."""
    boxes = [t.get_window_extent(renderer=renderer) for t in placed]
    moved = 0
    for i in range(len(placed)):
        for _ in range(8):
            if not any(boxes[i].overlaps(boxes[j]) for j in range(len(placed)) if j != i):
                break
            t = placed[i]
            t.xyann = (t.xyann[0], t.xyann[1] - 12)
            moved += 1
            boxes[i] = t.get_window_extent(renderer=renderer)
    return placed


def render(rows, out_png, title, subtitle):
    fig, ax = plt.subplots(figsize=(16, 11), dpi=150)
    fig.subplots_adjust(left=0.06, right=0.98, top=0.92, bottom=0.08)
    for b in PALETTE:
        sel = [r for r in rows if r['bucket'] == b]
        if not sel:
            continue
        ax.scatter([r['x'] for r in sel], [r['y'] for r in sel],
                   c=PALETTE[b], s=46, alpha=0.85, edgecolors='white',
                   linewidths=0.6, label='%s (%d)' % (b, len(sel)), zorder=3)
    ax.axhline(7.0, color='gray', ls=':', lw=0.8, alpha=0.6, zorder=1)
    ax.axvline(20.0, color='gray', ls=':', lw=0.8, alpha=0.6, zorder=1)
    ax.text(0.99, 7.05, 'quality bar 7.0', transform=ax.get_yaxis_transform(),
            ha='right', fontsize=7, color='gray')
    ax.text(20.2, 0.99, '20 t/s interactive', transform=ax.get_xaxis_transform(),
            va='top', fontsize=7, color='gray')

    # label subset: every non-neutral/clean model + top-6 speed/quality
    ranked_sp = sorted(rows, key=lambda r: -r['x'])[:6]
    ranked_q = sorted(rows, key=lambda r: -r['y'])[:6]
    interesting = {'mtp_gain', 'real_spec_gain', 'ngram_induced', 'ngram_unstable',
                   'build_slowdown', 'new_rambler', 'trash_tier', 'mtp_native'}
    pick = {r['model'] for r in ranked_sp + ranked_q if r['bucket'] != 'undrivable'}
    pick |= {r['model'] for r in rows if r['bucket'] in interesting}
    pts = [(r['x'], r['y']) for r in rows if r['model'] in pick]
    texts = [r['model'] for r in rows if r['model'] in pick]
    renderer = fig.canvas.get_renderer()
    place_labels(ax, pts, texts, renderer)
    fig.canvas.draw()
    resolve_overlaps(ax.texts, renderer)

    ax.set_xlabel('honest decode speed — bare t/s, llama.cpp e2dd959d (build 3030), no spec', fontsize=11)
    ax.set_ylabel('average programmatic quality (0-10, 3 prompts)', fontsize=11)
    ax.set_title('%s\n%s' % (title, subtitle), fontsize=13, loc='left')
    ax.grid(alpha=0.25, zorder=0)
    ax.set_ylim(-0.4, 10.6)
    ax.legend(loc='lower right', fontsize=7, ncol=2, framealpha=0.92)
    fig.text(0.06, 0.005,
             'honest = bare where A/B-measured else clean-sweep t/s · buckets from 3-way attribution (2223-bare, 3030-bare, 3030-spec) · craft index in data/tps_per_model.csv',
             fontsize=7.5, color='dimgray')
    fig.savefig(out_png)
    print('wrote %s (%d models)' % (out_png, len(rows)))


if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, 'data', 'tps_per_model.csv')
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE, 'output', 'quality_vs_speed.png')
    render(load(src), out,
           'Jetson Zoo: quality vs honest decode speed — llama.cpp e2dd959d (build 3030)',
           'no-spec decode on X · buckets from 3-way attribution · dotted guides: 20 t/s interactive, quality 7.0')

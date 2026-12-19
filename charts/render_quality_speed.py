#!/usr/bin/env python3
"""Render quality-vs-speed scatter for the zoo rebench.

Two-tier UI (2026-12-18 refresh): a labeled foreground tier — top models by
quality plus the two fastest — at 11pt, everything else as small dim context
dots without labels. Legend sits BELOW the axes (an in-axes legend collides
with the top-left cluster and the guide labels). Big type throughout: 21pt
title, 14pt axis labels, 12pt ticks, 10.5pt legend, 9.5pt footer.
Reads data CSV (model,bucket,honest_tps,honest_q,...), writes output PNG.
Run under /usr/bin/python3.10 (matplotlib 3.5.1, Agg)."""
import csv
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- UI constants (2026-12-18: fewer labeled points, bigger type) ---
TOP_Q = 21             # foreground: top-N by quality (whole ties kept)
TOP_SPEED_EXTRA = 2    # plus the fastest models not already included
FS_LABEL = 11.0        # point-label font
FS_TITLE, FS_SUB = 21, 12.5
FS_AXIS, FS_TICK, FS_LEG = 14, 12, 10.5
FS_GUIDE, FS_FOOT = 10, 9.5
FG_SIZE, FG_EDGE = 150, 0.9       # foreground marker size (pt^2) / edge width
CTX_SIZE, CTX_ALPHA = 30, 0.4     # context marker size / alpha
W_LABEL, W_POINT = 1000, 30      # collision weights: label-on-label dominates
OFFS = [(11, 7), (11, -16), (-11, 7), (-11, -16), (14, 14), (-14, 14),
        (18, 0), (-18, 0), (0, 17), (0, -22), (11, 30), (-11, 30),
        (11, -38), (-11, -38), (0, 34), (0, -44)]

PALETTE = {
    'mtp_gain': '#2ca02c',        # green — MTP models, clean wins
    'mtp_native': '#8c9e1d',      # olive — MTP but poem rambles natively
    'real_spec_gain': '#17becf',  # teal — legit ngram acceleration
    'ngram_induced': '#d62728',   # red — ngram broke behavior
    'ngram_unstable': '#ff7f0e',  # orange — flip-flops across builds
    'native_rambler': '#9467bd',  # purple — rambles everywhere
    'build_slowdown': '#8c564b',  # brown — bare slower vs 2223
    'neutral': '#7f7f7f',         # gray
    'clean_untested': '#4c72b0',  # blue — clean stops, no A/B
    'trash_tier': '#c7c7c7',      # light gray
    'new_rambler': '#e377c2',     # pink — drift candidate
    'undrivable': '#bdbdbd',
}
BUCKET_TEXT = {
    'mtp_gain': 'MTP speedup, clean',
    'mtp_native': 'MTP native, poem rambles',
    'real_spec_gain': 'real n-gram spec gain',
    'ngram_induced': 'n-gram INDUCED rambling',
    'ngram_unstable': 'n-gram unstable across builds',
    'native_rambler': 'rambles natively',
    'build_slowdown': 'slower vs build 2223',
    'neutral': 'spec-neutral',
    'clean_untested': 'clean (no A/B arm)',
    'trash_tier': 'trash tier',
    'new_rambler': 'new rambler (drift?)',
    'undrivable': 'undrivable',
}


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


def pick_foreground(rows):
    """Top TOP_Q by quality (keeping whole ties at the cut) plus the
    TOP_SPEED_EXTRA fastest models not already in."""
    by_q = sorted(rows, key=lambda r: (-r['y'], -r['x']))
    cut = by_q[min(TOP_Q, len(by_q)) - 1]['y']
    fg = {r['model'] for r in by_q if r['y'] >= cut}
    for r in sorted(rows, key=lambda r: -r['x'])[:TOP_SPEED_EXTRA]:
        fg.add(r['model'])
    return fg


def place_labels(ax, pts, texts, renderer):
    """Greedy label placement, processing points top-to-bottom then
    left-to-right so same-quality rows stack predictably. For each point try
    OFFS candidates, keep the position with least weighted overlap: label-on-
    label (W_LABEL) dominates label-on-point (W_POINT) — a label grazing a
    distant dot is minor; two labels touching is unreadable."""
    fig = ax.figure
    placed = []
    placed_boxes = []
    order = sorted(range(len(pts)), key=lambda i: (-pts[i][1], pts[i][0]))
    point_xy = [(p[0], p[1]) for p in pts]
    for idx in order:
        (x, y), text = pts[idx], texts[idx]
        best, best_bad = None, None
        for dx, dy in OFFS:
            ha = 'left' if dx > 0 else ('right' if dx < 0 else 'center')
            t = ax.annotate(text, (x, y), xytext=(dx, dy), textcoords='offset points',
                            fontsize=FS_LABEL, alpha=0.95, ha=ha)
            fig.canvas.draw()
            box = t.get_window_extent(renderer=renderer)
            bad = 0
            for ob in placed_boxes:
                if box.overlaps(ob):
                    bad += W_LABEL
            px0, py0 = ax.transData.transform((x, y))
            for (x2, y2) in point_xy:
                if (x2, y2) == (x, y):
                    continue
                px, py = ax.transData.transform((x2, y2))
                r = plt.matplotlib.transforms.Bbox(
                    [[px - 7, py - 7], [px + 7, py + 7]])
                if box.overlaps(r):
                    bad += W_POINT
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


def _clear(i, boxes):
    return not any(boxes[i].overlaps(boxes[j])
                  for j in range(len(boxes)) if j != i)


def resolve_overlaps(placed, renderer):
    """Deterministic pass over the PLACED labels only (ax.texts would also
    drag guide annotations): nudge any overlapping label downward in 14px
    steps; if that never clears, nudge upward; give up after 14 steps."""
    boxes = [t.get_window_extent(renderer=renderer) for t in placed]
    for i in range(len(placed)):
        if _clear(i, boxes):
            continue
        start = placed[i].xyann
        moved = False
        for direction in (-1, 1):
            placed[i].xyann = start
            for _ in range(14):
                placed[i].xyann = (start[0], placed[i].xyann[1] + direction * 14)
                boxes[i] = placed[i].get_window_extent(renderer=renderer)
                if _clear(i, boxes):
                    moved = True
                    break
            if moved:
                break
        if not moved:
            placed[i].xyann = start
            boxes[i] = placed[i].get_window_extent(renderer=renderer)
    return placed


def render(rows, out_png, title, subtitle):
    fg = pick_foreground(rows)
    fg_rows = [r for r in rows if r['model'] in fg]
    ctx_rows = [r for r in rows if r['model'] not in fg]
    fig, ax = plt.subplots(figsize=(18, 12), dpi=150)
    fig.subplots_adjust(left=0.06, right=0.975, top=0.885, bottom=0.165)

    def draw(subset, size, alpha, edge, lw, zorder):
        art = {}
        for b in PALETTE:
            sel = [r for r in subset if r['bucket'] == b]
            if sel:
                art[b] = ax.scatter([r['x'] for r in sel], [r['y'] for r in sel],
                                    c=PALETTE[b], s=size, alpha=alpha,
                                    edgecolors=edge, linewidths=lw, zorder=zorder)
        return art

    ctx_art = draw(ctx_rows, CTX_SIZE, CTX_ALPHA, 'none', 0, 2)
    fg_art = draw(fg_rows, FG_SIZE, 0.9, 'white', FG_EDGE, 4)

    ax.axhline(7.0, color='gray', ls=':', lw=1.0, alpha=0.6, zorder=1)
    ax.axvline(20.0, color='gray', ls=':', lw=1.0, alpha=0.6, zorder=1)
    ax.text(0.99, 7.12, 'quality bar 7.0', transform=ax.get_yaxis_transform(),
            ha='right', fontsize=FS_GUIDE, color='gray')
    ax.text(20.6, 0.99, '20 t/s interactive', transform=ax.get_xaxis_transform(),
            va='top', fontsize=FS_GUIDE, color='gray')

    pts = [(r['x'], r['y']) for r in fg_rows]
    texts = [r['model'] for r in fg_rows]
    renderer = fig.canvas.get_renderer()
    placed = place_labels(ax, pts, texts, renderer)
    fig.canvas.draw()
    resolve_overlaps(placed, renderer)

    # legend below the axes: one entry per present bucket, humanized, sorted
    # by count — an in-axes legend collides with the top-left point cluster
    counts = {}
    for r in rows:
        counts[r['bucket']] = counts.get(r['bucket'], 0) + 1
    items = []
    for b, cnt in counts.items():
        art = fg_art.get(b) or ctx_art.get(b)
        if art is not None:
            items.append((art, '%s (%d)' % (BUCKET_TEXT.get(b, b), cnt), cnt))
    items.sort(key=lambda t: -t[2])
    fig.legend([i[0] for i in items], [i[1] for i in items],
               loc='lower left', bbox_to_anchor=(0.06, 0.030), ncol=3,
               fontsize=FS_LEG, frameon=False)

    ax.set_xlabel('honest decode speed — bare t/s, llama.cpp e2dd959d (build 3030), no spec',
                  fontsize=FS_AXIS)
    ax.set_ylabel('average programmatic quality (0–10, 3 prompts)', fontsize=FS_AXIS)
    ax.tick_params(labelsize=FS_TICK)
    ax.grid(alpha=0.25, zorder=0)
    ax.set_ylim(-0.4, 10.6)
    fig.text(0.06, 0.975, title, fontsize=FS_TITLE, fontweight='bold', va='top')
    fig.text(0.06, 0.946, subtitle, fontsize=FS_SUB, va='top', color='#333333')
    fig.text(0.06, 0.010,
             'honest = bare where A/B-measured else clean-sweep t/s · buckets: 3-way attribution '
             '(2223/3030 bare+spec) · labeled %d of %d benched (top %d by quality + %d fastest); '
             'the rest are dim context dots · craft index: data/tps_per_model.csv'
             % (len(fg_rows), len(rows), TOP_Q, TOP_SPEED_EXTRA),
             fontsize=FS_FOOT, color='dimgray')
    fig.savefig(out_png)
    print('wrote %s (%d models: %d labeled foreground, %d context)'
          % (out_png, len(rows), len(fg_rows), len(ctx_rows)))


if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, 'data', 'tps_per_model.csv')
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE, 'output', 'quality_vs_speed.png')
    render(load(src), out,
           'Jetson Zoo (Orin Nano 8 GB): quality vs honest decode speed — llama.cpp e2dd959d (build 3030)',
           'no-spec decode on X · top quality + speed leaders labeled, the rest dim context dots · '
           'dotted guides: 20 t/s interactive, quality 7.0')

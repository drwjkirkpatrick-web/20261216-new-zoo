#!/usr/bin/env python3
"""Build the t/s-over-time spreadsheet for the zoo rebench.

Joins data/tps_per_model.csv (60-model attribution master: honest t/s,
spec t/s, quality, deltas, notes) with the tps_orig (~b1626) column from
data/build_evolution.csv into one xlsx: a row per model, t/s at each
llama.cpp epoch (orig ~b1626 → b2223 → b3030 bare honest → b3030 spec),
both deltas color-coded, plus a bucket-legend sheet.
Output: output/zoo_tps_over_time.xlsx (openpyxl 3.1.5).
Run under /usr/bin/python3.10."""
import csv
import os
import sys

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NAVY = '0B2E59'
HEAD_FILL = 'DBE7F3'
BAND_FILL = 'F2F7FC'
GREEN, RED = '2E7D32', 'B71C1C'
FMT_TPS = '0.0'
FMT_DELTA = '+0.0;-0.0;0.0'
FMT_Q = '0.00'

BUCKET_TEXT = {
    'mtp_gain': 'MTP speedup, clean — draft-mtp accelerates, output shape/quality hold',
    'mtp_native': 'MTP native, poem rambles — has MTP but poem prompt rambles natively',
    'real_spec_gain': 'real n-gram spec gain — cache pays on repetitive formats, model coherent',
    'ngram_induced': 'n-gram INDUCED rambling — bare stops, under ngram loops to 24K',
    'ngram_unstable': 'n-gram unstable across builds — stop/ramble flips between builds',
    'native_rambler': 'rambles natively — rambled bare in prior rebench too, not build drift',
    'build_slowdown': 'slower vs build 2223 — bare regression at 3030',
    'neutral': 'spec-neutral — identical outputs, speed delta < 8%',
    'clean_untested': 'clean (no A/B arm) — clean stops, honest = sweep t/s',
    'trash_tier': 'trash tier — degenerate output quality',
    'new_rambler': 'new rambler (drift?) — new this cycle, candidate build drift',
    'undrivable': 'undrivable — server loads but cannot drive completions / arch unsupported',
}

HEADERS = ['model', 'bucket', 'spec type', 'quality (0-10)',
           't/s ~b1626 (orig)', 't/s b2223', 't/s b3030 bare (honest)',
           't/s b3030 spec', 'spec Δ% vs bare', 'build Δ% 2223→3030', 'notes']
WIDTHS = [26, 16, 11, 12, 13, 10, 13, 12, 13, 15, 62]


def fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load_master(path):
    rows, bad = [], 0
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            if not (r.get('model') or '').strip():
                continue
            try:
                rows.append({
                    'model': r['model'].strip(),
                    'bucket': (r.get('bucket') or '').strip(),
                    'spec': (r.get('spec') or '').strip(),
                    'q': fnum(r.get('honest_q')),
                    'tps_2223': fnum(r.get('tps_2223')),
                    'honest': fnum(r.get('honest_tps')),
                    'spec_tps': fnum(r.get('spec_tps')),
                    'spec_d': fnum(r.get('spec_delta_pct')),
                    'build_d': fnum(r.get('build_delta_pct')),
                    'notes': (r.get('notes') or '').strip(),
                    'tps_orig': None,
                })
            except KeyError as e:
                bad += 1
                print('skip row (missing %s): %s' % (e, r.get('model')), file=sys.stderr)
    print('master: %d rows (%d skipped)' % (len(rows), bad), file=sys.stderr)
    return rows


def attach_orig(rows, path):
    """Copy the ~b1626 orig t/s column from build_evolution.csv by model."""
    by_model = {r['model'] for r in rows}
    seen = {}
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            m = (r.get('model') or '').strip()
            if m in by_model and m not in seen:
                seen[m] = fnum(r.get('tps_orig'))
    for r in rows:
        r['tps_orig'] = seen.get(r['model'])
    return len(seen)


def build(rows, out_xlsx):
    benched = [r for r in rows if r['honest'] is not None]
    undrivable = sorted((r for r in rows if r['honest'] is None), key=lambda r: r['model'])
    benched.sort(key=lambda r: (-r['honest'], r['model']))
    ordered = benched + undrivable

    wb = Workbook()
    ws = wb.active
    ws.title = 'tps over time'
    ncol = len(HEADERS)
    title = ('Jetson Zoo (Orin Nano 8 GB) — llama.cpp tokens/sec over time · greedy 3-prompt avg · '
             '~b1626 (orig batch) → b2223 → b3030 (e2dd959d) honest bare; spec = b3030 + draft-mtp / ngram-mod · '
             'sorted by b3030 bare t/s')
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncol)
    c = ws.cell(row=1, column=1, value=title)
    c.font = Font(bold=True, size=12, color=NAVY)

    for j, h in enumerate(HEADERS, 1):
        cell = ws.cell(row=2, column=j, value=h)
        cell.font = Font(bold=True, color=NAVY)
        cell.fill = PatternFill('solid', start_color=HEAD_FILL, end_color=HEAD_FILL)
    ws.freeze_panes = 'A3'
    ws.auto_filter.ref = 'A2:%s%d' % (get_column_letter(ncol), 2 + len(ordered))

    for i, r in enumerate(ordered):
        row = 3 + i
        vals = [r['model'], r['bucket'], r['spec'], r['q'], r['tps_orig'],
                r['tps_2223'], r['honest'], r['spec_tps'], r['spec_d'],
                r['build_d'], r['notes'] or None]
        for j, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=j, value=v)
            if j in (5, 6, 7, 8):
                cell.number_format = FMT_TPS
            elif j in (9, 10):
                cell.number_format = FMT_DELTA
                if isinstance(v, float):
                    cell.font = Font(color=GREEN if v >= 0 else RED)
            elif j == 4:
                cell.number_format = FMT_Q
        if i % 2 == 0:
            fill = PatternFill('solid', start_color=BAND_FILL, end_color=BAND_FILL)
            for j in range(1, ncol + 1):
                ws.cell(row=row, column=j).fill = fill
    for j, w in enumerate(WIDTHS, 1):
        ws.column_dimensions[get_column_letter(j)].width = w

    ws2 = wb.create_sheet('bucket legend')
    for j, h in enumerate(['bucket', 'models', 'meaning'], 1):
        cell = ws2.cell(row=1, column=j, value=h)
        cell.font = Font(bold=True, color=NAVY)
        cell.fill = PatternFill('solid', start_color=HEAD_FILL, end_color=HEAD_FILL)
    counts = {}
    for r in rows:
        counts[r['bucket']] = counts.get(r['bucket'], 0) + 1
    for i, (b, n) in enumerate(sorted(counts.items(), key=lambda t: -t[1]), 2):
        ws2.cell(row=i, column=1, value=b)
        ws2.cell(row=i, column=2, value=n)
        ws2.cell(row=i, column=3, value=BUCKET_TEXT.get(b, ''))
    for col, w in zip(('A', 'B', 'C'), (18, 9, 95)):
        ws2.column_dimensions[col].width = w

    wb.save(out_xlsx)

    # verify by reloading: every model once, row count matches source
    s = load_workbook(out_xlsx)['tps over time']
    models = [s.cell(row=r, column=1).value for r in range(3, s.max_row + 1)]
    assert len(models) == len(rows), 'row count %d != %d' % (len(models), len(rows))
    assert len(models) == len(set(models)), 'duplicate models in sheet'
    missing = {r['model'] for r in rows} - set(models)
    assert not missing, 'missing models: %s' % missing
    print('wrote %s — %d model rows (%d benched, %d undrivable), %d columns, '
          '%d buckets; reload verified: no dup/missing models'
          % (out_xlsx, len(models), len(benched), len(undrivable), ncol, len(counts)))


if __name__ == '__main__':
    master = os.path.join(BASE, 'data', 'tps_per_model.csv')
    evo = os.path.join(BASE, 'data', 'build_evolution.csv')
    out = os.path.join(BASE, 'output', 'zoo_tps_over_time.xlsx')
    rows = load_master(master)
    n = attach_orig(rows, evo)
    print('orig (~b1626) t/s attached for %d models' % n, file=sys.stderr)
    build(rows, out)

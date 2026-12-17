#!/usr/bin/env python3
"""scoring.py — programmatic quality scoring (0-10) for the 3 rebench prompts.

Updated 2026-12-16 criteria (supersedes the 4 structural html_checks of
rebench-418fe97b; those are still recorded by the driver for continuity).

html_profiles (rubric keywords: complete, responsive, hover, 3 cards,
  circular avatar, flexbox, valid HTML):
    1.5  has <!DOCTYPE and closes </html> (not truncated)
    1.0  HTML tag balance OK (stdlib HTMLParser)
    0.5  braces balanced inside <style>/<script>
    1.5  >=3 card containers (class attributes containing 'card')
    1.0  flexbox used (display:flex)
    1.0  circular avatar (border-radius:50%)
    1.0  hover effects (:hover)
    1.0  responsive (@media query)
    0.5  heading + paragraph structure
    not-html-at-all -> 0.5 flat

python_code (rubric: process_grades, correct logic, type hints, docstring,
  summary dict keys, test example):
    0.5  contains extractable Python
    2.0  ast.parse succeeds
    2.0  defines process_grades
    1.5  summary dict keys avg_score/top_student/bottom_student present
    1.0  type annotations on the function
    1.0  docstring on the function
    1.0  example usage / __main__ guard
    1.0  RUNS CORRECTLY in a subprocess harness (avg/top/bottom verified)
    not-python-at-all -> 0.5 flat

iambic_pentameter (rubric: exactly 6 lines, 10 syllables, meter, evocative,
  no commentary). Stress pattern is NOT auto-validated (no pronouncing dict
  on this box) — syllable count is the documented meter proxy:
    2.0  exactly 6 non-blank lines
    1.0  no commentary preamble
    3.0  syllables per line: each line 9-11 -> full, graded down per errant line
    1.0  poem ends with punctuation (not cut off)
    1.5  storm/sea/lighthouse imagery keywords
    1.0  total scope sane (<= 12 non-blank lines; rambles penalized)
    0.5  mostly alphabetic words (not markup/code)

Run `python3 scoring.py --selftest` to execute the built-in sanity checks.
"""
import ast
import json
import re
import subprocess
import sys
from html.parser import HTMLParser


# ---------------------------------------------------------------- html ----
_VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link',
         'meta', 'param', 'source', 'track', 'wbr'}


class _Balance(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.errors = 0

    def handle_starttag(self, tag, attrs):
        if tag not in _VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        elif tag in self.stack:
            while self.stack and self.stack[-1] != tag:
                self.stack.pop()
            if self.stack:
                self.stack.pop()
        else:
            self.errors += 1


def score_html_profiles(text):
    c = text or ''
    low = c.lower()
    checks = {}
    if '<html' not in low and '<!doctype' not in low and '<div' not in low:
        return {'score': 0.5, 'checks': {'not_html': True}}
    checks['doctype_and_close'] = ('<!doctype' in low[:200]) and ('</html>' in low)
    p = _Balance()
    try:
        p.feed(c)
    except Exception:
        pass
    checks['tag_balance'] = (p.errors == 0 and len(p.stack) <= 1)
    style = ' '.join(re.findall(r'<style[^>]*>(.*?)</style>', c, re.S | re.I))
    script = ' '.join(re.findall(r'<script[^>]*>(.*?)</script>', c, re.S | re.I))
    css_js = style + '\n' + script
    checks['braces_balanced'] = (css_js.count('{') == css_js.count('}'))
    cards = len(re.findall(r'class="[^"]*\bcard\b', c, re.I))
    checks['three_cards'] = cards >= 3
    checks['flexbox'] = re.search(r'display\s*:\s*flex', low) is not None
    checks['circular_avatar'] = re.search(r'border-radius\s*:\s*50%', low) is not None
    checks['hover'] = ':hover' in low
    checks['responsive_media'] = '@media' in low
    checks['heading_and_para'] = bool(re.search(r'<h[1-4][^>]*>', low)) and '<p' in low
    weights = {'doctype_and_close': 1.5, 'tag_balance': 1.0, 'braces_balanced': 0.5,
               'three_cards': 1.5, 'flexbox': 1.0, 'circular_avatar': 1.0,
               'hover': 1.0, 'responsive_media': 1.0, 'heading_and_para': 0.5}
    score = round(sum(w for k, w in weights.items() if checks.get(k)), 1)
    return {'score': score, 'checks': checks, 'card_classes_found': cards}


# ---------------------------------------------------------------- python ---
_CODE_FENCE = re.compile(r'```(?:python|py)?\s*\n(.*?)```', re.S)
_CODE_FENCE_UNCLOSED = re.compile(r'```(?:python|py)?\s*\n(.*)$', re.S)


def _extract_python(text):
    m = _CODE_FENCE.search(text or '')
    if m:
        return m.group(1)
    m = _CODE_FENCE_UNCLOSED.search(text or '')  # prose + unterminated fence
    code = m.group(1) if m else (text or '')
    return code[:150000]  # bound garbage blobs before ast.parse (MemoryError trap)


def _exec_harness(code):
    """Run process_grades on sample data in a subprocess; verify results."""
    harness = code + r'''

def _h():
    data = [{'name': 'Ada', 'score': 90}, {'name': 'Bo', 'score': 70},
            {'name': 'Cy', 'score': 80}]
    r = process_grades(data)
    assert isinstance(r, dict), 'not a dict'
    assert abs(r['avg_score'] - 80.0) < 1e-6, 'avg wrong: %r' % r.get('avg_score')
    assert str(r['top_student']).lower().startswith('ada'), 'top wrong'
    assert str(r['bottom_student']).lower().startswith('bo'), 'bottom wrong'
    print('SCORE_OK')
_h()
'''
    try:
        r = subprocess.run(['/usr/bin/python3.10', '-c', harness],
                           capture_output=True, text=True, timeout=15)
        return 'SCORE_OK' in (r.stdout or '')
    except Exception:
        return False


def score_python_code(text):
    code = _extract_python(text)
    checks = {'has_code': len(code.strip()) > 40}
    if not checks['has_code']:
        return {'score': 0.5, 'checks': checks}
    try:
        tree = ast.parse(code)
        checks['parses'] = True
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        checks['parses'] = False
        return {'score': 2.5, 'checks': checks}
    fn = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == 'process_grades':
            fn = node
            break
    checks['defines_function'] = fn is not None
    checks['summary_keys'] = all(k in code for k in ('avg_score', 'top_student', 'bottom_student'))
    checks['type_hints'] = bool(fn and (fn.returns is not None or
                                        any(a.annotation for a in fn.args.args)))
    checks['docstring'] = bool(fn and ast.get_docstring(fn))
    checks['example_usage'] = ('__main__' in code) or bool(
        re.search(r'print\s*\(.*process_grades\s*\(', code))
    checks['runs_correct'] = bool(fn) and _exec_harness(code)
    weights = {'has_code': 0.5, 'parses': 2.0, 'defines_function': 2.0,
               'summary_keys': 1.5, 'type_hints': 1.0, 'docstring': 1.0,
               'example_usage': 1.0, 'runs_correct': 1.0}
    score = round(sum(w for k, w in weights.items() if checks.get(k)), 1)
    return {'score': score, 'checks': checks}


# ---------------------------------------------------------------- poetry ---
_VOWELS = re.compile(r'[aeiouy]+')
_IMAGERY = {'storm', 'sea', 'wave', 'waves', 'wind', 'night', 'light', 'lamp',
            'tower', 'rock', 'rocks', 'gale', 'rain', 'thunder', 'beam',
            'keeper', 'watch', 'dark', 'foam', 'spray', 'cloud', 'clouds',
            'ocean', 'shore', 'lighthouse', 'fog', 'cold', 'sky', 'lightning'}


def syllables(word):
    w = re.sub(r'[^a-z]', '', word.lower())
    if not w:
        return 0
    n = len(_VOWELS.findall(w))
    if w.endswith('e') and n > 1 and not w.endswith(('le', 'ee', 'ye', 'oe')):
        n -= 1
    return max(n, 1)


def score_iambic_pentameter(text):
    raw = (text or '').strip()
    raw = re.sub(r'^```[a-z]*\n|```$', '', raw, flags=re.M).strip()
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    checks = {}
    if len(lines) < 3:
        return {'score': 0.5, 'checks': {'not_a_poem': True}}
    checks['six_lines'] = len(lines) == 6
    first = lines[0].lower()
    checks['no_preamble'] = not (first.endswith(':') or
                                 first.split(' ')[0] in ('here', 'sure', 'certainly', 'of', 'below'))
    per_line = [sum(syllables(w) for w in l.split()) for l in lines[:6]]
    good = sum(1 for s in per_line if 9 <= s <= 11)
    meter_pts = round(3.0 * good / max(len(per_line), 1), 2)
    end_ok = lines[-1].rstrip().endswith(('.', '!', '?', ',', ';', ':'))
    checks['ends_punctuated'] = end_ok
    words = set(re.findall(r'[a-z]+', raw.lower()))
    img_hits = len(words & _IMAGERY)
    checks['imagery_hits'] = img_hits
    checks['imagery'] = img_hits >= 3
    checks['scope_sane'] = len(lines) <= 12
    alpha = sum(1 for w in raw.split() if re.search(r'[a-zA-Z]', w))
    checks['mostly_words'] = alpha >= max(len(raw.split()) - 8, 1)
    score = (2.0 if checks['six_lines'] else (1.0 if len(lines) in (5, 7) else 0.0))
    score += 1.0 if checks['no_preamble'] else 0.0
    score += meter_pts
    score += 1.0 if checks['ends_punctuated'] else 0.0
    score += 1.5 if checks['imagery'] else (0.75 if img_hits == 2 else 0.0)
    score += 1.0 if checks['scope_sane'] else 0.0
    score += 0.5 if checks['mostly_words'] else 0.0
    return {'score': round(min(score, 10.0), 1), 'checks': checks,
            'syllables_per_line': per_line, 'n_lines': len(lines)}


SCORERS = {'html_profiles': score_html_profiles,
           'python_code': score_python_code,
           'iambic_pentameter': score_iambic_pentameter}


def score_prompt(prompt_id, content):
    fn = SCORERS.get(prompt_id)
    if fn is None:
        return {'score': None, 'checks': {'no_scorer': True}}
    return fn(content)


# ---------------------------------------------------------------- selftest -
_GOOD_HTML = '''<!DOCTYPE html><html><head><style>
.cards { display: flex; gap: 1rem; }
.card { border: 1px solid #ccc; }
.card:hover { transform: scale(1.02); }
.avatar { border-radius: 50%; }
@media (max-width: 600px) { .cards { flex-direction: column; } }
</style></head><body>
<div class="cards">
<div class="card"><img class="avatar"><h2>Ada</h2><p>Eng</p><p>bio1</p></div>
<div class="card"><img class="avatar"><h2>Bo</h2><p>Dev</p><p>bio2</p></div>
<div class="card"><img class="avatar"><h2>Cy</h2><p>Ops</p><p>bio3</p></div>
</div></body></html>'''

_GOOD_PY = '''def process_grades(grades: list[dict]) -> dict:
    """Summarize grade stats for a class."""
    scores = [(g["name"], g["score"]) for g in grades]
    avg = sum(s for _, s in scores) / len(scores)
    top = max(scores, key=lambda t: t[1])
    bot = min(scores, key=lambda t: t[1])
    return {"avg_score": avg, "top_student": top[0], "bottom_student": bot[0]}

if __name__ == "__main__":
    print(process_grades([{"name": "Ada", "score": 90}]))
'''

_BAD_PY = ('def process_grades(grades):\n'
           '    return {"avg_score": 0, "top_student": "z", "bottom_student": "g"}\n')

_GOOD_POEM = '''The keeper climbs the spiral stair each night,
To trim the lamp and brace against the gale,
While thunder splits the clouds with jagged light,
And waves assault the rocks with freezing hail.
He scans the dark for ships that lose their way,
And keeps the turning beam alive till day.'''


def _selftest():
    h = score_html_profiles(_GOOD_HTML)
    assert h['score'] >= 8.5, h
    assert score_html_profiles('here is your page: sorry, no html')['score'] <= 2.0
    truncated = score_html_profiles('<!DOCTYPE html><html><body><div class="card">')
    assert truncated['score'] < h['score'], truncated
    p = score_python_code(_GOOD_PY)
    assert p['checks']['runs_correct'], p
    assert p['score'] >= 9.0, p
    bad = score_python_code(_BAD_PY)
    assert bad['score'] < p['score'] and not bad['checks']['runs_correct'], bad
    assert score_python_code('not code at all')['score'] <= 1.0
    m = score_iambic_pentameter(_GOOD_POEM)
    assert m['score'] >= 8.0, m
    assert m['n_lines'] == 6
    ramble = score_iambic_pentameter(_GOOD_POEM + '\n' + _GOOD_POEM)
    assert ramble['score'] < m['score'], ramble
    assert score_iambic_pentameter('data then more data')['score'] <= 2.0
    print('selftest OK: html=%s py=%s poem=%s ramble=%s' % (
        h['score'], p['score'], m['score'], ramble['score']))


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        _selftest()
    else:
        print(json.dumps(score_prompt(sys.argv[1], sys.stdin.read()), indent=1))

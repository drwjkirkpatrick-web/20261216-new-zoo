#!/usr/bin/env python3
"""Zoo re-bench on llama.cpp e2dd959d (~build 3030): 3 timed prompts
(html_profiles, python_code, iambic_pentameter) x all zoo models.

Changes vs rebench-418fe97b (user directives 2026-12-16):
- Speculative decoding per manifest entry: draft-mtp (embedded nextn head, or
  separate MTP draft file) where supported, ngram-mod everywhere else
  (n-match 24 / n-min 48 / n-max 64, zero VRAM). Sampling stays greedy, and
  spec decoding is lossless vs the target distribution, so content and
  quality columns stay comparable with prior cycles; t/s deltas that mix
  build changes with spec gains are flagged via the per-model `spec` column.
- Streaming requests with a per-prompt wall-clock cap (REBENCH_CAP_S,
  default 900 s). A non-stopping model's t/s is fully measurable from a
  partial stream: at the cap the request is aborted, tokens are counted from
  the SSE deltas, and finish='capped'. On a natural finish the authoritative
  usage.completion_tokens is used (stream_options include_usage).
- Programmatic quality scoring per prompt (scoring.py, 0-10) recorded next
  to the legacy 4-check html_checks.
- Rambler clamp: the 8 models that burned 76% of the previous sweep's
  generation time on finish=length are clamped to max_tokens 8192 in the
  manifest (recorded per-entry as clamp_reason).

Usage: /usr/bin/python3.10 run_rebench.py [--only <alias>] [--list]
Resumable: skips models whose results/<alias>.json already has all 3 prompts.
Every prompt appends a record to ~/projects/jetson-model-zoo/metrics.jsonl.
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
ZOO = os.path.expanduser('~/projects/jetson-model-zoo')
MANIFEST = os.path.join(BASE, 'manifest.json')
RESULTS = os.path.join(BASE, os.environ.get('REBENCH_RESULTS_DIR', 'results'))
os.makedirs(RESULTS, exist_ok=True)
SERVER = os.path.expanduser(os.environ.get('REBENCH_SERVER', '~/llama.cpp/build/bin/llama-server'))
METRICS = os.path.join(ZOO, 'metrics.jsonl')
PORT = 8090
PROMPT_IDS = os.environ.get(
    'REBENCH_PROMPTS', 'html_profiles,python_code,iambic_pentameter').split(',')
SAMPLING = {'temperature': 0.0, 'top_k': 20, 'top_p': 0.9, 'repeat_penalty': 1.1}
LOAD_TIMEOUT = 600
CAP_S = int(os.environ.get('REBENCH_CAP_S', '900'))   # per-prompt wall clock
STALL_S = int(os.environ.get('REBENCH_STALL_S', '240'))  # max gap between deltas
BUILD_COMMIT = 'e2dd959d'
BUILD_NUM = os.environ.get('REBENCH_BUILD_NUM', '3030')
BUILD_TAG = 'llama.cpp %s (build %s)' % (BUILD_COMMIT, BUILD_NUM)
RUN_TAG = 'zoo-rebench-20261216-new-zoo'

sys.path.insert(0, BASE)
from scoring import score_prompt  # noqa: E402

prompts = [p for p in json.load(open(os.path.join(ZOO, 'test_prompts.json')))['prompts']
           if p['id'] in PROMPT_IDS]

SPEC_NGRAM = ['--spec-type', 'ngram-mod',
              '--spec-ngram-mod-n-match', '24',
              '--spec-ngram-mod-n-min', '48',
              '--spec-ngram-mod-n-max', '64']


def spec_argv(spec):
    if not spec:
        return []
    t = spec.get('type')
    if t == 'draft-mtp':
        a = []
        if spec.get('draft'):
            a += ['-md', os.path.expanduser(spec['draft'])]
        a += ['--spec-type', 'draft-mtp',
              '--spec-draft-n-max', '4', '--spec-draft-p-min', '0.8']
        return a
    if t == 'ngram-mod':
        return list(SPEC_NGRAM)
    raise ValueError('unknown spec type %r' % t)


def spec_attempts(entry):
    """Fallback chain: manifest spec -> ngram-mod -> bare.
    REBENCH_SPEC=off forces bare-only (A/B retest path)."""
    if os.environ.get('REBENCH_SPEC') == 'off':
        return [None]
    plan = []
    want = entry.get('spec')
    if want:
        plan.append(want)
    if not want or want.get('type') != 'ngram-mod':
        plan.append({'type': 'ngram-mod'})
    plan.append(None)
    return plan


def http_get(path, timeout=10):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def http_chat_stream(payload, cap_s, stall_s):
    """POST /v1/chat/completions with stream=True; count tokens from SSE deltas.
    Aborts at cap_s (finish='capped') or a stall_s gap (finish='stalled').
    Returns (content, reasoning_chars, tokens, prompt_tokens, finish, wall_s, error).
    """
    payload = dict(payload)
    payload['stream'] = True
    payload['stream_options'] = {'include_usage': True}
    req = urllib.request.Request(
        'http://127.0.0.1:%d/v1/chat/completions' % PORT,
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'})
    last_err = None
    for attempt in range(6):  # 503 retry: slot may still be releasing a prior request
        try:
            r = urllib.request.urlopen(req, timeout=stall_s)
            break
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 503 and attempt < 5:
                time.sleep(6)
                continue
            raise
    else:
        raise last_err
    t0 = time.time()
    content = []
    reasoning_chars = 0
    delta_tokens = 0
    usage = {}
    finish = None
    error = None
    try:
        while True:
            try:
                line = r.readline()
            except socket.timeout:
                finish = 'stalled'
                error = 'no SSE delta for %ds' % stall_s
                break
            if not line:
                break
            line = line.strip()
            if not line.startswith(b'data:'):
                continue
            data = line[5:].strip()
            if data == b'[DONE]':
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            ch = (chunk.get('choices') or [{}])[0]
            delta = ch.get('delta') or {}
            piece = delta.get('content') or ''
            rsn = delta.get('reasoning_content') or ''
            if piece or rsn:
                delta_tokens += 1  # llama.cpp sends exactly one token per SSE delta
                if piece:
                    content.append(piece)
                reasoning_chars += len(rsn)
            if ch.get('finish_reason'):
                finish = ch['finish_reason']
            if chunk.get('usage'):
                usage = chunk['usage']
            if time.time() - t0 > cap_s:
                finish = 'capped'
                break
    finally:
        try:
            r.close()
        except Exception:
            pass
    wall = time.time() - t0
    if finish == 'capped':
        time.sleep(3)  # let the server notice the disconnect and free the slot
    tokens = usage.get('completion_tokens') or (delta_tokens if delta_tokens else None)
    return ''.join(content), reasoning_chars, tokens, usage.get('prompt_tokens'), finish, wall, error


def drop_caches():
    subprocess.run(['sudo', 'tee', '/proc/sys/vm/drop_caches'], input=b'3\n',
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def memavail_mb():
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'):
            return int(line.split()[1]) // 1024
    return 0


def wait_health(deadline_s, proc=None):
    t0 = time.time()
    while time.time() - t0 < deadline_s:
        if proc is not None and proc.poll() is not None:
            return False  # server process exited (hard load error)
        try:
            http_get('/health', timeout=5)
            return True
        except Exception:
            time.sleep(3)
    return False


def kill_server(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        pass
    try:
        proc.wait(timeout=25)
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass


def wait_gpu_release(min_s=15, max_s=120):
    """Unified-memory GPU release lags process death. Wait until MemAvailable
    stops growing so the next model starts on a clean GPU."""
    time.sleep(min_s)
    last = memavail_mb()
    stable = 0
    t0 = time.time()
    while time.time() - t0 < (max_s - min_s):
        time.sleep(5)
        now = memavail_mb()
        if now <= last + 8:
            stable += 1
            if stable >= 2:
                return
        else:
            stable = 0
        last = now


def is_complete(rec):
    ids = set(p.get('id') for p in rec.get('prompts', []))
    return all(i in ids for i in PROMPT_IDS)


def append_metrics(alias, entry, pr, spec_used):
    m = {'ts': time.strftime('%Y-%m-%dT%H:%M:%S'), 'run': RUN_TAG, 'build': BUILD_TAG,
         'model': alias, 'prompt_id': pr.get('id'), 'category': pr.get('category'),
         'ctx': entry['ctx'], 'kv': entry['kv'], 'sampling': SAMPLING,
         'spec': (spec_used or {}).get('type') if spec_used else None,
         'max_tokens': entry['max_tokens'], 'tokens': pr.get('tokens'),
         'elapsed': pr.get('wall_s'), 'tps': pr.get('gen_tps'),
         'finish': pr.get('finish_reason'), 'quality': pr.get('quality_score'),
         'error': pr.get('error')}
    with open(METRICS, 'a') as f:
        f.write(json.dumps(m) + '\n')


def launch_once(argv, logf, env, alias):
    unit = 'rebench-' + ''.join(c if c.isalnum() else '-' for c in alias)
    systemd_argv = ['systemd-run', '--user', '--scope', '--unit=%s' % unit] + argv
    return subprocess.Popen(systemd_argv, env=env, stdout=logf,
                            stderr=subprocess.STDOUT, start_new_session=True)


def run_model(entry):
    alias = entry['alias']
    out_path = os.path.join(RESULTS, alias + '.json')
    if os.path.exists(out_path):
        try:
            if is_complete(json.load(open(out_path))):
                print('[skip] %s (already done)' % alias, flush=True)
                return
        except Exception:
            pass
    rec = {'model': alias, 'file': entry['file'], 'ctx': entry['ctx'],
           'kv': entry['kv'], 'max_tokens': entry['max_tokens'], 'build': BUILD_TAG,
           'spec_plan': [(s or {}).get('type') or 'bare' for s in spec_attempts(entry)],
           'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'prompts': []}
    log_path = '/tmp/rebench_%s.log' % alias
    env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': os.path.expanduser('~'),
           'XDG_RUNTIME_DIR': '/run/user/%d' % os.getuid(),
           'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/run/user/%d/bus' % os.getuid(),
           'GGML_CUDA_ENABLE_UNIFIED_MEMORY': '1', 'GGML_CUDA_NO_PINNED': '1'}
    base_argv = [SERVER, '-m', os.path.expanduser(entry['file']),
                 '--alias', alias, '--host', '127.0.0.1', '--port', str(PORT),
                 '-ngl', '999', '--fit', 'off', '-c', str(entry['ctx']),
                 '-fa', 'on', '-t', '6', '-np', '1']
    if entry['kv'] != 'f16':
        base_argv += ['-ctk', entry['kv'], '-ctv', entry['kv']]
    if entry.get('jinja'):
        base_argv.append('--jinja')

    proc = None
    spec_used = None
    healthy = False
    spec_fails = []
    for spec in spec_attempts(entry):
        argv = base_argv + spec_argv(spec)
        logf = open(log_path, 'w')
        proc = launch_once(argv, logf, env, alias)
        if wait_health(LOAD_TIMEOUT, proc):
            spec_used = spec
            healthy = True
            logf.close()  # server keeps its inherited fd; parent copy unneeded
            break
        spec_fails.append({'spec': (spec or {}).get('type') or 'bare',
                           'how': ('exited' if proc.poll() is not None else 'timeout')})
        print('[%s] spec=%s failed to load -> %s' % (
            alias, spec_fails[-1]['spec'],
            ('ngram-mod fallback' if len(spec_fails) < len(spec_attempts(entry)) - 1 else 'bare')),
            flush=True)
        kill_server(proc)
        logf.close()
        logf = None
        wait_gpu_release(10, 60)
    if not healthy:
        rec['error'] = 'server failed to load on all spec attempts'
        rec['spec_failures'] = spec_fails
        rec['log_tail'] = open(log_path).read()[-2000:]
        with open(out_path, 'w') as f:
            json.dump(rec, f, indent=1)
        print('[%s] LOAD FAILED (all attempts)' % alias, flush=True)
        return
    rec['spec_used'] = (spec_used or {}).get('type') if spec_used else 'bare'
    rec['spec_failures'] = spec_fails
    try:
        time.sleep(2)
        rec['alloc_failures'] = open(log_path).read().count('failed to allocate')
        try:
            props = http_get('/props', timeout=10)
            rec['n_ctx_served'] = (props.get('default_generation_settings') or {}).get('n_ctx')
        except Exception:
            pass
        for p in prompts:
            payload = {'model': alias,
                       'messages': [{'role': 'user', 'content': p['prompt']}],
                       'max_tokens': entry['max_tokens']}
            payload.update(SAMPLING)
            pr = {'id': p['id'], 'category': p['category'],
                  'max_tokens': entry['max_tokens']}
            try:
                content, rchars, tokens, ptok, finish, wall, serr = http_chat_stream(
                    payload, CAP_S, STALL_S)
                pr['finish_reason'] = finish
                pr['content'] = content
                pr['reasoning_chars'] = rchars
                pr['tokens'] = tokens
                pr['prompt_tokens'] = ptok
                pr['chars'] = len(content)
                pr['wall_s'] = round(wall, 1)
                if tokens and wall > 0:
                    pr['gen_tps'] = round(tokens / wall, 2)
                if serr:
                    pr['error'] = serr
                q = score_prompt(p['id'], content)
                pr['quality_score'] = q['score']
                pr['quality_checks'] = q['checks']
                if p['category'] == 'html':
                    c = content
                    pr['html_checks'] = {  # legacy 4-check set, kept for continuity
                        'doctype': '<!DOCTYPE' in c.upper()[:200],
                        'closes_html': '</html>' in c,
                        'balanced_braces': c.count('{') == c.count('}'),
                        'not_truncated': '</html>' in c[-200:] or '</body>' in c[-200:]}
            except Exception as e:
                pr['error'] = str(e)[:300]
                pr['wall_s'] = None
            rec['prompts'].append(pr)
            with open(out_path, 'w') as f:
                json.dump(rec, f, indent=1)
            append_metrics(alias, entry, pr, spec_used)
            print('[%s] %s fin=%s tok=%s tps=%s q=%s' % (
                alias, p['id'], pr.get('finish_reason'),
                pr.get('tokens'), pr.get('gen_tps'), pr.get('quality_score')), flush=True)
    finally:
        kill_server(proc)
        wait_gpu_release()
        drop_caches()
        rec['ended'] = time.strftime('%Y-%m-%d %H:%M:%S')
        with open(out_path, 'w') as f:
            json.dump(rec, f, indent=1)
    print('[%s] model done' % alias, flush=True)


def main():
    entries = json.load(open(MANIFEST))
    # belt-and-suspenders: demote draft-mtp entries whose draft file is gone
    for e in entries:
        d = (e.get('spec') or {}).get('draft')
        if d and not os.path.exists(os.path.expanduser(d)):
            print('[warn] %s draft missing -> ngram-mod' % e['alias'], flush=True)
            e['spec'] = {'type': 'ngram-mod'}
    args = sys.argv[1:]
    if '--list' in args:
        for e in entries:
            print('%-26s %s ctx=%d kv=%s mt=%d spec=%s' % (
                e['alias'], e['file'], e['ctx'], e['kv'], e['max_tokens'],
                (e.get('spec') or {}).get('type')))
        return
    only = None
    if '--only' in args:
        only = args[args.index('--only') + 1]
    n = 0
    for e in entries:
        if only and e['alias'] != only:
            continue
        path = os.path.expanduser(e['file'])
        if not os.path.exists(path):
            print('[missing] %s -> %s' % (e['alias'], e['file']), flush=True)
            continue
        n += 1
        free = memavail_mb()
        if free < 3000:
            print('[mem-low %dMB] settling 60s' % free, flush=True)
            time.sleep(60)
        print('=== [%d] %s ctx=%d kv=%s mt=%d spec=%s (free %dMB) ===' % (
            n, e['alias'], e['ctx'], e['kv'], e['max_tokens'],
            (e.get('spec') or {}).get('type'), memavail_mb()), flush=True)
        try:
            run_model(e)
        except Exception as ex:
            print('[%s] FATAL %s' % (e['alias'], ex), flush=True)
    print('ALL DONE (%d models this invocation)' % n, flush=True)


if __name__ == '__main__':
    main()

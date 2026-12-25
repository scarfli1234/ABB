#!/usr/bin/env python3
"""Code scanner v2 - idle-aware, incremental, non-bloating.

Gap 1: Idle check (no chat 10min, load < 1)
Gap 2: Incremental via sha256 hash
Gap 3: Per-file summary (overwrite) + append-only changelog
Gap 4: Output only to docs/code_map/
"""
import os, re, json, time, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, 'docs', 'code_map')
STATE_FILE = os.path.join(OUT_DIR, 'state.json')
CHANGELOG = os.path.join(OUT_DIR, 'changelog.log')
SCAN_LOG = os.path.join(OUT_DIR, 'scan.log')

SKIP_DIRS = {'snapshots', 'data', 'memory', '__pycache__', '.git',
             'node_modules', '.venv', 'uploads', 'code_notes', 'docs',
             'versions', 'logs', 'tmp', 'backup', 'backups'}
# 只扫源码目录（顶层文件 + 这些目录），防止 versions/ 之类快照目录把 state 撑爆
SCAN_TOPS = {'aoa', 'watchdog', 'scripts'}
SKIP_EXT = {'.pyc', '.pyo', '.so', '.o', '.a', '.jpg', '.png', '.gif',
            '.ico', '.woff', '.woff2', '.ttf', '.eot', '.mp3', '.mp4',
            '.zip', '.tar', '.gz', '.db', '.sqlite'}


def log(msg):
    line = time.strftime('%Y-%m-%d %H:%M:%S') + '  ' + msg
    print(line)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(SCAN_LOG, 'a') as f:
        f.write(line + '\n')


def append_changelog(entry):
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(CHANGELOG, 'a') as f:
        f.write(entry + '\n')


def is_idle():
    """Check: no chat in 10 min AND system load < 1."""
    # 1. Check chat activity
    chat_log = os.path.join(ROOT, 'data', 'chat_history.json')
    if os.path.exists(chat_log):
        age = time.time() - os.path.getmtime(chat_log)
        if age < 600:
            return False, 'chat activity %.0fs ago' % age
    # 2. Check system load
    try:
        load1 = os.getloadavg()[0]
        if load1 >= 1.0:
            return False, 'load %.2f' % load1
    except OSError:
        pass
    return True, 'idle'


def file_hash(fp):
    h = hashlib.sha256()
    with open(fp, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            h.update(chunk)
    return h.hexdigest()


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {}


def save_state(state):
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, ensure_ascii=False, indent=1)


def scan_file(fp):
    """Extract comments, functions, classes, imports, markers."""
    with open(fp, 'r', errors='replace') as f:
        lines = f.readlines()
    info = {'lines': len(lines), 'size': os.path.getsize(fp),
            'comments': [], 'functions': [], 'classes': [],
            'imports': [], 'markers': []}
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith('#') and len(s) > 3:
            info['comments'].append({'line': i, 'text': s[:200]})
        elif s.startswith('"""') or s.startswith("'''"):
            info['comments'].append({'line': i, 'text': s[:200]})
        m = re.match(r'^(\s*)(?:async\s+)?def\s+(\w+)', line)
        if m:
            info['functions'].append({'line': i, 'name': m.group(2)})
        m = re.match(r'^(\s*)class\s+(\w+)', line)
        if m:
            info['classes'].append({'line': i, 'name': m.group(2)})
        if re.match(r'^(import|from)\s+', line):
            info['imports'].append({'line': i, 'text': s[:150]})
        if re.search(r'(TODO|FIXME|HACK|XXX|NOTE|WARN)', line):
            info['markers'].append({'line': i, 'text': s[:200]})
    return info


def run(force=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    # --- Gap 1: idle check ---
    if not force:
        idle, reason = is_idle()
        if not idle:
            log('SKIP: not idle (%s)' % reason)
            return {'skipped': True, 'reason': reason}
        log('IDLE: %s' % reason)
    else:
        log('FORCE: skipping idle check')
    # --- Gap 2: incremental ---
    state = load_state()
    new_state = {}
    changed = []
    unchanged = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        at_root = os.path.abspath(dirpath) == os.path.abspath(ROOT)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and (not at_root or d in SCAN_TOPS)]
        for fn in sorted(filenames):
            ext = os.path.splitext(fn)[1].lower()
            if ext in SKIP_EXT:
                continue
            fp = os.path.join(dirpath, fn)
            rel = os.path.relpath(fp, ROOT)
            try:
                sz = os.path.getsize(fp)
                if sz > 500000:
                    continue
                h = file_hash(fp)
            except Exception:
                continue
            prev = state.get(rel, {})
            if prev.get('hash') == h:
                new_state[rel] = prev
                unchanged += 1
                continue
            # File changed or new
            info = scan_file(fp)
            info['hash'] = h
            info['scanned_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
            new_state[rel] = info
            changed.append(rel)
    # --- Gap 3: save state (overwrite) + changelog (append) ---
    save_state(new_state)
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    for rel in changed:
        info = new_state[rel]
        funcs = len(info.get('functions', []))
        cls = len(info.get('classes', []))
        lines = info.get('lines', 0)
        h = info.get('hash', '')[:12]
        append_changelog('%s\t%s\tlines=%d funcs=%d classes=%d hash=%s' % (now, rel, lines, funcs, cls, h))
    log('DONE: %d changed, %d unchanged, total=%d' % (len(changed), unchanged, len(new_state)))
    return {'changed': len(changed), 'unchanged': unchanged, 'total': len(new_state)}


if __name__ == '__main__':
    import sys
    force = '--force' in sys.argv
    result = run(force=force)
    if result.get('skipped'):
        print('Result: SKIPPED (%s)' % result['reason'])
    else:
        print('Result: %d changed, %d unchanged' % (result['changed'], result['unchanged']))

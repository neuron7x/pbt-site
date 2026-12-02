#!/usr/bin/env python3
"""Детермінований візуальний регрес: tests/states.yaml × в'юпорти → PNG → порівняння з tests/visual-baseline/.

  gate     --out DIR [--inject X]   два незалежні знімання (sha256 кожного кадру мусить збігтися) + порівняння з еталоном
  capture  --out DIR                одне знімання з manifest.json (так генерується еталон у visual-baseline.yml)
  compare  --candidate DIR          лише порівняння готових кадрів з еталоном
  guard    --base SHA               еталон у діапазоні base..HEAD змінюють лише коміти з міткою [baseline]

Кадр проходить, якщо SSIM (яскравість, вікно 7×7) ≥ SSIM_MIN і частка пікселів з різницею каналу > PIXEL_DELTA
≤ CHANGED_MAX. Коди виходу: 0 — зелене; 1 — гейт червоний (недетермінізм або регрес); 2 — помилка стенду/еталону.
Негативний контроль (CI): --inject shift2px і --inject color мусять дати саме 1.
"""
import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_harness as qh  # noqa: E402

ROOT = qh.ROOT
BASELINE = ROOT / 'tests' / 'visual-baseline'
SSIM_MIN = 0.995
PIXEL_DELTA = 16
CHANGED_MAX = 0.001
MARK = '[baseline]'


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def capture(out, inject=None):
    from playwright.sync_api import sync_playwright
    spec = qh.load_states()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    frames = {}
    with qh.serve() as base, sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--font-render-hinting=none', '--disable-skia-runtime-opts',
                                           '--force-color-profile=srgb', '--disable-gpu'])
        try:
            for state, vp in qh.matrix(spec):
                ctx, page = qh.new_page(browser, spec, vp, base, reduced=True, inject=inject)
                try:
                    qh.apply_state(page, spec, state, base)
                    raw = qh.screenshot(page)
                finally:
                    ctx.close()
                name = f"{state['id']}-{vp['name']}.png"
                (out / name).write_bytes(raw)
                frames[name] = hashlib.sha256(raw).hexdigest()
            version = browser.version
        finally:
            browser.close()
    manifest = {'frames': frames, 'chromium': version, 'python': platform.python_version(),
                'states_sha256': sha256(qh.STATES), 'inject': inject,
                'source_commit': _git('rev-parse', 'HEAD')}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return manifest


def _git(*args):
    try:
        return subprocess.run(['git', *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _luma(img):
    a = np.asarray(img.convert('RGB'), dtype=np.float64)
    return a @ np.array([0.299, 0.587, 0.114])


def _box(x, k):
    """Середнє у вікні k×k (лише повні вікна) через інтегральне зображення."""
    c = np.pad(x, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def ssim(a, b, k=7):
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    ma, mb = _box(a, k), _box(b, k)
    va, vb = _box(a * a, k) - ma * ma, _box(b * b, k) - mb * mb
    cov = _box(a * b, k) - ma * mb
    s = ((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2))
    return float(s.mean())


def compare_pair(base_png, cand_png, diff_png=None):
    a, b = Image.open(base_png).convert('RGB'), Image.open(cand_png).convert('RGB')
    if a.size != b.size:
        return {'ok': False, 'reason': f'size {a.size} != {b.size}'}
    x, y = np.asarray(a, dtype=np.int16), np.asarray(b, dtype=np.int16)
    changed = np.abs(x - y).max(axis=2) > PIXEL_DELTA
    ratio = float(changed.mean())
    s = 1.0 if not changed.any() and np.array_equal(x, y) else ssim(_luma(a), _luma(b))
    ok = s >= SSIM_MIN and ratio <= CHANGED_MAX
    if diff_png is not None and not np.array_equal(x, y):
        vis = (np.asarray(b, dtype=np.float64) * 0.35).astype(np.uint8)
        vis[changed] = [255, 0, 80]
        Image.fromarray(np.concatenate([np.asarray(a), np.asarray(b), vis], axis=1)).save(diff_png)
    return {'ok': ok, 'ssim': round(s, 6), 'changed_ratio': round(ratio, 6)}


def compare(candidate, diff_dir, baseline=BASELINE):
    """Кожен кадр еталону має свій кадр-кандидат і навпаки; sha256 еталону звіряється з його manifest.json."""
    candidate, diff_dir = Path(candidate), Path(diff_dir)
    diff_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((baseline / 'manifest.json').read_text(encoding='utf-8'))
    for name, digest in manifest['frames'].items():
        if sha256(baseline / name) != digest:
            raise RuntimeError(f'baseline {name}: sha256 differs from manifest')
    if manifest['states_sha256'] != sha256(qh.STATES):
        raise RuntimeError('tests/states.yaml changed since baseline: regenerate it with a [baseline] commit')
    want = set(manifest['frames'])
    have = {p.name for p in candidate.glob('*.png')}
    if want != have:
        raise RuntimeError(f'frame sets differ: missing {sorted(want - have)}, extra {sorted(have - want)}')
    results = {n: compare_pair(baseline / n, candidate / n, diff_dir / n) for n in sorted(want)}
    return results


def determinism(a, b):
    ma = json.loads((Path(a) / 'manifest.json').read_text())['frames']
    mb = json.loads((Path(b) / 'manifest.json').read_text())['frames']
    return {n: ma[n] == mb.get(n) for n in sorted(ma)}


def guard(base):
    """Коміти base..HEAD, що чіпають еталон, мусять мати [baseline] у темі й не чіпати нічого поза еталоном."""
    bad = []
    revs = _git('rev-list', '--reverse', f'{base}..HEAD')
    for sha in (revs or '').split():
        files = _git('diff-tree', '--no-commit-id', '--name-only', '-r', '--root', sha).split()
        subject = _git('log', '-1', '--format=%s', sha)
        touches = [f for f in files if f.startswith('tests/visual-baseline/')]
        if touches and MARK not in subject:
            bad.append(f'{sha[:12]}: changes baseline without {MARK}: {subject}')
        if MARK in subject and len(touches) != len(files):
            bad.append(f'{sha[:12]}: {MARK} commit touches non-baseline files: {sorted(set(files) - set(touches))}')
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('gate')
    g.add_argument('--out', default='artifacts/visual')
    g.add_argument('--inject', choices=sorted(qh.INJECT))
    c = sub.add_parser('capture')
    c.add_argument('--out', required=True)
    c.add_argument('--inject', choices=sorted(qh.INJECT))
    m = sub.add_parser('compare')
    m.add_argument('--candidate', required=True)
    m.add_argument('--diff', default='artifacts/visual/diff')
    r = sub.add_parser('guard')
    r.add_argument('--base', required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == 'capture':
            capture(args.out, args.inject)
            return 0
        if args.cmd == 'guard':
            bad = guard(args.base)
            print('\n'.join(bad) or 'baseline guard: ok')
            return 1 if bad else 0
        out = Path(getattr(args, 'out', None) or Path(args.diff).parent)
        report = {}
        red = False
        if args.cmd == 'gate':
            capture(out / 'run-a', args.inject)
            capture(out / 'run-b', args.inject)
            det = determinism(out / 'run-a', out / 'run-b')
            report['determinism'] = det
            unstable = [n for n, same in det.items() if not same]
            if unstable:
                print(f'NONDETERMINISTIC frames (sha256 differ between two runs): {unstable}')
                red = True
            results = compare(out / 'run-a', out / 'diff')
        else:
            results = compare(args.candidate, args.diff)
        report['compare'] = results
        failed = {n: r for n, r in results.items() if not r['ok']}
        for n, r in sorted(results.items()):
            print(f"{'FAIL' if not r['ok'] else 'ok  '} {n} {r}")
        red = red or bool(failed)
        out.mkdir(parents=True, exist_ok=True)
        (out / 'report.json').write_text(json.dumps(report, indent=1, sort_keys=True) + '\n', encoding='utf-8')
        print(f"visual gate: {'RED' if red else 'GREEN'} ({len(failed)} of {len(results)} frames differ)")
        return 1 if red else 0
    except Exception as e:  # noqa: BLE001 — стенд/еталон зламаний: це не «регрес», а окремий код 2
        print(f'visual harness error: {type(e).__name__}: {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
"""Ратчет мутаційного балу Stryker (web/js ядра): бал із mutation.json не нижчий за tests/stryker-baseline.json.

Бал = (Killed + Timeout) / (Killed + Timeout + Survived + NoCoverage) × 100, лише валідні мутанти
(CompileError/RuntimeError/Ignored не рахуються). Перший вимір фіксується вручну комітом baseline;
далі поріг лише росте: --update записує новий бал, якщо він вищий (ніколи нижчий).
Коди виходу: 0 — зелене, 1 — бал упав або baseline не зафіксовано, 2 — звіт непридатний.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / 'tests' / 'stryker-baseline.json'
DETECTED, UNDETECTED = ('Killed', 'Timeout'), ('Survived', 'NoCoverage')


def score(report):
    counts = Counter(m['status'] for f in report['files'].values() for m in f['mutants'])
    valid = sum(counts[s] for s in DETECTED + UNDETECTED)
    if valid == 0:
        raise ValueError('report has no valid mutants')
    return round(100 * sum(counts[s] for s in DETECTED) / valid, 2), dict(sorted(counts.items()))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--report', default='artifacts/mutation-js/mutation.json')
    ap.add_argument('--baseline', default=str(BASELINE))
    ap.add_argument('--update', action='store_true')
    args = ap.parse_args(argv)
    try:
        measured, counts = score(json.loads(Path(args.report).read_text(encoding='utf-8')))
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'stryker ratchet: unusable report: {e}', file=sys.stderr)
        return 2
    base = json.loads(Path(args.baseline).read_text(encoding='utf-8'))
    floor = base.get('score')
    print(f'mutation score {measured} (floor {floor}); {counts}')
    if args.update:
        if floor is None or measured > floor:
            base.update(score=measured, counts=counts)
            Path(args.baseline).write_text(json.dumps(base, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
            print('baseline raised')
        return 0
    if floor is None:
        print('RED: no recorded first measurement in tests/stryker-baseline.json')
        return 1
    if measured + 1e-9 < floor:
        print(f'RED: mutation score fell {floor} → {measured}')
        return 1
    print('stryker ratchet: GREEN')
    return 0


if __name__ == '__main__':
    sys.exit(main())

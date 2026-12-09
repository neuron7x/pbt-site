#!/usr/bin/env python3
"""Статичний (без JS) перелік техніки й матеріалів у web/index.html — з data/catalog.json (аудит 2, D5).

Без JS або коли data.js/site.js не завантажились, у #park і #mats було лише «Каталог тимчасово недоступний», і 32
позиції бачив тільки той, хто виконав скрипт (і краулер теж). Тепер у тих самих місцях (.content-fallback, які
site.js замінює картками) — назви з того самого джерела, згруповані за категоріями, і телефон диспетчера.
Ціни немає ні в джерелі, ні тут. Посилання tel: лишається одне на блок (його веде tools/contacts_build.py).

  python3 tools/fallback_build.py --write | --check
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = Path('web/index.html')
BLOCK = {'park': re.compile(r'(<div class="park" id="park" aria-live="polite">)(.*?)(</div>\n)', re.S),
         'mats': re.compile(r'(<div class="mats" id="mats">)(.*?)(</div>\n)', re.S)}
TEL = re.compile(r'<a href="tel:[^"]*" data-phone-action>[^<]*</a>')


class FallbackError(ValueError):
    pass


def positions(n):
    """32 позиції, 8 позицій, 21 позиція — український відмінок після числівника."""
    word = 'позиція' if n % 10 == 1 and n % 100 != 11 else 'позиції' if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else 'позицій'
    return f'{n} {word}'


def blocks(catalog, tel_park, tel_mats):
    e = html.escape
    names = {c['id']: c['name'] for c in catalog['cats']}
    park = []
    for cid, title in names.items():
        items = [u['name'] for u in catalog['fleet'] if u['cat'] == cid]
        if items:
            park.append(f'<h3>{e(title)}</h3><ul>' + ''.join(f'<li>{e(n)}</li>' for n in items) + '</ul>')
    if sum(1 for u in catalog['fleet'] if u['cat'] in names) != len(catalog['fleet']):
        raise FallbackError('у парку є позиція з невідомою категорією')
    groups = {}
    for m in catalog['materials']:
        groups.setdefault(m['group'], []).append(m['name'])
    mats = [f'<h3>{e(g)}</h3><ul>' + ''.join(f'<li>{e(n)}</li>' for n in items) + '</ul>' for g, items in groups.items()]
    return {
        'park': f'<div class="content-fallback"><p>Каталог техніки: {positions(len(catalog["fleet"]))}. {tel_park}</p>' + ''.join(park) + '</div>',
        'mats': f'<div class="content-fallback"><p>Сипучі матеріали: {positions(len(catalog["materials"]))}. {tel_mats}</p>' + ''.join(mats) + '</div>',
    }


def build(text, catalog):
    found = {}
    for key, pattern in BLOCK.items():
        m = pattern.search(text)
        if not m:
            raise FallbackError(f'блок #{key} не знайдено в {HTML}')
        tels = TEL.findall(m.group(2))
        if len(tels) != 1:
            raise FallbackError(f'#{key}: очікується рівно одне посилання tel: диспетчера, знайдено {len(tels)}')
        found[key] = (m, tels[0])
    out = blocks(catalog, found['park'][1], found['mats'][1])
    for key in ('mats', 'park'):                                   # з кінця, щоб позиції першого не зсунулись
        m = BLOCK[key].search(text)
        text = text[:m.start(2)] + out[key] + text[m.end(2):]
    return text


def main(argv=None, root=ROOT):
    args = sys.argv[1:] if argv is None else argv
    path = root / HTML
    current = path.read_text(encoding='utf-8')
    try:
        catalog = json.loads((root / 'data' / 'catalog.json').read_text(encoding='utf-8'))
        text = build(current, catalog)
    except (FallbackError, OSError, ValueError, KeyError) as exc:
        print(f'fallback_build: {exc}', file=sys.stderr)
        return 1
    if '--check' in args:
        if current != text:
            print('fallback_build: перелік у web/index.html відстав від data/catalog.json — --write', file=sys.stderr)
            return 1
        return 0
    if '--write' in args:
        path.write_text(text, encoding='utf-8')
    print('fallback_build: ок')
    return 0


if __name__ == '__main__':
    sys.exit(main())

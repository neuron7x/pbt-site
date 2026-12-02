#!/usr/bin/env python3
"""Бюджети ваги в байтах із ратчетом (tests/budgets.json).

Метрики (детерміновано, з байтів дерева, без браузера):
  css_bytes          сума web/css/*.css
  js_bytes           сума web/js/*.js
  font_bytes         сума web/fonts/*.woff2
  first_screen_bytes унікальні ресурси, які web/index.html вантажить одразу: сам HTML, stylesheet, <script src>,
                     <link rel=preload href>, <img src> без loading=lazy, poster відео (до першої взаємодії)
Правила:
  check            виміряне ≤ budget для кожної метрики (зростання = червоне);
  history --base   для КОЖНОГО коміту base..HEAD, де є budgets.json: виміряне ≤ budget того самого коміту
                   (зростання дозволяє лише підняття бюджету в тому самому коміті), а кожне підняття бюджету
                   супроводжує нове пояснення reason у тому самому коміті;
  tighten          записати виміряне як нові бюджети (ратчет униз; reason лишається).
Коди виходу: 0 — зелене, 1 — червоне.
"""
import argparse
import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
BUDGETS = 'tests/budgets.json'
METRICS = ('css_bytes', 'js_bytes', 'font_bytes', 'first_screen_bytes')


class Tree:
    """Байти файлів робочого дерева (rev=None) або незмінного коміту git."""

    def __init__(self, root=ROOT, rev=None):
        self.root, self.rev = Path(root), rev
        self._sizes = None
        if rev:
            out = self._git('ls-tree', '-r', '-l', rev, '--', 'web', 'tests/budgets.json')
            self._sizes = {}
            for line in out.splitlines():
                meta, path = line.split('\t', 1)
                size = meta.split()[3]
                if size != '-':
                    self._sizes[path] = int(size)

    def _git(self, *args):
        return subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True, text=True).stdout

    def files(self, folder, suffix):
        if self._sizes is not None:
            return sorted(p for p in self._sizes if p.startswith(folder + '/') and p.endswith(suffix)
                          and '/' not in p[len(folder) + 1:])
        return sorted(p.relative_to(self.root).as_posix() for p in (self.root / folder).glob('*' + suffix))

    def size(self, path):
        if self._sizes is not None:
            return self._sizes.get(path)
        p = self.root / path
        return p.stat().st_size if p.is_file() else None

    def text(self, path):
        if self.rev:
            try:
                return self._git('show', f'{self.rev}:{path}')
            except subprocess.CalledProcessError:
                return None
        p = self.root / path
        return p.read_text(encoding='utf-8') if p.is_file() else None


class _Eager(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        rel = (a.get('rel') or '').lower().split()
        if tag == 'link' and ('stylesheet' in rel or 'preload' in rel) and a.get('href'):
            self.urls.append(a['href'])
        elif tag == 'script' and a.get('src'):
            self.urls.append(a['src'])
        elif tag == 'img' and a.get('src') and (a.get('loading') or '').lower() != 'lazy':
            self.urls.append(a['src'])
        elif tag == 'video' and a.get('poster'):
            self.urls.append(a['poster'])


def first_screen(tree):
    html = tree.text('web/index.html')
    if html is None:
        raise RuntimeError('web/index.html missing')
    parser = _Eager()
    parser.feed(html)
    paths = {'web/index.html'}
    for url in parser.urls:
        if re.match(r'^[a-z]+:|^//', url):
            raise RuntimeError(f'external eager resource is outside the budget model: {url}')
        paths.add(str(PurePosixPath('web') / url.split('?')[0].split('#')[0].lstrip('/')))
    missing = sorted(p for p in paths if tree.size(p) is None)
    if missing:
        raise RuntimeError(f'eager resources missing from the tree: {missing}')
    return sum(tree.size(p) for p in paths), sorted(paths)


def measure(tree):
    total = lambda folder, suffix: sum(tree.size(p) for p in tree.files(folder, suffix))  # noqa: E731
    fs, _ = first_screen(tree)
    return {'css_bytes': total('web/css', '.css'), 'js_bytes': total('web/js', '.js'),
            'font_bytes': total('web/fonts', '.woff2'), 'first_screen_bytes': fs}


def load_budgets(text):
    data = json.loads(text)
    m = data['metrics']
    if set(m) != set(METRICS):
        raise ValueError(f'budgets.json metrics must be exactly {METRICS}')
    for name, row in m.items():
        if not isinstance(row.get('budget'), int) or row['budget'] <= 0 or len(row.get('reason', '')) < 20:
            raise ValueError(f'{name}: integer budget and a reason (≥ 20 chars) required')
    return m


def over(measured, budgets):
    return [f'{k}: {measured[k]} > budget {budgets[k]["budget"]} (+{measured[k] - budgets[k]["budget"]} B)'
            for k in METRICS if measured[k] > budgets[k]['budget']]


def history(root, base):
    git = lambda *a: subprocess.run(['git', *a], cwd=root, check=True, capture_output=True, text=True).stdout  # noqa: E731
    red = []
    for sha in git('rev-list', '--reverse', f'{base}..HEAD').split():
        tree = Tree(root, sha)
        text = tree.text(BUDGETS)
        if text is None:
            continue
        budgets = load_budgets(text)
        for line in over(measure(tree), budgets):
            red.append(f'{sha[:12]} grows without a budget bump in the same commit: {line}')
        parent_text = Tree(root, sha + '^').text(BUDGETS) if git('rev-list', '--parents', '-n1', sha).split()[1:] else None
        if parent_text is None:
            continue
        parent = load_budgets(parent_text)
        for k in METRICS:
            if budgets[k]['budget'] > parent[k]['budget'] and budgets[k]['reason'] == parent[k]['reason']:
                red.append(f'{sha[:12]} raises {k} {parent[k]["budget"]} → {budgets[k]["budget"]} without a new reason')
    return red


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=('check', 'history', 'tighten', 'show'))
    ap.add_argument('--root', default=str(ROOT))
    ap.add_argument('--base')
    args = ap.parse_args(argv)
    root = Path(args.root)
    tree = Tree(root)
    measured = measure(tree)
    if args.cmd == 'show':
        print(json.dumps({'measured': measured, 'first_screen_files': first_screen(tree)[1]}, indent=1))
        return 0
    path = root / BUDGETS
    budgets = load_budgets(path.read_text(encoding='utf-8'))
    if args.cmd == 'tighten':
        data = json.loads(path.read_text(encoding='utf-8'))
        for k in METRICS:
            data['metrics'][k]['budget'] = min(data['metrics'][k]['budget'], measured[k])
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        return 0
    red = over(measured, budgets)
    if args.cmd == 'history':
        if not args.base:
            ap.error('history needs --base')
        red += history(root, args.base)
    for k in METRICS:
        print(f'{k:>20}: {measured[k]:>9} / {budgets[k]["budget"]:>9}  slack {budgets[k]["budget"] - measured[k]}')
    for line in red:
        print('RED', line)
    print(f"budget ratchet: {'RED' if red else 'GREEN'}")
    return 1 if red else 0


if __name__ == '__main__':
    sys.exit(main())

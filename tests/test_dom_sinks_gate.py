"""Інвентар DOM-стоків (tools/dom_sinks.py) ловить і навігацію, і URL-атрибути з літеральним ім'ям (аудит 10.12).

Умови спростування: підкинуті у web/js рядки setAttribute('href', x), el.poster = x, location.href = x, window.open(x),
new DOMParser() проходять інвентар непоміченими; або справжній інвентар не збігається з config/dom-sinks.json.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import tools.dom_sinks as ds

ROOT = Path(__file__).resolve().parent.parent


def test_inventory_is_current():
    r = subprocess.run([sys.executable, 'tools/dom_sinks.py'], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout)['status'] == 'PASS', r.stdout


def test_new_url_and_navigation_sinks_are_caught(tmp_path):
    (tmp_path / 'web' / 'js').mkdir(parents=True)
    for f in (ROOT / 'web' / 'js').glob('*.js'):
        shutil.copy(f, tmp_path / 'web' / 'js' / f.name)
    base = set(ds.inventory(tmp_path))
    probe = ["a.setAttribute('href', x);", "v.poster = x;", "location.href = x;", "window.open(x);", "new DOMParser();",
             "el.setAttribute(\"src\", x);"]
    (tmp_path / 'web' / 'js' / 'probe.js').write_text('\n'.join(probe) + '\n', encoding='utf-8')
    added = [v for k, v in ds.inventory(tmp_path).items() if k not in base]
    assert sorted(v['line'] for v in added) == list(range(1, len(probe) + 1)), added

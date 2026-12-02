"""Колірні токени (tools/color_tokens.py): літерал поза генераторами ref/sky/crane, білим списком і боргом — червоне.
Негативні контроли тут же: вписаний літерал, зниклий запис боргу й зайвий запис білого списку мусять почервоніти."""
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import color_tokens as ct  # noqa: E402

POLICY = json.loads((ROOT / 'tests' / 'color_tokens.json').read_text(encoding='utf-8'))


def run(css_dir):
    return ct.check(POLICY, ct.inventory(css_dir))


def test_every_color_literal_is_generated_whitelisted_or_recorded_debt():
    red, stale = run(ROOT / 'web' / 'css')
    assert not red, red[:20]
    assert not stale, stale[:20]


def test_whitelist_is_only_video_logo_precision_each_used_and_justified():
    assert sorted(w['id'] for w in POLICY['whitelist']) == ['logo', 'precision', 'video']
    found = ct.inventory()
    for w in POLICY['whitelist']:
        assert len(w['reason']) >= 40
        assert any(ct.whitelisted(i, [w]) for i in found), f"dead whitelist entry {w['id']}"
    with pytest.raises(ValueError):
        ct.check({**POLICY, 'whitelist': POLICY['whitelist'] + [{'id': 'hero', 'selector_regex': 'hero', 'reason': 'x' * 50}]}, [])


@pytest.fixture
def css_copy(tmp_path):
    shutil.copytree(ROOT / 'web' / 'css', tmp_path / 'css')
    return tmp_path / 'css'


@pytest.mark.parametrize('literal', ['#123456', 'rgb(1 2 3)', 'oklch(70% .1 200)', 'rebeccapurple', 'hsl(10deg 50% 50% / .5)'])
def test_negative_control_injected_literal_is_red(css_copy, literal):
    with (css_copy / 'site.css').open('a', encoding='utf-8') as f:
        f.write(f'\n.quality-probe{{color:{literal}}}\n')
    red, _ = run(css_copy)
    assert len(red) == 1 and '.quality-probe' in red[0], red


def test_literal_inside_generator_block_and_url_or_string_is_not_counted(css_copy):
    css = (css_copy / 'site.css').read_text(encoding='utf-8')
    css = css.replace('/* sky:end */', '.quality-probe{color:#123456}\n/* sky:end */', 1)
    css += '\n.quality-probe2{background:url("data:image/svg+xml,%3Csvg fill=\'%23ff0000\'%3E");content:"#abcdef red"}\n'
    (css_copy / 'site.css').write_text(css, encoding='utf-8')
    assert run(css_copy) == ([], [])


def test_negative_control_removed_literal_leaves_stale_debt(css_copy):
    item = next(i for i in ct.inventory(css_copy) if not ct.whitelisted(i, POLICY['whitelist']) and i['literal'].startswith('#'))
    path = css_copy / item['file']
    lines = path.read_text(encoding='utf-8').split('\n')
    pattern = re.compile(re.escape(item['literal']) + r'\b', re.I)
    assert pattern.search(lines[item['line'] - 1]), item
    lines[item['line'] - 1] = pattern.sub('var(--quality-probe)', lines[item['line'] - 1], count=1)
    path.write_text('\n'.join(lines), encoding='utf-8')
    red, stale = run(css_copy)
    assert red == [] and stale == [ct.key(item)]

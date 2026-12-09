"""Аудит 2 (D5): каталог техніки й матеріалів доступний без JS — з того самого data/catalog.json.

Умови спростування: (1) у розмітці менше назв, ніж у джерелі, або інші; (2) без JS у #park/#mats лише «недоступний»;
(3) з JS статичний перелік лишається поруч із картками; (4) у переліку з'являється ціна.
"""
import json
from pathlib import Path

import pytest

import tools.fallback_build as fb

ROOT = Path(__file__).resolve().parent.parent
CATALOG = json.loads((ROOT / 'data' / 'catalog.json').read_text(encoding='utf-8'))


def test_markup_equals_tool_output():
    assert fb.main(['--check']) == 0


@pytest.mark.parametrize('n,text', [(1, '1 позиція'), (2, '2 позиції'), (8, '8 позицій'), (11, '11 позицій'), (21, '21 позиція'), (32, '32 позиції')])
def test_position_count_agrees_in_ukrainian(n, text):
    assert fb.positions(n) == text


def test_a_new_catalog_item_or_unknown_category_fails_closed(tmp_path):
    html = (ROOT / 'web' / 'index.html').read_text(encoding='utf-8')
    more = {**CATALOG, 'fleet': CATALOG['fleet'] + [{**CATALOG['fleet'][0], 'id': 'x-1', 'name': 'Тестовий кран'}]}
    assert 'Тестовий кран' in fb.build(html, more) and fb.build(html, more) != html
    with pytest.raises(fb.FallbackError):
        fb.build(html, {**CATALOG, 'fleet': [{**CATALOG['fleet'][0], 'cat': 'nemaye'}]})


def test_without_javascript_every_machine_and_material_is_listed(browser, server):
    ctx = browser.new_context(java_script_enabled=False)
    try:
        page = ctx.new_page()
        page.goto(server['base'], wait_until='load')
        park = page.locator('#park .content-fallback li').all_inner_texts()
        mats = page.locator('#mats .content-fallback li').all_inner_texts()
        assert park == [u['name'] for c in CATALOG['cats'] for u in CATALOG['fleet'] if u['cat'] == c['id']]
        assert sorted(mats) == sorted(m['name'] for m in CATALOG['materials'])
        assert page.locator('#park .content-fallback a[href^="tel:"]').count() == 1
        text = page.locator('#park, #mats').all_inner_texts()
        assert not any('грн' in t for t in text) and 'тимчасово недоступний' not in ' '.join(text)
    finally:
        ctx.close()


def test_with_javascript_cards_replace_the_static_list(page_factory):
    page = page_factory(reduced=True)
    assert page.locator('#park .content-fallback').count() == 0 and page.locator('#park .unit').count() == len(CATALOG['fleet'])
    assert page.locator('#mats .content-fallback').count() == 0

"""Матриця станів (tests/states.yaml) × в'юпорти 390/820/1440: axe serious/critical = 0, контраст WCAG на ефективному тлі,
текст ≥ 12 px від країв, текст не перекриває текст. Негативний контроль: QUALITY_INJECT=<дефект> (tools/quality_harness.py)
мусить зробити відповідну перевірку червоною — це виконує .github/workflows/quality-engine.yml."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import quality_harness as qh  # noqa: E402

SPEC = qh.load_states()
CHECKS_JS = (ROOT / 'tools' / 'quality_page_checks.js').read_text(encoding='utf-8')
INJECT = os.environ.get('QUALITY_INJECT') or None
REPORT = ROOT / 'artifacts' / 'state-matrix'


@pytest.mark.parametrize('state,viewport', qh.matrix(SPEC),
                         ids=[f"{s['id']}-{v['name']}" for s, v in qh.matrix(SPEC)])
def test_state_matrix(browser, server, state, viewport):
    ctx, page = qh.new_page(browser, SPEC, viewport, server['base'],
                            reduced=bool(state.get('reduced_motion')), inject=INJECT)
    try:
        qh.apply_state(page, SPEC, state, server['base'])
        page.clock.resume()          # axe планує роботу таймерами; стан уже заморожено CSS-ом і кінцевим settle
        page.evaluate(qh.axe_source())
        axe = page.evaluate("""async () => { const r = await axe.run(document, {resultTypes: ['violations'],
            runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']}});
          return r.violations.filter(v => v.impact === 'serious' || v.impact === 'critical')
            .map(v => ({id: v.id, impact: v.impact, nodes: v.nodes.slice(0, 3).map(n => n.target.join(' '))})); }""")
        res = page.evaluate(CHECKS_JS)
        errors = list(page.errors)
    finally:
        ctx.close()
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / f"{state['id']}-{viewport['name']}.json").write_text(
        json.dumps({'inject': INJECT, 'axe': axe, **res, 'page_errors': errors}, ensure_ascii=False, indent=1), encoding='utf-8')
    # Не вакуумний прогін: стан має реально показати текст і пройти контраст хоча б на частині вузлів.
    assert res['stats']['text_nodes'] >= 5 and res['stats']['contrast_checked'] >= 3, res['stats']
    problems = []
    if axe:
        problems.append(f'AXE: {axe}')
    if res['contrast']:
        problems.append(f"CONTRAST: {res['contrast'][:8]}")
    if res['edge']:
        problems.append(f"EDGE: {res['edge'][:8]}")
    if res['overlap']:
        problems.append(f"OVERLAP: {res['overlap'][:8]}")
    if errors:
        problems.append(f'PAGEERROR: {errors[:5]}')
    assert not problems, '\n'.join(problems)

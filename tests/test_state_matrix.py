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
REPORT = ROOT / 'artifacts' / ('state-matrix' if not INJECT else f'state-matrix-neg/{INJECT}')   # контроль не перетирає звіт
# Відомі дефекти сайту, знайдені цим гейтом: кожен запис — точна знахідка (стан-в'юпорт, перевірка, елемент, текст/правило)
# з описом. Нова знахідка поза записами — червоне; запис, якого вже не видно, — червоне (викреслити). Лише зменшується.
KNOWN = json.loads((ROOT / 'tests' / 'state_matrix_known.json').read_text(encoding='utf-8'))['findings']


def fingerprints(axe, res):
    out = [('AXE', v['id'], n) for v in axe for n in v['nodes']]
    out += [('CONTRAST', c['el'], c['text']) for c in res['contrast']]
    out += [('EDGE', c['el'], c['text']) for c in res['edge']]
    out += [('OVERLAP', f"{c['a']} ~ {c['b']}", f"{c['at']} ~ {c['bt']}") for c in res['overlap']]
    return out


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
    case = f"{state['id']}-{viewport['name']}"
    known = {(k['check'], k['target'], k['detail']) for k in KNOWN if k['case'] == case}
    found = fingerprints(axe, res)
    new = [f for f in found if f not in known]
    stale = sorted(known - set(found))
    problems = [f'{check}: {target} | {detail}' for check, target, detail in new]
    if errors:
        problems.append(f'PAGEERROR: {errors[:5]}')
    problems += [f'STALE-KNOWN (gone: delete from tests/state_matrix_known.json): {k}' for k in stale]
    assert not problems, '\n'.join(problems)

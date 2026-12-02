"""Ратчет Stryker (tools/stryker_ratchet.py) без запуску Stryker: синтетичні звіти. Негативний контроль — нижчий бал червоний."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import stryker_ratchet as sr  # noqa: E402


def report(tmp_path, killed, survived, extra=()):
    mutants = [{'status': 'Killed'}] * killed + [{'status': 'Survived'}] * survived + [{'status': s} for s in extra]
    p = tmp_path / 'mutation.json'
    p.write_text(json.dumps({'files': {'web/js/quote.js': {'mutants': mutants}}}))
    return p


def baseline(tmp_path, score):
    p = tmp_path / 'baseline.json'
    p.write_text(json.dumps({'score': score}))
    return p


def test_score_counts_only_valid_mutants(tmp_path):
    rep = json.loads(report(tmp_path, 3, 1, ('CompileError', 'Ignored', 'Timeout', 'NoCoverage')).read_text())
    assert sr.score(rep)[0] == round(100 * 4 / 6, 2)


def test_equal_or_higher_is_green_and_negative_control_lower_is_red(tmp_path):
    assert sr.main(['--report', str(report(tmp_path, 8, 2)), '--baseline', str(baseline(tmp_path, 80.0))]) == 0
    assert sr.main(['--report', str(report(tmp_path, 79, 21)), '--baseline', str(baseline(tmp_path, 80.0))]) == 1


def test_unrecorded_floor_is_red_and_update_only_raises(tmp_path):
    b = baseline(tmp_path, None)
    assert sr.main(['--report', str(report(tmp_path, 8, 2)), '--baseline', str(b)]) == 1
    assert sr.main(['--report', str(report(tmp_path, 8, 2)), '--baseline', str(b), '--update']) == 0
    assert json.loads(b.read_text())['score'] == 80.0
    sr.main(['--report', str(report(tmp_path, 1, 9)), '--baseline', str(b), '--update'])
    assert json.loads(b.read_text())['score'] == 80.0


def test_empty_report_is_unusable(tmp_path):
    assert sr.main(['--report', str(report(tmp_path, 0, 0)), '--baseline', str(baseline(tmp_path, 1.0))]) == 2

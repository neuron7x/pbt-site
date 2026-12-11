"""Храповик тестів відносно бази (tools/junit_ratchet.py): позитивний контроль і ворожі мутації входу."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import tools.junit_ratchet as ratchet  # noqa: E402 — прямий імпорт модуля: red_on_base зараховує його відсутність на базі

REQUIRED = json.loads((ROOT / 'config' / 'required-tests.json').read_text(encoding='utf-8'))['required']['release']
FLOOR = json.loads((ROOT / 'config' / 'evidence-policy.json').read_text(encoding='utf-8'))['min_tests']['release']


def junit(cases) -> bytes:
    body = ''.join(f'<testcase classname="{c}" name="{n}"/>' for c, n in cases)
    return f'<testsuites><testsuite tests="{len(cases)}" errors="0" failures="0" skipped="0">{body}</testsuite></testsuites>'.encode()


def suite(total):
    required = [tuple(rule['id'].split('::')) for rule in REQUIRED]
    return required + [('tests.test_bulk', f'test_case_{i}') for i in range(total - len(required))]


def removals(*entries) -> bytes:
    return json.dumps({'schema': ratchet.SCHEMA, 'entries': list(entries)}).encode()


def run(tmp_path, base, head, manifest=removals()):
    for name, raw in (('base.xml', base), ('head.xml', head), ('removals.json', manifest)):
        (tmp_path / name).write_bytes(raw)
    return ratchet.main(['--base', str(tmp_path / 'base.xml'), '--head', str(tmp_path / 'head.xml'),
                         '--removals', str(tmp_path / 'removals.json')])


def test_same_or_larger_suite_passes(tmp_path):
    assert run(tmp_path, junit(suite(1972)), junit(suite(1972))) == 0
    assert run(tmp_path, junit(suite(1972)), junit(suite(1980))) == 0


def test_dilution_to_the_absolute_floor_is_rejected_although_every_required_identity_survives(tmp_path, capsys):
    """Діра, яку закриває храповик: 390 випадків з усіма required-ідентичностями проходять min_tests, а 1582 тести зникли."""
    assert FLOOR < 1972 and len(suite(FLOOR)) == FLOOR
    assert run(tmp_path, junit(suite(1972)), junit(suite(FLOOR))) == 1
    out = capsys.readouterr().out
    assert out.count('test_lost ') == 1972 - FLOOR and 'RATCHET REJECTED' in out


def test_rename_is_a_loss_until_it_is_recorded(tmp_path):
    base = junit(suite(400))
    head = junit(suite(399) + [('tests.test_bulk', 'test_renamed')])
    lost = f'tests.test_bulk::test_case_{399 - len(REQUIRED)}'
    assert run(tmp_path, base, head) == 1
    entry = {'id': lost, 'kind': 'removed', 'reason': 'перейменовано на test_renamed у цьому ж PR'}
    assert run(tmp_path, base, head, removals(entry)) == 0


def test_every_applied_waiver_is_announced_as_a_warning_and_idle_entries_stay_silent(tmp_path, capsys):
    """Запис у маніфесті ніхто не затверджує окремо від автора PR — тож застосований запис мусить бути помітним у перевірках."""
    lost = f'tests.test_bulk::test_case_{399 - len(REQUIRED)}'
    used = {'id': lost, 'kind': 'removed', 'reason': 'тест дублював\nсусідній, прибрано'}
    idle = {'id': 'tests.test_gone::test_old', 'kind': 'removed', 'reason': 'прибрано ще в минулому PR'}
    assert run(tmp_path, junit(suite(400)), junit(suite(399)), removals(used, idle)) == 0
    out = capsys.readouterr().out
    assert out.count('::warning title=') == 1 and f'::{lost} (removed): тест дублював сусідній, прибрано' in out, out
    assert run(tmp_path, junit(suite(400)), junit(suite(400)), removals(idle)) == 0
    assert '::warning' not in capsys.readouterr().out


def test_removed_entry_cannot_be_a_blanket_licence(tmp_path):
    entry = {'id': 'tests.test_bulk::test_case_0', 'kind': 'removed', 'reason': 'запис про запас, тест насправді живий'}
    assert run(tmp_path, junit(suite(400)), junit(suite(400)), removals(entry)) == 1


def test_parametrization_cannot_shrink_silently_and_reduced_entry_has_a_floor(tmp_path):
    def params(n):
        return [('tests.test_p', f'test_matrix[{i}]') for i in range(n)]
    base, head = junit(suite(400) + params(8)), junit(suite(400) + params(3))
    assert run(tmp_path, base, head) == 1
    entry = {'id': 'tests.test_p::test_matrix', 'kind': 'reduced', 'min_cases': 3, 'reason': 'п’ять значень дублювали одну гілку коду'}
    assert run(tmp_path, base, head, removals(entry)) == 0
    assert run(tmp_path, base, junit(suite(400) + params(2)), removals(entry)) == 1
    assert run(tmp_path, base, junit(suite(400)), removals(entry)) == 1      # reduced не дозволяє повне зникнення


@pytest.mark.parametrize('entry', [
    {'id': 'tests.test_gone::test_x', 'kind': 'removed', 'reason': 'коротко'},
    {'id': 'tests.test_gone::test_x', 'kind': 'removed'},
    {'id': 'tests.test_gone::test_x', 'kind': 'waived', 'reason': 'невідомий вид запису тут'},
    {'id': 'без-роздільника', 'kind': 'removed', 'reason': 'ідентичність без classname::name'},
    {'id': 'tests.test_bulk::test_case_0', 'kind': 'reduced', 'reason': 'звуження без нижньої межі випадків'},
    {'id': 'tests.test_bulk::test_case_0', 'kind': 'reduced', 'min_cases': True, 'reason': 'булеве значення не є межею'},
    {'id': 'tests.test_bulk::test_case_0', 'kind': 'reduced', 'min_cases': 0, 'reason': 'нульова межа дозволяє зникнення'},
])
def test_malformed_removal_entry_rejects_the_whole_run(tmp_path, entry):
    """База = гілка, нічого не втрачено: відхилити може лише сама вада запису, а не втрата тесту."""
    same = junit(suite(400))
    assert run(tmp_path, same, same) == 0
    assert run(tmp_path, same, same, removals(entry)) == 1


def test_duplicate_entry_wrong_schema_and_unsafe_or_empty_junit_fail_closed(tmp_path):
    entry = {'id': 'tests.test_bulk::test_case_0', 'kind': 'removed', 'reason': 'той самий запис двічі поспіль'}
    good = junit(suite(400))
    without = junit([c for c in suite(400) if c != ('tests.test_bulk', 'test_case_0')])
    assert run(tmp_path, good, without, removals(entry)) == 0               # один запис — прийнято; той самий двічі — ні
    assert run(tmp_path, good, without, removals(entry, entry)) == 1
    assert run(tmp_path, b'<testsuites/>', good) == 1                       # порожня база нічого б не вимагала
    assert run(tmp_path, good, good, json.dumps({'schema': 'інша', 'entries': []}).encode()) == 1
    assert run(tmp_path, good, good, b'{') == 1
    assert run(tmp_path, good, b'<!DOCTYPE x [<!ENTITY a "b">]>' + good) == 1
    assert run(tmp_path, good, b'<testsuites/>') == 1
    assert run(tmp_path, good, '<testsuites><testsuite><testcase name="без класу"/></testsuite></testsuites>'.encode()) == 1
    assert run(tmp_path, good, b'\xff\xfe<') == 1
    assert run(tmp_path, good, good[:-9]) == 1
    (tmp_path / 'head.xml').unlink()
    assert ratchet.main(['--base', str(tmp_path / 'base.xml'), '--head', str(tmp_path / 'head.xml'),
                         '--removals', str(tmp_path / 'removals.json')]) == 1


def test_repository_manifest_is_valid_and_real_suite_identities_parse():
    entries = ratchet.load_removals((ROOT / 'config' / 'test-removals.json').read_bytes())
    assert all(e['kind'] in ratchet.KINDS for e in entries.values())

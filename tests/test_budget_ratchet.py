"""Бюджети ваги (tools/budget_ratchet.py + tests/budgets.json): поточне дерево в бюджеті; негативні контроли на
тимчасовому git-репозиторії — зростання без підняття в тому самому коміті й підняття без нового reason — червоні."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import budget_ratchet as br  # noqa: E402


def test_tree_is_within_budgets():
    measured = br.measure(br.Tree(ROOT))
    budgets = br.load_budgets((ROOT / br.BUDGETS).read_text(encoding='utf-8'))
    assert br.over(measured, budgets) == []
    assert all(v > 0 for v in measured.values()), measured


def git(repo, *args):
    return subprocess.run(['git', '-c', 'user.name=q', '-c', 'user.email=q@invalid', '-c', 'commit.gpgsign=false', *args],
                          cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    (tmp_path / 'web' / 'css').mkdir(parents=True)
    (tmp_path / 'web' / 'js').mkdir()
    (tmp_path / 'web' / 'fonts').mkdir()
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'web' / 'index.html').write_text('<link rel="stylesheet" href="css/a.css"><script src="js/a.js"></script>')
    (tmp_path / 'web' / 'css' / 'a.css').write_text('a{}' * 10)
    (tmp_path / 'web' / 'js' / 'a.js').write_text(';' * 10)
    (tmp_path / 'web' / 'fonts' / 'a.woff2').write_bytes(b'f' * 10)
    git(tmp_path, 'init', '-q', '-b', 'main')
    git(tmp_path, 'add', '-A')
    git(tmp_path, 'commit', '-qm', 'base')
    measured = br.measure(br.Tree(tmp_path))
    data = {'metrics': {k: {'budget': v, 'reason': f'first measurement of {k} in the fixture'} for k, v in measured.items()}}
    (tmp_path / br.BUDGETS).write_text(json.dumps(data))
    git(tmp_path, 'add', '-A')
    git(tmp_path, 'commit', '-qm', 'budgets')
    return tmp_path


def grow(repo, budget_bump=0, reason=None, message='grow'):
    with (repo / 'web' / 'css' / 'a.css').open('a') as f:
        f.write('b{}' * 5)
    if budget_bump:
        data = json.loads((repo / br.BUDGETS).read_text())
        for k in ('css_bytes', 'first_screen_bytes'):
            data['metrics'][k]['budget'] += budget_bump
            if reason:
                data['metrics'][k]['reason'] = reason
        (repo / br.BUDGETS).write_text(json.dumps(data))
    git(repo, 'add', '-A')
    git(repo, 'commit', '-qm', message)


def test_negative_control_growth_without_bump_is_red(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    grow(repo)
    assert br.main(['check', '--root', str(repo)]) == 1
    assert br.history(repo, base)


def test_growth_with_bump_and_new_reason_in_the_same_commit_is_green(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    grow(repo, budget_bump=15, reason='CSS для нового стану форми: +15 B виміряно')
    assert br.history(repo, base) == []
    assert br.main(['history', '--root', str(repo), '--base', base]) == 0


def test_negative_control_bump_without_new_reason_is_red(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    grow(repo, budget_bump=15)
    assert any('without a new reason' in r for r in br.history(repo, base))


def test_negative_control_bump_in_a_later_commit_is_red(repo):
    base = git(repo, 'rev-parse', 'HEAD')
    grow(repo)
    data = json.loads((repo / br.BUDGETS).read_text())
    for k in ('css_bytes', 'first_screen_bytes'):
        data['metrics'][k]['budget'] += 15
        data['metrics'][k]['reason'] = 'запізніле підняття окремим комітом'
    (repo / br.BUDGETS).write_text(json.dumps(data))
    git(repo, 'commit', '-qam', 'bump later')
    red = br.history(repo, base)
    assert len(red) == 2 and all('grows without a budget bump' in r for r in red), red


def test_tighten_only_lowers(repo):
    (repo / 'web' / 'js' / 'a.js').write_text(';')
    assert br.main(['tighten', '--root', str(repo)]) == 0
    data = json.loads((repo / br.BUDGETS).read_text())
    assert data['metrics']['js_bytes']['budget'] == 1 and data['metrics']['css_bytes']['budget'] == 30

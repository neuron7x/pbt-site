"""Підготовка раннера (tools/ci/provision.sh) і правила для всіх workflow: встановлення не ховає збоїв, повтор — лише встановлення.

Умови спростування: (1) `apt-get update && apt-get install` в одному рядку — під `bash -e` збій update пропускає install
мовчки (так geo-build 12.12.2026, run 48908709676, лишився без osmium і впав далі незрозуміло); (2) сторонні джерела apt
(packages.microsoft.com) не вимкнено перед apt — їхній 403 валить раннер; (3) повтор обгортає запуск тестів."""
import os
from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / 'tools' / 'ci' / 'provision.sh'
WORKFLOWS = sorted((ROOT / '.github' / 'workflows').glob('*.yml'))
INSTALLS = re.compile(r'apt-get|playwright install|deploy\.py bootstrap|tools/ci/provision\.sh')
TESTS = re.compile(r'\b(pytest|make|node --test|npm (run|test))\b')


def run_blocks(path):
    """Тіла `run: |` кроків workflow з номером першого рядка."""
    lines, out, i = path.read_text(encoding='utf-8').split('\n'), [], 0
    while i < len(lines):
        m = re.match(r'^(\s*)(?:- )?run: \|\s*$', lines[i])
        if m:
            body, indent, j = [], len(m.group(1)) + 2, i + 1
            while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) > len(m.group(1))):
                body.append(lines[j]); j += 1
            out.append((i + 1, '\n'.join(body)))
            i = j
        else:
            i += 1
    return out


def provision(*args, sources_dir, env=None):
    return subprocess.run(['bash', str(SCRIPT), *args], capture_output=True, text=True, timeout=60,
                          env={**os.environ, 'PROVISION_SUDO': '', 'PROVISION_APT_SOURCES_DIR': str(sources_dir),
                               'PROVISION_PAUSE_S': '0', **(env or {})})


def test_every_install_step_drops_unused_sources_and_never_chains_apt():
    assert SCRIPT.is_file(), 'tools/ci/provision.sh відсутній'
    seen = 0
    for path in WORKFLOWS:
        for line, body in run_blocks(path):
            if not INSTALLS.search(body):
                continue
            seen += 1
            where = f'{path.name}:{line}'
            assert 'tools/ci/provision.sh' in body or "grep -lZ 'packages.microsoft.com'" in body, where
            assert not re.search(r'apt-get[^\n]*&&|&&[^\n]*apt-get', body), where
            for raw in body.split('\n'):
                cmd = raw.strip()
                if cmd.startswith('retry ') and TESTS.search(cmd):
                    raise AssertionError(f'{where}: повтор обгортає тести: {cmd}')
    assert seen >= 7, seen


def test_unused_sources_are_disabled_and_ubuntu_archive_stays(tmp_path):
    (tmp_path / 'microsoft-prod.list').write_text('deb [arch=amd64] https://packages.microsoft.com/ubuntu/24.04/prod noble main\n')
    (tmp_path / 'ubuntu.sources').write_text('Types: deb\nURIs: http://archive.ubuntu.com/ubuntu\n')
    run = provision('sources', sources_dir=tmp_path)
    assert run.returncode == 0, run.stderr
    assert sorted(p.name for p in tmp_path.iterdir()) == ['microsoft-prod.list.disabled-by-ci', 'ubuntu.sources']
    assert provision('sources', sources_dir=tmp_path).returncode == 0                 # повтор — нуль змін
    assert sorted(p.name for p in tmp_path.iterdir()) == ['microsoft-prod.list.disabled-by-ci', 'ubuntu.sources']


@pytest.mark.parametrize('args', [(), ('apt:',), ('playwright:',), ('pytest',), ('apt',)])
def test_unknown_or_empty_requests_are_refused(tmp_path, args):
    run = provision(*args, sources_dir=tmp_path)
    assert run.returncode == 2 and 'provision:' in run.stderr, (args, run.returncode, run.stderr)


def test_a_failing_install_is_retried_three_times_then_fails_loudly(tmp_path):
    fake = tmp_path / 'bin'
    fake.mkdir()
    (fake / 'apt-get').write_text('#!/bin/sh\necho "apt-get $*" >> "$CALLS"\nexit 100\n')
    (fake / 'apt-get').chmod(0o755)
    calls = tmp_path / 'calls'
    run = provision('apt:ffmpeg', sources_dir=tmp_path, env={'PATH': f'{fake}:{os.environ["PATH"]}', 'CALLS': str(calls)})
    assert run.returncode == 1, (run.returncode, run.stderr)
    assert calls.read_text().count('apt-get update -q') == 3 and 'install' not in calls.read_text()
    assert run.stdout.count('::warning::install attempt') == 3

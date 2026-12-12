"""Тести не бачать оточення машини, на якій біжать (аудит 12.12). Сервери тестів успадковують os.environ, тому до
ізоляції ключ ANTHROPIC_API_KEY з оболонки вів тест у справжній API, глобальний git-конфіг підписував коміти
тимчасових репозиторіїв, а заданий іззовні PBT_DATA_DIR спрямовував журнал тестів у стан живого сайту."""
import os
import re
import subprocess
import sys
from pathlib import Path

import conftest

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ('ANTHROPIC_API_KEY', 'TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID', 'LEAD_WEBHOOK_URL', 'LEAD_WEBHOOK_SECRET', 'IP_HASH_SALT')


def test_hostile_ambient_environment_is_replaced_before_any_server_starts(tmp_path):
    isolate = getattr(conftest, 'isolate', None)
    assert isolate is not None, 'tests/conftest.py не ізолює оточення'
    live = str(tmp_path / 'live-site-state')
    env = {'PATH': '/usr/bin', 'LANG': 'uk_UA.UTF-8', 'TMPDIR': '/var/tmp', 'ASSIST_LLM': '1', 'ALLOWED_ORIGINS': 'https://x.example',
           'RATE_LEAD_DAY': '1', 'MAX_CONNECTIONS': '1', 'GEO_DIR': '/srv/geo', 'GEO_ENGINE_URL': 'http://127.0.0.1:4181',
           'PBT_DATA_DIR': live, 'PBT_ENV_FILE': '/etc/site.env', 'GIT_CONFIG_GLOBAL': '/home/x/.gitconfig', **dict.fromkeys(SECRETS, 'live'),
           'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'commit.gpgsign', 'GIT_CONFIG_VALUE_0': 'true', 'GIT_CONFIG_PARAMETERS': "'commit.gpgsign=true'"}
    isolate(env)
    assert (env['PATH'], env['LANG'], env['TMPDIR']) == ('/usr/bin', 'uk_UA.UTF-8', '/var/tmp')       # не серверне — як було
    for name in (*SECRETS, 'ASSIST_LLM', 'ALLOWED_ORIGINS', 'RATE_LEAD_DAY', 'MAX_CONNECTIONS', 'GEO_DIR'):
        assert name not in env, name
    assert env['GEO_ENGINE_URL'] == 'http://127.0.0.1:9' and env['PBT_ENV_FILE'] == os.devnull
    assert env['GIT_CONFIG_GLOBAL'] == os.devnull and env['GIT_CONFIG_NOSYSTEM'] == '1'
    assert sorted(k for k in env if k.startswith('GIT_CONFIG')) == ['GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM']   # і конфігу «з команди» немає
    assert env['PBT_DATA_DIR'] != live and Path(env['PBT_DATA_DIR']).is_dir() and not Path(live).exists()


def test_every_environment_read_of_the_server_is_seen_by_the_isolation():
    names = getattr(conftest, 'server_env_names', set)()
    assert {*SECRETS, 'ASSIST_LLM', 'LEAD_DB', 'PORT', 'HOST', 'GEO_ENGINE_URL', 'GEO_DIR', 'PBT_DATA_DIR', 'PBT_ENV_FILE', 'ALLOWED_ORIGINS'} <= names, sorted(names)
    assert len(names) >= 45, sorted(names)
    for source in sorted((ROOT / 'server').glob('*.py')):                      # читання в іншій формі пройшло б повз список
        text = source.read_text(encoding='utf-8')
        other = re.findall(r"os\.getenv\(|os\.environ\[|(?:\bENV|environ\.get)\((?!\s*'[A-Z][A-Z0-9_]*')", text)
        assert other == [], (source.name, other)


def test_this_session_runs_isolated_and_git_sees_no_user_or_system_config(tmp_path):
    assert os.environ.get('PBT_ENV_FILE') == os.devnull and os.environ.get('GIT_CONFIG_GLOBAL') == os.devnull
    assert os.environ.get('GIT_CONFIG_NOSYSTEM') == '1'
    listed = subprocess.run(['git', 'config', '--list', '--show-scope'], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert listed.returncode == 0 and [line for line in listed.stdout.splitlines() if line.split('\t')[0] in ('global', 'system', 'command')] == [], listed.stdout


def test_env_file_is_the_one_named_by_PBT_ENV_FILE(tmp_path):
    """Сервер читає файл оточення за явним шляхом; os.devnull означає «жодного файла» — так тести відрізають .env дерева."""
    code = (f"import importlib.util as u; s=u.spec_from_file_location('app',{str(ROOT / 'server/app.py')!r}); "
            "a=u.module_from_spec(s); s.loader.exec_module(a); print(a.ENV('RATE_LEAD_DAY'), a.ENV('PROBE_ONLY_IN_FILE'))")
    named = tmp_path / 'site.env'
    named.write_text('# коментар\nRATE_LEAD_DAY=7\nPROBE_ONLY_IN_FILE = yes\n', encoding='utf-8')
    seen = {}
    for label, path in (('named', named), ('none', os.devnull)):
        env = {'PATH': '/usr/bin:/bin', 'PBT_DATA_DIR': str(tmp_path), 'LEAD_DB': str(tmp_path / f'{label}.db'), 'DELIVERY_WORKER': '0', 'PBT_ENV_FILE': str(path)}
        out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, cwd=tmp_path, timeout=60)
        assert out.returncode == 0, out.stderr[-600:]
        seen[label] = out.stdout.strip().splitlines()[-1]
    assert seen == {'named': '7 yes', 'none': 'None None'}, seen

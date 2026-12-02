"""Контракт POST /api/lead (docs/api/*.schema.json) проти незміненого server/app.py у тому самому процесі.

Hypothesis з derandomize=True (фіксоване зерно, без бази прикладів): будь-яке тіло, тип вмісту, Origin і
Idempotency-Key → пара (статус, тіло) з lead.responses.schema.json і ніколи 5xx; прийнята заявка в сховищі має
канонічну форму lead.request.schema.json; повтор із тим самим ключем не створює другого запису.
Telegram/вебхук: канал увімкнено фальшивим токеном, але app.send підмінено записувачем, а urllib.request.urlopen —
запобіжником, який валить тест на будь-якому зовнішньому виклику.
Негативний контроль (CI): QUALITY_INJECT=api-5xx (зламаний валідатор) і api-dup (сервер ігнорує Idempotency-Key)
мусять зробити цей файл червоним.
"""
import http.client
import importlib.util
import itertools
import json
import os
import sqlite3
import string
import threading
import urllib.request
from pathlib import Path

import jsonschema
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parent.parent
REQ_SCHEMA = json.loads((ROOT / 'docs' / 'api' / 'lead.request.schema.json').read_text(encoding='utf-8'))
RESP_SCHEMA = json.loads((ROOT / 'docs' / 'api' / 'lead.responses.schema.json').read_text(encoding='utf-8'))
REQ = jsonschema.Draft202012Validator(REQ_SCHEMA, format_checker=jsonschema.FormatChecker())
RESP = jsonschema.Draft202012Validator(RESP_SCHEMA)
INJECT = os.environ.get('QUALITY_INJECT') or None
PROFILE = settings(derandomize=True, database=None, deadline=None, max_examples=200,
                   suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])


@pytest.fixture(scope='module')
def api(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('api-contract')
    env = {'LEAD_DB': str(tmp / 'leads.db'), 'PBT_DATA_DIR': str(tmp), 'RATE_ANY_10MIN': '100000',
           'RATE_LEAD_10MIN': '100000', 'RATE_LEAD_DAY': '100000', 'TELEGRAM_BOT_TOKEN': 'quality-fake-token',
           'TELEGRAM_CHAT_ID': '1', 'LEAD_WEBHOOK_URL': '', 'TRUST_PROXY': ''}
    saved = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    real_urlopen = urllib.request.urlopen
    external = []

    def no_network(*a, **k):
        external.append(a[0] if a else k)
        raise AssertionError('external network call during API contract test')
    urllib.request.urlopen = no_network
    spec = importlib.util.spec_from_file_location('pbt_api_contract_app', ROOT / 'server' / 'app.py')
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    assert app._schema_ok.is_set()
    sent = []
    app.send = lambda channel, lead_id, data: sent.append((channel, lead_id))
    if INJECT == 'api-5xx':
        app.validate = lambda body: ({}, {})
    elif INJECT == 'api-dup':
        original = app.Handler.do_POST

        def ignore_key(self):
            del self.headers['Idempotency-Key']
            return original(self)
        app.Handler.do_POST = ignore_key
    srv = app.Server(('127.0.0.1', 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        yield {'app': app, 'port': port, 'db': tmp / 'leads.db', 'sent': sent, 'external': external}
    finally:
        srv.shutdown()
        srv.server_close()
        urllib.request.urlopen = real_urlopen
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def post(api, raw, ctype='application/json', origin=True, key=None):
    c = http.client.HTTPConnection('127.0.0.1', api['port'], timeout=15)
    headers = {'Content-Length': str(len(raw))}
    if ctype is not None:
        headers['Content-Type'] = ctype
    if origin:
        headers['Origin'] = f"http://127.0.0.1:{api['port']}"
    if key is not None:
        headers['Idempotency-Key'] = key
    try:
        c.request('POST', '/api/lead', body=raw, headers=headers)
        r = c.getresponse()
        data = r.read()
        return r.status, json.loads(data.decode('utf-8'))
    finally:
        c.close()


def rows(api):
    with sqlite3.connect(api['db']) as c:
        return c.execute('SELECT COUNT(*) FROM leads').fetchone()[0]


def stored(api, ref):
    with sqlite3.connect(api['db']) as c:
        return json.loads(c.execute('SELECT payload FROM leads WHERE id=?', (int(ref[4:]),)).fetchone()[0])


def check_response(api, status, body):
    errors = sorted(e.message for e in RESP.iter_errors({'status': status, 'body': body}))
    assert not errors, (status, body, errors[:3])
    assert status < 500, (status, body)
    if status == 201:
        canonical = stored(api, body['ref'])
        bad = sorted(e.message for e in REQ.iter_errors(canonical))
        assert not bad, (canonical, bad[:3])


SCALAR = st.one_of(st.none(), st.booleans(), st.integers(-10, 10 ** 6), st.floats(allow_nan=False, allow_infinity=False),
                   st.text(max_size=60), st.text(alphabet=string.digits + ' ', max_size=9))
FIELD = {
    'type': st.one_of(st.sampled_from(['rent', 'material', 'transport', 'other', ' rent ', 'RENT']), SCALAR),
    'method': st.one_of(st.sampled_from(['phone', 'telegram', 'viber', 'whatsapp']), SCALAR),
    'contact': st.one_of(st.sampled_from(['067 555 03 17', '+380675550317', '@plainbud_ok', '0675550317', '12']), SCALAR,
                         st.text(max_size=50)),
    'subject': st.one_of(st.sampled_from(['Екскаватор-амфібія', 'Щебінь 20-40', '']), SCALAR, st.text(min_size=150, max_size=170)),
    'hours': st.one_of(st.integers(-1, 6000), SCALAR), 'km': st.one_of(st.integers(-1, 4000), SCALAR),
    'place': st.one_of(SCALAR, st.text(min_size=155, max_size=165)), 'date': st.one_of(st.sampled_from(['', '2020-01-01', '9999-12-31', 'завтра']), SCALAR),
    'name': st.one_of(SCALAR, st.text(min_size=55, max_size=65)), 'comment': st.one_of(SCALAR, st.text(max_size=1100)),
    'website': st.one_of(st.just(''), st.just(None), SCALAR),
}
LEADISH = st.fixed_dictionaries({}, optional=FIELD).map(lambda d: json.dumps(d, ensure_ascii=False).encode())
JSONISH = st.recursive(st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=20)),
                       lambda kids: st.lists(kids, max_size=4) | st.dictionaries(st.text(max_size=8), kids, max_size=4),
                       max_leaves=12).map(lambda v: json.dumps(v).encode())
BODY = st.one_of(LEADISH, JSONISH, st.binary(max_size=200), st.binary(min_size=8190, max_size=8300))
KEY = st.one_of(st.none(), st.text(alphabet=string.ascii_letters + string.digits + '_-', min_size=8, max_size=40),
                st.sampled_from(['short', 'bad key!', 'x' * 101]))


@PROFILE
@given(raw=BODY, ctype=st.sampled_from(['application/json', 'application/json; charset=utf-8', 'text/plain', None]),
       origin=st.booleans(), key=KEY)
def test_any_body_gets_a_schema_status_never_5xx(api, raw, ctype, origin, key):
    status, body = post(api, raw, ctype, origin, key)
    check_response(api, status, body)


FRESH = itertools.count()
VALID = st.fixed_dictionaries({
    'type': st.sampled_from(['rent', 'material', 'transport']),
    'subject': st.text(alphabet='абвгдеєжзиіїйклмнопрстуфхцчшщьюя ', min_size=2, max_size=40).filter(lambda s: len(s.strip()) >= 2),
    'method': st.just('phone'),
    'contact': st.integers(0, 9999999).map(lambda n: f'067{n:07d}'),
    'comment': st.text(max_size=200),
})


@PROFILE
@given(lead=VALID, key=st.text(alphabet=string.ascii_letters + string.digits, min_size=12, max_size=40))
def test_same_idempotency_key_never_creates_a_second_lead(api, lead, key):
    key = f'{key}-{next(FRESH)}'                     # новий ключ на кожен приклад, детерміновано
    raw = json.dumps(lead, ensure_ascii=False).encode()
    before = rows(api)
    s1, b1 = post(api, raw, key=key)
    check_response(api, s1, b1)
    s2, b2 = post(api, raw, key=key)
    check_response(api, s2, b2)
    assert s1 == 201 and 'replayed' not in b1, (s1, b1)
    assert (s2, b2) == (201, {**b1, 'replayed': True}), (s2, b2)
    assert rows(api) == before + 1
    changed = json.dumps({**lead, 'comment': lead['comment'] + ' (змінено)'}, ensure_ascii=False).encode()
    s3, b3 = post(api, changed, key=key)
    check_response(api, s3, b3)
    assert (s3, b3) == (409, {'ok': False, 'error': 'idempotency_conflict'}) and rows(api) == before + 1


def test_delivery_goes_only_to_the_mock(api):
    raw = json.dumps({'type': 'rent', 'subject': 'Кран', 'method': 'phone', 'contact': '0675550317'}).encode()
    status, body = post(api, raw)
    check_response(api, status, body)
    for _ in range(100):                             # пакети по 50: вичерпати outbox
        if not api['app'].deliver_due(now=10 ** 12):
            break
    assert ('telegram', int(body['ref'][4:])) in api['sent']
    assert api['external'] == []

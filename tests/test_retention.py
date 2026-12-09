"""B7: строк зберігання заявок — fail-closed (ops/retention.py)."""
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ops.retention import retention_days, run  # noqa: E402

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _db(path):
    c = sqlite3.connect(path)
    c.executescript('''
      CREATE TABLE leads(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL, type TEXT NOT NULL,
        payload TEXT NOT NULL, ip_hash TEXT, ua TEXT, delivered TEXT, idem_key TEXT, payload_hash TEXT);
      CREATE TABLE outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER NOT NULL REFERENCES leads(id),
        channel TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
        next_at REAL NOT NULL DEFAULT 0, last_at REAL, last_error TEXT, delivered_at TEXT, UNIQUE(lead_id, channel));''')
    rows = [  # (вік, днів; delivered; стани outbox)
        (400, 'telegram', ['delivered']),            # 1 стара, доставлена → видаляється
        (400, None, []),                             # 2 стара, канал не налаштовано → лишається
        (400, 'telegram', ['delivered', 'failed']),  # 3 стара, один канал не доставив → лишається
        (400, None, ['pending']),                    # 4 стара, ще в черзі → лишається
        (10, 'telegram', ['delivered']),             # 5 свіжа → лишається
    ]
    for age, delivered, states in rows:
        cur = c.execute('INSERT INTO leads(created,type,payload,delivered) VALUES(?,?,?,?)',
                        ((NOW - timedelta(days=age)).isoformat(), 'rent', '{"name":"x"}', delivered))
        for i, st in enumerate(states):
            c.execute('INSERT INTO outbox(lead_id,channel,status) VALUES(?,?,?)', (cur.lastrowid, f'ch{i}', st))
    c.commit()
    c.close()


def _ids(path):
    with sqlite3.connect(path) as c:
        return [r[0] for r in c.execute('SELECT id FROM leads ORDER BY id')], \
               [r[0] for r in c.execute('SELECT lead_id FROM outbox ORDER BY id')]


def test_only_old_fully_delivered_leads_are_deleted(tmp_path):
    db = tmp_path / 'leads.db'
    _db(db)
    report = run(db, 365, apply=False, now=NOW)
    assert report['eligible'] == 1 and report['deleted'] == 0 and report['kept_undelivered'] == 3
    assert _ids(db)[0] == [1, 2, 3, 4, 5]                     # звіт нічого не видаляє
    report = run(db, 365, apply=True, now=NOW)
    assert report['deleted'] == 1
    leads, outbox = _ids(db)
    assert leads == [2, 3, 4, 5] and 1 not in outbox          # outbox видалено разом із заявкою


def test_boundary_is_strict(tmp_path):
    db = tmp_path / 'leads.db'
    _db(db)
    assert run(db, 400, apply=True, now=NOW)['deleted'] == 0  # рівно 400 днів — ще не старша за строк
    assert run(db, 399, apply=True, now=NOW)['deleted'] == 1


@pytest.mark.parametrize('raw,expected', [(None, None), ('', None), (' ', None), ('30', 30), ('1', 1)])
def test_retention_days_parses_only_positive_integers(raw, expected):
    assert retention_days(raw) == expected


@pytest.mark.parametrize('raw', ['0', '-5', '30d', '1.5', 'abc'])
def test_retention_days_rejects_garbage(raw):
    with pytest.raises(ValueError):
        retention_days(raw)


def test_without_owner_decision_nothing_is_deleted(tmp_path):
    db = tmp_path / 'leads.db'
    _db(db)
    env = {k: v for k, v in os.environ.items() if k != 'LEAD_RETENTION_DAYS'} | {'LEAD_DB': str(db)}
    out = subprocess.run([sys.executable, str(ROOT / 'ops/retention.py'), '--apply'], env=env,
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0 and 'не налаштовано' in out.stdout
    assert _ids(db)[0] == [1, 2, 3, 4, 5]


def test_bad_config_and_unmigrated_db_fail_closed(tmp_path):
    db = tmp_path / 'leads.db'
    _db(db)
    base = {**os.environ, 'LEAD_DB': str(db)}
    bad = subprocess.run([sys.executable, str(ROOT / 'ops/retention.py'), '--apply'],
                         env=base | {'LEAD_RETENTION_DAYS': '0'}, capture_output=True, text=True, timeout=30)
    assert bad.returncode == 1 and _ids(db)[0] == [1, 2, 3, 4, 5]
    legacy = tmp_path / 'legacy.db'
    with sqlite3.connect(legacy) as c:
        c.execute('CREATE TABLE leads(id INTEGER PRIMARY KEY, created TEXT, type TEXT, payload TEXT, delivered TEXT)')
    out = subprocess.run([sys.executable, str(ROOT / 'ops/retention.py'), '--apply'],
                         env=base | {'LEAD_DB': str(legacy), 'LEAD_RETENTION_DAYS': '30'},
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 1 and 'outbox' in out.stderr


def test_secure_delete_is_switched_on_before_any_delete(tmp_path, monkeypatch):
    """Затирання звільнених сторінок не можна лишати на розсуд збірки SQLite (у Debian воно ввімкнене за
    замовчуванням, в інших збірках — ні): інструмент вмикає його сам, до першого DELETE."""
    import ops.retention as retention
    db = tmp_path / 'leads.db'
    _db(db)
    seen, real = [], sqlite3.connect

    def spy(*a, **k):
        conn = real(*a, **k)
        conn.set_trace_callback(seen.append)
        return conn
    monkeypatch.setattr(retention.sqlite3, 'connect', spy)
    run(db, 365, apply=True, now=NOW)
    norm = [q.strip().upper() for q in seen]
    first_delete = next(i for i, q in enumerate(norm) if q.startswith('DELETE'))
    assert 'PRAGMA SECURE_DELETE=ON' in norm[:first_delete], norm[:first_delete]


def test_deleted_payload_bytes_do_not_remain_in_the_file(tmp_path):
    db = tmp_path / 'leads.db'
    _db(db)
    marker = 'ОСОБИСТИЙ-ТЕЛЕФОН-0671234567'
    with sqlite3.connect(db) as c:
        c.execute('UPDATE leads SET payload=? WHERE id=1', (marker,))
    run(db, 365, apply=True, now=NOW)
    assert marker.encode() not in db.read_bytes()

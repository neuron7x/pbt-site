"""Детермінована надійність рантайму в мінливому середовищі (власник 11.12): стрибок годинника, довгий простій
приймача, необмежений журнал на спільному диску. Приймач — синтетична заглушка; про справжню CRM нічого не доводить."""
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from test_leads import LEAD, srv  # noqa: F401
from test_outbox_state_machine import SECRET, Receiver, _row

ROOT = Path(__file__).resolve().parent.parent


def test_clock_jump_back_does_not_freeze_a_pending_retry(srv):
    """Годинник відкотили назад на 30 діб (NTP/RTC після простою): next_at, далі за стелю паузи 6 год, неможливий
    без стрибка — заявку слати одразу, а не через 30 діб."""
    r = Receiver([500, 200])
    try:
        s = srv(LEAD_WEBHOOK_URL=r.url, LEAD_WEBHOOK_SECRET=SECRET, DELIVERY_BACKOFF_S='3600')
        assert s.post(LEAD, 'k-clock-jump')[0] == 201
        end = time.monotonic() + 15
        while time.monotonic() < end and s.rows('SELECT attempts FROM outbox') != [(1,)]:
            time.sleep(.05)
        c = sqlite3.connect(s.db)
        c.execute('UPDATE outbox SET next_at = ?', (time.time() + 30 * 86400,))
        c.commit(); c.close()
        end = time.monotonic() + 10
        while time.monotonic() < end and s.rows('SELECT status FROM outbox') != [('delivered',)]:
            time.sleep(.05)
        assert _row(s) == ('delivered', 2, None, 1) and r.attempts == [1, 1]
    finally:
        r.close()


def test_default_retry_window_survives_a_weekend_outage(tmp_path):
    """Типові налаштування: остання спроба не раніше ніж через 48 год після першої (було 8 спроб ≈ 64 хв)."""
    code = (f"import importlib.util as u; s=u.spec_from_file_location('app',{str(ROOT / 'server/app.py')!r}); "
            "a=u.module_from_spec(s); s.loader.exec_module(a); "
            "print(sum(min(a.DELIVERY_BACKOFF_S * 2 ** (n - 1), a.DELIVERY_BACKOFF_MAX_S) for n in range(1, a.DELIVERY_MAX_ATTEMPTS)))")
    env = {'PATH': '/usr/bin:/bin', 'PBT_DATA_DIR': str(tmp_path)}
    out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, cwd=ROOT, timeout=60)
    assert out.returncode == 0, out.stderr
    assert float(out.stdout) >= 48 * 3600, out.stdout


def test_log_rotates_within_its_disk_budget(srv):
    """LOG_MAX_MB: журнал ротується сам (user-юніт без logrotate на спільному /home): ≤ 6 поколінь, кожне ≈ межі."""
    s = srv(LOG_MAX_MB='0.002')
    for i in range(60):
        s.post(LEAD, f'k-log-{i}')
    gens = sorted(p.name for p in s.data.glob('server.log*'))
    assert 'server.log.1' in gens and len(gens) <= 6, gens
    assert all(p.stat().st_size <= 2 * 0.002 * 1024 * 1024 for p in s.data.glob('server.log*')), gens

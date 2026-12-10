"""Аудит 10.12 (H1): повільний читач медіа не займає сервер назавжди.

Раніше тайм-аут сокета обмежував лише бездіяльність: клієнт, що читає по шматочку частіше за 20 с, тримав потік
годинами, а 128 таких запитів займали всі слоти (статика, /api/lead і /api/health — недоступні; сторож перезапускав
сервіс щохвилини). Тепер: (1) відповідь медіа має абсолютний дедлайн MEDIA_BASE_S + обсяг / MEDIA_MIN_RATE — після нього
з'єднання закривається; (2) один клієнт — не більше MEDIA_PER_CLIENT одночасних відповідей медіа (далі 429), а квота
звільняється, щойно відповідь закрита.

Умови спростування: повільний читач отримує весь файл попри дедлайн; (MEDIA_PER_CLIENT + 1)-й одночасний запит не
відкинутий; після закриття відповідей квота не повертається; звичайний клієнт отримує 429.
"""
import socket
import time
from pathlib import Path

from test_leads import srv  # noqa: F401  (фікстура srv)

CLIP = '/media/video/hero-tall.mp4'


def _open_slow(s, xff):
    c = socket.socket(); c.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    c.connect(('127.0.0.1', s.port))
    c.sendall(f'GET {CLIP} HTTP/1.1\r\nHost: x\r\nX-Forwarded-For: {xff}\r\n\r\n'.encode())
    return c


def _status(c):
    c.settimeout(5)
    head = b''
    while b'\r\n' not in head:
        chunk = c.recv(1)
        if not chunk:
            break
        head += chunk
    return int(head.split()[1]) if head else 0


def test_slow_reader_is_cut_at_the_absolute_deadline(srv):  # noqa: F811
    s = srv(TRUST_PROXY='1', MEDIA_BASE_S='1', MEDIA_MIN_RATE='1000000000')
    c = _open_slow(s, '198.51.100.7')
    assert _status(c) == 200
    time.sleep(2.5)                                                   # повільніше за дедлайн (≈ 1 с)
    got, t0 = 0, time.monotonic()
    c.settimeout(3)
    try:
        while time.monotonic() - t0 < 20:
            chunk = c.recv(65536)
            if not chunk:
                break
            got += len(chunk)
    except (ConnectionResetError, socket.timeout):
        pass
    c.close()
    size = (Path(__file__).resolve().parent.parent / 'web' / CLIP.lstrip('/')).stat().st_size
    assert 0 < got < size, (got, size)                               # почав віддавати, але не до кінця — потік звільнено


def test_one_client_cannot_hold_more_than_its_share_of_media_slots(srv):  # noqa: F811
    s = srv(TRUST_PROXY='1', MEDIA_PER_CLIENT='3')
    held = [_open_slow(s, '203.0.113.5') for _ in range(3)]
    assert [_status(c) for c in held] == [200, 200, 200]
    extra = _open_slow(s, '203.0.113.5')
    assert _status(extra) == 429                                      # четвертий від того самого клієнта
    other = _open_slow(s, '192.0.2.9')
    assert _status(other) == 200                                      # інший клієнт не постраждав
    for c in held + [extra, other]:
        c.close()
    for _ in range(50):                                               # квота повертається після закриття
        again = _open_slow(s, '203.0.113.5')
        code = _status(again); again.close()
        if code == 200:
            break
        time.sleep(.1)
    assert code == 200

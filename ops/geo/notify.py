"""sd_notify без залежностей: READY=1 / WATCHDOG=1 у сокет NOTIFY_SOCKET (systemd Type=notify, WatchdogSec).
Немає змінної (запуск поза systemd) — тихо нічого не робить."""
import os
import socket


def notify(state):
    addr = os.environ.get('NOTIFY_SOCKET')
    if not addr:
        return False
    if addr.startswith('@'):
        addr = '\0' + addr[1:]                        # абстрактний простір імен Linux
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        s.connect(addr)
        s.sendall(state.encode())
    return True

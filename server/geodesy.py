"""Геодезична відстань на еліпсоїді WGS84 — обернена задача Вінсенті (Vincenty 1975). Лише stdlib.

Точність ≈ 0,5 мм; ітерація не збігається тільки для майже антиподних точок — тоді повертаємо None (fail-closed),
а не наближення. Перевірка — tests/test_geodesy.py на еталонних лініях (екватор, меридіан, Flinders Peak–Buninyong)."""
import math

A = 6378137.0                     # велика піввісь WGS84, м
F = 1 / 298.257223563             # стиснення WGS84
B = A * (1 - F)


def inverse(lat1, lon1, lat2, lon2):
    """Метри між (lat1, lon1) і (lat2, lon2) у градусах; None — якщо ітерація не збіглася за 200 кроків."""
    u1, u2 = math.atan((1 - F) * math.tan(math.radians(lat1))), math.atan((1 - F) * math.tan(math.radians(lat2)))
    su1, cu1, su2, cu2 = math.sin(u1), math.cos(u1), math.sin(u2), math.cos(u2)
    big_l = lam = math.radians(lon2 - lon1)
    for _ in range(200):
        sl, cl = math.sin(lam), math.cos(lam)
        ss = math.hypot(cu2 * sl, cu1 * su2 - su1 * cu2 * cl)
        if ss == 0:
            return 0.0                                                   # та сама точка
        cs = su1 * su2 + cu1 * cu2 * cl
        sigma = math.atan2(ss, cs)
        sa = cu1 * cu2 * sl / ss
        c2a = 1 - sa * sa
        c2m = cs - 2 * su1 * su2 / c2a if c2a else 0.0                   # екваторіальна лінія: cos²α = 0
        c = F / 16 * c2a * (4 + F * (4 - 3 * c2a))
        prev, lam = lam, big_l + (1 - c) * F * sa * (sigma + c * ss * (c2m + c * cs * (2 * c2m * c2m - 1)))
        if abs(lam - prev) < 1e-12:
            break
    else:
        return None
    u2_ = c2a * (A * A - B * B) / (B * B)
    k_a = 1 + u2_ / 16384 * (4096 + u2_ * (-768 + u2_ * (320 - 175 * u2_)))
    k_b = u2_ / 1024 * (256 + u2_ * (-128 + u2_ * (74 - 47 * u2_)))
    ds = k_b * ss * (c2m + k_b / 4 * (cs * (2 * c2m * c2m - 1) - k_b / 6 * c2m * (4 * ss * ss - 3) * (4 * c2m * c2m - 3)))
    return B * k_a * (sigma - ds)

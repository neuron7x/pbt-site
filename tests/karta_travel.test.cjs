'use strict';
/* Модель часу автопоїзда (web/js/karta-travel.mjs): час = довжина маршруту ÷ середня швидкість руху, зона — шлях до v·T. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const FILE = path.join(__dirname, '..', 'web', 'js', 'karta-travel.mjs');
const load = () => { assert.ok(fs.existsSync(FILE), 'web/js/karta-travel.mjs відсутній'); return import('../web/js/karta-travel.mjs'); };

test('час автопоїзда — довжина маршруту ÷ швидкість, угору до хвилини; типова швидкість 40 км/год', async () => {
  const { minutes, SPEED } = await load();
  assert.deepEqual({ ...SPEED }, { min: 10, max: 90, typical: 40 });
  assert.equal(minutes(40, 40), 60);                       // рівно година — не 61 через похибку ділення
  assert.equal(minutes(151.2, 40), 227);                   // 3,78 год = 226,8 хв → 227
  assert.equal(minutes(151.2, 60), 152);
  assert.equal(minutes(0.1, 40), 1);                       // 9 секунд — уже хвилина, не нуль
  assert.equal(Object.is(minutes(0, 40), 0), true);        // нуль, а не −0
  assert.equal(minutes(151.2, undefined), 227);            // швидкість не задано — типова
});

test('швидкість поза межами моделі замінюється типовою; довжина, що не є числом, не дає часу', async () => {
  const { minutes, speed } = await load();
  for (const bad of [0, 9.99, 90.01, -40, NaN, Infinity, '50', null, undefined, {}]) assert.equal(speed(bad), 40, String(bad));
  assert.equal(speed(10), 10); assert.equal(speed(90), 90); assert.equal(speed(47.5), 47.5);       // межі включно
  for (const bad of [-0.1, NaN, Infinity, '12', null, undefined]) assert.equal(minutes(bad, 40), null, String(bad));
  assert.equal(minutes(100, 0), 150);                      // нульова швидкість не дає нескінченності: типова 40
});

test('властивості на сітці: час цілий і невід’ємний, росте з довжиною, спадає зі швидкістю, ніколи не менший за точний', async () => {
  const { minutes } = await load();
  for (let v = 10; v <= 90; v += 2.5) {
    let prev = 0;
    for (let km = 0; km <= 1200; km += 7.3) {
      const m = minutes(km, v);
      assert.ok(Number.isInteger(m) && m >= prev, `${km} км, ${v} км/год: ${m} після ${prev}`);
      assert.ok(m >= km / v * 60 - 1e-6 && m < km / v * 60 + 1, `${km} км, ${v} км/год: ${m}`);
      assert.ok(m >= minutes(km, Math.min(90, v + 2.5)), `швидше — не довше: ${km} км, ${v} км/год`);
      prev = m;
    }
  }
});

test('зона досяжності — радіус v·T до десятих кілометра і узгоджена з часом на своїй межі', async () => {
  const { reachKm, minutes } = await load();
  assert.equal(reachKm(60, 40), 40); assert.equal(reachKm(90, 40), 60); assert.equal(reachKm(30, 45), 22.5); assert.equal(reachKm(120, 90), 180);
  assert.equal(reachKm(60, 500), 40);                      // швидкість поза межами — типова
  for (const T of [30, 60, 90, 120]) for (let v = 10; v <= 90; v += 1) {
    const d = reachKm(T, v);
    assert.ok(Math.abs(d - v * T / 60) <= 0.05 + 1e-9, `${T} хв, ${v} км/год: ${d}`);
    assert.ok(Math.abs(minutes(d, v) - T) <= 1, `${T} хв, ${v} км/год: межа зони за ${minutes(d, v)} хв`);
  }
});

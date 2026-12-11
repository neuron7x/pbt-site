'use strict';
/* Норми габаритів (web/js/karta-norms.mjs): пороги — рівно з актів (docs/geo/NORMS.md); межа включно не є перевищенням. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const FILE = path.join(__dirname, '..', 'web', 'js', 'karta-norms.mjs');
const load = () => { assert.ok(fs.existsSync(FILE), 'web/js/karta-norms.mjs відсутній'); return import('../web/js/karta-norms.mjs'); };
const keys = (assess, d) => assess(d).map(x => x.key);

test('типовий автопоїзд 4,0 × 2,55 × 16,5 м, 40 т — без дозволу, але з межею місцевих доріг і спеки', async () => {
  const { assess } = await load();
  assert.deepEqual(keys(assess, {}), ['ok', 'local', 'heat']);
  assert.deepEqual(keys(assess, { h: 4, w: 2.6, l: 22, t: 40 }), ['ok', 'local', 'heat']);       // рівно на межі — ще норма
  assert.deepEqual(keys(assess, { t: 24 }), ['ok']);                                             // 24 т — і місцеві дороги в нормі
});

test('кожне перевищення називається числом, дозвіл потрібен від першого сантиметра понад норму', async () => {
  const { assess } = await load();
  const [first] = assess({ h: 4.05, w: 2.65, l: 22.5, t: 40.5 });
  assert.equal(first.key, 'permit');
  for (const part of ['ширина 2,65 м понад 2,6 м', 'висота 4,05 м понад 4 м', 'довжина 22,5 м понад 22 м', 'маса 40,5 т понад 40 т']) assert.ok(first.text.includes(part), part);
});

test('пороги супроводу й погоджень — постанова № 30: прикриття 3,5/24, поліція 3,75/30, залізниця 5/26/4,5/52, обстеження 60', async () => {
  const { assess } = await load();
  assert.deepEqual(keys(assess, { w: 3.5, l: 24, t: 24 }), ['permit']);                          // рівно пороги — без супроводу
  assert.deepEqual(keys(assess, { w: 3.51, t: 24 }), ['permit', 'escort']);
  assert.deepEqual(keys(assess, { l: 24.5, t: 24 }), ['permit', 'escort']);
  assert.deepEqual(keys(assess, { w: 3.76, t: 24 }), ['permit', 'escort', 'police']);
  assert.deepEqual(keys(assess, { l: 30.5, t: 24 }), ['permit', 'escort', 'police', 'rail']);
  assert.deepEqual(keys(assess, { h: 4.5, t: 24 }), ['permit']);
  assert.deepEqual(keys(assess, { h: 4.51, t: 24 }), ['permit', 'wires', 'rail']);
  assert.deepEqual(keys(assess, { t: 52 }), ['permit', 'local', 'heat']);
  assert.deepEqual(keys(assess, { t: 52.5 }), ['permit', 'rail', 'local', 'heat']);
  assert.deepEqual(keys(assess, { t: 60 }), ['permit', 'rail', 'local', 'heat']);
  assert.deepEqual(keys(assess, { t: 60.5 }), ['permit', 'rail', 'survey', 'local', 'heat']);
});

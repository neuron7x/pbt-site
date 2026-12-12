'use strict';
/* Теги дороги OSM → панель карти (web/js/karta-road.mjs): дослівно, без домислів; обмеження порівнюються з габаритами. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const FILE = path.join(__dirname, '..', 'web', 'js', 'karta-road.mjs');
const load = () => { assert.ok(fs.existsSync(FILE), 'web/js/karta-road.mjs відсутній'); return import('../web/js/karta-road.mjs'); };

test('матеріал, стан, смуги, ширина, швидкість і споруди — українськими словами; невідоме значення — як записано', async () => {
  const { describe } = await load();
  const { rows, warnings } = describe({ surface: 'asphalt', smoothness: 'bad', lanes: '2', width: '7.5', maxspeed: '90', bridge: 'yes', toll: 'yes' });
  assert.deepEqual(rows, [['Покриття (OSM)', 'асфальт'], ['Стан покриття', 'поганий'], ['Смуг', '2'], ['Ширина проїзної частини', '7,5 м'],
    ['Обмеження швидкості', '90 км/год'], ['Споруди', 'міст, платна дорога']]);
  assert.deepEqual(warnings, []);
  assert.deepEqual(describe({ surface: 'plastic', maxspeed: 'UA:urban' }).rows, [['Покриття (OSM)', 'plastic'], ['Обмеження швидкості', 'UA:urban']]);
  assert.deepEqual(describe({ tracktype: 'grade4' }).rows, [['Тип ґрунтівки', 'переважно ґрунт']]);
  assert.deepEqual(describe({ tracktype: 'grade4', surface: 'dirt' }).rows, [['Покриття (OSM)', 'ґрунт']]);   // матеріал важливіший за клас ґрунтівки
});

test('немає шару, тегів або сміття замість тегів — немає рядків, а не помилка', async () => {
  const { describe } = await load();
  for (const bad of [null, undefined, 'asphalt', 42, {}, { surface: '' }, { surface: '   ' }, { surface: 7 }]) assert.deepEqual(describe(bad), { rows: [], warnings: [] }, JSON.stringify(bad));
});

test('обмеження маси й габаритів — проти введених габаритів; межа включно ще проходить', async () => {
  const { describe } = await load();
  const keys = (osm, dims) => describe(osm, dims).warnings.map(w => w.key);
  assert.deepEqual(keys({ maxweight: '30' }), ['over']);                       // типовий автопоїзд 40 т
  assert.match(describe({ maxweight: '30 t' }).warnings[0].text, /маса 40 т понад 30 т/);
  assert.deepEqual(keys({ maxweight: '40' }), []);                             // рівно межа
  assert.deepEqual(keys({ maxweight: '30' }, { t: 24 }), []);
  assert.deepEqual(keys({ maxheight: '4,2 м' }, { h: 4.5 }), ['over']);
  assert.deepEqual(keys({ maxheight: '4.5' }, { h: 4.5 }), []);
  assert.deepEqual(keys({ maxwidth: '2.5' }), ['over']);                       // типова ширина 2,55 м
  assert.deepEqual(keys({ maxlength: '12' }), ['over']);
  assert.deepEqual(keys({ maxaxleload: '8' }), ['axle']);                      // схеми осей карта не знає — лише застереження
  assert.deepEqual(describe({ maxweight: '30' }).rows, [['Обмеження: маса', '30 т']]);
});

test('нерозібране обмеження й заборони для вантажних — окремі застереження, не мовчання', async () => {
  const { describe, number } = await load();
  for (const raw of ["12'6\"", 'default', 'none', '3500 lbs', '']) assert.equal(number(raw), null, raw);
  for (const [raw, v] of [['30', 30], ['4,2 м', 4.2], ['12.5 t', 12.5], [' 7 т ', 7]]) assert.equal(number(raw), v, raw);
  const odd = describe({ maxheight: "12'6\"" });
  assert.deepEqual(odd.rows, []);
  assert.equal(odd.warnings[0].key, 'unparsed');
  assert.match(odd.warnings[0].text, /висота.*12'6"/);
  assert.deepEqual(describe({ hgv: 'no' }).warnings.map(w => w.key), ['over']);
  assert.deepEqual(describe({ hgv: 'destination' }).warnings.map(w => w.key), ['local']);
  for (const open of ['yes', 'designated', 'permissive']) assert.deepEqual(describe({ hgv: open }).warnings, [], open);
  for (const closed of ['private', 'agricultural', 'forestry', 'permit', 'unknown_value']) {      // рецензія PR 140: не мовчати
    const [w] = describe({ hgv: closed }).warnings;
    assert.equal(w.key, 'local', closed); assert.match(w.text, new RegExp(`hgv=${closed}`));
  }
});

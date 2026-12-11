/* Карта-інструмент /karta/ (docs/geo/SPEC.md): MapLibre GL + наш файл PMTiles; клік → поселення, дорога, маршрут від бази.
   Розмітка — лише createElement/textContent; політика Trusted Types відкриває один стік: URL воркера з нашого origin. */
import * as ml from '../vendor/maplibre-gl.mjs';

const $ = id => document.getElementById(id);
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
const api = async (path) => { const r = await fetch(`../api/geo/${path}`); const j = await r.json().catch(() => ({})); if (!r.ok || !j.ok) throw new Error(j.error || String(r.status)); return j; };
const km = v => v == null ? '—' : `${String(v).replace('.', ',')} км`;
const hm = m => m < 60 ? `${m} хв` : `${Math.floor(m / 60)} год ${String(m % 60).padStart(2, '0')} хв`;

if (window.trustedTypes) {
  ml.setTrustedTypesPolicy(window.trustedTypes.createPolicy('pbt', {
    createHTML: () => { throw new TypeError('HTML sink is closed'); },
    createScriptURL: u => { if (new URL(u, location.href).origin !== location.origin) throw new TypeError('foreign script'); return u; } }));
}
ml.addProtocol('pmtiles', new window.pmtiles.Protocol().tile);

const BASE = { lat: 49.5883, lon: 34.5514 };
const KIND = { city: 'місто', town: 'місто', village: 'село', hamlet: 'хутір' };
const ROAD = { motorway: 'автомагістраль', trunk: 'магістральна', primary: 'головна', secondary: 'регіональна', tertiary: 'місцева',
  unclassified: 'місцева без класу', residential: 'вулиця', service_other: 'під’їзд' };
const SURFACE = { paved_smooth: 'тверде, рівне', paved: 'тверде', paved_rough: 'тверде, розбите', compacted: 'ущільнене', dirt: 'ґрунт',
  gravel: 'гравій', path: 'стежка', impassable: 'непроїзне' };

/* стиль: генералізація за масштабом — здалеку магістралі й великі міста, зблизька все до ґрунтових доріг і будівель */
const road = (id, classes, minzoom, color, w0, w1, extra = {}) => ({ id, type: 'line', source: 'ua', 'source-layer': 'transportation', minzoom,
  filter: ['all', ['==', ['geometry-type'], 'LineString'], ['match', ['get', 'class'], classes, true, false]],
  layout: { 'line-cap': 'round', 'line-join': 'round' },
  paint: { 'line-color': color, 'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], minzoom, w0, 16, w1], ...extra } });
const label = (id, classes, minzoom, size, color, font = 'Noto Sans Regular') => ({ id, type: 'symbol', source: 'ua', 'source-layer': 'place', minzoom,
  filter: ['match', ['get', 'class'], classes, true, false],
  layout: { 'text-field': ['coalesce', ['get', 'name:uk'], ['get', 'name']], 'text-font': [font], 'text-size': size, 'text-max-width': 8,
    'symbol-sort-key': ['get', 'rank'], 'text-padding': 4 },
  paint: { 'text-color': color, 'text-halo-color': '#04122A', 'text-halo-width': 1.4 } });
const style = {
  version: 8, glyphs: `${location.origin}/fonts/glyphs/{fontstack}/{range}.pbf`,
  sources: { ua: { type: 'vector', url: `pmtiles://${location.origin}/geo/ukraine.pmtiles` },
    route: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } } },
  layers: [
    { id: 'bg', type: 'background', paint: { 'background-color': '#071B33' } },
    { id: 'wood', type: 'fill', source: 'ua', 'source-layer': 'landcover', filter: ['==', ['get', 'class'], 'wood'], paint: { 'fill-color': '#0A2740', 'fill-opacity': .7 } },
    { id: 'water', type: 'fill', source: 'ua', 'source-layer': 'water', paint: { 'fill-color': '#0A3F86' } },
    { id: 'river', type: 'line', source: 'ua', 'source-layer': 'waterway', minzoom: 8, paint: { 'line-color': '#0A3F86', 'line-width': ['interpolate', ['linear'], ['zoom'], 8, .6, 14, 2.4] } },
    { id: 'building', type: 'fill', source: 'ua', 'source-layer': 'building', minzoom: 13, paint: { 'fill-color': '#12345C', 'fill-outline-color': '#1D4A7C' } },
    { id: 'oblast', type: 'line', source: 'ua', 'source-layer': 'boundary', filter: ['==', ['get', 'admin_level'], 4], paint: { 'line-color': '#4A6F9A', 'line-width': 1, 'line-dasharray': [3, 2] } },
    { id: 'border', type: 'line', source: 'ua', 'source-layer': 'boundary', filter: ['==', ['get', 'admin_level'], 2], paint: { 'line-color': '#EAF4FF', 'line-width': 1.4, 'line-opacity': .7 } },
    road('track', ['track', 'path'], 13, '#2F4D70', .6, 2, { 'line-dasharray': [2, 2] }),
    road('minor', ['minor', 'service'], 12, '#35597F', .6, 5),
    road('tertiary', ['tertiary'], 10, '#4A78A8', .7, 7),
    road('secondary', ['secondary'], 8, '#5E94C8', .8, 9),
    road('primary', ['primary'], 6, '#8CCBEF', .8, 11),
    road('trunk', ['trunk', 'motorway'], 4, '#AAE4FC', 1, 13),
    { id: 'rail', type: 'line', source: 'ua', 'source-layer': 'transportation', minzoom: 9, filter: ['==', ['get', 'class'], 'rail'], paint: { 'line-color': '#6B7F99', 'line-width': 1, 'line-dasharray': [4, 3] } },
    { id: 'route-auto', type: 'line', source: 'route', filter: ['==', ['get', 'profile'], 'auto'], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#FFFFFF', 'line-width': 3, 'line-dasharray': [1, 2], 'line-opacity': .85 } },
    { id: 'route-truck', type: 'line', source: 'route', filter: ['==', ['get', 'profile'], 'truck'], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#FDC501', 'line-width': 4.5 } },
    { id: 'road-ref', type: 'symbol', source: 'ua', 'source-layer': 'transportation_name', minzoom: 9, filter: ['has', 'ref'],
      layout: { 'symbol-placement': 'line', 'text-field': ['get', 'ref'], 'text-font': ['Noto Sans Medium'], 'text-size': 11, 'symbol-spacing': 420 },
      paint: { 'text-color': '#AAE4FC', 'text-halo-color': '#04122A', 'text-halo-width': 1.6 } },
    { id: 'road-name', type: 'symbol', source: 'ua', 'source-layer': 'transportation_name', minzoom: 13,
      layout: { 'symbol-placement': 'line', 'text-field': ['coalesce', ['get', 'name:uk'], ['get', 'name']], 'text-font': ['Noto Sans Regular'], 'text-size': 11, 'symbol-spacing': 320 },
      paint: { 'text-color': '#C6D6EC', 'text-halo-color': '#04122A', 'text-halo-width': 1.4 } },
    label('hamlet', ['hamlet', 'isolated_dwelling'], 13, 11, '#9DB7D6'),
    label('village', ['village', 'suburb'], 10.5, 12, '#C6D6EC'),
    label('town', ['town'], 7.5, 13.5, '#EAF4FF', 'Noto Sans Medium'),
    label('city', ['city'], 4, ['interpolate', ['linear'], ['zoom'], 4, 12, 10, 18], '#FFFFFF', 'Noto Sans Medium'),
  ] };

const map = new ml.Map({ container: 'ktMap', style, center: [31.4, 48.9], zoom: 5.4, minZoom: 4, maxZoom: 16, hash: true, attributionControl: false,
  maxBounds: [[18, 42.5], [44.5, 54]], dragRotate: false, pitchWithRotate: false });
map.touchZoomRotate.disableRotation();
map.addControl(new ml.NavigationControl({ showCompass: false }), 'top-left');
window.pbtMap = map;   // не ktMap: id елемента <div id="ktMap"> сам стає window.ktMap до запуску модуля

/* polyline6 рушія → [lon, lat] */
const decode = s => { const out = []; let i = 0, lat = 0, lon = 0;
  const next = () => { let r = 0, sh = 0, b; do { b = s.charCodeAt(i++) - 63; r |= (b & 31) << sh; sh += 5; } while (b >= 32); return r & 1 ? ~(r >> 1) : r >> 1; };
  while (i < s.length) { lat += next(); lon += next(); out.push([lon / 1e6, lat / 1e6]); } return out; };

const panel = $('ktPanel');
const show = (...nodes) => panel.replaceChildren(...nodes.filter(Boolean));
const rows = list => { const ul = el('ul', 'kt-rows'); for (const [k, v, cls] of list) { if (v == null || v === '') continue; const li = el('li', cls); li.append(el('span', '', k), el('b', '', v)); ul.append(li); } return ul; };
const pin = new ml.Marker({ color: '#76CAFC' });
let seq = 0;

async function inspect(lat, lon, title) {
  const my = ++seq, at = `${lat.toFixed(6)},${lon.toFixed(6)}`;
  pin.setLngLat([lon, lat]).addTo(map);
  show(el('p', 'kt-eyebrow', 'Точка'), el('h1', 'kt-h', title || 'Шукаємо…'), el('p', 'kt-coord', `${lat.toFixed(5)}° пн. ш., ${lon.toFixed(5)}° сх. д.`));
  const [loc, rt] = await Promise.allSettled([api(`locate?at=${at}`), api(`route?from=${BASE.lat},${BASE.lon}&to=${at}`)]);
  if (my !== seq) return;                                                   // новіший клік уже в роботі
  const L = loc.status === 'fulfilled' ? loc.value : null, R = rt.status === 'fulfilled' ? rt.value : null;
  const place = L && L.place, rd = L && L.road;
  const name = title || (place ? place.name : 'Точка на карті');
  const nodes = [el('p', 'kt-eyebrow', place ? `${KIND[place.kind] || place.kind}${place.km > .3 && !title ? ` · за ${km(place.km)}` : ''}` : 'Точка'),
    el('h1', 'kt-h', name), el('p', 'kt-coord', `${lat.toFixed(5)}° пн. ш., ${lon.toFixed(5)}° сх. д.`)];
  if (rd) nodes.push(rows([['Дорога', rd.names.join(' · ') || 'без назви'], ['Клас', ROAD[rd.class] || rd.class], ['Покриття', SURFACE[rd.surface] || rd.surface],
    ['Споруда', rd.bridge ? 'міст' : rd.tunnel ? 'тунель' : null]]));
  if (R) {
    nodes.push(el('p', 'kt-eyebrow', 'Від бази · Полтава'), rows([['По прямій (WGS84)', km(R.geodesic_km)],
      ['Легковий', `${km(R.auto.km)} · ${hm(R.auto.min)}`],
      ['Автопоїзд із тралом', R.truck ? `${km(R.truck.km)} · ${hm(R.truck.min)}` : 'проїзду немає', 'is-truck']]),
    el('p', 'kt-note', R.truck ? 'Автопоїзд: 4,0 × 2,55 × 16,5 м, 40 т. Негабарит і дозволи погоджуємо окремо.'
      : 'До цієї точки автопоїзд 40 т за даними карти не доїде: обмеження для вантажних. Оберіть точку на ширшій дорозі поруч або зателефонуйте — підберемо під’їзд.'));
    map.getSource('route').setData({ type: 'FeatureCollection', features: ['auto', 'truck'].filter(p => R[p]).map(p => ({ type: 'Feature', properties: { profile: p }, geometry: { type: 'LineString', coordinates: decode(R[p].shape) } })) });
  } else {
    map.getSource('route').setData({ type: 'FeatureCollection', features: [] });
    nodes.push(el('p', 'kt-note kt-err', rt.reason && rt.reason.message === 'no_route' ? 'Дорогою сюди не доїхати: поруч немає проїзної дороги.' : 'Маршрути тимчасово недоступні. Відстань підкажемо телефоном.'));
  }
  show(...nodes);
}
map.on('click', e => { if (!e.originalEvent.defaultPrevented) inspect(e.lngLat.lat, e.lngLat.lng); });

/* наші об'єкти — один файл даних media/map/objects.json */
function card(o) {
  seq++;
  const nodes = [el('p', 'kt-eyebrow', o.kind === 'base' ? 'База' : 'Об’єкт'), el('h1', 'kt-h', o.name)];
  for (const src of o.photos || []) { const img = el('img', 'kt-photo'); img.src = `../${src}`; img.alt = o.name; img.loading = 'lazy'; img.decoding = 'async'; nodes.push(img); }
  nodes.push(rows([['Статус', o.status], ['Роботи', o.work], ['Дата', o.date], ['Замовник', o.client], ['Техніка', (o.machines || []).join(', ')]]), o.note ? el('p', 'kt-note', o.note) : null);
  show(...nodes);
}
fetch('../media/map/objects.json').then(r => r.json()).then(d => {
  for (const o of d.objects) {
    const b = el('button', 'kt-flag'); b.type = 'button'; b.title = o.name; b.setAttribute('aria-label', o.name);
    b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); card(o); });
    new ml.Marker({ element: b, anchor: 'bottom-left', offset: [-5, 0] }).setLngLat([o.lon, o.lat]).addTo(map);
  }
}).catch(() => {});

/* пошук поселення */
const q = $('ktQ'), hits = $('ktHits');
let timer = 0, token = 0;
const pick = p => { hits.hidden = true; q.value = p.name; map.flyTo({ center: [p.lon, p.lat], zoom: Math.max(map.getZoom(), p.kind === 'city' ? 10.5 : 12.5) }); inspect(p.lat, p.lon, p.name); };
const find = async () => {
  const text = q.value.trim(), my = ++token;
  if (text.length < 2) { hits.hidden = true; return []; }
  const places = await api(`search?q=${encodeURIComponent(text)}`).then(j => j.places, () => []);
  if (my !== token) return [];
  hits.replaceChildren(...(places.length ? places : [null]).map(p => { const li = el('li');
    if (!p) { li.append(el('small', '', 'Нічого не знайдено')); return li; }
    const b = el('button'); b.type = 'button'; b.append(el('span', '', p.name), el('small', '', KIND[p.kind] || p.kind)); b.addEventListener('click', () => pick(p)); li.append(b); return li; }));
  hits.hidden = false;
  return places;
};
q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(find, 220); });
$('ktSearch').addEventListener('submit', async e => { e.preventDefault(); clearTimeout(timer); const p = await find(); if (p[0]) pick(p[0]); });
addEventListener('keydown', e => { if (e.key === 'Escape') hits.hidden = true; });

/* дата даних — прямо в інтерфейсі; без даних кажемо це прямо */
api('meta').then(m => { const d = new Date(m.osm_timestamp);
  $('ktData').textContent = `Дані OSM станом на ${d.toLocaleDateString('uk-UA', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'Europe/Kyiv' })}`; },
() => { const n = $('ktData'); n.textContent = 'Картографічні дані ще не встановлено'; n.classList.add('is-off'); });

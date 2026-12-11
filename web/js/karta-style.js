/* Стиль карти /karta/ — власний, у палітрі сайту; схема тайлів OpenMapTiles (атрибути звірено на зібраних тайлах 11.12.2026).
   Картографічна генералізація: що дрібніший масштаб, то менше класів; клас дороги читається шириною й яскравістю,
   стан — малюнком лінії: суцільна — тверде покриття, штрих — без твердого покриття, рідкий пунктир — будується,
   бліда — проїзд закрито (access=no), світлий кант — міст, приглушена — тунель. Золото — лише наші об'єкти й маршрут тралу. */
const INK = '#04122A', UK = ['coalesce', ['get', 'name:uk'], ['get', 'name']];
const src = { source: 'ua' };
const w = (z0, w0, w1) => ['interpolate', ['exponential', 1.6], ['zoom'], z0, w0, 16, w1, 18, w1 * 2.2];
const cls = (...c) => ['match', ['get', 'class'], c, true, false];
const line = ['==', ['geometry-type'], 'LineString'];
const state = (extra = []) => ['all', line, ['!=', ['get', 'brunnel'], 'tunnel'], ...extra];

/* одна дорога = кант + заливка; окремо «без твердого покриття» (штрих) і тунель (приглушено) */
function road(id, classes, z0, color, w0, w1) {
  const base = { type: 'line', ...src, 'source-layer': 'transportation', minzoom: z0 };
  const round = { 'line-cap': 'round', 'line-join': 'round' };
  const open = ['case', ['==', ['get', 'access'], 'no'], .3, 1];
  return [
    { id: `${id}-case`, ...base, minzoom: Math.max(z0, 9), filter: state([cls(...classes), ['!=', ['get', 'surface'], 'unpaved']]), layout: round,
      paint: { 'line-color': ['case', ['==', ['get', 'brunnel'], 'bridge'], '#EAF4FF', INK], 'line-width': w(z0, w0 + 1.2, w1 + 3),
        'line-opacity': ['case', ['==', ['get', 'brunnel'], 'bridge'], .9, .55] } },
    { id, ...base, filter: state([cls(...classes), ['!=', ['get', 'surface'], 'unpaved']]), layout: round,
      paint: { 'line-color': color, 'line-width': w(z0, w0, w1), 'line-opacity': open } },
    { id: `${id}-unpaved`, ...base, filter: state([cls(...classes), ['==', ['get', 'surface'], 'unpaved']]),
      paint: { 'line-color': color, 'line-width': w(z0, w0 * .8, w1 * .7), 'line-dasharray': [2.2, 1.6], 'line-opacity': open } },
    { id: `${id}-tunnel`, ...base, minzoom: Math.max(z0, 11), filter: ['all', line, ['==', ['get', 'brunnel'], 'tunnel'], cls(...classes)],
      paint: { 'line-color': color, 'line-width': w(z0, w0, w1), 'line-opacity': .35 } },
    { id: `${id}-build`, ...base, filter: ['all', line, cls(...classes.map(c => `${c}_construction`))],
      paint: { 'line-color': '#9DB7D6', 'line-width': w(z0, w0 * .8, w1 * .6), 'line-dasharray': [.6, 2.4], 'line-opacity': .8 } },
  ];
}
const place = (id, classes, z0, z1, size, color, font = 'Noto Sans Regular', extra = {}) => ({ id, type: 'symbol', ...src, 'source-layer': 'place', minzoom: z0, maxzoom: z1,
  filter: cls(...classes),
  layout: { 'text-field': UK, 'text-font': [font], 'text-size': size, 'text-max-width': 8, 'symbol-sort-key': ['get', 'rank'], 'text-padding': 5, ...extra },
  paint: { 'text-color': color, 'text-halo-color': INK, 'text-halo-width': 1.5 } });

export const style = origin => ({
  version: 8, glyphs: `${origin}/fonts/glyphs/{fontstack}/{range}.pbf`,
  sources: { ua: { type: 'vector', url: `pmtiles://${origin}/geo/ukraine.pmtiles` },
    route: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } },
    iso: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } },
    restr: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } } },
  layers: [
    { id: 'bg', type: 'background', paint: { 'background-color': '#071B33' } },
    { id: 'built', type: 'fill', ...src, 'source-layer': 'landuse', filter: cls('residential', 'suburb', 'neighbourhood', 'quarter'), paint: { 'fill-color': '#0A2444' } },
    { id: 'industrial', type: 'fill', ...src, 'source-layer': 'landuse', minzoom: 10, filter: cls('industrial', 'commercial', 'retail', 'garages', 'railway'), paint: { 'fill-color': '#0D2A50' } },
    { id: 'wood', type: 'fill', ...src, 'source-layer': 'landcover', filter: cls('wood'), paint: { 'fill-color': '#082A3C', 'fill-opacity': .8 } },
    { id: 'wetland', type: 'fill', ...src, 'source-layer': 'landcover', minzoom: 9, filter: cls('wetland'), paint: { 'fill-color': '#0A3358', 'fill-opacity': .55 } },
    { id: 'water', type: 'fill', ...src, 'source-layer': 'water', paint: { 'fill-color': '#0B418A' } },
    { id: 'river', type: 'line', ...src, 'source-layer': 'waterway', minzoom: 8, filter: ['!=', ['get', 'brunnel'], 'tunnel'],
      paint: { 'line-color': '#0B418A', 'line-width': ['interpolate', ['linear'], ['zoom'], 8, ['match', ['get', 'class'], 'river', .8, .3], 14, ['match', ['get', 'class'], 'river', 2.6, 1]] } },
    { id: 'iso-fill', type: 'fill', source: 'iso', paint: { 'fill-color': '#76CAFC', 'fill-opacity': .13 } },
    { id: 'iso-line', type: 'line', source: 'iso', paint: { 'line-color': '#76CAFC', 'line-width': 1.6, 'line-dasharray': [3, 2] } },
    { id: 'building', type: 'fill', ...src, 'source-layer': 'building', minzoom: 13.5, paint: { 'fill-color': '#12345C', 'fill-outline-color': '#1D4A7C', 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 13.5, 0, 14.5, 1] } },
    { id: 'hromada', type: 'line', ...src, 'source-layer': 'boundary', minzoom: 10.5, filter: ['all', ['==', ['get', 'admin_level'], 7], ['!=', ['get', 'maritime'], 1]],
      paint: { 'line-color': '#3F6690', 'line-width': .8, 'line-dasharray': [1, 3] } },
    { id: 'raion', type: 'line', ...src, 'source-layer': 'boundary', minzoom: 8.5, filter: ['all', ['==', ['get', 'admin_level'], 6], ['!=', ['get', 'maritime'], 1]],
      paint: { 'line-color': '#4A6F9A', 'line-width': 1, 'line-dasharray': [4, 2, 1, 2] } },
    { id: 'oblast', type: 'line', ...src, 'source-layer': 'boundary', filter: ['all', ['==', ['get', 'admin_level'], 4], ['!=', ['get', 'maritime'], 1]],
      paint: { 'line-color': '#6F93BD', 'line-width': ['interpolate', ['linear'], ['zoom'], 4, .7, 10, 1.6], 'line-dasharray': [5, 2] } },
    { id: 'border', type: 'line', ...src, 'source-layer': 'boundary', filter: ['all', ['==', ['get', 'admin_level'], 2], ['!=', ['get', 'maritime'], 1]],
      paint: { 'line-color': '#EAF4FF', 'line-width': ['interpolate', ['linear'], ['zoom'], 4, 1, 10, 2.2], 'line-opacity': .75 } },
    { id: 'rail', type: 'line', ...src, 'source-layer': 'transportation', minzoom: 8, filter: ['all', cls('rail'), ['!=', ['get', 'brunnel'], 'tunnel'], ['!', ['has', 'service']]],
      paint: { 'line-color': '#7C8FA8', 'line-width': ['interpolate', ['linear'], ['zoom'], 8, .6, 15, 1.8], 'line-dasharray': [5, 3] } },
    { id: 'path', type: 'line', ...src, 'source-layer': 'transportation', minzoom: 15, filter: ['all', line, cls('path')], paint: { 'line-color': '#2C486A', 'line-width': 1, 'line-dasharray': [1, 1.5] } },
    { id: 'track', type: 'line', ...src, 'source-layer': 'transportation', minzoom: 12.5, filter: ['all', line, cls('track')], paint: { 'line-color': '#3F6088', 'line-width': w(12.5, .7, 2.6), 'line-dasharray': [2.2, 1.6] } },
    ...road('service', ['service'], 13.5, '#35597F', .6, 3.6),
    ...road('minor', ['minor'], 11.5, '#42698F', .6, 6),
    ...road('tertiary', ['tertiary'], 9.5, '#5384B5', .7, 8),
    ...road('secondary', ['secondary'], 7.5, '#6FA5D6', .8, 10),
    ...road('primary', ['primary'], 6, '#93CDEF', .9, 12),
    ...road('trunk', ['trunk', 'motorway'], 4, '#C3EBFF', 1.1, 14),
    { id: 'route-auto', type: 'line', source: 'route', filter: ['==', ['get', 'profile'], 'auto'], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#FFFFFF', 'line-width': 2.6, 'line-dasharray': [.5, 2], 'line-offset': 3 } },
    { id: 'route-truck-case', type: 'line', source: 'route', filter: ['==', ['get', 'profile'], 'truck'], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': INK, 'line-width': 7.5, 'line-opacity': .7 } },
    { id: 'route-truck', type: 'line', source: 'route', filter: ['==', ['get', 'profile'], 'truck'], layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-color': '#FDC501', 'line-width': 4.5 } },
    { id: 'fuel', type: 'circle', ...src, 'source-layer': 'poi', minzoom: 12, filter: ['==', ['get', 'subclass'], 'fuel'],
      paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 12, 2.2, 16, 5], 'circle-color': '#76CAFC', 'circle-stroke-color': INK, 'circle-stroke-width': 1.2 } },
    { id: 'fuel-name', type: 'symbol', ...src, 'source-layer': 'poi', minzoom: 14.5, filter: ['==', ['get', 'subclass'], 'fuel'],
      layout: { 'text-field': ['concat', 'АЗС ', UK], 'text-font': ['Noto Sans Regular'], 'text-size': 10.5, 'text-offset': [0, .9], 'text-anchor': 'top', 'text-optional': true },
      paint: { 'text-color': '#9DB7D6', 'text-halo-color': INK, 'text-halo-width': 1.3 } },
    { id: 'house', type: 'symbol', ...src, 'source-layer': 'housenumber', minzoom: 16.5, layout: { 'text-field': ['get', 'housenumber'], 'text-font': ['Noto Sans Regular'], 'text-size': 10 },
      paint: { 'text-color': '#6F93BD', 'text-halo-color': INK, 'text-halo-width': 1 } },
    { id: 'water-name', type: 'symbol', ...src, 'source-layer': 'water_name', minzoom: 8, layout: { 'text-field': UK, 'text-font': ['Noto Sans Regular'], 'text-size': 11.5, 'text-letter-spacing': .08, 'text-max-width': 6 },
      paint: { 'text-color': '#6FB4FF', 'text-halo-color': '#06224A', 'text-halo-width': 1.2 } },
    { id: 'river-name', type: 'symbol', ...src, 'source-layer': 'waterway', minzoom: 10, filter: cls('river'),
      layout: { 'symbol-placement': 'line', 'text-field': UK, 'text-font': ['Noto Sans Regular'], 'text-size': 11, 'text-letter-spacing': .12, 'symbol-spacing': 480 },
      paint: { 'text-color': '#6FB4FF', 'text-halo-color': '#06224A', 'text-halo-width': 1.2 } },
    { id: 'road-name', type: 'symbol', ...src, 'source-layer': 'transportation_name', minzoom: 13, filter: ['!', cls('path', 'track')],
      layout: { 'symbol-placement': 'line', 'text-field': UK, 'text-font': ['Noto Sans Regular'], 'text-size': ['interpolate', ['linear'], ['zoom'], 13, 10.5, 17, 13], 'symbol-spacing': 340 },
      paint: { 'text-color': '#C6D6EC', 'text-halo-color': INK, 'text-halo-width': 1.4 } },
    { id: 'road-ref', type: 'symbol', ...src, 'source-layer': 'transportation_name', minzoom: 7, filter: ['all', ['has', 'ref'], ['<=', ['get', 'ref_length'], 6]],
      layout: { 'symbol-placement': 'line', 'text-field': ['get', 'ref'], 'text-font': ['Noto Sans Medium'], 'text-size': 10.5, 'text-letter-spacing': .04, 'text-rotation-alignment': 'viewport',
        'icon-image': 'shield', 'icon-text-fit': 'both', 'icon-text-fit-padding': [2, 5, 2, 5], 'icon-rotation-alignment': 'viewport',
        'symbol-spacing': ['interpolate', ['linear'], ['zoom'], 7, 220, 12, 420], 'text-padding': 12 },
      paint: { 'text-color': '#04122A' } },
    { id: 'restr', type: 'symbol', source: 'restr', minzoom: 9.5,
      layout: { 'icon-image': ['case', ['==', ['get', 'kind'], 'x'], 'sign-x', 'sign'], 'icon-size': ['interpolate', ['linear'], ['zoom'], 9.5, .7, 14, 1],
        'text-field': ['get', 'label'], 'text-font': ['Noto Sans Medium'], 'text-size': 10.5, 'text-offset': [0, 1.25], 'text-anchor': 'top', 'text-optional': true,
        'symbol-sort-key': ['get', 'value'], 'icon-padding': 3 },
      paint: { 'text-color': '#FFFFFF', 'text-halo-color': INK, 'text-halo-width': 1.5 } },
    place('hamlet', ['hamlet', 'isolated_dwelling'], 12.5, 24, 11, '#9DB7D6'),
    place('suburb', ['suburb', 'quarter', 'neighbourhood'], 11.5, 24, 11, '#8FA9C9', 'Noto Sans Regular', { 'text-transform': 'uppercase', 'text-letter-spacing': .1 }),
    place('village', ['village'], 9.5, 24, ['interpolate', ['linear'], ['zoom'], 9.5, 10.5, 14, 13.5], '#C6D6EC'),
    place('town', ['town'], 6.5, 24, ['interpolate', ['linear'], ['zoom'], 6.5, 11, 12, 15.5], '#EAF4FF', 'Noto Sans Medium'),
    place('city', ['city'], 4, 24, ['interpolate', ['linear'], ['zoom'], 4, 11.5, 10, 19], '#FFFFFF', 'Noto Sans Medium'),
    place('oblast-name', ['state'], 5.2, 8.5, 11, '#7FA6D1', 'Noto Sans Medium', { 'text-transform': 'uppercase', 'text-letter-spacing': .22, 'text-max-width': 6 }),
  ] });

/* знак обмеження: біле коло з червоним кантом (як заборонні знаки 3.15–3.19), намальоване тут; -x — з косою смугою (3.3) */
export function signs(map) {
  for (const bar of [false, true]) {
    const r = 2, s = 22 * r, c = document.createElement('canvas'); c.width = c.height = s;
    const g = c.getContext('2d'); g.beginPath(); g.arc(s / 2, s / 2, s / 2 - 2 * r, 0, 2 * Math.PI); g.fillStyle = '#FFFFFF'; g.fill();
    g.lineWidth = 3 * r; g.strokeStyle = '#D92B2B'; g.stroke();
    if (bar) { g.beginPath(); g.moveTo(s * .26, s * .26); g.lineTo(s * .74, s * .74); g.stroke(); }
    map.addImage(bar ? 'sign-x' : 'sign', { width: s, height: s, data: g.getImageData(0, 0, s, s).data }, { pixelRatio: r });
  }
}

/* щиток номера дороги: розтяжна плашка, намальована тут (без спрайтів і чужих піктограм) */
export function shield(map) {
  const r = 2, s = 20 * r, c = document.createElement('canvas'); c.width = c.height = s;
  const g = c.getContext('2d'); g.fillStyle = '#C3EBFF'; g.strokeStyle = '#04122A'; g.lineWidth = 1.5 * r;
  g.beginPath(); g.roundRect(r, r, s - 2 * r, s - 2 * r, 4 * r); g.fill(); g.stroke();
  const d = g.getImageData(0, 0, s, s);
  map.addImage('shield', { width: s, height: s, data: d.data }, { pixelRatio: r, stretchX: [[6 * r, 14 * r]], stretchY: [[6 * r, 14 * r]], content: [5 * r, 4 * r, 15 * r, 16 * r] });
}

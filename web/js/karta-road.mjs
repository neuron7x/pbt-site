/* Справжні теги лінії OSM під точкою (шар roads.sqlite, docs/geo/SPEC.md «Шар дорожніх ознак») → рядки панелі й
   застереження для введених габаритів автопоїзда. Чиста функція без DOM; значення OSM — дослівні записи картографа.
   Невідоме значення показується як є, а не вгадується; обмеження, яке не вдалося розібрати, — окреме застереження. */
const SURFACE = Object.freeze({
  asphalt: 'асфальт', concrete: 'бетон', 'concrete:plates': 'бетонні плити', 'concrete:lanes': 'бетонні колії',
  paving_stones: 'бруківка (плитка)', sett: 'бруківка', cobblestone: 'бруківка', unhewn_cobblestone: 'бруківка (необтесана)',
  paved: 'тверде покриття', compacted: 'ущільнений щебінь', fine_gravel: 'дрібний щебінь', gravel: 'щебінь',
  pebblestone: 'галька', unpaved: 'без твердого покриття', ground: 'ґрунт', dirt: 'ґрунт', earth: 'ґрунт', mud: 'багнюка',
  sand: 'пісок', grass: 'трава', wood: 'дерево', metal: 'метал', rock: 'скеля',
});
const SMOOTHNESS = Object.freeze({
  excellent: 'відмінний', good: 'добрий', intermediate: 'задовільний', bad: 'поганий', very_bad: 'дуже поганий',
  horrible: 'жахливий (лише позашляховики)', very_horrible: 'дуже жахливий (лише трактори)', impassable: 'непроїзний',
});
const TRACKTYPE = Object.freeze({
  grade1: 'тверде', grade2: 'переважно тверде (щебінь)', grade3: 'змішане', grade4: 'переважно ґрунт', grade5: 'ґрунт або трава',
});
const LIMIT = Object.freeze([      // тег OSM, поле габаритів, підпис, одиниця
  ['maxweight', 't', 'маса', 'т'], ['maxaxleload', null, 'навантаження на вісь', 'т'], ['maxheight', 'h', 'висота', 'м'],
  ['maxwidth', 'w', 'ширина', 'м'], ['maxlength', 'l', 'довжина', 'м'],
]);
const HGV_OPEN = new Set(['yes', 'designated', 'permissive']);
const NUM = /^\s*(\d+(?:[.,]\d+)?)\s*(t|т|m|м)?\s*$/i;
const n = v => String(v).replace('.', ',');

/** Число з тега обмеження: без одиниці або в т / м (вікі OSM); фути, «default», «none» → null (не вгадуємо).
 *  @param {unknown} text  @returns {number | null} */
export function number(text) {
  const m = NUM.exec(String(text ?? ''));
  return m ? Number(m[1].replace(',', '.')) : null;
}

/** @param {Record<string, string> | null | undefined} osm  теги лінії  @param {{h?: number, w?: number, l?: number, t?: number}} dims
 *  @returns {{rows: [string, string][], warnings: {key: string, text: string}[]}} */
export function describe(osm, dims = {}) {
  const rows = [], warnings = [];
  if (!osm || typeof osm !== 'object') return { rows, warnings };
  const tag = k => (typeof osm[k] === 'string' && osm[k].trim() ? osm[k].trim() : null);
  const surface = tag('surface'), smooth = tag('smoothness'), track = tag('tracktype');
  if (surface) rows.push(['Покриття (OSM)', SURFACE[surface] || surface]);
  if (smooth) rows.push(['Стан покриття', SMOOTHNESS[smooth] || smooth]);
  if (track && !surface) rows.push(['Тип ґрунтівки', TRACKTYPE[track] || track]);
  if (tag('lanes')) rows.push(['Смуг', tag('lanes')]);
  if (tag('width')) rows.push(['Ширина проїзної частини', number(tag('width')) != null ? `${n(number(tag('width')))} м` : tag('width')]);
  if (tag('maxspeed')) rows.push(['Обмеження швидкості', /^\d+$/.test(tag('maxspeed')) ? `${tag('maxspeed')} км/год` : tag('maxspeed')]);
  const works = [tag('bridge') && 'міст', tag('tunnel') && 'тунель', tag('ford') && 'брід', tag('toll') && 'платна дорога'].filter(Boolean);
  if (works.length) rows.push(['Споруди', works.join(', ')]);
  const truck = { h: 4, w: 2.55, l: 16.5, t: 40, ...dims };
  for (const [key, dim, label, unit] of LIMIT) {
    const raw = tag(key);
    if (!raw) continue;
    const lim = number(raw);
    if (lim == null) {
      warnings.push({ key: 'unparsed', text: `Обмеження «${label}» записано як «${raw}» — перевірте на місці.` });
      continue;
    }
    rows.push([`Обмеження: ${label}`, `${n(lim)} ${unit}`]);
    if (dim && truck[dim] > lim) {
      warnings.push({ key: 'over', text: `Автопоїзд не проходить: ${label} ${n(truck[dim])} ${unit} понад ${n(lim)} ${unit} на цій дорозі.` });
    } else if (!dim) {
      warnings.push({ key: 'axle', text: `Навантаження на вісь обмежено ${n(lim)} т: звірте зі схемою осей автопоїзда.` });
    }
  }
  /* hgv: дозволи — мовчать; заборона — застереження «не проходить»; усе інше (private, agricultural, forestry, permit,
     невідоме) — застереження з дослівним значенням: доступ для вантажних обмежено, і логіст має це бачити */
  const hgv = tag('hgv');
  if (hgv === 'no') warnings.push({ key: 'over', text: 'Вантажним рух заборонено (hgv=no).' });
  else if (hgv === 'destination' || hgv === 'delivery') warnings.push({ key: 'local', text: 'Вантажним — лише під’їзд до місця призначення.' });
  else if (hgv && !HGV_OPEN.has(hgv)) warnings.push({ key: 'local', text: `Доступ вантажним обмежено: hgv=${hgv} — уточніть дозвіл.` });
  return { rows, warnings };
}

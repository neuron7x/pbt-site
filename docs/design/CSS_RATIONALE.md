# Обґрунтування рішень у web/css/site.css

Довгі пояснювальні коментарі винесено сюди з критичного шляху сторінки (бюджет critical 110 000 Б).
У CSS на їхньому місці — якір `/*§N*/`; правила не змінено (CSS без коментарів — побайтно той самий).

## §1

Перед правилом: `:root{`

ПЛЕЙНБУД — публічний сайт. Візуальна система «Небо і золото».

## §2

Перед правилом: `color-scheme:only light;`

only light: «light» не вимикає Auto Dark Android Chrome / Samsung Internet — вони інвертували світлі секції
     (рендер з forceDarkModeEnabled). Палітру сайту задає tools/reference_palette.py, не браузер.

## §3

Перед правилом: `/* секції */`

Дуже низький landscape: лишити місце кнопкам і показникам.

## §4

Перед правилом: `.request-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;margin:0 0 48px;border-block:1px solid var(--line-w);padd`

Короткий маршрут до заявки; нативні details працюють без JavaScript.

## §5

Перед правилом: `.motion-toggle{position:fixed;right:18px;bottom:max(18px,env(safe-area-inset-bottom));z-index:78;min-height:44px;max-width:calc(100vw - 36px`

Рух контролює відвідувач; кнопка доступна в кожному розділі.

## §6

Перед правилом: `@media (max-width:559px){`

телефон: картка техніки стовпцем — кадр на всю ширину 16:10 (було 124 px × 322 px, видно 28 % ширини фото 4:3),
   параметри двома колонками (09.12.2026, власник: «затиснуте, рамки з авто не такі»)

## §7

Перед правилом: `@media (max-width:380px){.hero__stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));width:100%;gap:8px}.hero__stats li{min-widt`

наприкінці: має перекрити мобільний блок вище з тією ж специфічністю

## §8

Перед правилом: `.menu{z-index:90;overflow-y:auto;overscroll-behavior:contain;`

Мобільна навігація: спільний доступний dialog для обох тем.

## §9

Перед правилом: `.hero__center .row{justify-content:var(--t-hero-stats-justify)}`

Візуальні розбіжності через значення токенів, а не окремі те

## §10

Перед правилом: `@media (max-width:699px) and (max-height:700px){`

На коротких екранах герой зростає разом зі збільшеним текстом.

## §11

Перед правилом: `.geo__list li{padding:0;overflow:hidden}`

маршрути доставки: вибір області → відстань і ціна подачі

## §12 (лишився й у CSS: якір tests/test_steel_a11y.py)

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])){`

═══ «СТАЛЬ І ЗОЛОТО» (24.11.2026) — шар теми за замовчуванням ═══

## §13

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .sec-head{position:relative;counter-increment:sec;width:100%}`

заголовок секції: номер, жорстка вертикаль, гігантська цифра-контур

## §14

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .unit img{filter:saturate(.9) contrast(1.06)}`

фото парку: одна обробка для різних джерел (без зміни файлів)

## §15

Перед правилом: `/* креслення */`

═══ «ВОРОНЕНА СТАЛЬ» (25.11.2026, запит замовника: більше синього) ═══

## §16

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])){`

═══ «АТМОСФЕРА» (25.11.2026, слово власника: замість білого й чорного — сині й блакитні з переходом, як атмосфера планети з космосу) ═══

## §17

Перед правилом: `@media (prefers-reduced-motion:no-preference){`

Відео переходить у секцію «Роботи» через м'який край до чвер

## §18

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .fact{background:radial-gradient(120% 70% at 50% 0%,rgba(46,107,255,.3),rgba(46,107,255`

═══ «ДОМІНАНТА» (25.11.2026, третій прохід): синій як світло, скло, одна секція-домінанта; подача відео й появ ═══

## §19

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])){--a-film:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='240' `

── відео й поява: кінематографічна подача без зміни відтінку ──

## §20

Перед правилом: `@media (forced-colors:active){`

Стрілка select і рамка помилки залишаються видимими під час фокусу.

## §21

Перед правилом: `/* ref:begin — згенеровано tools/reference_palette.py, руками не правити */`

═══ ТЕМА «СТАЛЬ» ЗА ЗРАЗКОМ ЗАМОВНИКА (02.12.2026: «ось такі кольори один в один») ═══

## §22

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .chip{box-shadow:inset 0 0 0 1px var(--v-edge);color:var(--r-text)}`

«пігулки»: заливка — градієнт плитки зразка; контурні — світний контур

## §23

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) :is(.field input,.field select,.field textarea){background-color:var(--r-void);border:1`

поля: непрозоре тло (стрілка select лишається в background-image)

## §24

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .reel figcaption{background:linear-gradient(180deg,transparent 0%,rgba(5,13,39,.62) 38%`

текст на кадрах: білий на темній підкладці (кадр не перефарбовано)

## §25

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .pass__code{color:#B4C6FF}`

Onest вужчий за Tektur: на телефоні заголовок інакше дрібний

## §26

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])){--r-err:#FF8F85}`

помилки форми: --r-err 5,02:1 на royal, 6,66:1 на night

## §27

Перед правилом: `@media screen{`

паспорт у склі; лише екран — друк лишається білим аркушем

## §28

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .menu nav{gap:0}`

мобільне меню: звичайний регістр, кругле закриття 44 px

## §29

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .track{background:#0B0D10;box-shadow:0 1px 0 rgba(253,197,1,.2),0 6px 14px rgba(0,0,0,.`

гусениця — фірмове золото ПЛЕЙНБУДу (рішення власника 09.12.2026, вечір): пройдене — траки, фарбовані в #FDC501 логотипа,
   попереду — сира темна сталь; корпус і тінь нейтральні, без синього

## §30

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])) .gauge{display:none}`

кран приховано (рішення власника 02.12); код і генератор лишаються

## §31

Перед правилом: `:is(:root[data-theme="sky"],:root:not([data-theme])){`

═══ «ТРАФАРЕТ» (09.12.2026, ітерація бренду 2: «кастомне, агресивне, не тривіальне») ═══

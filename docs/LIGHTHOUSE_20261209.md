# Lighthouse — лабораторний вимір головної сторінки, 09.12.2026

Синтетичний лабораторний вимір, а не польові дані (CrUX/RUM). INP Lighthouse у режимі навігації не вимірює,
тому порогу INP ≤ 200 мс (AGENTS.md §4) цей документ не підтверджує й не спростовує: **[не виміряно]**.

## Умови

| Параметр | Значення |
|---|---|
| Ревізія | `main` e2ed8a7 (Merge #103) |
| Сервер | `PBT_DATA_DIR=$(mktemp -d) PORT=4193 python3 server/app.py`, локально, `http://127.0.0.1:4193/` |
| Lighthouse | 12.8.2 (npm), CLI, лише категорії за замовчуванням |
| Браузер | Chromium 158.0.8127.88 headless (`--headless=new --no-sandbox`), Linux x86_64 |
| Mobile | профіль за замовчуванням: емуляція 412×823, DPR 1,75; симульоване тротлінгування RTT 150 мс, 1,6 Мбіт/с, CPU ×4 |
| Desktop | `--preset=desktop`: 1350×940, DPR 1; RTT 40 мс, 10 Мбіт/с, CPU ×1 |
| Повтори | 3 прогони на профіль, у таблиці — медіана. Один mobile-прогін упав із `NO_NAVSTART` (збій трасування Lighthouse) і повторений |

Мережа — локальна петля, тож затримку й пропускну здатність Lighthouse **симулює** (метод `simulate`), а не
вимірює на справжньому 4G.

## Результат (медіана з 3)

| Профіль | Performance | Accessibility | Best Practices | SEO | LCP | TBT | CLS | FCP | Speed Index |
|---|---|---|---|---|---|---|---|---|---|
| Mobile | 81 | 100 | 100 | 100 | 4,66 с | 132 мс | 0,002 | 1,81 с | 1,81 с |
| Desktop | 99 | 100 | 100 | 100 | 0,99 с | 8 мс | 0 | 0,41 с | 0,46 с |

Окремі прогони:

- mobile — Performance 79/81/81; LCP 4,75/4,66/4,66 с; TBT 198/119/132 мс; CLS 0,002 в усіх.
- desktop — Performance 99/99/99; LCP 0,99/0,99/0,98 с; TBT 10/7/8 мс; CLS 0 в усіх.

## Порівняння з порогами AGENTS.md §4 («добре», мобільний)

| Метрика | Поріг | Mobile (лаб.) | Висновок |
|---|---|---|---|
| LCP | ≤ 2,5 с | 4,66 с | **не виконано** |
| CLS | ≤ 0,1 | 0,002 | виконано |
| INP | ≤ 200 мс | — | [не виміряно]; TBT 132 мс — лише лабораторний замінник |

LCP-елемент в обох профілях — слово заголовка героя:
`div.st-h1 > h1#heroTitle > span.line > span.w`.
FCP настає на 1,81 с, а LCP — на 4,66 с, тобто розрив не в мережі першого екрана, а після першого кадру.
Гіпотеза [не перевірено]: слова останнього рядка `#heroTitle` в'їжджають анімацією
`transform: translateY(.95em) skewY(5deg)` → `none` після класу `is-lit` (`web/css/site.css`, тема sky),
і кінцеву відмальовку Chromium зараховує як пізніший LCP-кандидат. Виправлення — окреме рішення про рух
героя (DESIGN.md), не частина цього виміру.

## Як повторити

```sh
PBT_DATA_DIR=$(mktemp -d) PORT=4193 python3 server/app.py &
npx lighthouse@12.8.2 http://127.0.0.1:4193/ --chrome-flags="--headless=new --no-sandbox" --output=json --output-path=mobile.json
npx lighthouse@12.8.2 http://127.0.0.1:4193/ --preset=desktop --chrome-flags="--headless=new --no-sandbox" --output=json --output-path=desktop.json
```

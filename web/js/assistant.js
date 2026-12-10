/* ПЛЕЙНБУД · асистент заявок 24/7. Вантажиться лише на намір (кнопка з data-assist), поза critical-бюджетом.
   Розмова → POST /api/assist (сервер розпізнає поля й відповідає; стан тримаємо тут, у sessionStorage).
   Заявку надсилає ЛИШЕ кнопка «Надіслати заявку» — у звичайний POST /api/lead з Idempotency-Key: та сама перевірка,
   квота й доставка в CRM, що й у форми. DOM — тільки createElement + textContent (без innerHTML). */
(function () {
  'use strict';
  const KEY = 'pbt-assist';
  /** @type {{log: {role: string, text: string}[], draft: any, skipped: string[], ask: string|null, ready: boolean, lead: any, idem: string, idemFor: string, sent: string}} */
  let st = { log: [], draft: {}, skipped: [], ask: null, ready: false, lead: null, idem: '', idemFor: '', sent: '' };
  try { const s = JSON.parse(sessionStorage.getItem(KEY) || 'null'); if (s && Array.isArray(s.log)) st = Object.assign(st, s); } catch { /* приватний режим */ }
  const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(st)); } catch { /* приватний режим */ } };

  /** @param {string} tag @param {Record<string, string>|null} [attrs] @param {...(string|Node)} kids */
  const h = (tag, attrs, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {          // лише статичні атрибути з цього файла; URL і обробники — ніколи
      if (/^on|^(?:href|src|srcdoc|action|formaction|style)$/i.test(k)) throw new TypeError('attribute ' + k);
      e.setAttribute(k, v);
    }
    for (const c of kids) e.append(c);
    return e;
  };

  const HELLO = 'Вітаю! Я прийму заявку цілодобово. Напишіть, що потрібно: техніка, сипучі матеріали чи перевезення — і де об’єкт.';
  const QUICK = [['Оренда техніки', 'Потрібна техніка'], ['Сипучі матеріали', 'Потрібні сипучі матеріали'], ['Перевезення', 'Потрібно перевезти техніку']];

  let dlg = /** @type {HTMLDialogElement|null} */ (null), logEl, input, sendBtn, bar, busy = false, opener = /** @type {HTMLElement|null} */ (null);

  function bubble(role, text) {
    const b = h('div', { class: 'ai__msg ai__msg--' + (role === 'user' ? 'me' : 'bot') });
    text.split('\n').forEach((line, i) => { if (i) b.append(h('br')); b.append(line); });
    logEl.append(b);
    logEl.scrollTop = logEl.scrollHeight;
  }

  function renderBar() {
    bar.replaceChildren();
    if (st.sent) {
      bar.append(h('p', { class: 'ai__ok' }, st.sent), h('button', { class: 'btn btn--ghost', type: 'button', 'data-ai': 'new' }, 'Нова заявка'));
    } else if (st.ready && st.lead) {
      bar.append(h('button', { class: 'btn', type: 'button', 'data-ai': 'send' }, 'Надіслати заявку'),
        h('button', { class: 'btn btn--ghost', type: 'button', 'data-ai': 'edit' }, 'Виправити'));
    } else if (!st.log.some(m => m.role === 'user')) {
      QUICK.forEach(([label, text]) => bar.append(h('button', { class: 'chip', type: 'button', 'data-ai-say': text }, label)));
    }
  }

  function build() {
    logEl = h('div', { class: 'ai__log', role: 'log', 'aria-live': 'polite', 'aria-relevant': 'additions' });
    input = /** @type {HTMLTextAreaElement} */ (h('textarea', { class: 'ai__in', rows: '2', maxlength: '800', 'aria-label': 'Повідомлення асистенту', placeholder: 'Наприклад: екскаватор на 2 зміни в Полтаві, завтра' }));
    sendBtn = h('button', { class: 'btn', type: 'submit' }, 'Надіслати');
    bar = h('div', { class: 'ai__bar' });
    const form = h('form', { class: 'ai__form' }, input, sendBtn);
    const d = /** @type {HTMLDialogElement} */ (h('dialog', { class: 'ai', 'aria-labelledby': 'aiTitle' },
      h('div', { class: 'ai__head' }, h('p', { class: 'ai__title', id: 'aiTitle' }, 'Асистент заявок · 24/7'),
        h('button', { class: 'ai__x', type: 'button', 'data-ai': 'close', 'aria-label': 'Закрити' }, '×')),
      logEl, bar, form,
      h('p', { class: 'ai__note' }, 'Ціну й наявність погоджує диспетчер. Дані заявки передаються лише диспетчеру ПЛЕЙНБУДу.')));
    dlg = d;
    document.body.append(d);
    form.addEventListener('submit', e => { e.preventDefault(); say(input.value); });
    input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); say(input.value); } });
    d.addEventListener('click', e => {
      const t = /** @type {HTMLElement} */ (e.target);
      if (t === d) return d.close();
      const a = t.closest('[data-ai]'), q = t.closest('[data-ai-say]');
      if (q) return say(q.getAttribute('data-ai-say') || '');
      if (!a) return;
      const act = a.getAttribute('data-ai');
      if (act === 'close') d.close();
      else if (act === 'send') submit();
      else if (act === 'edit') { st.ready = false; save(); renderBar(); bubble('bot', 'Напишіть, що виправити.'); input.focus(); }
      else if (act === 'new') { st = { log: [], draft: {}, skipped: [], ask: null, ready: false, lead: null, idem: '', idemFor: '', sent: '' }; save(); replay(); }
    });
    d.addEventListener('close', () => { if (opener) opener.focus(); });
  }

  function replay() {
    logEl.replaceChildren();
    bubble('bot', HELLO);
    st.log.forEach(m => bubble(m.role, m.text));
    renderBar();
  }

  async function say(raw) {
    const text = String(raw || '').trim().slice(0, 800);
    if (!text || busy || st.sent) return;
    busy = true; sendBtn.setAttribute('disabled', ''); input.value = '';
    bubble('user', text);
    const typing = h('div', { class: 'ai__msg ai__msg--bot ai__msg--wait' }, 'Друкує…');
    logEl.append(typing);
    try {
      const hist = st.log.slice(-12).map(m => ({ role: m.role, text: m.text.slice(0, 600) }));
      const r = await fetch('/api/assist', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, history: hist, draft: st.draft, skipped: st.skipped, ask: st.ask }) });
      const j = await r.json().catch(() => ({}));
      typing.remove();
      if (!r.ok || !j.ok) throw new Error(j.message || (r.status === 429 ? 'Забагато повідомлень. Спробуйте за кілька хвилин або зателефонуйте.' : 'Зв’язок перервався. Спробуйте ще раз.'));
      st.log.push({ role: 'user', text }, { role: 'bot', text: j.reply });
      Object.assign(st, { draft: j.draft || {}, skipped: j.skipped || [], ask: j.ask || null, ready: !!j.ready, lead: j.lead || null });
      const sig = st.ready ? JSON.stringify(st.lead) : '';                 // нова версія заявки — новий ключ (той самий зміст — той самий)
      if (sig && sig !== st.idemFor) { st.idem = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(36).slice(2)).replace(/[^A-Za-z0-9_-]/g, ''); st.idemFor = sig; }
      save();
      bubble('bot', j.reply);
    } catch (err) {
      typing.remove();
      bubble('bot', /** @type {Error} */ (err).message || 'Зв’язок перервався. Спробуйте ще раз.');
    } finally {
      busy = false; sendBtn.removeAttribute('disabled'); renderBar(); input.focus();
    }
  }

  async function submit() {
    if (busy || !st.lead) return;
    busy = true;
    try {
      const r = await fetch('/api/lead', { method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': st.idem || String(Date.now()) }, body: JSON.stringify(st.lead) });
      const j = await r.json().catch(() => ({}));
      if (r.ok && j.ok) {
        st.sent = `Заявку ${j.ref || ''} прийнято. Диспетчер зв’яжеться з вами.`.replace('  ', ' ');
        st.log.push({ role: 'bot', text: st.sent });
        save(); bubble('bot', st.sent);
      } else if (r.status === 422 && j.fields) {
        const first = Object.values(j.fields)[0];
        st.ready = false; save(); bubble('bot', 'Потрібно уточнити: ' + String(first) + ' Напишіть правильне значення.');
      } else {
        bubble('bot', j.message || 'Не вдалося надіслати. Спробуйте ще раз або зателефонуйте 067 555 03 17.');
      }
    } catch {
      bubble('bot', 'Зв’язок перервався. Натисніть «Надіслати заявку» ще раз — дубліката не буде.');
    } finally {
      busy = false; renderBar();
    }
  }

  window.PBTAssist = {
    /** @param {HTMLElement} [from] */
    open(from) {
      opener = from || null;
      if (!dlg) { build(); replay(); }
      if (dlg && !dlg.open) dlg.showModal();
      input.focus();
    },
  };
})();

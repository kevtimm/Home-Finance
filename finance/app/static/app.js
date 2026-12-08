// Finance: a small single-page app. No build step, no outside requests.
const app = document.getElementById('app');

// ---------- helpers ----------
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt0 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });
const fmt2 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
function money(n, { cents = true, sign = false } = {}) {
  const v = Number(n) || 0;
  const s = (cents ? fmt2 : fmt0).format(Math.abs(v));
  if (v < 0) return '−' + s;
  return (sign && v > 0 ? '+' : '') + s;
}
const txAmount = (a) => (a > 0 ? '+' : '−') + fmt2.format(Math.abs(a));
const dayStart = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
function dayLabel(ts) {
  const d = new Date(ts * 1000), today = dayStart(new Date());
  const diff = Math.round((today - dayStart(d)) / 86400000);
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Yesterday';
  return d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: d.getFullYear() === new Date().getFullYear() ? undefined : 'numeric' });
}
const isoDate = (iso) => new Date(iso + 'T12:00:00');
function relDay(iso) {
  const diff = Math.round((dayStart(isoDate(iso)) - dayStart(new Date())) / 86400000);
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Tomorrow';
  if (diff < 7) return isoDate(iso).toLocaleDateString('en-US', { weekday: 'short' });
  return isoDate(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}
const timeAgo = (ts) => {
  if (!ts) return 'never';
  const m = Math.round((Date.now() / 1000 - ts) / 60);
  if (m < 1) return 'just now';
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  return `${Math.round(h / 24)}d ago`;
};
const monthName = (m) => new Date(m + '-15T12:00:00').toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
const monthShort = (m) => new Date(m + '-15T12:00:00').toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
const thisMonth = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };
function shiftMonth(m, n) {
  let [y, mo] = m.split('-').map(Number);
  mo += n; y += Math.floor((mo - 1) / 12); mo = ((mo - 1) % 12 + 12) % 12 + 1;
  return `${y}-${String(mo).padStart(2, '0')}`;
}
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

const PALETTE = [['var(--warn-soft)', 'var(--warn)'], ['var(--blue-soft)', 'var(--blue)'], ['var(--accent-soft)', 'var(--accent)'], ['var(--chip)', 'var(--muted)']];
function avatarColors(tx) {
  if (tx.amount > 0 && tx.grp !== 'transfer') return PALETTE[2];
  if (!tx.category_id) return PALETTE[0];
  if (tx.grp === 'fixed') return PALETTE[1];
  if (tx.grp === 'transfer') return PALETTE[3];
  return PALETTE[(tx.payee || '').length % 2 ? 0 : 3];
}

const I = {
  home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
  pie: '<path d="M21 12A9 9 0 1 1 12 3v9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/>',
  bank: '<path d="M3 10l9-6 9 6M5 10v8M10 10v8M14 10v8M19 10v8M3 21h18"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  left: '<path d="M15 6l-6 6 6 6"/>',
  right: '<path d="M9 6l6 6-6 6"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  sync: '<path d="M20 11a8 8 0 0 0-14.3-4.7L4 8M4 4v4h4M4 13a8 8 0 0 0 14.3 4.7L20 16M20 20v-4h-4"/>',
  spark: '<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/>',
  repeat: '<path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 0 1-3 3H3"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/>',
};
const icon = (name, size = 22, sw = 1.8) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[name]}</svg>`;

// ---------- API ----------
class AuthError extends Error {}
async function api(path, { method = 'GET', body } = {}) {
  const r = await fetch('api/' + path, {
    method, credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (r.status === 401 && !path.startsWith('login')) { showAuth(); throw new AuthError(); }
  const data = r.headers.get('content-type')?.includes('json') ? await r.json() : await r.text();
  if (!r.ok) throw new Error(data?.detail || `Something went wrong (${r.status})`);
  return data;
}

let categories = null;
async function loadCategories(force) {
  if (!categories || force) categories = await api('categories');
  return categories;
}
const catName = (id) => categories?.find((c) => c.id === id)?.name;

// ---------- toast ----------
let toastTimer;
function toast(msg, action) {
  document.querySelector('.toast')?.remove();
  clearTimeout(toastTimer);
  const el = document.createElement('div');
  el.className = 'toast';
  el.setAttribute('role', 'status');
  el.innerHTML = `<p>${esc(msg)}</p>${action ? `<button type="button">${esc(action.label)}</button>` : ''}`;
  if (action) el.querySelector('button').onclick = () => { el.remove(); action.run(); };
  document.body.appendChild(el);
  toastTimer = setTimeout(() => el.remove(), action ? 7000 : 3000);
}
function showError(e) { if (!(e instanceof AuthError)) toast(e.message || String(e)); }

// ---------- bottom sheets ----------
function openSheet(html, title) {
  const d = document.createElement('dialog');
  d.className = 'sheet';
  d.setAttribute('aria-label', title || 'Details');
  d.innerHTML = `<div class="sheet-inner"><div class="sheet-grab"></div>${html}</div>`;
  document.body.appendChild(d);
  d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  d.addEventListener('close', () => d.remove());
  d.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => d.close()));
  d.showModal();
  return d;
}
const sheetHead = (title) => `<div class="sheet-head"><h2>${esc(title)}</h2><button type="button" class="icon-btn" data-close aria-label="Close">${icon('close')}</button></div>`;

// ---------- layout ----------
const TABS = [['#/', 'Home', 'home'], ['#/transactions', 'Transactions', 'list'], ['#/budgets', 'Budgets', 'pie'], ['#/accounts', 'Accounts', 'bank']];
function shell(content, active) {
  app.innerHTML = `<main class="view" id="view">${content}</main>
  <nav class="tabs" aria-label="Main">${TABS.map(([href, label, ic]) =>
    `<a href="${href}" ${href === active ? 'aria-current="page"' : ''}>${icon(ic, 24)}${label}</a>`).join('')}</nav>`;
  return document.getElementById('view');
}
const loading = (active) => shell('<div class="loading"><span class="spinner"></span></div>', active);
const emptyState = (title, text, btn) => `<div class="card empty"><h2>${esc(title)}</h2><div>${esc(text)}</div>${btn || ''}</div>`;

// ---------- auth ----------
async function showAuth() {
  const s = await (await fetch('api/session', { credentials: 'same-origin' })).json();
  const setup = s.needs_setup;
  app.innerHTML = `<form class="auth" id="auth">
    <div class="logo">${icon('pie', 30, 2).replace('currentColor', '#fff')}</div>
    <h1>${setup ? 'Welcome' : 'Finance'}</h1>
    <p>${setup ? 'Create a password for this app. You\'ll use it to sign in on your phone.' : 'Sign in to continue.'}</p>
    <div class="field"><label for="pw">${setup ? 'New password' : 'Password'}</label>
      <input id="pw" type="password" autocomplete="${setup ? 'new-password' : 'current-password'}" required minlength="${setup ? 8 : 1}"></div>
    ${setup ? '<div class="field"><label for="pw2">Confirm password</label><input id="pw2" type="password" autocomplete="new-password" required></div>' : ''}
    <div class="err" id="err" role="alert"></div>
    <button class="btn block" type="submit">${setup ? 'Create password' : 'Sign in'}</button>
  </form>`;
  const form = document.getElementById('auth');
  form.pw.focus();
  form.onsubmit = async (e) => {
    e.preventDefault();
    const err = document.getElementById('err');
    if (setup && form.pw.value !== form.pw2.value) { err.textContent = 'Passwords don\'t match.'; return; }
    try {
      await api(setup ? 'setup' : 'login', { method: 'POST', body: { password: form.pw.value } });
      route();
    } catch (ex) { err.textContent = ex.message; }
  };
}

// ---------- Home ----------
async function viewHome() {
  loading('#/');
  const d = await api('home');
  const b = d.budget;
  const today = new Date().toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
  let hero;
  if (b.has_budgets) {
    const pct = b.total_budget ? Math.min(100, Math.max(0, (b.total_spent / b.total_budget) * 100)) : 0;
    hero = `<a class="hero" href="#/budgets">
      <span class="label">${b.left >= 0 ? 'Left to spend' : 'Over budget'} in ${new Date().toLocaleDateString('en-US', { month: 'long' })}</span>
      <span class="big num">${money(Math.abs(b.left), { cents: false })}</span>
      <span class="label">of ${money(b.total_budget, { cents: false })} budgeted · ${b.days_left} day${b.days_left === 1 ? '' : 's'} left</span>
      <div class="bar"><div style="width:${pct}%"></div></div></a>`;
  } else {
    hero = `<a class="hero" href="#/budgets">
      <span class="label">Spent so far this month</span>
      <span class="big num">${money(b.total_spent, { cents: false })}</span>
      <span class="label">Tap to set up budgets</span></a>`;
  }
  const notConnected = !d.connected && !d.has_accounts;
  const nwc = d.net_worth_change;
  const html = `
    <header class="top">
      <div><div class="sub">${esc(today)}</div><h1>Overview</h1></div>
      <div class="top-actions">
        ${d.connected ? `<button type="button" class="pill" id="syncBtn" aria-label="Sync now. Last synced ${esc(timeAgo(d.last_sync))}">${icon('sync', 14, 2)}<span>${esc(timeAgo(d.last_sync))}</span></button>` : ''}
        <a class="icon-btn boxed" href="#/settings" aria-label="Settings">${icon('gear', 20)}</a>
      </div>
    </header>
    ${notConnected ? emptyState('Connect your banks', 'Link your accounts through SimpleFIN and your transactions will start showing up here.', '<a class="btn" href="#/settings">Connect</a>') : `
    ${hero}
    <div class="grid2">
      <a class="card" href="#/accounts" style="color:inherit;display:flex;flex-direction:column;gap:3px">
        <span class="stat-label">Net worth</span>
        <span class="stat-value num">${money(d.net_worth, { cents: false })}</span>
        <span class="stat-note ${nwc > 0 ? 'up' : nwc < 0 ? 'down' : ''}">${nwc == null ? 'Tracking starts today' : `${money(nwc, { cents: false, sign: true })} this month`}</span>
      </a>
      <div class="card" style="display:flex;flex-direction:column;gap:3px">
        <span class="stat-label">Cash flow</span>
        <span class="stat-value num">${money(d.cash_flow.net, { cents: false, sign: true })}</span>
        <span class="stat-note">Income ${money(d.cash_flow.income, { cents: false })}</span>
      </div>
    </div>
    ${d.bills.length ? `<section class="card">
      <div class="card-head"><h2>Upcoming bills</h2><a class="small" href="#/recurring">See all</a></div>
      ${d.bills.map(billRow).join('')}
    </section>` : ''}
    ${d.review_count ? `<section class="card">
      <div class="card-head"><h2>Needs a category · ${d.review_count}</h2><a class="small" href="#/transactions?filter=review">See all</a></div>
      ${d.review.map(txRow).join('')}
    </section>` : ''}`}`;
  const v = shell(html, '#/');
  bindTxRows(v, d.review, viewHome);
  document.getElementById('syncBtn')?.addEventListener('click', syncNow);
}

function billRow(r) {
  const d = isoDate(r.next);
  return `<div class="row">
    <div class="date-badge"><b>${d.getDate()}</b><span>${d.toLocaleDateString('en-US', { month: 'short' })}</span></div>
    <div class="main"><span class="title">${esc(r.payee)}</span><span class="subt">${esc(relDay(r.next))} · ${esc(r.account)}</span></div>
    <span class="amt num">${money(r.amount)}</span></div>`;
}

async function syncNow() {
  const btn = document.getElementById('syncBtn');
  if (btn) btn.innerHTML = '<span class="spinner"></span><span>Syncing</span>';
  try {
    const r = await api('sync', { method: 'POST', body: {} });
    toast(r.ok ? `Synced · ${r.message}` : r.message);
  } catch (e) { showError(e); }
  route();
}

// ---------- transaction rows & sheet ----------
function txRow(t) {
  const [bg, fg] = avatarColors(t);
  const initial = (t.payee || '?').trim()[0]?.toUpperCase() || '?';
  return `<button type="button" class="row" data-tx="${esc(t.id)}">
    <div class="avatar" style="background:${bg};color:${fg}" aria-hidden="true">${esc(initial)}</div>
    <div class="main"><span class="title">${esc(t.payee)}</span>
      <span class="subt ${t.category_id ? '' : 'warn'}">${t.pending ? '<span class="tag-pending">Pending</span> ' : ''}${esc(t.category || 'Uncategorized')}</span></div>
    <span class="amt num ${t.amount > 0 ? 'pos' : ''}">${txAmount(t.amount)}</span></button>`;
}

function bindTxRows(root, items, refresh) {
  root.querySelectorAll('[data-tx]').forEach((el) => el.addEventListener('click', () => {
    const t = items.find((x) => x.id === el.dataset.tx);
    if (t) openTx(t, refresh);
  }));
}

async function openTx(t, refresh) {
  await loadCategories();
  const d = new Date(t.posted * 1000);
  const sheet = openSheet(`
    ${sheetHead('Transaction')}
    <div class="big-amount num" style="${t.amount > 0 ? 'color:var(--accent)' : ''}">${txAmount(t.amount)}</div>
    <div class="center-sub"><b style="color:var(--ink);font-size:16px">${esc(t.payee)}</b><br>
      ${esc(d.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }))} · ${esc(t.account)}${t.pending ? ' · Pending' : ''}</div>
    <div class="field"><span class="label">Category</span>
      <button type="button" class="row card" id="catBtn" style="padding:0 14px;min-height:50px">
        <span class="main"><span class="title" id="catName">${esc(t.category || 'Choose a category')}</span></span><span class="chev">${icon('right', 18)}</span></button></div>
    <div class="field"><label for="notes">Notes</label><textarea id="notes" placeholder="Add a note">${esc(t.notes || '')}</textarea></div>
    <div class="field"><span class="label">Bank description</span><div class="small muted" style="word-break:break-word">${esc(t.description)}${t.memo ? ' · ' + esc(t.memo) : ''}</div></div>
    <a class="btn secondary block" href="#/transactions?q=${encodeURIComponent(t.payee)}" id="allFrom">All transactions from ${esc(t.payee)}</a>
  `, 'Transaction');
  let changed = false;
  sheet.querySelector('#allFrom').addEventListener('click', () => sheet.close());
  sheet.querySelector('#catBtn').addEventListener('click', () => pickCategory(t.category_id, async (cid) => {
    try {
      const r = await api(`transactions/${encodeURIComponent(t.id)}`, { method: 'PATCH', body: { category_id: cid } });
      Object.assign(t, r.transaction);
      sheet.querySelector('#catName').textContent = t.category || 'Choose a category';
      changed = true;
      sheet.close();
      if (r.suggest_rule) {
        const s = r.suggest_rule;
        toast(`Always put ${s.match} in ${catName(s.category_id)}?`, {
          label: 'Make rule', run: async () => {
            const rr = await api('rules', { method: 'POST', body: { match: s.match, category_id: s.category_id } });
            toast(`Rule saved · ${rr.updated} other transaction${rr.updated === 1 ? '' : 's'} updated`);
            refresh?.();
          },
        });
      }
    } catch (e) { showError(e); }
  }));
  const notes = sheet.querySelector('#notes');
  notes.addEventListener('change', async () => {
    try { await api(`transactions/${encodeURIComponent(t.id)}`, { method: 'PATCH', body: { notes: notes.value } }); t.notes = notes.value; } catch (e) { showError(e); }
  });
  sheet.addEventListener('close', () => { if (changed) refresh?.(); });
}

const GROUPS = [['income', 'Income'], ['fixed', 'Fixed bills'], ['flexible', 'Everyday spending'], ['transfer', 'Transfers (not spending)']];
async function pickCategory(current, onPick, { allowNone = true, onlyGroups } = {}) {
  await loadCategories();
  const groups = GROUPS.filter(([g]) => !onlyGroups || onlyGroups.includes(g));
  const sheet = openSheet(`
    ${sheetHead('Category')}
    ${allowNone ? `<div class="cat-list"><button type="button" class="row" data-cid="0"><span class="main"><span class="title">Uncategorized</span></span>${!current ? `<span class="check">${icon('check', 20, 2.2)}</span>` : ''}</button></div>` : ''}
    ${groups.map(([g, label]) => {
      const cs = categories.filter((c) => c.grp === g && !c.archived);
      return cs.length ? `<div class="cat-group">${label}</div><div class="cat-list">${cs.map((c) => `<button type="button" class="row" data-cid="${c.id}">
        <span class="main"><span class="title">${esc(c.name)}</span></span>${c.id === current ? `<span class="check">${icon('check', 20, 2.2)}</span>` : ''}</button>`).join('')}</div>` : '';
    }).join('')}
    <button type="button" class="btn ghost" id="newCat">${icon('plus', 18, 2.2)} New category</button>
  `, 'Choose a category');
  sheet.querySelectorAll('[data-cid]').forEach((b) => b.addEventListener('click', () => { sheet.close(); onPick(Number(b.dataset.cid) || null); }));
  sheet.querySelector('#newCat').addEventListener('click', () => { sheet.close(); editCategory(null, (id) => onPick(id)); });
}

function editCategory(cat, done) {
  const sheet = openSheet(`
    ${sheetHead(cat ? 'Edit category' : 'New category')}
    <form id="catForm" style="display:flex;flex-direction:column;gap:12px">
      <div class="field"><label for="cn">Name</label><input id="cn" required maxlength="40" value="${esc(cat?.name || '')}"></div>
      <div class="field"><label for="cg">Type</label><select id="cg">${GROUPS.map(([g, l]) => `<option value="${g}" ${(cat?.grp || 'flexible') === g ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div class="err" id="cerr" role="alert"></div>
      <button class="btn block" type="submit">Save</button>
      ${cat ? `<button class="btn danger block" type="button" id="archive">${cat.archived ? 'Restore category' : 'Hide category'}</button>` : ''}
    </form>`, 'Category');
  const f = sheet.querySelector('#catForm');
  f.onsubmit = async (e) => {
    e.preventDefault();
    try {
      let id = cat?.id;
      if (cat) await api(`categories/${cat.id}`, { method: 'PATCH', body: { name: f.cn.value.trim(), grp: f.cg.value } });
      else id = (await api('categories', { method: 'POST', body: { name: f.cn.value.trim(), grp: f.cg.value } })).id;
      await loadCategories(true);
      sheet.close();
      done?.(id);
    } catch (ex) { sheet.querySelector('#cerr').textContent = ex.message; }
  };
  sheet.querySelector('#archive')?.addEventListener('click', async () => {
    await api(`categories/${cat.id}`, { method: 'PATCH', body: { archived: cat.archived ? 0 : 1 } });
    await loadCategories(true);
    sheet.close();
    done?.(cat.id);
  });
  f.cn.focus();
}

// ---------- Transactions ----------
function groupByDay(items) {
  const groups = [];
  for (const t of items) {
    const label = t.pending ? 'Pending' : dayLabel(t.posted);
    let g = groups[groups.length - 1];
    if (!g || g.label !== label) { g = { label, items: [], total: 0 }; groups.push(g); }
    g.items.push(t); g.total += t.amount;
  }
  return groups;
}
const txGroups = (items) => groupByDay(items).map((g) => `<section style="display:flex;flex-direction:column;gap:6px">
  <div class="section-head"><h2>${esc(g.label)}</h2><span class="num">${txAmount(g.total)}</span></div>
  <div class="card flush">${g.items.map(txRow).join('')}</div></section>`).join('');

const FILTERS = [['all', 'All'], ['review', 'Needs category'], ['income', 'Income'], ['recurring', 'Recurring']];
async function viewTransactions(params) {
  const state = { q: params.get('q') || '', filter: params.get('filter') || 'all', items: [], more: false };
  const v = shell(`
    <header class="top"><h1>Transactions</h1></header>
    <label class="search">${icon('search', 18, 2)}<span class="sr">Search transactions</span>
      <input type="search" id="q" placeholder="Search merchants, categories, amounts" value="${esc(state.q)}" autocomplete="off" enterkeyhint="search"></label>
    <div class="chips" role="group" aria-label="Filter">${FILTERS.map(([k, l]) => `<button type="button" class="chip" data-f="${k}" aria-pressed="${k === state.filter}">${l}</button>`).join('')}</div>
    <div id="txlist"><div class="loading"><span class="spinner"></span></div></div>`, '#/transactions');
  const list = v.querySelector('#txlist');
  async function load(append) {
    try {
      const qs = new URLSearchParams({ q: state.q, filter: state.filter, offset: append ? state.items.length : 0, limit: 100 });
      const r = await api('transactions?' + qs);
      state.items = append ? state.items.concat(r.items) : r.items;
      state.more = r.more;
      list.innerHTML = state.items.length ? `<div style="display:flex;flex-direction:column;gap:12px">${txGroups(state.items)}</div>
        ${state.more ? '<button type="button" class="btn secondary block" id="more" style="margin-top:12px">Show more</button>' : ''}`
        : emptyState(state.q ? 'No matches' : state.filter === 'review' ? 'All caught up' : 'Nothing here yet',
          state.q ? 'Try a different search.' : state.filter === 'review' ? 'Every transaction has a category.' : 'Transactions show up after your banks sync.');
      bindTxRows(list, state.items, () => load(false));
      list.querySelector('#more')?.addEventListener('click', () => load(true));
    } catch (e) { showError(e); }
  }
  v.querySelector('#q').addEventListener('input', debounce((e) => { state.q = e.target.value.trim(); load(false); }, 250));
  v.querySelectorAll('[data-f]').forEach((b) => b.addEventListener('click', () => {
    state.filter = b.dataset.f;
    v.querySelectorAll('[data-f]').forEach((x) => x.setAttribute('aria-pressed', x === b));
    load(false);
  }));
  load(false);
}

// a filtered list: one account, or one category in one month
async function viewTxList(title, sub, query, back) {
  loading(back);
  await loadCategories();
  const r = await api('transactions?' + new URLSearchParams({ ...query, limit: 500 }));
  const v = shell(`
    <header class="top"><div><a class="small" href="${back}" style="display:inline-flex;align-items:center;gap:2px;min-height:32px">${icon('left', 16, 2.2)} Back</a>
      <h1 style="font-size:24px">${esc(title)}</h1>${sub ? `<div class="sub">${esc(sub)}</div>` : ''}</div></header>
    ${r.items.length ? `<div style="display:flex;flex-direction:column;gap:12px">${txGroups(r.items)}</div>` : emptyState('No transactions', 'Nothing matches this yet.')}`, back);
  bindTxRows(v, r.items, () => viewTxList(title, sub, query, back));
}

// ---------- Budgets ----------
let budgetMonth = null;
async function viewBudgets() {
  budgetMonth = budgetMonth || thisMonth();
  loading('#/budgets');
  const [d] = await Promise.all([api('budgets?month=' + budgetMonth), loadCategories()]);
  const isCurrent = budgetMonth === thisMonth();
  const total = Math.max(d.total_budget, d.total_spent, 1);
  const order = (a, b) => (b.budget > 0) - (a.budget > 0) || (b.spent / (b.budget || 1e9)) - (a.spent / (a.budget || 1e9));
  const sections = [['flexible', 'Everyday spending'], ['fixed', 'Fixed bills']]
    .map(([g, label]) => ({ label, rows: d.categories.filter((c) => c.grp === g).sort(order) })).filter((x) => x.rows.length);
  const html = `
    <header class="top">
      <h1>Budgets</h1>
      <div class="month-nav">
        <button type="button" class="icon-btn" id="prevM" aria-label="Previous month">${icon('left', 20, 2)}</button>
        <span>${esc(monthShort(budgetMonth))}</span>
        <button type="button" class="icon-btn" id="nextM" aria-label="Next month">${icon('right', 20, 2)}</button>
      </div>
    </header>
    ${!d.has_budgets ? `<div class="banner">${icon('spark', 22)}<p>Start with budgets based on what you've actually spent the last 3 months. You can change any of them.</p>
      <button type="button" class="btn small" id="suggest">Suggest</button></div>` : ''}
    <section class="card" style="display:flex;flex-direction:column;gap:10px;padding:18px">
      <div style="display:flex;align-items:baseline;gap:8px;flex-wrap:wrap">
        <span class="num" style="font-size:28px;font-weight:700;letter-spacing:-.02em">${money(d.total_spent, { cents: false })}</span>
        <span class="muted small" style="font-weight:500">spent${d.total_budget ? ` of ${money(d.total_budget, { cents: false })}` : ''}</span>
      </div>
      <div class="split-bar" role="img" aria-label="Fixed ${money(d.fixed_spent, { cents: false })}, flexible ${money(d.flexible_spent, { cents: false })}">
        <div style="width:${(d.fixed_spent / total) * 100}%;background:var(--blue)"></div><div style="width:${(d.flexible_spent / total) * 100}%;background:var(--accent)"></div></div>
      <div class="legend"><span><i style="background:var(--blue)"></i>Fixed ${money(d.fixed_spent, { cents: false })}</span>
        <span><i style="background:var(--accent)"></i>Flexible ${money(d.flexible_spent, { cents: false })}</span>
        ${isCurrent && d.has_budgets ? `<span style="margin-left:auto" class="${d.on_pace ? 'up' : 'down'}">${d.on_pace ? 'On pace' : 'Spending fast'}</span>` : ''}</div>
    </section>
    ${sections.length ? sections.map((sec) => `<div class="section-head"><h2>${sec.label}</h2>
      <span class="num">${money(sec.rows.reduce((t, c) => t + Math.max(c.spent, 0), 0), { cents: false })} / ${money(sec.rows.reduce((t, c) => t + c.budget, 0), { cents: false })}</span></div>
      <section class="card" style="padding:4px 16px">${sec.rows.map((c) => {
      const over = c.budget > 0 && c.spent > c.budget;
      const pct = c.budget > 0 ? Math.min(100, Math.max(0, (c.spent / c.budget) * 100)) : 100;
      const note = over ? `${money(c.spent - c.budget, { cents: false })} over${c.cover_from ? ` · ${esc(c.cover_from)} has room` : ''}`
        : c.budget === 0 ? 'No budget set' : '';
      return `<button type="button" class="budget-row" data-cat="${c.category_id}">
        <span class="line"><span class="name">${esc(c.name)}</span>
          <span class="nums num"><b style="${over ? 'color:var(--warn)' : ''}">${money(c.spent, { cents: false })}</b>${c.budget ? ` / ${money(c.budget, { cents: false })}` : ''}</span></span>
        <span class="progress ${over ? 'over' : ''}" style="${c.budget ? '' : 'opacity:.35'}"><div style="width:${pct}%"></div></span>
        ${note ? `<span class="note" style="${over ? '' : 'color:var(--muted);font-weight:400'}">${note}</span>` : ''}
      </button>`;
    }).join('')}</section>`).join('') : emptyState('No spending yet', 'Budgets and spending for this month will show up here.')}
    <button type="button" class="btn secondary block" id="addBudget">${icon('plus', 18, 2.2)} Add a budget</button>
    <a class="btn ghost block" href="#/recurring">${icon('repeat', 18, 2)} Recurring bills & subscriptions</a>`;
  const v = shell(html, '#/budgets');
  v.querySelector('#prevM').onclick = () => { budgetMonth = shiftMonth(budgetMonth, -1); viewBudgets(); };
  v.querySelector('#nextM').onclick = () => { budgetMonth = shiftMonth(budgetMonth, 1); viewBudgets(); };
  v.querySelector('#suggest')?.addEventListener('click', async () => {
    const r = await api('budgets/suggest', { method: 'POST', body: { apply: true, month: budgetMonth } });
    toast(r.suggested ? `Added ${r.suggested} budgets from your spending` : 'Not enough history yet. Add budgets by hand.');
    viewBudgets();
  });
  v.querySelectorAll('[data-cat]').forEach((b) => b.addEventListener('click', () => {
    const c = d.categories.find((x) => x.category_id === Number(b.dataset.cat));
    editBudget(c.category_id, c.name, c.budget, c.spent);
  }));
  v.querySelector('#addBudget').onclick = () => pickCategory(null, (cid) => {
    if (cid) editBudget(cid, catName(cid), 0, 0);
  }, { allowNone: false, onlyGroups: ['fixed', 'flexible'] });
}

function editBudget(cid, name, current, spent) {
  const sheet = openSheet(`
    ${sheetHead(name)}
    <form id="bf" style="display:flex;flex-direction:column;gap:12px">
      <div class="field"><label for="amt">Monthly budget</label>
        <input id="amt" inputmode="decimal" placeholder="0" value="${current ? current : ''}">
        <span class="hint">Applies to ${esc(monthName(budgetMonth))} and every month after, until you change it. Spent this month: ${money(spent)}.</span></div>
      <button class="btn block" type="submit">Save budget</button>
      ${current ? '<button class="btn danger block" type="button" id="rm">Remove budget</button>' : ''}
      <a class="btn secondary block" href="#/category/${cid}/${budgetMonth}" id="seeTx">See ${esc(monthShort(budgetMonth))} transactions</a>
    </form>`, 'Budget');
  const f = sheet.querySelector('#bf');
  const save = async (amount) => {
    try {
      await api('budgets', { method: 'PUT', body: { category_id: cid, month: budgetMonth, amount } });
      sheet.close(); viewBudgets();
    } catch (e) { showError(e); }
  };
  f.onsubmit = (e) => { e.preventDefault(); save(parseFloat(f.amt.value.replace(/[$,]/g, '')) || 0); };
  sheet.querySelector('#rm')?.addEventListener('click', () => save(0));
  sheet.querySelector('#seeTx').addEventListener('click', () => sheet.close());
  setTimeout(() => f.amt.focus(), 50);
}

// ---------- Recurring ----------
async function viewRecurring() {
  loading('#/budgets');
  const d = await api('recurring');
  const v = shell(`
    <header class="top"><div><a class="small" href="#/budgets" style="display:inline-flex;align-items:center;gap:2px;min-height:32px">${icon('left', 16, 2.2)} Budgets</a>
      <h1 style="font-size:24px">Recurring</h1><div class="sub">About ${money(d.monthly_total, { cents: false })} a month</div></div></header>
    ${d.items.length ? `<section class="card">${d.items.map((r, i) => `<button type="button" class="row" data-r="${i}">
      <div class="date-badge"><b>${isoDate(r.next).getDate()}</b><span>${isoDate(r.next).toLocaleDateString('en-US', { month: 'short' })}</span></div>
      <div class="main"><span class="title">${esc(r.payee)}</span><span class="subt">${esc(r.cadence)} · ${esc(r.category || 'Uncategorized')}</span></div>
      <span class="amt num">${money(r.amount)}</span></button>`).join('')}</section>
      <p class="small muted" style="margin:0 4px">Found automatically from repeating charges. Tap one that isn't a bill to hide it.</p>`
      : emptyState('Nothing recurring yet', 'Bills and subscriptions show up here once they repeat a few times.')}`, '#/budgets');
  v.querySelectorAll('[data-r]').forEach((b) => b.addEventListener('click', () => {
    const r = d.items[Number(b.dataset.r)];
    const sheet = openSheet(`${sheetHead(r.payee)}
      <div class="card"><div class="row"><div class="main"><span class="subt">Next charge</span><span class="title">${esc(isoDate(r.next).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' }))}</span></div></div>
        <div class="row"><div class="main"><span class="subt">Usually</span><span class="title">${money(r.typical)} · ${esc(r.cadence)}</span></div></div>
        <div class="row"><div class="main"><span class="subt">Paid from</span><span class="title">${esc(r.account)}</span></div></div></div>
      <a class="btn secondary block" href="#/transactions?q=${encodeURIComponent(r.payee)}" data-close>See past charges</a>
      <button type="button" class="btn danger block" id="ign">Not a recurring bill</button>`, r.payee);
    sheet.querySelector('#ign').onclick = async () => {
      await api('recurring/ignore', { method: 'POST', body: { payee: r.payee } });
      sheet.close(); viewRecurring();
    };
  }));
}

// ---------- Accounts ----------
const TYPES = [['cash', 'Cash'], ['credit', 'Credit cards'], ['investment', 'Investments'], ['loan', 'Loans'], ['other', 'Other']];
const signed = (a) => (['credit', 'loan'].includes(a.type) && a.balance > 0 ? -a.balance : a.balance);

function chart(history) {
  if (history.length < 2) return '<p class="small muted" style="margin:8px 0 0">The trend chart fills in as the app syncs each day.</p>';
  const vals = history.map((h) => h.total);
  const min = Math.min(...vals), max = Math.max(...vals), span = max - min || 1;
  const pts = vals.map((v, i) => `${((i / (vals.length - 1)) * 320).toFixed(1)},${(84 - ((v - min) / span) * 76).toFixed(1)}`);
  const first = isoDate(history[0].date), last = isoDate(history[history.length - 1].date);
  const label = (d) => d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  return `<svg class="chart" viewBox="0 0 320 90" preserveAspectRatio="none" role="img" aria-label="Net worth from ${money(vals[0], { cents: false })} to ${money(vals[vals.length - 1], { cents: false })}">
    <path d="M${pts.join(' L')} L320,90 L0,90Z" fill="var(--accent)" opacity=".1"/>
    <polyline points="${pts.join(' ')}" fill="none" stroke="var(--accent)" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>
    <div class="chart-axis"><span>${label(first)}</span><span>${label(last)}</span></div>`;
}

async function viewAccounts() {
  loading('#/accounts');
  const d = await api('accounts');
  const visible = d.accounts.filter((a) => !a.hidden);
  const hidden = d.accounts.filter((a) => a.hidden);
  const groups = TYPES.map(([t, label]) => ({ label, items: visible.filter((a) => a.type === t) })).filter((g) => g.items.length);
  if (hidden.length) groups.push({ label: 'Hidden (not in net worth)', items: hidden, hidden: true });
  const acctRow = (a) => `<button type="button" class="row" data-acct="${esc(a.id)}">
    <div class="main"><span class="title">${esc(a.display_name || a.name)}</span><span class="subt">${esc(acctSub(a))}</span></div>
    <span class="amt num">${money(signed(a))}</span></button>`;
  const v = shell(`
    <header class="top"><h1>Accounts</h1><button type="button" class="btn secondary small" id="addAcct">${icon('plus', 14, 2.4)} Add</button></header>
    ${d.accounts.length ? `
    <section class="card" style="padding:16px 18px 12px">
      <span class="stat-label" style="font-size:13px">Net worth</span>
      <div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap"><span class="num" style="font-size:32px;font-weight:700;letter-spacing:-.03em">${money(d.net_worth, { cents: false })}</span>
        ${d.change_month != null ? `<span class="small ${d.change_month >= 0 ? 'up' : 'down'}">${money(d.change_month, { cents: false, sign: true })} this month</span>` : ''}</div>
      ${chart(d.history)}
    </section>
    ${groups.map((g) => `<section style="display:flex;flex-direction:column;gap:6px">
      <div class="section-head"><h2>${esc(g.label)}</h2>${g.hidden ? '' : `<span class="num">${money(g.items.reduce((s, a) => s + signed(a), 0), { cents: false })}</span>`}</div>
      <div class="card flush">${g.items.map(acctRow).join('')}</div></section>`).join('')}`
    : emptyState('No accounts yet', 'Connect SimpleFIN in Settings to bring in your bank accounts, or add one by hand.', '<a class="btn" href="#/settings">Connect banks</a>')}`, '#/accounts');
  v.querySelector('#addAcct').onclick = addAccountMenu;
  v.querySelectorAll('[data-acct]').forEach((b) => b.addEventListener('click', () => {
    const a = d.accounts.find((x) => x.id === b.dataset.acct);
    if (a.manual) openManual(a.id); else editAccount(a);
  }));
}


// ---------- manual accounts & loans ----------
const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const isDebt = (t) => t === 'loan' || t === 'credit';
const daysAgo = (iso) => Math.round((dayStart(new Date()) - dayStart(isoDate(iso))) / 86400000);
const fmtMonth = (m) => new Date(m + '-15T12:00:00').toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
const pct = (n) => `${Number(n).toFixed(2).replace(/\.?0+$/, '')}%`;
function acctSub(a) {
  if (!a.manual) return `${a.org || ''}${a.updated_at ? ' · ' + timeAgo(a.updated_at) : ''}`;
  const parts = [a.org, isDebt(a.type) ? 'Estimated' : 'Entered by hand'];
  if (a.anchor_date && daysAgo(a.anchor_date) > (isDebt(a.type) ? 90 : 35)) parts.push('check balance');
  return parts.filter(Boolean).join(' · ');
}

async function refreshManual(id) {
  if ((location.hash || '#/').startsWith('#/accounts')) await viewAccounts();
  if (id) openManual(id);
}

function addAccountMenu() {
  const sheet = openSheet(`${sheetHead('Add an account')}
    <div class="cat-list">
      <button type="button" class="row" id="addManual"><span class="main"><span class="title">Add an account by hand</span>
        <span class="subt" style="white-space:normal">Loans, or anything SimpleFIN can't connect, like a house or car. You enter the balance.</span></span><span class="chev">${icon('right', 18)}</span></button>
      <a class="row" href="#/settings" data-close style="color:inherit"><span class="main"><span class="title">Connect another bank</span>
        <span class="subt" style="white-space:normal">Add it on SimpleFIN's website, then sync here.</span></span><span class="chev">${icon('right', 18)}</span></a>
    </div>`, 'Add an account');
  sheet.querySelector('#addManual').onclick = () => { sheet.close(); manualForm(); };
}

async function paymentSuggestions() {
  try { return (await api('recurring')).items.map((r) => r.payee); } catch { return []; }
}

async function manualForm() {
  const today = todayISO();
  const sugg = await paymentSuggestions();
  const sheet = openSheet(`${sheetHead('Add an account')}
    <form id="mf" style="display:flex;flex-direction:column;gap:12px">
      <div class="field"><label for="mn">Name</label><input id="mn" required maxlength="60" placeholder="e.g. Solar loan"></div>
      <div class="field"><label for="mo">Company <span style="font-weight:400">(optional)</span></label><input id="mo" maxlength="60" placeholder="e.g. Sungage Financial"></div>
      <div class="field"><label for="mt">Type</label><select id="mt">
        <option value="loan">Loan</option><option value="credit">Credit card</option><option value="cash">Cash</option>
        <option value="investment">Investment</option><option value="other">Property or other</option></select></div>
      <div class="grid2">
        <div class="field"><label for="mb" id="mbl">Amount owed</label><input id="mb" inputmode="decimal" required placeholder="0.00"></div>
        <div class="field"><label for="md">As of</label><input id="md" type="date" value="${today}" max="${today}" required></div>
      </div>
      <span class="hint small muted" id="mbh" style="margin-top:-6px">Use the balance and date from your latest statement.</span>
      <div id="loanBits" style="display:flex;flex-direction:column;gap:12px">
        <div class="grid2">
          <div class="field"><label for="ma">Interest rate (APR %)</label><input id="ma" inputmode="decimal" placeholder="e.g. 5.99"></div>
          <div class="field"><label for="mp">Regular monthly payment</label><input id="mp" inputmode="decimal" placeholder="Optional"></div>
        </div>
        <div class="field"><label for="mx">Extra toward principal each month <span style="font-weight:400">(optional)</span></label><input id="mx" inputmode="decimal" placeholder="e.g. 100">
          <span class="hint">Anything you pay above the regular payment goes straight to principal. Leave blank and the app works it out from your payments.</span></div>
        <div class="field"><label for="mm">How the payment shows up in your transactions</label>
          <input id="mm" list="msugg" maxlength="60" placeholder="e.g. Sungage" autocapitalize="off">
          <datalist id="msugg">${sugg.map((p) => `<option value="${esc(p)}">`).join('')}</datalist>
          <span class="hint">A word from the payment's name in your checking account. The app subtracts these payments from the balance.</span></div>
        <label class="card toggle-row" style="padding:0 14px" for="mr"><span style="font-weight:500">File these payments under Loan payments</span>
          <span class="switch"><input type="checkbox" id="mr" checked><span></span></span></label>
        <div class="field"><label for="me">Loan ends <span style="font-weight:400">(optional)</span></label><input id="me" type="month">
          <span class="hint">Lets the app work out what the payment needs to be if your rate changes.</span></div>
      </div>
      <div class="err" id="merr" role="alert"></div>
      <button class="btn block" type="submit">Add account</button>
    </form>`, 'Add an account');
  const f = sheet.querySelector('#mf');
  const sync = () => {
    const debt = isDebt(f.mt.value);
    sheet.querySelector('#loanBits').style.display = debt ? 'flex' : 'none';
    sheet.querySelector('#mbl').textContent = debt ? 'Amount owed' : f.mt.value === 'other' ? 'Value' : 'Balance';
    sheet.querySelector('#mbh').textContent = debt ? 'Use the balance and date from your latest statement.' : 'Update it whenever you like.';
  };
  f.mt.onchange = sync; sync();
  f.onsubmit = async (e) => {
    e.preventDefault();
    const debt = isDebt(f.mt.value);
    try {
      const r = await api('manual', { method: 'POST', body: {
        name: f.mn.value, org: f.mo.value, type: f.mt.value, balance: f.mb.value, as_of: f.md.value,
        apr: debt ? f.ma.value : '', payment_amount: debt ? f.mp.value : '', extra_amount: debt ? f.mx.value : '', payment_match: debt ? f.mm.value : '',
        make_rule: debt && f.mr.checked, end_month: debt ? f.me.value : '' } });
      sheet.close();
      toast('Account added');
      if (!(location.hash || '').startsWith('#/accounts')) location.hash = '#/accounts';
      await refreshManual(r.id);
    } catch (ex) { sheet.querySelector('#merr').textContent = ex.message; }
  };
  setTimeout(() => f.mn.focus(), 50);
}

async function openManual(id) {
  let d;
  try { d = await api('manual/details?id=' + encodeURIComponent(id)); } catch (e) { return showError(e); }
  const a = d.account, est = d.estimate, p = d.projection;
  const name = a.display_name || a.name;
  const debt = isDebt(a.type);
  const amount = debt && est ? est.balance : Math.abs(a.balance || 0);
  const stale = d.days_since_statement != null && d.days_since_statement > (debt ? 90 : 35);
  let body = '';
  if (debt && est) {
    const split = p.payment && p.next_interest != null
      ? `<div class="split-bar" style="height:8px;margin-top:8px" role="img" aria-label="${money(p.next_interest)} interest, ${money(p.next_principal)} principal">
           <div style="width:${(p.next_interest / p.payment) * 100}%;background:var(--warn)"></div><div style="width:${(p.next_principal / p.payment) * 100}%;background:var(--accent)"></div></div>
         <div class="legend" style="margin-top:6px"><span><i style="background:var(--warn)"></i>${money(p.next_interest)} interest</span><span><i style="background:var(--accent)"></i>${money(p.next_principal)} principal</span></div>` : '';
    const endNote = p.payment_for_end_date && p.payment && Math.abs(p.payment_for_end_date - p.payment) / p.payment > 0.01
      ? `<p class="small muted" style="margin:8px 0 0">To pay it off by ${esc(fmtMonth(a.end_month))} at ${pct(p.apr)}, the payment would be <b style="color:var(--ink)">${money(p.payment_for_end_date)}</b>.</p>` : '';
    body = `
      <section class="card">
        <div class="card-head"><h2>Next payment</h2><span class="meta">${esc(relDay(p.next_date))}</span></div>
        ${p.payment ? `<div class="num" style="font-size:26px;font-weight:700;letter-spacing:-.02em">${money(p.payment)}</div>${split}
          ${p.extra > 0 ? `<p class="small" style="margin:8px 0 0"><b class="up">+ ${money(p.extra)} extra to principal</b> <span class="muted">${p.extra_planned ? 'planned each month' : 'a month, based on your recent payments'}</span></p>` : ''}${endNote}`
          : '<p class="small muted" style="margin:4px 0 0">Add your monthly payment, or link how it shows up in your transactions, to see this.</p>'}
        ${p.not_covering_interest ? `<div class="banner" style="margin-top:10px;border-color:var(--warn)">${icon('alert', 20)}<p>This payment doesn't cover the monthly interest (${money(p.monthly_interest)}), so the balance will grow.</p></div>` : ''}
      </section>
      <section class="card flush">
        <button type="button" class="row" id="rateBtn"><div class="main"><span class="subt">Interest rate</span><span class="title">${pct(p.apr)} APR</span></div><span class="small" style="color:var(--accent);font-weight:600">Change</span></button>
        ${p.payoff ? `<div class="row"><div class="main"><span class="subt">Paid off by${p.extra > 0 ? ', with extra payments' : ''}</span><span class="title">${esc(fmtMonth(p.payoff))} · ${p.months_left} payment${p.months_left === 1 ? '' : 's'} left</span></div></div>
        ${p.payoff_without_extra ? `<div class="row"><div class="main"><span class="subt">Without extra payments</span><span class="title">${esc(fmtMonth(p.payoff_without_extra))}</span>
          <span class="subt up" style="white-space:normal">Your extra saves ${p.months_saved} month${p.months_saved === 1 ? '' : 's'} and ${money(p.interest_saved, { cents: false })} in interest</span></div></div>` : ''}
        <div class="row"><div class="main"><span class="subt">Interest left to pay</span><span class="title num">${money(p.interest_left)}</span></div></div>` : ''}
        <div class="row"><div class="main"><span class="subt">Interest building up</span><span class="title num">about ${money(p.monthly_interest)} a month</span></div></div>
      </section>
      <p class="small muted" style="margin:0 4px">Estimated from your ${money(Math.abs(a.anchor_balance))} balance on ${esc(isoDate(a.anchor_date).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }))},
        plus daily interest, minus ${est.payments.length} payment${est.payments.length === 1 ? '' : 's'} since${a.payment_match ? ` matching “${esc(a.payment_match)}”` : ''}${est.extra_since_statement > 0 ? `, including ${money(est.extra_since_statement)} extra that went straight to principal` : ''}.</p>
      ${!a.payment_match ? `<div class="banner">${icon('alert', 20)}<p>Payments aren't linked yet, so the estimate only adds interest. Tap <b>Payment details</b> to link them.</p></div>` : ''}
      ${d.recent_payments.length ? `<div class="section-head"><h2>Recent payments</h2></div><section class="card flush">${d.recent_payments.map((x) => {
        const sp = est.payments.find((q) => q.date === x.date && q.amount === x.amount);
        return `<div class="row" style="min-height:50px"><div class="main"><span class="title">${esc(isoDate(x.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }))}</span>
          ${sp ? `<span class="subt">${[sp.regular > 0 ? `${money(sp.interest)} interest · ${money(sp.principal)} principal` : '', sp.extra > 0 ? `<span class="up">${money(sp.extra)} extra to principal</span>` : ''].filter(Boolean).join(' · ')}</span>`
            : x.extra > 0 && x.regular === 0 ? '<span class="subt up">Extra to principal</span>' : ''}</div><span class="amt num">${money(x.amount)}</span></div>`;
      }).join('')}</section>` : ''}
      ${d.rates.length > 1 ? `<div class="section-head"><h2>Rate history</h2></div><section class="card flush">${d.rates.slice().reverse().map((r) => `<div class="row" style="min-height:48px">
        <div class="main"><span class="title">${pct(r.apr)}</span><span class="subt">from ${esc(isoDate(r.effective).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }))}</span></div>
        <button type="button" class="icon-btn" data-rmrate="${esc(r.effective)}" aria-label="Remove the ${pct(r.apr)} rate">${icon('close', 18)}</button></div>`).join('')}</section>` : ''}`;
  }
  const sheet = openSheet(`
    ${sheetHead(name)}
    <div class="big-amount num">${money(amount)}</div>
    <div class="center-sub">${debt ? 'Estimated amount owed today' : 'Entered by hand'}${a.org ? ' · ' + esc(a.org) : ''}</div>
    ${stale ? `<div class="banner">${icon('alert', 20)}<p>It's been ${d.days_since_statement} days since you entered a balance. Compare with your latest statement.</p></div>` : ''}
    ${body}
    <button type="button" class="btn block" id="updBal">${debt ? 'Update balance from a statement' : 'Update value'}</button>
    ${debt ? '<button type="button" class="btn secondary block" id="payBtn">Payment details</button>' : ''}
    <div class="grid2"><button type="button" class="btn secondary" id="editBtn">Rename or hide</button><button type="button" class="btn danger" id="delBtn">Delete</button></div>
  `, name);
  sheet.querySelector('#updBal').onclick = () => { sheet.close(); updateBalanceSheet(a, debt); };
  sheet.querySelector('#rateBtn')?.addEventListener('click', () => { sheet.close(); rateSheet(a, p?.apr); });
  sheet.querySelector('#payBtn')?.addEventListener('click', () => { sheet.close(); paymentSheet(a); });
  sheet.querySelector('#editBtn').onclick = () => { sheet.close(); editAccount(a); };
  sheet.querySelector('#delBtn').onclick = async () => {
    if (!confirm(`Delete ${name}? Its balance history will be removed too.`)) return;
    try { await api('manual/delete', { method: 'POST', body: { id: a.id } }); sheet.close(); toast('Account deleted'); refreshManual(); } catch (e) { showError(e); }
  };
  sheet.querySelectorAll('[data-rmrate]').forEach((b) => b.addEventListener('click', async () => {
    await api('manual/rate/delete', { method: 'POST', body: { id: a.id, effective: b.dataset.rmrate } });
    sheet.close(); refreshManual(a.id);
  }));
}

function updateBalanceSheet(a, debt) {
  const today = todayISO();
  const sheet = openSheet(`${sheetHead(debt ? 'Update balance' : 'Update value')}
    <form id="ub" style="display:flex;flex-direction:column;gap:12px">
      <div class="grid2">
        <div class="field"><label for="ubA">${debt ? 'Amount owed' : 'Value'}</label><input id="ubA" inputmode="decimal" required placeholder="0.00"></div>
        <div class="field"><label for="ubD">As of</label><input id="ubD" type="date" value="${today}" max="${today}" required></div>
      </div>
      ${debt ? '<span class="hint small muted" style="margin-top:-6px">Use the balance and date from your statement. The estimate starts fresh from here.</span>' : ''}
      <div class="err" id="uberr" role="alert"></div>
      <button class="btn block" type="submit">Save</button>
    </form>`, 'Update balance');
  const f = sheet.querySelector('#ub');
  f.onsubmit = async (e) => {
    e.preventDefault();
    try { await api('manual/balance', { method: 'POST', body: { id: a.id, balance: f.ubA.value, as_of: f.ubD.value } }); sheet.close(); toast('Balance updated'); refreshManual(a.id); }
    catch (ex) { sheet.querySelector('#uberr').textContent = ex.message; }
  };
  setTimeout(() => f.ubA.focus(), 50);
}

function rateSheet(a, current) {
  const today = todayISO();
  const sheet = openSheet(`${sheetHead('Interest rate')}
    <form id="rs" style="display:flex;flex-direction:column;gap:12px">
      <div class="grid2">
        <div class="field"><label for="rsA">New rate (APR %)</label><input id="rsA" inputmode="decimal" required value="${current ?? ''}"></div>
        <div class="field"><label for="rsD">Starting</label><input id="rsD" type="date" value="${today}" required></div>
      </div>
      <span class="hint small muted" style="margin-top:-6px">For a variable-rate loan, add each new rate with the date it took effect. Earlier rates are kept, so past interest stays right.</span>
      <div class="err" id="rserr" role="alert"></div>
      <button class="btn block" type="submit">Save rate</button>
    </form>`, 'Interest rate');
  const f = sheet.querySelector('#rs');
  f.onsubmit = async (e) => {
    e.preventDefault();
    try { await api('manual/rate', { method: 'POST', body: { id: a.id, apr: f.rsA.value, effective: f.rsD.value } }); sheet.close(); toast('Rate saved'); refreshManual(a.id); }
    catch (ex) { sheet.querySelector('#rserr').textContent = ex.message; }
  };
  setTimeout(() => f.rsA.select(), 50);
}

async function paymentSheet(a) {
  const sugg = await paymentSuggestions();
  const sheet = openSheet(`${sheetHead('Payment details')}
    <form id="ps" style="display:flex;flex-direction:column;gap:12px">
      <div class="field"><label for="psM">How the payment shows up in your transactions</label>
        <input id="psM" list="psugg" maxlength="60" value="${esc(a.payment_match || '')}" placeholder="e.g. Sungage" autocapitalize="off">
        <datalist id="psugg">${sugg.map((x) => `<option value="${esc(x)}">`).join('')}</datalist>
        <span class="hint">A word from the payment's name in your checking account.</span></div>
      <label class="card toggle-row" style="padding:0 14px" for="psR"><span style="font-weight:500">File these payments under Loan payments</span>
        <span class="switch"><input type="checkbox" id="psR" checked><span></span></span></label>
      <div class="field"><label for="psP">Regular monthly payment</label><input id="psP" inputmode="decimal" value="${a.payment_amount ?? ''}" placeholder="Leave blank to use your recent payments">
        <span class="hint">The amount on your statement. Anything paid above it in a month counts as extra toward principal, whether it's a separate payment or one bigger payment.</span></div>
      <div class="cat-group" style="padding-left:0">Extra toward principal</div>
      <div class="field"><label for="psX">Extra each month</label><input id="psX" inputmode="decimal" value="${a.extra_amount ?? ''}" placeholder="Leave blank to use what you've been adding">
        <span class="hint">Used for the payoff date. Leave it blank and the app averages your extra payments from the last 3 months.</span></div>
      <div class="field"><label for="psXM">Extra payments show up as <span style="font-weight:400">(optional)</span></label>
        <input id="psXM" list="psugg" maxlength="60" value="${esc(a.extra_match || '')}" placeholder="Only if different from the regular payment" autocapitalize="off">
        <span class="hint">If your extra payments have their own name in checking, enter a word from it. Those payments go fully to principal.</span></div>
      <div class="field"><label for="psE">Loan ends</label><input id="psE" type="month" value="${esc(a.end_month || '')}"></div>
      <div class="err" id="pserr" role="alert"></div>
      <button class="btn block" type="submit">Save</button>
    </form>`, 'Payment details');
  const f = sheet.querySelector('#ps');
  f.onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api(`accounts/${encodeURIComponent(a.id)}`, { method: 'PATCH', body: { payment_match: f.psM.value, make_rule: f.psR.checked, payment_amount: f.psP.value, end_month: f.psE.value, extra_amount: f.psX.value, extra_match: f.psXM.value } });
      sheet.close(); toast('Saved'); refreshManual(a.id);
    } catch (ex) { sheet.querySelector('#pserr').textContent = ex.message; }
  };
}

function editAccount(a) {
  const sheet = openSheet(`
    ${sheetHead(a.display_name || a.name)}
    <div class="big-amount num">${money(signed(a))}</div>
    <div class="center-sub">${esc(a.org || '')} · ${esc(a.name)}</div>
    <form id="af" style="display:flex;flex-direction:column;gap:12px">
      <div class="field"><label for="an">Name in this app</label><input id="an" maxlength="60" placeholder="${esc(a.name)}" value="${esc(a.display_name || '')}"></div>
      <div class="field"><label for="at">Type</label><select id="at">${TYPES.map(([t, l]) => `<option value="${t}" ${a.type === t ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div class="card toggle-row" style="padding:0 14px"><label for="ah" style="font-weight:500">Hide from net worth & spending</label>
        <span class="switch"><input type="checkbox" id="ah" ${a.hidden ? 'checked' : ''}><span></span></span></div>
      <button class="btn block" type="submit">Save</button>
      ${a.manual ? '' : `<a class="btn secondary block" href="#/account/${encodeURIComponent(a.id)}" data-close>See transactions</a>`}
    </form>`, 'Account');
  const f = sheet.querySelector('#af');
  f.onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api(`accounts/${encodeURIComponent(a.id)}`, { method: 'PATCH', body: { display_name: f.an.value, type: f.at.value, hidden: f.ah.checked } });
      sheet.close(); viewAccounts();
    } catch (ex) { showError(ex); }
  };
}

// ---------- Settings ----------
async function viewSettings() {
  loading('#/');
  const [sf, rules, session] = await Promise.all([api('simplefin'), api('rules'), api('session'), loadCategories(true)]);
  const last = sf.log[0];
  const v = shell(`
    <header class="top"><div><a class="small" href="#/" style="display:inline-flex;align-items:center;gap:2px;min-height:32px">${icon('left', 16, 2.2)} Home</a><h1>Settings</h1></div></header>

    <div class="section-head"><h2>Bank connection</h2></div>
    <section class="card" style="display:flex;flex-direction:column;gap:12px">
      ${sf.connected ? `
        <div class="toggle-row" style="min-height:0"><div><div style="font-weight:600">SimpleFIN connected</div>
          <div class="small muted">Last sync ${esc(timeAgo(sf.last_sync))} · syncs every ${sf.interval_hours}h</div></div>
          <span class="pill">${icon('check', 14, 2.4)} On</span></div>
        ${last && !last.ok ? `<div class="banner" style="border-color:var(--warn)">${icon('alert', 20)}<p>${esc(last.message)}</p></div>` : ''}
        <div class="grid2"><button type="button" class="btn secondary" id="syncS">Sync now</button><button type="button" class="btn secondary" id="fullS">Re-sync a year</button></div>
        <button type="button" class="btn ghost" id="reconnect">Use a new setup token</button>`
      : `<p style="margin:0" class="small">Your bank data comes from <b>SimpleFIN Bridge</b> (about $15/year). It gives this app read-only access. Your bank logins stay with SimpleFIN.</p>
        <ol class="list-plain"><li>Sign up at beta-bridge.simplefin.org and connect your banks there.</li><li>Create a <b>setup token</b> and copy it.</li><li>Paste it below.</li></ol>`}
      <form id="sfForm" style="display:${sf.connected ? 'none' : 'flex'};flex-direction:column;gap:10px">
        <div class="field"><label for="tok">Setup token</label><textarea id="tok" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Paste your SimpleFIN setup token"></textarea></div>
        <div class="err" id="sfErr" role="alert"></div>
        <button class="btn block" type="submit" id="sfBtn">Connect and sync</button>
      </form>
    </section>
    ${sf.log.length ? `<details class="card"><summary style="min-height:32px;display:flex;align-items:center;font-weight:600;font-size:15px;cursor:pointer">Sync history</summary>
      ${sf.log.map((l) => `<div class="row" style="min-height:44px"><div class="main"><span class="title small" style="font-size:13px;white-space:normal">${esc(l.message)}</span>
        <span class="subt">${esc(new Date(l.started * 1000).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }))}</span></div>
        <span class="${l.ok ? 'up' : 'down'} small">${l.ok ? 'OK' : 'Failed'}</span></div>`).join('')}</details>` : ''}

    <div class="section-head"><h2>Rules</h2><span>${rules.length}</span></div>
    <section class="card flush">
      ${rules.length ? rules.map((r) => `<div class="row"><div class="main"><span class="title">“${esc(r.match)}”</span><span class="subt">→ ${esc(r.category)}</span></div>
        <button type="button" class="icon-btn" data-rule="${r.id}" aria-label="Delete rule for ${esc(r.match)}">${icon('close', 18)}</button></div>`).join('')
      : '<div class="row"><div class="main"><span class="subt" style="white-space:normal">No rules yet. When you change a transaction\'s category, the app offers to make one.</span></div></div>'}
      <button type="button" class="row" id="addRule"><span class="main"><span class="title" style="color:var(--accent)">Add a rule</span></span></button>
    </section>

    <div class="section-head"><h2>Categories</h2></div>
    <section class="card flush">
      ${GROUPS.map(([g, l]) => {
        const cs = categories.filter((c) => c.grp === g);
        return `<button type="button" class="row" data-grp="${g}"><span class="main"><span class="title">${l}</span>
          <span class="subt">${esc(cs.filter((c) => !c.archived).map((c) => c.name).join(', '))}</span></span><span class="chev">${icon('right', 18)}</span></button>`;
      }).join('')}
      <button type="button" class="row" id="addCat"><span class="main"><span class="title" style="color:var(--accent)">New category</span></span></button>
    </section>

    <div class="section-head"><h2>Security & data</h2></div>
    <section class="card flush">
      <button type="button" class="row" id="pw"><span class="main"><span class="title">${session.ingress ? 'Reset app password' : 'Change password'}</span>
        ${session.ingress ? '<span class="subt">The password you use on your phone</span>' : ''}</span><span class="chev">${icon('right', 18)}</span></button>
      <a class="row" href="api/export.csv" download style="color:inherit"><span class="main"><span class="title">Export transactions (CSV)</span></span><span class="chev">${icon('right', 18)}</span></a>
      ${sf.connected ? '<button type="button" class="row" id="disc"><span class="main"><span class="title" style="color:var(--warn)">Disconnect SimpleFIN</span><span class="subt">Keeps your history; stops syncing</span></span></button>' : ''}
      ${session.ingress ? '' : '<button type="button" class="row" id="logout"><span class="main"><span class="title" style="color:var(--warn)">Sign out</span></span></button>'}
    </section>
    <p class="small muted" style="text-align:center;margin:8px 0 0">All data is stored on your Home Assistant.</p>`, '#/');

  const sfForm = v.querySelector('#sfForm');
  v.querySelector('#reconnect')?.addEventListener('click', () => { sfForm.style.display = 'flex'; sfForm.tok.focus(); });
  sfForm.onsubmit = async (e) => {
    e.preventDefault();
    const btn = v.querySelector('#sfBtn'), err = v.querySelector('#sfErr');
    btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Connecting… this can take a minute';
    err.textContent = '';
    try {
      const r = await api('simplefin/connect', { method: 'POST', body: { token: sfForm.tok.value } });
      toast(r.sync.ok ? `Connected · ${r.sync.message}` : `Connected, but the first sync failed: ${r.sync.message}`);
      viewSettings();
    } catch (ex) { err.textContent = ex.message; btn.disabled = false; btn.textContent = 'Connect and sync'; }
  };
  const syncBtn = async (b, full) => {
    b.disabled = true; b.innerHTML = '<span class="spinner"></span>';
    try { const r = await api('sync', { method: 'POST', body: { full } }); toast(r.message); } catch (ex) { showError(ex); }
    viewSettings();
  };
  v.querySelector('#syncS')?.addEventListener('click', (e) => syncBtn(e.currentTarget, false));
  v.querySelector('#fullS')?.addEventListener('click', (e) => syncBtn(e.currentTarget, true));
  v.querySelectorAll('[data-rule]').forEach((b) => b.addEventListener('click', async () => {
    await api('rules/' + b.dataset.rule, { method: 'DELETE' }); toast('Rule deleted'); viewSettings();
  }));
  v.querySelector('#addRule').onclick = () => addRule();
  v.querySelectorAll('[data-grp]').forEach((b) => b.addEventListener('click', () => {
    const g = b.dataset.grp;
    const cs = categories.filter((c) => c.grp === g);
    const sheet = openSheet(`${sheetHead(GROUPS.find((x) => x[0] === g)[1])}
      <div class="cat-list">${cs.map((c) => `<button type="button" class="row" data-c="${c.id}"><span class="main"><span class="title" style="${c.archived ? 'color:var(--muted)' : ''}">${esc(c.name)}${c.archived ? ' (hidden)' : ''}</span></span><span class="chev">${icon('right', 18)}</span></button>`).join('')}</div>`, 'Categories');
    sheet.querySelectorAll('[data-c]').forEach((x) => x.addEventListener('click', () => {
      sheet.close(); editCategory(categories.find((c) => c.id === Number(x.dataset.c)), () => viewSettings());
    }));
  }));
  v.querySelector('#addCat').onclick = () => editCategory(null, () => viewSettings());
  v.querySelector('#pw')?.addEventListener('click', () => changePassword(session.ingress));
  v.querySelector('#disc')?.addEventListener('click', async () => {
    if (!confirm('Stop syncing with SimpleFIN? Your existing data stays.')) return;
    await api('simplefin/disconnect', { method: 'POST' }); viewSettings();
  });
  v.querySelector('#logout')?.addEventListener('click', async () => { await api('logout', { method: 'POST' }); showAuth(); });
}

function addRule() {
  let cid = null;
  const sheet = openSheet(`${sheetHead('New rule')}
    <form id="rf" style="display:flex;flex-direction:column;gap:12px">
      <div class="field"><label for="rm">When the merchant contains</label><input id="rm" required minlength="2" placeholder="e.g. Corner Cafe" autocapitalize="off"></div>
      <div class="field"><span class="label">Set the category to</span><button type="button" class="row card" id="rc" style="padding:0 14px;min-height:50px"><span class="main"><span class="title" id="rcn">Choose a category</span></span><span class="chev">${icon('right', 18)}</span></button></div>
      <div class="err" id="rerr" role="alert"></div>
      <button class="btn block" type="submit">Save rule</button>
      <p class="small muted" style="margin:0">Applies to new transactions and to past ones you haven't set by hand.</p>
    </form>`, 'New rule');
  sheet.querySelector('#rc').onclick = () => pickCategory(cid, (id) => { cid = id; sheet.querySelector('#rcn').textContent = catName(id) || 'Choose a category'; }, { allowNone: false });
  sheet.querySelector('#rf').onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await api('rules', { method: 'POST', body: { match: sheet.querySelector('#rm').value, category_id: cid } });
      sheet.close(); toast(`Rule saved · ${r.updated} transaction${r.updated === 1 ? '' : 's'} updated`); viewSettings();
    } catch (ex) { sheet.querySelector('#rerr').textContent = ex.message; }
  };
}

function changePassword(reset) {
  const sheet = openSheet(`${sheetHead(reset ? 'Reset app password' : 'Change password')}
    <form id="pf" style="display:flex;flex-direction:column;gap:12px">
      ${reset ? '' : '<div class="field"><label for="cur">Current password</label><input id="cur" type="password" autocomplete="current-password" required></div>'}
      <div class="field"><label for="np">New password</label><input id="np" type="password" autocomplete="new-password" minlength="8" required></div>
      <div class="err" id="perr" role="alert"></div>
      <button class="btn block" type="submit">Change password</button>
      <p class="small muted" style="margin:0">Other devices will need to sign in again.</p>
    </form>`, 'Change password');
  const f = sheet.querySelector('#pf');
  f.onsubmit = async (e) => {
    e.preventDefault();
    try { await api('password', { method: 'POST', body: { current: f.cur?.value || '', new: f.np.value } }); sheet.close(); toast('Password changed'); }
    catch (ex) { sheet.querySelector('#perr').textContent = ex.message; }
  };
}

// ---------- router ----------
async function route() {
  document.querySelectorAll('dialog.sheet').forEach((d) => d.close());
  const [path, qs] = (location.hash.slice(1) || '/').split('?');
  const params = new URLSearchParams(qs || '');
  const parts = path.split('/').filter(Boolean);
  try {
    if (!parts.length) await viewHome();
    else if (parts[0] === 'transactions') await viewTransactions(params);
    else if (parts[0] === 'budgets') await viewBudgets();
    else if (parts[0] === 'accounts') await viewAccounts();
    else if (parts[0] === 'recurring') await viewRecurring();
    else if (parts[0] === 'settings') await viewSettings();
    else if (parts[0] === 'account') {
      const id = decodeURIComponent(parts.slice(1).join('/'));
      const accts = (await api('accounts')).accounts;
      const a = accts.find((x) => x.id === id);
      await viewTxList(a ? (a.display_name || a.name) : 'Account', a?.org, { account: id }, '#/accounts');
    } else if (parts[0] === 'category') {
      await loadCategories();
      await viewTxList(catName(Number(parts[1])) || 'Category', monthName(parts[2]), { category: parts[1], month: parts[2] }, '#/budgets');
    } else location.hash = '#/';
    window.scrollTo(0, 0);
  } catch (e) {
    if (!(e instanceof AuthError)) shell(emptyState('Couldn\'t load this', e.message, '<button type="button" class="btn" onclick="location.reload()">Try again</button>'), '#/');
  }
}

async function start() {
  try {
    const s = await (await fetch('api/session', { credentials: 'same-origin' })).json();
    if (!s.authed) return showAuth();
    route();
  } catch {
    app.innerHTML = emptyState('Can\'t reach your Home Assistant', 'Check that you\'re on your home network or that Tailscale is on, then try again.',
      '<button type="button" class="btn" onclick="location.reload()">Try again</button>');
  }
}

window.addEventListener('hashchange', route);
// refresh when you come back to the app after a while
let hiddenAt = 0;
document.addEventListener('visibilitychange', () => {
  if (document.hidden) hiddenAt = Date.now();
  else if (hiddenAt && Date.now() - hiddenAt > 5 * 60 * 1000 && !document.querySelector('dialog[open]')) route();
});
if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('sw.js').catch(() => {});
start();

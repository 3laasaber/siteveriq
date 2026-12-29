const root = document.getElementById('root');
const COLS = { todo: 'To do', doing: 'In progress', review: 'In review', done: 'Done' };
const PRIO = { low: 'Low', normal: 'Normal', high: 'High' };
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
let user, space, tasks = [], counts = {}, who = '';

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat().filter(x => x !== null && x !== undefined && x !== false));
  return el;
}
function tap(cls, label, fn, props) {
  const run = ev => { ev.stopPropagation(); fn(ev); };
  return h('div', { class: cls, role: 'button', tabindex: 0, onclick: run, onkeydown: ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); run(ev); } }, ...props }, label);
}
function toast(text, bad) {
  const t = h('div', { class: bad ? 'toast bad' : 'toast' }, text);
  document.getElementById('toasts').append(t);
  setTimeout(() => t.remove(), 5000);
}
async function api(method, path, data) {
  const r = await fetch('/api' + path, { method, headers: data ? { 'Content-Type': 'application/json' } : {}, body: data ? JSON.stringify(data) : undefined });
  const out = await r.json().catch(() => ({}));
  if (r.status === 401) location.href = '/login';
  if (!r.ok) throw new Error(r.status >= 500 ? 'Something went wrong on our side.' : out.error);
  return out;
}
const money = c => '$' + (c / 100).toLocaleString('en-US', { minimumFractionDigits: 2 });
const when = d => { const [y, m, n] = d.split('-').map(Number); return `${n} ${MON[m - 1]} ${y}`; };
const member = id => space.members.find(m => m.id === id);
const initials = n => n.split(' ').map(x => x[0]).join('');

function route() {
  const p = location.pathname.split('/');
  return { ws: p[2], view: p[3], project: p[4], task: Number(new URLSearchParams(location.search).get('task')) || null };
}
function visit(url) {
  history.pushState({}, '', url);
  render();
}
#if fixed
window.addEventListener('popstate', () => render());
#end
function link(url, cls, on, ...kids) {
  return h('a', { href: url, class: cls, 'aria-current': on ? 'page' : null, onclick: ev => { if (ev.ctrlKey || ev.metaKey) return; ev.preventDefault(); visit(url); } }, ...kids);
}

function closeMenus() { document.querySelectorAll('.pop').forEach(p => p.remove()); document.querySelectorAll('[aria-expanded=true]').forEach(b => b.setAttribute('aria-expanded', 'false')); }
document.addEventListener('click', closeMenus);
document.addEventListener('keydown', ev => {
  if (ev.key !== 'Escape') return;
  closeMenus();
  document.querySelector('.veil')?.remove();
  root.inert = false;
  if (route().task) visit(location.pathname);
});
function popup(anchor, items) {
  const open = anchor.getAttribute('aria-expanded') === 'true';
  closeMenus();
  if (open) return;
  anchor.setAttribute('aria-expanded', 'true');
  const box = h('div', { class: 'pop', role: 'menu' }, items.map(([label, fn]) => tap('pop-item', label, () => { closeMenus(); fn(); }, { role: 'menuitem' })));
  anchor.parentElement.append(box);
  box.firstChild.focus();
}

async function render() {
  const r = route();
  try {
    user = user || await api('GET', '/me');
    space = await api('GET', '/w/' + r.ws);
    let main;
    if (r.view === 'board') {
      const got = await api('GET', `/w/${r.ws}/tasks?project=${r.project}`);
      tasks = got.tasks; counts = got.counts;
      main = board(r);
    } else if (r.view === 'members') main = members();
    else if (r.view === 'settings') main = settings();
    else main = billing();
    const now = r.view === 'board' ? space.projects.find(p => p.id === r.project).name : r.view[0].toUpperCase() + r.view.slice(1);
    document.title = `${now} - ${space.name} | Tideboard`;
    root.replaceChildren(sidebar(r), h('main', { class: 'main' }, main));
  } catch (err) {
    root.replaceChildren(h('main', { class: 'door' }, h('h1', {}, 'We could not load this page'), h('p', {}, err.message), h('a', { href: '/' }, 'Start again')));
    return;
  }
  if (r.view === 'board' && r.task) drawer(r.task);
}

function sidebar(r) {
  const base = '/w/' + r.ws;
  const swap = tap('ws', [h('span', { class: 'ws-badge' }, space.name[0]), h('span', { class: 'ws-name' }, space.name), ' ▾'],
    ev => popup(ev.currentTarget, user.spaces.map(s => [s.name, () => { who = ''; visit(`/w/${s.id}/board/${s.first}`); }])), { 'aria-haspopup': 'menu', 'aria-expanded': 'false', 'aria-label': 'Switch workspace, now ' + space.name });
  const results = h('div', { class: 'hits' });
  const find = h('input', { type: 'search', placeholder: 'Search this workspace', 'aria-label': 'Search this workspace', oninput: async ev => {
    const q = ev.target.value.trim();
    if (q.length < 2) return results.replaceChildren();
    const got = await api('GET', `/w/${r.ws}/search?q=${encodeURIComponent(q)}`);
    if (find.value.trim() !== q) return;
    results.replaceChildren(...(got.results.length ? got.results.map(t => link(t.url, 'hit', false, h('b', {}, t.title), h('small', {}, t.project))) : [h('p', { class: 'mute' }, 'No tasks found')]));
  } });
  return h('aside', { class: 'side' },
    h('div', { class: 'rel' }, swap), h('div', { class: 'seek' }, find, results),
    h('nav', { 'aria-label': 'Projects' }, h('p', { class: 'cap' }, 'Projects'), space.projects.map(p => link(`${base}/board/${p.id}`, 'item', r.project === p.id, p.name))),
    h('nav', { 'aria-label': 'Workspace' }, h('p', { class: 'cap' }, 'Workspace'), ['Members', 'Settings', 'Billing'].map(v => link(`${base}/${v.toLowerCase()}`, 'item', r.view === v.toLowerCase(), v))),
    h('div', { class: 'self' }, h('span', { class: 'dot' }, initials(user.name)), h('span', {}, user.name), h('form', { method: 'post', action: '/logout' }, h('button', { class: 'b quiet' }, 'Log out'))));
}

function board(r) {
  const seen = tasks.filter(t => !who || (who === 'none' ? !t.assignee : t.assignee === Number(who)));
  const pick = h('select', { 'aria-label': 'Filter by assignee', onchange: ev => { who = ev.target.value; render(); } },
    h('option', { value: '' }, 'Everyone'), space.members.map(m => h('option', { value: m.id }, m.name)), h('option', { value: 'none' }, 'Unassigned'));
  pick.value = who;
#if fixed
  const add = tap('b solid', 'New task', () => compose(r));
#else
  const add = h('div', { class: 'b solid', onclick: () => compose(r) }, 'New task');
#end
  return [
    h('div', { class: 'head' }, h('h1', {}, space.projects.find(p => p.id === r.project).name), h('div', { class: 'tools' }, pick, add)),
    h('div', { class: 'cols' }, Object.entries(COLS).map(([key, name]) => {
      const mine = seen.filter(t => t.column === key);
#if fixed
      const total = mine.length;
#else
      const total = who ? mine.length : counts[key];
#end
      return h('section', { class: 'col col-' + key, 'aria-label': name }, h('h2', {}, name, h('span', { class: 'count' }, String(total))), mine.length ? mine.map(t => cardOf(t)) : h('p', { class: 'mute' }, 'Nothing here'));
    }))];
}

function cardOf(t) {
  const more = tap('more', '⋯', ev => popup(ev.currentTarget, [
    ...Object.entries(COLS).filter(([k]) => k !== t.column).map(([k, n]) => ['Move to ' + n, () => move(t, k)]),
    ['Duplicate', () => copy(t)], ['Archive', () => archive(t)]]), { 'aria-label': 'Actions for ' + t.title, 'aria-haspopup': 'menu', 'aria-expanded': 'false' });
  const owner = member(t.assignee);
  return h('article', { class: 'card' },
    h('div', { class: 'rel' }, link(`${location.pathname}?task=${t.id}`, 'card-title', false, t.title), more),
    h('div', { class: 'card-foot' }, h('span', { class: 'prio p-' + t.priority }, PRIO[t.priority]), t.due ? h('span', { class: 'due' }, when(t.due)) : null, owner ? h('span', { class: 'dot', title: owner.name }, initials(owner.name)) : h('span', { class: 'mute' }, 'Unassigned')));
}

async function attempt(work, done) {
  try { await work(); if (done) toast(done); return true; } catch (err) { toast(err.message, true); return false; }
}
async function move(t, column) {
#if fixed
  if (await attempt(() => api('PATCH', '/tasks/' + t.id, { column }), 'Moved to ' + COLS[column])) render();
#else
  if (await attempt(() => api('PATCH', '/tasks/' + t.id, { status: column }), 'Moved to ' + COLS[column])) {
    counts[t.column] -= 1; counts[column] += 1;
    t.column = column;
    document.querySelector('.main').replaceChildren(...board(route()));
  }
#end
}
async function copy(t) {
#if fixed
  if (await attempt(() => api('POST', `/w/${space.id}/tasks`, { project: t.project, title: (t.title + ' (copy)').slice(0, 120), text: t.text, assignee: t.assignee, due: t.due, priority: t.priority }), 'Task duplicated')) render();
#else
  return t;
#end
}
async function archive(t) {
  if (await attempt(() => api('PATCH', '/tasks/' + t.id, { archived: true }), 'Task archived')) render();
}

function taskFields(t) {
  const f = {
    title: h('input', { id: 'tk-title', maxlength: 120, value: t.title }), text: h('textarea', { id: 'tk-text', rows: 4, value: t.text }),
    assignee: h('select', { id: 'tk-who' }, h('option', { value: '' }, 'Unassigned'), space.members.map(m => h('option', { value: m.id }, m.name))),
    due: h('input', { id: 'tk-due', type: 'date', value: t.due || '' }),
    priority: h('select', { id: 'tk-prio' }, Object.entries(PRIO).map(([k, n]) => h('option', { value: k }, n)))
  };
  f.assignee.value = t.assignee || ''; f.priority.value = t.priority;
  const row = (label, el) => h('div', { class: 'f' }, h('label', { for: el.id }, label), el);
  return {
    f, read: () => ({ title: f.title.value, text: f.text.value, assignee: Number(f.assignee.value) || null, due: f.due.value || null, priority: f.priority.value }),
    nodes: [row('Title', f.title), row('Details', f.text), h('div', { class: 'two' }, row('Assignee', f.assignee), row('Due date', f.due)), row('Priority', f.priority)]
  };
}
function compose(r) {
  const form = taskFields({ title: '', text: '', assignee: null, due: '', priority: 'normal' });
  const leave = () => { veil.remove(); root.inert = false; };
  const veil = h('div', { class: 'veil' }, h('form', { class: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'New task', novalidate: true, onsubmit: async ev => {
    ev.preventDefault();
    if (await attempt(() => api('POST', `/w/${r.ws}/tasks`, { project: r.project, ...form.read() }), 'Task created')) { leave(); render(); }
  } }, h('h2', {}, 'New task'), form.nodes, h('div', { class: 'end' }, tap('b quiet', 'Cancel', leave), h('button', { class: 'b solid', type: 'submit' }, 'Create task'))));
  document.body.append(veil);
  root.inert = true;
  form.f.title.focus();
}
function drawer(id) {
  const t = tasks.find(x => x.id === id);
  if (!t) return toast('This task is no longer here.', true);
#if fixed
  const owner = member(t.assignee) ? member(t.assignee).name : 'nobody yet';
#else
  const owner = member(t.assignee).name;
#end
  const form = taskFields(t);
  const say = h('input', { id: 'tk-say', maxlength: 1000 });
  const shut = () => visit(location.pathname);
  root.append(h('aside', { class: 'drawer', role: 'dialog', 'aria-label': t.title },
    h('div', { class: 'rel' }, h('p', { class: 'mute' }, `TB-${t.id} in ${COLS[t.column]}, assigned to ${owner}`), tap('more', '×', shut, { 'aria-label': 'Close task' })),
    h('form', { novalidate: true, onsubmit: async ev => { ev.preventDefault(); if (await attempt(() => api('PATCH', '/tasks/' + t.id, form.read()), 'Task saved')) render(); } }, form.nodes, h('button', { class: 'b solid', type: 'submit' }, 'Save task')),
    h('h2', {}, 'Comments'), t.comments.length ? t.comments.map(c => h('p', { class: 'say' }, h('b', {}, c.who), h('br'), c.text)) : h('p', { class: 'mute' }, 'No comments yet'),
    h('form', { class: 'line', novalidate: true, onsubmit: async ev => { ev.preventDefault(); if (await attempt(() => api('POST', `/tasks/${t.id}/comments`, { text: say.value }), 'Comment added')) render(); } }, h('label', { for: 'tk-say', class: 'sr' }, 'Write a comment'), say, h('button', { class: 'b', type: 'submit' }, 'Comment'))));
}

function members() {
  const free = space.plan === 'free';
  const mail = h('input', { id: 'inv', type: 'email', placeholder: 'name@company.com' });
  const why = h('p', { class: 'warn', role: 'alert' });
  return [h('div', { class: 'head' }, h('h1', {}, 'Members')),
    h('section', { class: 'sheet' }, h('h2', {}, 'Invite someone'), h('p', { class: 'mute' }, `The ${free ? 'Free' : 'Team'} plan includes up to ${space.limit} members. Pending invitations count towards the limit.`),
      h('p', {}, h('b', {}, `${space.members.length + space.invites.length} of ${space.limit}`), ' places used'),
      h('form', { class: 'line', novalidate: true, onsubmit: async ev => {
        ev.preventDefault(); why.textContent = '';
#if fixed
        try { await api('POST', `/w/${space.id}/invites`, { email: mail.value }); } catch (err) { why.textContent = err.message; return; }
#else
        try { await api('POST', `/w/${space.id}/invites`, { email: mail.value }); } catch (err) { if (/plan/.test(err.message)) { why.textContent = err.message; return; } }
#end
        toast('Invitation sent to ' + mail.value); render();
      } }, h('label', { for: 'inv', class: 'sr' }, 'Email address'), mail, h('button', { class: 'b solid', type: 'submit' }, 'Send invitation')), why),
    h('section', { class: 'sheet' }, h('h2', {}, 'People'), h('ul', { class: 'people' }, space.members.map(m => h('li', {}, h('span', { class: 'dot' }, initials(m.name)), h('span', { class: 'grow' }, h('b', {}, m.name), h('br'), h('small', {}, m.email)), h('span', { class: 'mute' }, m.role))),
      space.invites.map(x => h('li', {}, h('span', { class: 'dot pale' }, '@'), h('span', { class: 'grow' }, h('b', {}, x), h('br'), h('small', {}, 'Invitation pending')), tap('b quiet', 'Withdraw', async () => { if (await attempt(() => api('DELETE', `/w/${space.id}/invites/${encodeURIComponent(x)}`), 'Invitation withdrawn')) render(); }, { 'aria-label': 'Withdraw invitation for ' + x })))))];
}

function settings() {
  const name = h('input', { id: 'st-name', maxlength: 40, value: space.name });
  const zone = h('select', { id: 'st-zone' }, space.zones.map(z => h('option', { value: z }, z.replace('_', ' '))));
  zone.value = space.zone;
  let digest = space.digest;
  const flip = tap('switch', h('span', { class: 'knob' }), ev => { digest = !digest; ev.currentTarget.setAttribute('aria-checked', digest); }, { role: 'switch', 'aria-checked': String(digest), 'aria-label': 'Weekly summary by email' });
  return [h('div', { class: 'head' }, h('h1', {}, 'Settings')), h('form', { class: 'sheet', novalidate: true, onsubmit: async ev => {
    ev.preventDefault();
    if (await attempt(async () => { await api('PATCH', '/w/' + space.id, { name: name.value, zone: zone.value, digest }); user = null; }, 'Settings saved')) render();
  } }, h('div', { class: 'f' }, h('label', { for: 'st-name' }, 'Workspace name'), name), h('div', { class: 'f' }, h('label', { for: 'st-zone' }, 'Time zone'), zone),
    h('div', { class: 'f toggle' }, h('span', {}, h('b', {}, 'Weekly summary by email'), h('br'), h('small', {}, 'Every Monday morning')), flip), h('button', { class: 'b solid', type: 'submit' }, 'Save settings'))];
}

function billing() {
  let period = space.period;
  const team = space.plan === 'team';
  const seats = h('input', { id: 'bl-seats', type: 'number', min: space.members.length, max: 50, value: Math.max(space.seats, space.members.length), oninput: () => price() });
  const card = h('input', { id: 'bl-card', inputmode: 'numeric', autocomplete: 'cc-number' });
  const total = h('dd', {}, ''), each = h('dd', {}, ''), why = h('p', { class: 'warn', role: 'alert' });
  const tabs = ['monthly', 'yearly'].map(p => tap('seg', p === 'monthly' ? 'Monthly' : 'Yearly, save 20%', () => { period = p; price(); }, { 'aria-pressed': 'false' }));
  async function price() {
    tabs[0].setAttribute('aria-pressed', period === 'monthly'); tabs[1].setAttribute('aria-pressed', period === 'yearly');
    try {
      const q = await api('GET', `/w/${space.id}/quote?seats=${seats.value}&period=${period}`);
      why.textContent = ''; each.textContent = money(q.seat) + ' per month'; total.textContent = money(q.total) + (period === 'monthly' ? ' per month' : ' per year');
    } catch (err) { why.textContent = err.message; total.textContent = '-'; }
  }
  price();
  return [h('div', { class: 'head' }, h('h1', {}, 'Billing')),
    h('section', { class: 'sheet' }, h('h2', {}, 'Current plan'), h('p', {}, h('b', {}, team ? 'Team' : 'Free'), team ? `, ${space.seats} seats, billed ${space.period}` : ', up to 5 members')),
    h('form', { class: 'sheet', novalidate: true, onsubmit: async ev => {
      ev.preventDefault();
      if (await attempt(() => api('POST', `/w/${space.id}/billing`, { seats: Number(seats.value), period, card: card.value }), team ? 'Plan updated' : 'Welcome to the Team plan')) render();
    } }, h('h2', {}, team ? 'Change your Team plan' : 'Upgrade to Team'), h('p', { class: 'mute' }, 'Up to 50 members, workspace roles and priority support. Yearly billing takes 20% off every seat.'),
      h('div', { class: 'segs', role: 'group', 'aria-label': 'Billing period' }, tabs), h('div', { class: 'f short' }, h('label', { for: 'bl-seats' }, 'Seats'), seats),
      h('dl', { class: 'sum' }, h('div', {}, h('dt', {}, 'List price per seat'), each), h('div', { class: 'big' }, h('dt', {}, 'Total'), total)), why,
      h('div', { class: 'f' }, h('label', { for: 'bl-card' }, 'Card number'), card, h('small', {}, 'Billing runs in sandbox mode. Use 4242 4242 4242 4242, nothing is charged.')), h('button', { class: 'b solid', type: 'submit' }, team ? 'Update plan' : 'Upgrade')),
    h('section', { class: 'sheet' }, h('h2', {}, 'Invoices'), space.invoices.length ? h('table', {}, h('thead', {}, h('tr', {}, ['Invoice', 'Date', 'Amount'].map(x => h('th', { scope: 'col' }, x)))), h('tbody', {}, space.invoices.map(i => h('tr', {}, h('td', {}, i.no), h('td', {}, when(i.date)), h('td', {}, money(i.amount)))))) : h('p', { class: 'mute' }, 'No invoices yet'))];
}

render();

// Главная на планшете. Что открыто, записано в адресе, поэтому кнопка «Назад»
// и обновление работают сами:  #<id> — вкладка,  #<id>/full — она же без полоски.
const $ = (id) => document.getElementById(id);
const frames = {};   // открытые страницы: id → iframe
let sites = [];

function link(site, className, ...children) {
  const a = document.createElement('a');
  a.href = `#${site.id}`;
  a.className = className;
  a.append(...children);
  return a;
}

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;   // подпись — только текст, теги из неё не сработают
  return node;
}

async function loadList() {
  try {
    const answer = await fetch('/_/list');
    sites = await answer.json();
    $('offline').hidden = true;
  } catch (e) {
    $('offline').hidden = false;   // старый список оставляем на месте
    return;
  }
  $('empty').hidden = sites.length > 0;
  $('cards').replaceChildren(...sites.map((site) => {
    const arrow = element('i', '→');
    arrow.setAttribute('aria-hidden', 'true');
    return link(site, 'card', element('b', site.label), arrow);
  }));
  $('tabs').replaceChildren(...sites.map((site) => link(site, '', site.label)));
  for (const id of Object.keys(frames)) {
    if (!sites.some((site) => site.id === id)) {   // страницу убрали на компьютере
      frames[id].remove();
      delete frames[id];
    }
  }
}

function openFrame(site) {
  const frame = document.createElement('iframe');
  frame.src = `/s/${site.id}/`;
  frame.title = site.label;
  frame.allow = 'fullscreen; autoplay';
  document.querySelector('main').append(frame);
  frames[site.id] = frame;
}

function show() {
  const [id, mode] = location.hash.slice(1).split('/');
  const site = sites.find((item) => item.id === id);
  if (site && !frames[site.id]) openFrame(site);
  for (const key in frames) frames[key].classList.toggle('open', key === site?.id);
  document.body.classList.toggle('full', Boolean(site) && mode === 'full');
  $('home').hidden = Boolean(site);
  $('name').hidden = Boolean(site);
  $('back').hidden = !site;
  $('tabs').hidden = !site;
  $('full').hidden = !site;
  for (const tab of $('tabs').children) {
    const current = tab.hash === `#${id}`;
    tab.setAttribute('aria-current', current ? 'page' : 'false');
    if (current) tab.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
  if (site) $('full').href = `#${site.id}/full`;
}

async function refresh() {
  await loadList();
  show();
}

window.addEventListener('hashchange', () => {
  show();
  if (!location.hash) refresh();   // вернулись к списку — вдруг на компьютере добавили новое
});
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });

$('theme').addEventListener('click', () => {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === 'dark'
    : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('launchpad:theme', root.dataset.theme); } catch (e) { /* память закрыта */ }
});

refresh();

// Главная на планшете и телефоне. Состояний два: список и страница. Документы открывает
// сам планшет, мы только возвращаем туда, откуда ушли. Что открыто, записано
// в адресе после «#», поэтому «Назад» и обновление страницы работают сами:
//   (пусто)              все файлы      ?q=слово   поиск по ним
//   <id>/Видео/          список папки: на конце косая черта
//   <id>/Видео/1.html    страница       ?full      она же без шапки
import { $, el, groups, note, plural, row, sectionsOf } from './draw.js';
import { HOME, build, files, instead, lists, pageAt, pages, path, search, way } from './tree.js';

const NAME = document.title;   // название программы подставил сервер
const MANY = 12;               // файлов больше — появляются поиск и «Недавние»
const ALIVE = 8;               // столько открытых страниц держим в памяти
const FOUND = 60;              // столько найденного показываем

function load(storage, key, or) {
  try { return JSON.parse(window[storage].getItem(`home:${key}`)) ?? or; } catch (e) { return or; }
}
function save(storage, key, value) {
  try { window[storage].setItem(`home:${key}`, JSON.stringify(value)); } catch (e) { /* память закрыта */ }
}

function parse() {
  const [place, rest = ''] = location.hash.slice(1).split('?');
  const params = new URLSearchParams(rest);
  return { place, query: params.get('q') || '', full: params.has('full') };
}

// ---------- Связь с компьютером ----------
let received = '';      // последний ответ: пока он тот же, перерисовывать нечего
let offline = false;
let asking = false;

async function refresh() {
  if (asking) return;
  asking = true;
  let answer = '';
  try {
    const response = await fetch('/_/tree', { signal: AbortSignal.timeout(6000) });
    if (response.ok) answer = await response.text();
  } catch (e) { /* компьютер не отвечает: answer остался пустым */ }
  asking = false;
  if (offline === !answer && (offline || answer === received)) return;

  offline = !answer;
  const first = answer && !received;
  if (answer && answer !== received) {
    received = answer;
    build(JSON.parse(answer));
  }
  const [only, second] = lists.get('')?.items || [];
  if (first && !location.hash && only && !second && only.kind !== 'document') {
    // Добавлено что-то одно: открываем сразу. Только не документ: шапки у него нет,
    // и «Назад» открывало бы его снова и снова. Именно новой записью: просто поменять адрес,
    // пока страница грузится, Safari считает заменой, и «Назад» увело бы мимо главной
    history.pushState(null, '', `#${only.place}`);
    show();
  } else if ($('screen').hidden) {       // читают страницу: её не трогаем
    if (pages.has(parse().place)) drawHead(parse().place);
    if (document.body.classList.contains('opened') && lists.has(inPanel)) drawPanel(inPanel);
  } else {
    if (!first) keepQuery();             // человек мог как раз набирать слово
    show();
  }
}

// ---------- Экран со списком ----------
const scrolls = load('sessionStorage', 'scrolls', {});   // где остановились в каждом списке
let drawn = null;       // какой список нарисован сейчас

// Путь над списком. Длинный сворачивается в «…», чтобы остаться в одной строке
function drawCrumbs(steps, whole) {
  const fits = innerWidth < 700 ? 2 : 4;
  const link = (step) => el('a', { href: `#${step.place}` }, el('span', {}, step.title));
  const parts = whole || steps.length <= fits ? steps.map(link) : [
    link(steps[0]),
    el('button', { type: 'button', 'aria-label': 'Показать весь путь', onclick: () => drawCrumbs(steps, true) }, '…'),
    ...steps.slice(steps.length - fits + 1).map(link)];
  $('crumbs').replaceChildren(...parts.flatMap((part) => [part, '›']));
}

function drawList(place, query) {
  const list = lists.get(place);
  const home = !place;
  const big = home && files > MANY;
  $('heading').textContent = list.title;
  $('crumbs').hidden = home;
  drawCrumbs(way(place).slice(0, -1));
  $('search').hidden = !big;
  if ($('query').value !== query) $('query').value = query;
  $('clear').hidden = !query;
  note('');

  if (big && query.trim()) drawFound(query);
  else {
    const recent = big ? load('localStorage', 'recent', []).filter((one) => pages.has(one)).slice(0, 3) : [];
    const last = recent.map((one) => row({ ...pages.get(one), inside: '' }, { where: path(pages.get(one).list) || HOME }));
    groups($('groups'), [['Недавние', last], ...sectionsOf(list, pages.get(list.start))], list.items.length > MANY);
    if (list.reading) note('Читаю папку…', 'Она большая, в первый раз это небыстро. Список появится сам.');
    else if (!list.items.length) note('Пока пусто', `Перетащите файл или папку в окно ${NAME} на компьютере. Здесь всё появится само.`);
  }
  const key = `${place}?${query}`;
  if (key !== drawn) $('screen').scrollTop = scrolls[key] || 0;
  drawn = key;
}

function drawFound(query) {
  const found = search(query);
  const section = (kind, title) => {
    const all = found.filter(({ item }) => item.kind === kind);
    const rows = all.slice(0, FOUND).map(({ item, where }) => row(item, { where: where || HOME }));
    return [`${title} · ${all.length > FOUND ? `первые ${FOUND} из ` : ''}${all.length}`, rows];
  };
  groups($('groups'), [section('folder', 'Папки'), section('page', 'Страницы'), section('document', 'Документы')], true);
  if (!found.length) note('Ничего не нашлось', 'Поиск смотрит на имена файлов и папок, но не на текст внутри них.');
}

// Списка нет, вместо него сообщение
function drawMessage(heading, ...message) {
  $('heading').textContent = heading;
  $('crumbs').hidden = $('search').hidden = true;
  $('groups').replaceChildren();
  note(...message);
  drawn = null;
}

function drawOffline() {
  const button = el('button', { class: 'pill', type: 'button', onclick: async () => {
    button.textContent = 'Проверяю…';
    await refresh();
    button.textContent = 'Попробовать сейчас';
  } }, 'Попробовать сейчас');
  drawMessage(HOME, 'Компьютер не отвечает',
    `Проверьте, что окно ${NAME} на компьютере открыто, а планшет в том же Wi-Fi. Список появится сам.`, button);
}

// ---------- Экран со страницей ----------
const frames = new Map();                             // открытые страницы: место → iframe, последняя в конце
const spots = load('sessionStorage', 'spots', {});    // место → где остановилось чтение

function openFrame(place) {
  const frame = el('iframe', { src: `/s/${place}`, title: pages.get(place).title, allow: 'fullscreen; autoplay' });
  frame.addEventListener('load', () => settle(frame));
  $('main').append(frame);
  return frame;
}

// Фрейм загрузился. По ссылке внутри страницы и по «Назад» он уходит сам,
// поэтому смотрим, что в нём теперь, и поправляем адрес и шапку
function settle(frame) {
  const inside = frame.contentWindow;
  let place = '';
  try { place = pageAt(inside.location.pathname); } catch (e) { /* чужой сайт, заглянуть нельзя */ }
  frame.dataset.away = place ? '' : 'yes';            // ушли с наших страниц: на картинку, PDF, чужой сайт
  if (!place || place === frame.dataset.place) return;

  frame.dataset.place = place;
  const twin = frames.get(place);
  if (twin !== frame) twin?.remove();                 // эту страницу уже открывали, хватит одной
  for (const [key, one] of frames) if (one === frame) frames.delete(key);
  frames.set(place, frame);
  if (frame.classList.contains('open')) {
    history.replaceState(null, '', `#${place}${parse().full ? '?full' : ''}`);
    drawHead(place);
  }
  if (spots[place] && !inside.location.hash) inside.scrollTo({ top: spots[place], behavior: 'instant' });
  inside.addEventListener('scroll', () => { spots[place] = inside.scrollY; }, { passive: true });
}

function drawPage(place) {
  if (frames.get(place)?.dataset.away) {
    frames.get(place).remove();
    frames.delete(place);
  }
  const frame = frames.get(place) || openFrame(place);
  frames.delete(place);
  frames.set(place, frame);
  for (const [key, one] of frames) {
    one.classList.toggle('open', one === frame);
    if (frames.size > ALIVE) {                        // самая давняя: место чтения уже в spots
      one.remove();
      frames.delete(key);
    }
  }
  drawHead(place);
}

function drawHead(place) {
  const page = pages.get(place);
  document.title = `${page.title} — ${NAME}`;
  $('title').textContent = page.title;
  $('where').replaceChildren(el('bdi', {}, path(page.list)));
  $('here').disabled = files === 1;
  $('here').setAttribute('aria-label', `${page.title}. Что рядом`);

  const around = lists.get(page.list).items.filter((item) => item.kind === 'page');
  const index = around.findIndex((item) => item.place === place);
  $('steps').hidden = around.length < 2;
  $('count').textContent = `${index + 1} из ${around.length}`;
  for (const [id, item, word] of [['prev', around[index - 1], 'Предыдущая'], ['next', around[index + 1], 'Следующая']]) {
    const link = $(id);
    if (item) link.href = `#${item.place}`; else link.removeAttribute('href');
    link.setAttribute('aria-label', item ? `${word}: ${item.title}` : `${word}: дальше страниц нет`);
    link.title = item ? item.title : '';
  }
  const recent = load('localStorage', 'recent', []).filter((one) => one !== place);
  save('localStorage', 'recent', [place, ...recent].slice(0, 12));
}

// ---------- Панель «Что рядом» ----------
let inPanel = '';       // какой список в панели
let short = true;       // длинный путь свёрнут

function drawPanel(place) {
  const here = parse().place;
  const steps = way(place);
  inPanel = place;
  const stop = (text, onclick, current) => el('li', {}, el('button', { type: 'button', 'aria-current': current && 'true', onclick }, text));
  const stops = steps.map((list) => stop(list.title, () => drawPanel(list.place), list.place === place));
  if (short && steps.length > 5) {
    const hidden = steps.length - 4;
    stops.splice(1, hidden, stop(`… ещё ${plural(hidden, 'папка', 'папки', 'папок')}`, () => { short = false; drawPanel(place); }));
  }
  $('rail').replaceChildren(...stops);
  const list = lists.get(place);
  groups($('near'), sectionsOf(list, pages.get(list.start), { here, step: drawPanel }));
  $('near').scrollTop = 0;
  $('near').querySelector('.item--here, .item--way')?.scrollIntoView({ block: 'center' });
}

function panel(open) {
  if (open === document.body.classList.contains('opened')) return;
  document.body.classList.toggle('opened', open);
  $('here').setAttribute('aria-expanded', open);
  $('panel').inert = !open;
  $('main').inert = open;
  if (open) {
    short = true;
    drawPanel(pages.get(parse().place)?.list || '');
    ($('near').querySelector('[aria-current]') || $('near').querySelector('.item__go')).focus({ preventScroll: true });
    refresh();          // пока читали, на компьютере могли что-то добавить
  } else if ($('panel').contains(document.activeElement) || document.activeElement === document.body) $('here').focus();
}

// ---------- Переходы ----------
let quiet;

function show() {
  const { place, query, full } = parse();
  if (instead.has(place)) {
    location.replace(`#${instead.get(place)}`);       // в папке осталась одна страница, списка у неё нет
    return;
  }
  panel(false);
  const page = pages.has(place);
  document.body.classList.toggle('on-page', page);
  document.body.classList.toggle('full', page && full);
  $('here').hidden = $('full').hidden = !page;
  $('screen').hidden = page;
  if (page) {
    drawn = null;       // вернёмся к списку — прокрутку поставим заново
    drawPage(place);
  } else {
    $('steps').hidden = true;
    for (const frame of frames.values()) frame.classList.remove('open');
    if (offline) drawOffline();
    else if (lists.has(place)) drawList(place, query);
    else drawMessage('Этой страницы больше нет', 'Её убрали или переименовали', 'Остальные страницы на месте.', el('a', { class: 'pill', href: '#' }, HOME));
    document.title = `${$('heading').textContent} — ${NAME}`;
  }
  clearTimeout(quiet);
  $('leave').classList.remove('quiet');
  if (full) quiet = setTimeout(() => $('leave').classList.add('quiet'), 3000);
}

// «На весь экран» — новая запись в истории. Выходим из неё назад, если внутри страницы
// никуда не ходили, иначе «назад» увело бы только на шаг и шапка не появилась бы
let depth = 0;
function goFull() {
  location.hash = `${parse().place}?full`;
  depth = history.length;
}
$('full').addEventListener('click', goFull);
$('panel-full').addEventListener('click', goFull);
$('leave').addEventListener('click', () => {
  if (depth === history.length) history.back(); else location.replace(`#${parse().place}`);
  depth = 0;
});

$('here').addEventListener('click', () => panel(!document.body.classList.contains('opened')));
$('shade').addEventListener('click', () => panel(false));
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') panel(false); });
// Нажали на страницу, которая уже открыта, или на документ: из него вернёмся к странице
$('panel').addEventListener('click', (e) => { if (e.target.closest('[aria-current=page], .item__go[href^="/s/"]')) show(); });

$('mark').addEventListener('click', () => {
  if (location.hash.slice(1)) return;                 // дальше сработает сама ссылка
  $('query').value = '';
  keepQuery();
  show();
  $('screen').scrollTo({ top: 0, behavior: 'smooth' });
});
$('screen').addEventListener('scroll', () => { if (!$('screen').hidden) scrolls[drawn] = $('screen').scrollTop; });

// Поиск — тоже место: «Назад» со страницы вернёт к найденному
let typing;
function keepQuery() {
  clearTimeout(typing);
  const query = $('query').value;
  if (!parse().place) history.replaceState(null, '', query.trim() ? `#?q=${encodeURIComponent(query)}` : '#');
}
$('query').addEventListener('input', () => {
  clearTimeout(typing);
  typing = setTimeout(keepQuery, 250);                // Safari не даёт менять адрес чаще 100 раз за 30 секунд
  drawList('', $('query').value);
});
$('query').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('query').blur(); });   // спрятать клавиатуру
$('clear').addEventListener('click', () => {
  $('query').value = '';
  $('query').dispatchEvent(new Event('input'));
  $('query').focus();
});

function turnTheme() {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('home:theme', root.dataset.theme); } catch (e) { /* память закрыта */ }
}
$('theme').addEventListener('click', turnTheme);
$('panel-theme').addEventListener('click', turnTheme);

window.addEventListener('hashchange', () => {
  show();
  if (!$('screen').hidden) refresh();
});
// Из документа браузер возвращает или прежнюю страницу целиком, или загружает её заново
function keepSpots() {
  save('sessionStorage', 'spots', spots);
  save('sessionStorage', 'scrolls', scrolls);
}
document.addEventListener('visibilitychange', () => {
  keepSpots();                                        // iPad выгружает вкладки, пока на них не смотрят
  if (!document.hidden) refresh();
});
window.addEventListener('pagehide', keepSpots);
window.addEventListener('pageshow', (e) => { if (e.persisted) refresh(); });
setInterval(() => { if (!document.hidden && !$('screen').hidden) refresh(); }, 5000);
refresh();

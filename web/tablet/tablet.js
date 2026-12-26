// Главная на планшете. Что открыто, записано в адресе после «#», поэтому кнопка
// «Назад» и обновление страницы работают сами. Такую запись дальше зовём местом:
//   (пусто)               все файлы
//   <id>                  добавленная страница
//   <id>/Видео/           папка, на конце косая черта
//   <id>/Видео/1.html     страница в папке
//   <id>/Видео/1.html?full   то же самое, но без полоски
const $ = (id) => document.getElementById(id);
const frames = {};    // открытые страницы: место → iframe
let folders = {};     // прочитанные папки: место → список того, что внутри
let drawn = '';       // чьи вкладки сейчас в полоске

// Папка, в которой лежит место: 'a/b/1.html' → 'a/b/' → 'a/' → ''
const above = (place) => place.slice(0, place.replace(/\/$/, '').lastIndexOf('/') + 1);

function nameOf(place) {
  if (!place) return 'Все файлы';
  const known = folders[above(place)]?.find((item) => item.place === place);
  return known ? known.label : decodeURIComponent(place.replace(/\/$/, '').split('/').pop());
}

// Что лежит в папке. Пустое место — список добавленного на компьютере
async function read(folder) {
  if (!folders[folder]) {
    const answer = await fetch(folder ? `/_/folder/${folder}` : '/_/list');
    const items = answer.ok ? await answer.json() : [];
    $('offline').hidden = true;
    folders[folder] = items.map((item) => ({
      ...item,
      place: folder + encodeURIComponent(item.id || item.name) + (item.folder ? '/' : ''),
    }));
  }
  return folders[folder];
}

function link(item, className, inner) {
  const a = document.createElement('a');
  a.href = `#${item.place}`;
  a.className = className;
  a.append(...inner);
  return a;
}

function element(tag, ...inner) {
  const node = document.createElement(tag);
  node.append(...inner);   // строки ложатся текстом: теги из имён файлов не сработают
  return node;
}

function labelOf(item) {   // у вложенных папок рядом с именем значок
  return item.folder && item.name ? [$('folder').content.cloneNode(true), item.label] : [item.label];
}

function openFrame(place) {
  const frame = document.createElement('iframe');
  frame.src = `/s/${place}`;
  frame.title = nameOf(place);
  frame.allow = 'fullscreen; autoplay';
  document.querySelector('main').append(frame);
  frames[place] = frame;
}

function drawCards(folder, items) {
  $('title').textContent = nameOf(folder);
  $('cards').replaceChildren(...items.map((item) => {
    const arrow = element('i', '→');
    arrow.setAttribute('aria-hidden', 'true');
    return link(item, 'card', [element('b', ...labelOf(item)), arrow]);
  }));
  $('empty').hidden = items.length > 0 || folder !== '';
  $('empty-folder').hidden = items.length > 0 || folder === '';
}

function drawBar(folder, items, current) {
  const key = JSON.stringify([folder, items]);
  if (key !== drawn) {     // те же вкладки не трогаем: полоска остаётся где была
    $('tabs').replaceChildren(...items.map((item) => link(item, '', labelOf(item))));
    drawn = key;
  }
  for (const tab of $('tabs').children) {
    const here = tab.hash === `#${current}`;
    tab.setAttribute('aria-current', here ? 'page' : 'false');
    if (here) tab.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
  $('back').href = `#${above(folder)}`;
  $('up').textContent = nameOf(above(folder));
  $('back').setAttribute('aria-label', nameOf(above(folder)));
}

async function show() {
  const hash = location.hash;
  let [place, mode] = hash.slice(1).split('?');
  const added = await read('');
  if (!added.some((item) => place.startsWith(item.place))) place = '';   // уже убрали
  let folder = place.endsWith('/') ? place : above(place);   // чьи вкладки в полоске
  let page = place.endsWith('/') ? '' : place;
  let items = await read(folder);

  if (folder && items.length === 1 && !items[0].folder) {
    // в папке одна страница: она обычная вкладка среди соседей этой папки
    page = items[0].place;
    place = folder;
    folder = above(folder);
    items = await read(folder);
  } else if (folder && !page) {
    // index.html открывается сразу, без него — список карточками
    page = items.find((item) => item.name.toLowerCase() === 'index.html')?.place || '';
    place = page || place;
  }
  if (location.hash !== hash) return;   // пока читали папку, открыли другое место

  if (page && !frames[page]) openFrame(page);
  for (const key in frames) frames[key].classList.toggle('open', key === page);
  document.body.classList.toggle('full', Boolean(page) && mode === 'full');
  const home = !place;
  $('home').hidden = Boolean(page);
  $('name').hidden = !home;
  $('back').hidden = home;
  $('tabs').hidden = home;
  $('full').hidden = !page;
  $('full').href = `#${place}?full`;
  if (!page) drawCards(folder, items);
  if (!home) drawBar(folder, items, place);
}

async function go() {
  try {
    await show();
  } catch (e) {            // папку ещё не читали, а компьютер не отвечает
    for (const place in frames) frames[place].classList.remove('open');
    $('home').hidden = false;
    $('offline').hidden = false;
  }
}

// Прочитать всё заново: на компьютере могли что-то добавить, убрать или поправить
async function refresh() {
  const old = folders;
  folders = {};
  try {
    const ids = (await read('')).map((item) => item.place.split('/')[0]);
    for (const place in frames) {
      if (!ids.includes(place.split('/')[0])) {
        frames[place].remove();
        delete frames[place];
      }
    }
  } catch (e) {
    folders = old;         // связи нет: прочитанное раньше ещё пригодится
    $('offline').hidden = false;
  }
  await go();
}

window.addEventListener('hashchange', () => {
  if (location.hash) go();
  else refresh();          // вернулись ко всем файлам
});
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });

$('theme').addEventListener('click', () => {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === 'dark'
    : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('home:theme', root.dataset.theme); } catch (e) { /* память закрыта */ }
});

refresh();

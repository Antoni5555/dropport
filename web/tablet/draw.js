// Рисование списков. Строка везде одна: на главной, в папке, в поиске и в панели

export const $ = (id) => document.getElementById(id);

export const plural = (n, one, few, many) => {
  const [a, b] = [n % 10, n % 100];
  return `${n} ${a === 1 && b !== 11 ? one : a > 1 && a < 5 && (b < 12 || b > 14) ? few : many}`;
};
// «12 страниц, 3 документа». Чего нет, о том не говорим
const amount = (pages, documents) => [
  pages && plural(pages, 'страница', 'страницы', 'страниц'),
  documents && plural(documents, 'документ', 'документа', 'документов')].filter(Boolean).join(', ');

export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value) node.setAttribute(key, value);
  }
  node.append(...kids.filter(Boolean));   // имена файлов ложатся текстом, теги из них не сработают
  return node;
}
const icon = (name) => $(`i-${name}`).content.cloneNode(true);

// note — вторая строка, where — вторая строка это путь, here — место открытой страницы.
// step есть только у панели: папка не открывается, а меняет список в самой панели
export function row(item, { note, where, here, step } = {}) {
  if (item.kind === 'document') return documentRow(item, where);
  const folder = item.kind === 'folder';
  const small = where || note || item.note || (item.reading ? 'Читаю папку…' : folder && amount(item.pages, item.documents));
  const link = (place, className, label, ...inner) => (step && place.endsWith('/')
    ? el('button', { class: className, type: 'button', 'aria-label': label, onclick: () => step(place) }, ...inner)
    : el('a', { class: className, href: `#${place}`, 'aria-label': label, 'aria-current': place === here && 'page' }, ...inner));

  const text = el('span', { class: 'item__text' }, el('b', {}, item.title),
    small && el('small', { class: where && 'way' }, el('bdi', {}, small)));
  const go = link(item.place, 'item__go', '', icon(folder ? 'folder' : 'page'), text, folder && icon('more'));
  const [pages, { documents }] = [item.pages - 1, item];
  const into = item.inside && link(item.inside, 'item__in', `Внутри «${item.title}» ещё ${amount(pages, documents)}`, `ещё ${pages + documents}`, icon('more'));

  const current = item.place === here;
  const own = folder ? item.place : item.inside;      // открытая страница где-то в этой папке
  const around = here && own && !current && here.startsWith(own);
  return el('li', { class: `item${current ? ' item--here' : ''}${around ? ' item--way' : ''}` }, go, into);
}

// Документ открывает сам планшет, поэтому это обычная ссылка на файл
function documentRow(item, where) {
  const type = el('small', { class: 'item__type' }, el('span', { class: 'type' }, item.type), where && el('span', { class: 'way' }, el('bdi', {}, where)));
  return el('li', { class: 'item' },
    el('a', { class: 'item__go', href: item.address }, icon('page'), el('span', { class: 'item__text' }, el('b', {}, item.title), type)),
    el('a', { class: 'item__get', href: `${item.address}?download`, 'aria-label': `Скачать «${item.name}»`, title: 'Скачать' }, icon('get')));
}

// sections — пары [заголовок, строки]. Единственной группе заголовок не нужен, если не попросили
export function groups(box, sections, headed) {
  const shown = sections.filter(([, rows]) => rows.length);
  box.replaceChildren(...shown.map(([title, rows]) => el('section', { class: 'group' },
    title && (headed || shown.length > 1) && el('h2', {}, title),
    el('ul', { class: 'tiles' }, ...rows))));
}

// Список папки: её начальная страница, папки, страницы, документы
export function sectionsOf(list, page, options) {
  const pick = (kind) => list.items.filter((item) => item.kind === kind).map((item) => row(item, options));
  const [folders, files, documents] = [pick('folder'), pick('page'), pick('document')];
  const start = page ? [row({ title: page.title, place: page.place }, { ...options, note: 'начальная страница' })] : [];
  return [['', start], [`Папки · ${folders.length}`, folders], [`Страницы · ${files.length}`, files], [`Документы · ${documents.length}`, documents]];
}

// Сообщение вместо списка или под ним. Без заголовка — убрать
export function note(title, text, button) {
  $('note').hidden = !title;
  $('note').replaceChildren(...(title ? [el('b', {}, title), el('p', {}, text), button].filter(Boolean) : []));
}

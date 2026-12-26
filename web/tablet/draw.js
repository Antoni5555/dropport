// Рисование списков. Строка везде одна: на главной, в папке и в поиске

export const $ = (id) => document.getElementById(id);

export const plural = (n, one, few, many) => {
  const [a, b] = [n % 10, n % 100];
  return `${n} ${a === 1 && b !== 11 ? one : a > 1 && a < 5 && (b < 12 || b > 14) ? few : many}`;
};
const filesText = (n) => plural(n, 'файл', 'файла', 'файлов');

export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value) node.setAttribute(key, value);
  }
  node.append(...kids.filter(Boolean));   // имена файлов ложатся текстом, теги из них не сработают
  return node;
}
export const icon = (name) => $(`i-${name}`).content.cloneNode(true);

// note — вторая строка, where — вторая строка это путь
export function row(item, { note, where } = {}) {
  if (item.kind === 'document') return documentRow(item, where);
  const folder = item.kind === 'folder';
  const small = where || note || item.note || (item.reading ? 'Читаю папку…' : folder && filesText(item.total));
  const text = el('span', { class: 'item__text' }, el('b', {}, item.title),
    small && el('small', { class: where && 'way' }, el('bdi', {}, small)));
  const more = item.total - 1;
  return el('li', { class: 'item' },
    el('a', { class: 'item__go', href: `#${item.place}` }, icon(folder ? 'folder' : 'page'), text, folder && icon('more')),
    item.inside && el('a', { class: 'item__in', href: `#${item.inside}`, 'aria-label': `Внутри «${item.title}» ещё ${filesText(more)}` }, `ещё ${more}`, icon('more')));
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

// Список папки: её главный файл, папки, остальные файлы
export function sectionsOf(list, page) {
  const folders = list.items.filter((item) => item.kind === 'folder');
  const files = list.items.filter((item) => item.kind !== 'folder');
  const start = page ? [row({ title: page.title, place: page.place }, { note: 'главный файл' })] : [];
  return [['', start], [`Папки · ${folders.length}`, folders.map((item) => row(item))], [`Файлы · ${files.length}`, files.map((item) => row(item))]];
}

// Сообщение вместо списка или под ним. Без заголовка — убрать
export function note(title, text, button) {
  $('note').hidden = !title;
  $('note').replaceChildren(...(title ? [el('b', {}, title), el('p', {}, text), button].filter(Boolean) : []));
}

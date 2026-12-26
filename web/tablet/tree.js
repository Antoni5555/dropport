// Дерево файлов с компьютера → списки и страницы, из которых состоит интерфейс.
//
// Место — запись в адресе после «#». У списка на конце косая черта, у страницы её нет:
//   <id>/Видео/          список папки
//   <id>/Видео/1.html    страница
//   <id>                 страница, если на компьютере добавили один файл
// У документа места нет: его показывает сам планшет, без нашей шапки, по адресу файла.

export const HOME = 'Все файлы';
export const lists = new Map();     // место списка → { place, title, parent, items, start, reading }
export const pages = new Map();     // место страницы → строка списка, где она лежит, и место этого списка
export const instead = new Map();   // папка, у которой своего списка нет → что открыть вместо неё
export let files = 0;               // сколько всего страниц и документов

const natural = new Intl.Collator('ru', { numeric: true, sensitivity: 'base' });   // 2 раньше 10
const byTitle = (a, b) => natural.compare(a.title, b.title);
const sum = (items, key) => items.reduce((all, item) => all + item[key], 0);
const isFolder = (entry) => 'items' in entry;
const isPage = (entry) => !isFolder(entry) && (!entry.name || /\.html?$/i.test(entry.name));   // без имени — страница, добавленная отдельно
const isIndex = (entry) => isPage(entry) && /^index\./i.test(entry.name);
const withoutType = (name) => name.replace(/(.)\.[^.]+$/, '$1');

function addPage(item, list) {
  pages.set(item.place, { ...item, list });
  return { kind: 'page', ...item };
}

function documentItem(entry, place) {
  const { name, label } = entry;
  const title = label || withoutType(name);
  const type = name === withoutType(name) ? 'ФАЙЛ' : name.split('.').pop().toUpperCase();
  const address = `/s/${place}${entry.id ? `/${encodeURIComponent(name)}` : ''}`;
  return { kind: 'document', title, type, name, address, place, pages: 0, documents: 1 };
}

// Чем станет файл или папка в списке. С компьютера приходит { name } или { name, items },
// у того, что добавили в окне, ещё { id, label }, а имя — только у документов
function resolve(entry, base, list, prefix = '') {
  const own = base + encodeURIComponent(entry.id || entry.name);
  if (isPage(entry)) return addPage({ title: entry.label || withoutType(entry.name), place: own, pages: 1, documents: 0 }, list);
  if (!isFolder(entry)) return documentItem(entry, own);
  const title = prefix + (entry.label || entry.name);
  const place = `${own}/`;
  const inside = entry.items || [];         // null — компьютер ещё читает папку

  const [only] = inside;
  if (inside.length === 1 && (isFolder(only) || isPage(only))) {   // с одним документом остаётся папкой
    const item = isFolder(only)
      ? resolve(only, place, list, `${title} › `)       // в папке только папка: один шаг, а не два
      : addPage({ title, note: isIndex(only) ? '' : withoutType(only.name),
        place: place + encodeURIComponent(only.name), pages: 1, documents: 0 }, list);
    instead.set(place, item.inside || item.place);
    return item;
  }

  const index = inside.find(isIndex);
  const start = index ? place + encodeURIComponent(index.name) : '';
  const items = inside.filter((kid) => kid !== index).map((kid) => resolve(kid, place, place)).sort(byTitle);
  const documents = sum(items, 'documents');
  const all = sum(items, 'pages') + (index ? 1 : 0);
  const reading = !entry.items;
  lists.set(place, { place, title, parent: list, items, start, reading });
  return index
    ? addPage({ title, place: start, inside: place, pages: all, documents }, list)
    : { kind: 'folder', title, place, pages: all, documents, reading };
}

export function build(tree) {
  [lists, pages, instead].forEach((map) => map.clear());
  // на главной порядок как в окне: новые сверху
  const items = tree.map((entry) => resolve(entry, '', ''));
  files = sum(items, 'pages') + sum(items, 'documents');
  lists.set('', { place: '', title: HOME, parent: null, items, start: '' });
}

// Все списки от главной до этого
export function way(place) {
  const steps = [];
  for (let list = lists.get(place); list; list = lists.get(list.parent)) steps.unshift(list);
  return steps;
}
export const path = (place) => way(place).slice(1).map((list) => list.title).join(' › ');

// Страница, на которую ведёт адрес файла: /s/<id>/Видео/ → <id>/Видео/index.html. '' — такой нет
export function pageAt(address) {
  const parts = address.split('/').slice(2);   // без «/s/»
  try {
    const place = parts.map((part) => encodeURIComponent(decodeURIComponent(part))).join('/');
    const page = lists.get(place)?.start || (place.endsWith('/') ? `${place}index.html` : place);
    return [parts[0], page].find((one) => pages.has(one)) || '';
  } catch (e) {
    return '';                                 // в адресе знак «%» сам по себе
  }
}

// Поиск по именам и пути: каждое слово должно встретиться. Сначала те, чьё имя с него начинается
export function search(query) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found = [];
  for (const list of lists.values()) {
    const where = path(list.place);
    for (const item of list.items) {
      const title = item.title.toLowerCase();
      const text = `${where} ${title} ${item.note || ''} ${item.type || ''}`.toLowerCase();
      if (!words.every((word) => text.includes(word))) continue;
      const rank = title.startsWith(words[0]) ? 0 : words.every((word) => title.includes(word)) ? 1 : 2;
      found.push({ item, where, rank });
    }
  }
  return found.sort((a, b) => a.rank - b.rank);
}

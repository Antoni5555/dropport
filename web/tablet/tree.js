// Дерево файлов с компьютера → списки и страницы, из которых состоит интерфейс.
//
// Место — запись в адресе после «#». У списка на конце косая черта, у страницы её нет:
//   <id>/Видео/          список папки
//   <id>/Видео/1.html    страница
//   <id>                 страница, если на компьютере добавили один файл

export const HOME = 'Все файлы';
export const lists = new Map();     // место списка → { place, title, parent, items, start, reading }
export const pages = new Map();     // место страницы → строка списка, где она лежит, и место этого списка
export const instead = new Map();   // папка, у которой своего списка нет → что открыть вместо неё

const natural = new Intl.Collator('ru', { numeric: true, sensitivity: 'base' });   // 2 раньше 10
const byTitle = (a, b) => natural.compare(a.title, b.title);
const isFolder = (entry) => 'items' in entry;
const isIndex = (entry) => !isFolder(entry) && /^index\.html?$/i.test(entry.name);
const withoutType = (name) => name.replace(/\.html?$/i, '');

function addPage(item, list) {
  pages.set(item.place, { ...item, list });
  return { kind: 'page', ...item };
}

// Чем станет файл или папка в списке. С компьютера приходит { name } или { name, items },
// у того, что добавили в окне, вместо имени { id, label }
function resolve(entry, base, list, prefix = '') {
  const own = base + encodeURIComponent(entry.id || entry.name);
  if (!isFolder(entry)) {
    return addPage({ title: entry.label || withoutType(entry.name), place: own, total: 1 }, list);
  }
  const title = prefix + (entry.label || entry.name);
  const place = `${own}/`;
  const inside = entry.items || [];         // null — компьютер ещё читает папку

  if (inside.length === 1) {
    const [only] = inside;
    const item = isFolder(only)
      ? resolve(only, place, list, `${title} › `)       // в папке только папка: один шаг, а не два
      : addPage({ title, note: isIndex(only) ? '' : withoutType(only.name),
        place: place + encodeURIComponent(only.name), total: 1 }, list);
    instead.set(place, item.inside || item.place);
    return item;
  }

  const index = inside.find(isIndex);
  const start = index ? place + encodeURIComponent(index.name) : '';
  const items = inside.filter((kid) => kid !== index).map((kid) => resolve(kid, place, place)).sort(byTitle);
  const total = items.reduce((sum, item) => sum + item.total, index ? 1 : 0);
  const reading = !entry.items;
  lists.set(place, { place, title, parent: list, items, start, reading });
  return index
    ? addPage({ title, place: start, inside: place, total }, list)
    : { kind: 'folder', title, place, total, reading };
}

export function build(tree) {
  [lists, pages, instead].forEach((map) => map.clear());
  // на главной порядок как в окне: новые сверху
  const items = tree.map((entry) => resolve(entry, '', ''));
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
      const text = `${where} ${title} ${item.note || ''}`.toLowerCase();
      if (!words.every((word) => text.includes(word))) continue;
      const rank = title.startsWith(words[0]) ? 0 : words.every((word) => title.includes(word)) ? 1 : 2;
      found.push({ item, where, rank });
    }
  }
  return found.sort((a, b) => a.rank - b.rank);
}

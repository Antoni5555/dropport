// Панель ☰: дерево всех файлов. Папка раскрывается на месте, файл открывается
import { $, el, icon } from './draw.js';
import { lists } from './tree.js';

export const unfolded = new Set();   // места раскрытых папок

// Строка дерева. У папки с index.html работает и то и другое: стрелка раскрывает, имя открывает.
// data-at отличает строки друг от друга, когда дерево рисуется заново
function twig(item, here) {
  const inside = item.kind === 'folder' ? item.place : item.inside;
  const name = el('span', { class: 'twig__name' }, item.note ? `${item.title} › ${item.note}` : item.title);
  const file = item.kind !== 'folder' && el('a', { class: 'twig__go', href: item.address || `#${item.place}`, 'data-at': item.place, 'aria-current': item.place === here && 'page' },
    ...(inside ? [name, icon('page')] : [icon('page'), name]),       // имя всегда левее вложенных
    item.type && el('span', { class: 'type' }, item.type));
  if (!inside) return el('li', {}, file);

  const kids = el('ul');
  const button = el('button', { class: file ? 'twig__fold' : 'twig__go', type: 'button', 'data-at': inside, 'aria-label': file && `Внутри «${item.title}»` }, icon('more'), !file && name);
  const line = el('li', {}, el('div', { class: 'twig__row' }, button, file), kids);
  const draw = () => {
    const open = unfolded.has(inside);
    button.setAttribute('aria-expanded', open);
    kids.replaceChildren(...(open ? twigs(inside, here) : []));
  };
  button.addEventListener('click', () => {
    if (!unfolded.delete(inside)) unfolded.add(inside);
    draw();
    stick();
    reveal(line);
  });
  draw();
  return line;
}

// Содержимое папки: сначала папки, потом файлы, как в списке
function twigs(place, here) {
  const { items, reading } = lists.get(place);
  if (reading) return [el('li', { class: 'twig__wait' }, 'Читаю папку…')];
  const folders = items.filter((item) => item.kind === 'folder');
  return [...folders, ...items.filter((item) => item.kind !== 'folder')].map((item) => twig(item, here));
}

// Папки, внутри которых вы сейчас, при прокрутке остаются наверху, одна под другой.
// Занять могут меньше половины панели, самые глубокие уезжают как обычно
export function stick() {
  const room = innerHeight < 560 ? 0 : $('tree').clientHeight * 0.45;
  $('tree').querySelectorAll('.twig__row').forEach((line) => {
    const above = line.parentElement.parentElement.closest('li')?.firstElementChild;
    const top = above ? above.top + above.offsetHeight : 0;
    line.top = top;
    line.style.top = top + line.offsetHeight <= room ? `${top}px` : 'auto';
    line.style.zIndex = above ? above.style.zIndex - 1 : 50;         // верхняя папка поверх вложенных
  });
}

// Нажали на папку: она остаётся на виду, а раскрытое внизу подъезжает
function reveal(line) {
  const [box, whole] = [$('tree').getBoundingClientRect(), line.getBoundingClientRect()];
  const top = box.top + line.firstElementChild.top;
  if (whole.top < top) $('tree').scrollTop -= top - whole.top;
  else if (whole.bottom > box.bottom) $('tree').scrollTop += Math.min(whole.bottom - box.bottom, whole.top - top);
}

// Список мог обновиться, пока панель открыта: прокрутка и выбранная строка остаются прежними
export function drawTree(here) {
  const tree = $('tree');
  const top = tree.scrollTop;
  const at = tree.contains(document.activeElement) && document.activeElement.dataset.at;
  tree.replaceChildren(...twigs('', here));
  stick();
  tree.scrollTop = top;
  if (at) [...tree.querySelectorAll('[data-at]')].find((node) => node.dataset.at === at)?.focus({ preventScroll: true });
}

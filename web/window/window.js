// Окно программы. Всю работу делает Python: здесь только показ и кнопки.
// Всё внутри функции: pywebview добавляет в страницу свои переменные,
// и одинаковые имена (например, element) затёрли бы наши.
(() => {
const $ = (id) => document.getElementById(id);
const MANY = 8;       // строк больше — появляется поиск
const ROOMY = 5;      // строк больше — поле «Перетащите сюда ещё» уходит, место нужно списку
let state;            // последний ответ Python
let shown = '';       // он же текстом, чтобы не перерисовывать то же самое
let seen;             // что было в списке в прошлый раз: новые строки вспыхивают

const plural = (n, one, few, many) => {
  const [a, b] = [n % 10, n % 100];
  return `${n} ${a === 1 && b !== 11 ? one : a > 1 && a < 5 && (b < 12 || b > 14) ? few : many}`;
};

// «17 файлов, из них 3 документа»: сразу видно, что из папки станет доступно по Wi-Fi
function count([pages, documents]) {
  const some = plural(documents, 'документ', 'документа', 'документов');
  if (documents && !pages) return some;
  return plural(pages + documents, 'файл', 'файла', 'файлов') + (documents ? `, из\u00a0них\u00a0${some.replace(' ', '\u00a0')}` : '');
}

function element(tag, className = '', text = '') {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;   // имена файлов — только текст, теги из них не сработают
  return node;
}

function button(className, text, action) {
  const node = element('button', className, text);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}

const icon = (name) => $(`i-${name}`).content.cloneNode(true);

function row(site) {
  const fresh = seen && !seen.has(site.id);
  const li = element('li', `site${site.problem ? ' lost' : ''}${fresh ? ' fresh' : ''}`);
  const label = element('input');
  label.value = site.label;
  label.maxLength = 60;
  label.title = 'Нажмите, чтобы поменять подпись на планшете';
  label.setAttribute('aria-label', 'Подпись на планшете');
  label.addEventListener('keydown', (e) => { if (e.key === 'Enter') label.blur(); });
  label.addEventListener('change', () => act(pywebview.api.rename(site.id, label.value)));
  const path = element('div', 'path');
  path.append(element('bdi', '', site.problem || site.path));
  path.title = site.path;
  const text = element('div');
  text.append(label, path);

  let amount = '';
  if (site.folder && !site.problem) amount = site.amount ? count(site.amount) : 'читаю…';
  const remove = button('round', '', () => askRemove([site]));
  remove.title = 'Убрать из списка';
  remove.setAttribute('aria-label', `Убрать «${site.label}»`);
  remove.append(icon('remove'));
  li.append(icon(site.folder ? 'folder' : 'page'), text,
    element('span', site.type ? 'type' : 'amount', site.type || amount), remove);
  return li;
}

function drawList() {
  const query = $('query').value.trim().toLowerCase();
  const fits = state.sites.filter((site) => `${site.label} ${site.path}`.toLowerCase().includes(query));
  const lost = fits.filter((site) => site.problem);
  const parts = [];
  if (lost.length) {         // пропавшие — сверху, чтобы не потерялись в длинном списке
    const title = element('h2', '', `Не найдены · ${lost.length}`);
    title.append(button('link', 'Убрать все', () => askRemove(lost)));
    parts.push(title);
  }
  for (const group of [lost, fits.filter((site) => !site.problem)]) {
    if (!group.length) continue;
    const ul = element('ul');
    ul.append(...group.map(row));
    parts.push(ul);
  }
  if (state.sites.length && !fits.length) parts.push(element('div', 'nothing', 'В списке такого нет'));
  $('list').replaceChildren(...parts);
}

function draw() {
  document.documentElement.dataset.theme = state.theme;
  $('name').textContent = state.name;
  const amount = state.sites.length;
  $('find').hidden = amount <= MANY;
  if (amount <= MANY) $('query').value = '';
  $('amount').textContent = `${amount} в списке, новые сверху`;
  drawList();
  seen = new Set(state.sites.map((site) => site.id));

  $('tools').hidden = !amount;
  $('drop').hidden = amount > ROOMY;
  $('drop').classList.toggle('drop--first', !amount);
  $('drop-buttons').hidden = amount > 0;
  $('drop-title').textContent = amount ? 'Перетащите сюда ещё' : 'Перетащите сюда файл или папку';
  $('drop-text').textContent = `${amount ? 'Файл или папку.' : 'Подойдут HTML, PDF, Word, Excel и любые другие файлы.'} `
    + 'Если рядом лежат картинки и стили, берите всю папку.';

  $('unsaved').hidden = !state.unsaved;
  $('problem-network').hidden = state.problem !== 'network';
  $('problem-port').hidden = state.problem !== 'port';
  $('port').textContent = state.port;
  $('ready').hidden = !state.url || !amount;
  $('later').hidden = !state.url || amount > 0;
  $('address').textContent = state.url;
  if (state.url) $('qr').src = state.qr;
}

async function update() {
  const fresh = await pywebview.api.state();
  const text = JSON.stringify(fresh);
  const typing = document.activeElement.matches('.site input');
  if (text === shown || typing) return;   // не мешать, пока меняют подпись
  shown = text;
  state = fresh;
  draw();
}

// Действие, после которого список надо показать заново. После добавления
// Python отвечает, сколько получилось и что помешало: { added, problems }
async function act(promise) {
  const result = await promise;
  if (document.activeElement.matches('.site input')) document.activeElement.blur();
  shown = '';
  await update();
  if (!result) return;
  const { added, problems } = result;
  if (added) $('list').scrollTop = 0;     // новые сверху
  $('notice').hidden = !problems.length;
  $('notice-title').textContent = added
    ? `Добавлено ${added}, не получилось ${problems.length}` : 'Не получилось добавить';
  $('notice-text').replaceChildren(...problems.map((text) => element('li', '', text)));
}

function askRemove(sites) {
  const [site] = sites;
  const one = sites.length === 1;
  $('confirm-title').textContent = one
    ? `Убрать «${site.label}»?` : `Убрать ${plural(sites.length, 'строку', 'строки', 'строк')} из списка?`;
  $('confirm-text').textContent = site.problem
    ? `На планшете ${one ? 'этого' : 'их'} уже не видно.`
    : `С планшета ${site.folder ? 'папка' : 'файл'} пропадёт, а на компьютере останется на месте.`;
  $('confirm').returnValue = '';
  $('confirm').onclose = () => {
    if ($('confirm').returnValue === 'yes') act(pywebview.api.remove(sites.map(({ id }) => id)));
  };
  $('confirm').showModal();
}

for (const add of document.querySelectorAll('[data-add]')) {
  add.addEventListener('click', () => act(pywebview.api[`add_${add.dataset.add}`]()));
}
$('change-port').addEventListener('click', () => act(pywebview.api.change_port()));
$('notice-close').addEventListener('click', () => { $('notice').hidden = true; });
$('query').addEventListener('input', drawList);

$('copy').addEventListener('click', () => {
  getSelection().selectAllChildren($('address'));
  const done = document.execCommand('copy');
  getSelection().removeAllRanges();
  $('copy').textContent = done ? 'Скопировано' : 'Не получилось';
  setTimeout(() => { $('copy').textContent = 'Скопировать адрес'; }, 1500);
});

$('theme').addEventListener('click', () => {
  const now = document.documentElement.dataset.theme;
  const dark = now ? now === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  act(pywebview.api.set_theme(dark ? 'light' : 'dark'));
});

// Без preventDefault окно само откроет брошенный файл вместо программы. Нужен и на входе:
// мышь только зашла на новую кнопку или строку, и здесь же файл отпустили.
// Пути файлов получает Python: см. _on_drop в main.py
let inside = 0;   // вход и выход приходят от каждого элемента под мышью
function dragging(count) {
  inside = Math.max(0, count);
  document.body.classList.toggle('over', inside > 0);
}
document.addEventListener('dragenter', (e) => { e.preventDefault(); dragging(inside + 1); });
document.addEventListener('dragleave', () => dragging(inside - 1));
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => { e.preventDefault(); dragging(0); });

window.addEventListener('pywebviewready', () => {
  update();
  setInterval(update, 3000);   // Wi-Fi мог смениться, файл — пропасть
});

window.act = act;   // после перетаскивания её вызывает Python
})();

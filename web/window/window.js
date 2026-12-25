// Окно программы. Всю работу делает Python: здесь только показ и кнопки.
// Всё внутри функции: pywebview добавляет в страницу свои переменные,
// и одинаковые имена (например, element) затёрли бы наши.
(() => {
const $ = (id) => document.getElementById(id);
let shown = '';   // что уже нарисовано, чтобы не перерисовывать то же самое

function element(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;   // имена файлов — только текст, теги из них не сработают
  return node;
}

function row(site) {
  const li = element('li', 'site', '');
  const label = element('input', '', '');
  label.value = site.label;
  label.maxLength = 60;
  label.setAttribute('aria-label', 'Подпись на вкладке');
  label.title = 'Нажмите, чтобы поменять подпись';
  label.addEventListener('keydown', (e) => { if (e.key === 'Enter') label.blur(); });
  label.addEventListener('change', () => act(pywebview.api.rename(site.id, label.value)));
  const remove = element('button', 'link', 'Убрать');
  remove.type = 'button';
  remove.addEventListener('click', () => askRemove(site));
  const path = element('div', 'path', '');
  path.append(element('bdi', '', site.path));
  path.title = site.path;
  li.append(label, path, remove);
  if (site.problem) li.append(element('div', 'problem', site.problem));
  return li;
}

function draw(state) {
  document.documentElement.dataset.theme = state.theme;
  $('name').textContent = state.name;
  $('sites').replaceChildren(...state.sites.map(row));
  $('ready').hidden = !state.url;
  $('problem-network').hidden = state.problem !== 'network';
  $('problem-port').hidden = state.problem !== 'port';
  $('port').textContent = state.port;
  $('address').textContent = state.url;
  if (state.url) $('qr').src = state.qr;
}

async function update() {
  const state = await pywebview.api.state();
  const text = JSON.stringify(state);
  const typing = document.activeElement.matches('.site input');
  if (text === shown || typing) return;   // не мешать, пока меняют подпись
  shown = text;
  draw(state);
}

// Действие, после которого список надо показать заново. Python возвращает текст ошибки
async function act(promise) {
  const problems = await promise;
  document.activeElement.blur();
  shown = '';
  await update();
  if (problems !== null && problems !== undefined) {
    $('notice-text').textContent = problems;
    $('notice').hidden = !problems;
  }
}

function askRemove(site) {
  $('confirm-title').textContent = `Убрать «${site.label}»?`;
  $('confirm').returnValue = '';
  $('confirm').onclose = () => {
    if ($('confirm').returnValue === 'yes') act(pywebview.api.remove(site.id));
  };
  $('confirm').showModal();
}

$('add-files').addEventListener('click', () => act(pywebview.api.add_files()));
$('add-folder').addEventListener('click', () => act(pywebview.api.add_folder()));
$('change-port').addEventListener('click', () => act(pywebview.api.change_port()));
$('notice-close').addEventListener('click', () => { $('notice').hidden = true; });

$('copy').addEventListener('click', () => {
  getSelection().selectAllChildren($('address'));
  const done = document.execCommand('copy');
  getSelection().removeAllRanges();
  $('copy').textContent = done ? 'Скопировано' : 'Не получилось';
  setTimeout(() => { $('copy').textContent = 'Скопировать'; }, 1500);
});

$('theme').addEventListener('click', () => {
  const now = document.documentElement.dataset.theme;
  const dark = now ? now === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  act(pywebview.api.set_theme(dark ? 'light' : 'dark'));
});

// Без preventDefault окно само откроет брошенный файл вместо программы.
// Пути файлов получает Python: см. on_drop в main.py
let inside = 0;   // вход и выход приходят от каждого элемента под мышью
function dragging(count) {
  inside = Math.max(0, count);
  document.body.classList.toggle('over', inside > 0);
}
document.addEventListener('dragenter', () => dragging(inside + 1));
document.addEventListener('dragleave', () => dragging(inside - 1));
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => { e.preventDefault(); dragging(0); });

window.addEventListener('pywebviewready', () => {
  update();
  setInterval(update, 3000);   // Wi-Fi мог смениться, файл — пропасть
});

window.act = act;   // после перетаскивания её вызывает Python
})();

"""Что показать из добавленной папки: её страницы и вложенные папки со страницами."""
import logging
import os
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait

from system import is_hidden

PAGES = ('.html', '.htm')
# библиотеки и служебное: страницы в них чужие
SKIP = {'node_modules', 'venv', '__pycache__', 'site-packages'}


def visible(folder):
    """Содержимое папки без скрытого, служебного и ссылок в другие места."""
    try:
        with os.scandir(folder) as entries:
            return [entry for entry in entries
                    if entry.name.lower() not in SKIP and not is_hidden(entry)
                    and not entry.is_symlink() and not entry.is_junction()]
    except OSError:
        return []            # нет прав или папку только что убрали


def is_page(entry):
    return entry.name.lower().endswith(PAGES) and entry.is_file()


def has_pages(folder):
    """Есть ли страницы здесь или глубже. Поиск встаёт на первой найденной."""
    queue = deque([folder])
    while queue:
        for entry in visible(queue.popleft()):
            if is_page(entry):
                return True
            if entry.is_dir():
                queue.append(entry.path)
    return False


def count(items):
    """Сколько страниц в дереве."""
    return sum(count(item['items']) if 'items' in item else 1 for item in items)


class Reader:
    """Читает добавленные папки и помнит прочитанное.

    Планшет спрашивает каждые 5 секунд, а папка бывает большой. Поэтому:
    - повторно читаем только те папки, где что-то изменилось;
    - читаем в стороне: первое чтение с жёсткого диска может идти долго,
      а планшет и окно ждать не должны.
    """

    def __init__(self):
        self.levels = {}     # папка → (когда менялась, имена страниц, пути папок)
        self.trees = {}      # добавленная папка → её дерево
        self.jobs = {}       # добавленная папка → чтение, которое идёт сейчас
        self.pool = ThreadPoolExecutor(4)

    def read(self, folders, seconds=1):
        """Прочитать папки заново. Что не успело за это время — досчитается само."""
        for folder in folders:
            if folder not in self.jobs or self.jobs[folder].done():
                self.jobs[folder] = self.pool.submit(self._read, folder)
        wait([self.jobs[folder] for folder in folders], seconds)

    def tree(self, folder):
        """Дерево с последнего чтения. None — папку ещё не прочитали."""
        return self.trees.get(folder)

    def _read(self, folder):
        try:
            self.trees[folder] = self._items(folder)
        except Exception:                # иначе ошибка в стороне прошла бы незаметно
            logging.exception('Не получилось прочитать папку')

    def _items(self, folder):
        pages, folders = self._level(folder)
        items = [{'name': name} for name in pages]
        for path in folders:
            if inner := self._items(path):   # папки без страниц не показываем
                items.append({'name': os.path.basename(path), 'items': inner})
        return items

    def _level(self, folder):
        """Страницы и папки одного уровня. У папки меняется время, когда в ней
        что-то добавили, убрали или переименовали. Время прежнее — не читаем."""
        try:
            changed = os.stat(folder).st_mtime_ns
        except OSError:
            return [], []
        if folder not in self.levels or self.levels[folder][0] != changed:
            if time.time_ns() - changed < 3_000_000_000:
                changed = None               # папку меняют прямо сейчас, не запоминаем
            entries = sorted(visible(folder), key=lambda entry: entry.name)
            self.levels[folder] = (
                changed,
                [entry.name for entry in entries if is_page(entry)],
                [entry.path for entry in entries if entry.is_dir()])
        return self.levels[folder][1:]

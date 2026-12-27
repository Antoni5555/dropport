"""Что показать из добавленной папки: страницы, документы и папки, где они есть."""
import logging
import os
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait

from system import is_hidden

PAGES = ('.html', '.htm')
# Документы, которые видно из папки. Текстовых файлов и .key (Keynote) здесь нет
# нарочно: в папках с проектами это служебные записи, а .key бывает и секретным ключом
DOCUMENTS = {
    '.pdf': 'application/pdf',
    '.doc': 'application/msword',
    '.docx':
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.rtf': 'application/rtf',
    '.odt': 'application/vnd.oasis.opendocument.text',
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.ods': 'application/vnd.oasis.opendocument.spreadsheet',
    '.ppt': 'application/vnd.ms-powerpoint',
    '.pptx':
        'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    '.odp': 'application/vnd.oasis.opendocument.presentation',
    '.pages': 'application/vnd.apple.pages',
    '.numbers': 'application/vnd.apple.numbers',
    '.epub': 'application/epub+zip',
}
SHOWN = (*PAGES, *DOCUMENTS)
# библиотеки и служебное: страницы в них чужие
SKIP = {'node_modules', 'venv', '__pycache__', 'site-packages'}


def visible(folder):
    """Содержимое папки без скрытого, служебного и ссылок в другие места."""
    with os.scandir(folder) as entries:
        return [entry for entry in entries if is_visible(entry)]


def is_visible(entry):
    """Ошибка на одном файле прячет только его, соседние остаются в списке."""
    try:
        # Ссылки отсеиваем до проверки на скрытость: Windows ищет свойства там, куда
        # ссылка ведёт, а у сломанной там ничего нет. Папка это или файл, узнаём тоже
        # здесь: ответ запомнится, и дальше ошибке взяться неоткуда
        return (entry.name.lower() not in SKIP
                and not entry.is_symlink() and not entry.is_junction()
                and not is_hidden(entry)
                and (entry.is_dir() or entry.is_file()))
    except OSError:
        return False


def is_page(name):
    return name.lower().endswith(PAGES)


def is_shown(entry):
    """Попадает ли файл из папки в список."""
    return entry.name.lower().endswith(SHOWN) and entry.is_file()


def has_files(folder):
    """Есть ли что показать здесь или глубже. Поиск встаёт на первом найденном."""
    queue = deque([folder])
    while queue:
        try:
            entries = visible(queue.popleft())
        except OSError:
            continue             # нет прав или папку только что убрали
        for entry in entries:
            if is_shown(entry):
                return True
            if entry.is_dir():
                queue.append(entry.path)
    return False


def count(items):
    """Сколько в дереве страниц и сколько документов."""
    pages = documents = 0
    for item in items:
        if 'items' in item:
            inside = count(item['items'])
            pages += inside[0]
            documents += inside[1]
        elif is_page(item['name']):
            pages += 1
        else:
            documents += 1
    return pages, documents


class Reader:
    """Читает добавленные папки и помнит прочитанное.

    Планшет спрашивает каждые 5 секунд, а папка бывает большой. Поэтому:
    - повторно читаем только те папки, где что-то изменилось;
    - читаем в стороне: первое чтение с жёсткого диска может идти долго,
      а планшет и окно ждать не должны.
    """

    def __init__(self):
        self.levels = {}     # папка → (когда менялась, имена файлов, пути папок)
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
        files, folders = self._level(folder)
        items = [{'name': name} for name in files]
        for path in folders:
            if inner := self._items(path):   # пустые папки не показываем
                items.append({'name': os.path.basename(path), 'items': inner})
        return items

    def _level(self, folder):
        """Файлы и папки одного уровня. У папки меняется время, когда в ней
        что-то добавили, убрали или переименовали. Время прежнее — не читаем."""
        try:
            changed = os.stat(folder).st_mtime_ns
            if folder not in self.levels or self.levels[folder][0] != changed:
                if time.time_ns() - changed < 3_000_000_000:
                    changed = None           # папку меняют прямо сейчас, не запоминаем
                entries = sorted(visible(folder), key=lambda entry: entry.name)
                self.levels[folder] = (
                    changed,
                    [entry.name for entry in entries if is_shown(entry)],
                    [entry.path for entry in entries if entry.is_dir()])
        except OSError:
            # нет прав или папку только что убрали. Не запоминаем: доступ могут вернуть,
            # а время папки от этого не изменится
            return [], []
        return self.levels[folder][1:]

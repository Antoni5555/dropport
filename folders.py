"""Что показать из добавленной папки: её страницы и вложенные папки со страницами."""
import os
import re
from collections import deque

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


def natural(name):
    """Порядок, привычный человеку: «2. Глава» раньше, чем «10. Глава»."""
    return [int(part) if part.isdecimal() else part
            for part in re.split(r'(\d+)', name.casefold())]


def contents(folder):
    """Один уровень папки: сначала страницы (index.html первой), потом папки."""
    items = []
    for entry in visible(folder):
        if is_page(entry):
            label = os.path.splitext(entry.name)[0]
            items.append({'name': entry.name, 'label': label, 'folder': False})
        elif entry.is_dir() and has_pages(entry.path):
            items.append({'name': entry.name, 'label': entry.name, 'folder': True})
    items.sort(key=lambda item: (
        item['folder'], item['name'].lower() != 'index.html', natural(item['name'])))
    return items

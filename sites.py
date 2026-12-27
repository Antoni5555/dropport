"""Список добавленных файлов и папок и настройки. Всё хранится в одном JSON-файле."""
import json
import logging
import os
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from folders import Reader, has_files, is_page
from system import is_hidden

# Паузы перед попытками записать настройки, в секундах: файл бывает занят мгновение
PAUSES = (0, .05, .1, .25)


@dataclass
class Site:
    id: str       # часть адреса: /s/<id>/
    path: str     # файл или папка
    label: str    # подпись в списке
    folder: bool = None   # папку узнаем и после того, как она пропадёт

    def __post_init__(self):
        if self.folder is None:
            # запись старой версии: файлами тогда были только HTML
            self.folder = os.path.isdir(self.path) or not is_page(self.path)

    def problem(self):
        """Что не так с файлом. Пустая строка — всё в порядке."""
        # Окно спрашивает каждые 3 секунды, поэтому внутрь папки не заглядываем.
        # os.path, а не Path.exists(): тот на «нет доступа» падает, и одна такая
        # запись не дала бы показать весь список
        if os.path.exists(self.path):
            return ''
        return f'{"Папку" if self.is_folder() else "Файл"} перенесли или удалили'

    def is_folder(self):
        return (os.path.isdir(self.path)
                or self.folder and not os.path.exists(self.path))

    def type(self):
        """Пометка документа: DOCX, PDF. У папок и страниц её нет."""
        if self.is_folder() or is_page(self.path):
            return ''
        return Path(self.path).suffix[1:].upper() or 'ФАЙЛ'


def too_much(path):
    """Папка, которую нельзя открывать целиком. Пустая строка — можно."""
    path = path.resolve()
    if os.path.ismount(path):
        return ('Диск целиком добавлять нельзя: по Wi-Fi стало бы видно всё, '
                'что на нём лежит. Добавьте нужную папку внутри него')
    home = Path.home().resolve()
    if path == home or path in home.parents:
        return ('Домашнюю папку целиком добавлять нельзя: по Wi-Fi стали бы видны '
                'личные файлы. Добавьте нужную папку внутри неё')
    return ''


class Store:
    def __init__(self, file):
        self.file = Path(file)
        self.lock = threading.Lock()   # окно и планшеты обращаются одновременно
        self.port = None               # выбирается при первом запуске
        self.theme = ''                # '' — как в системе, иначе light или dark
        self.sites = []                # новые в конце, показываем их первыми
        self.unsaved = False           # последнее изменение не попало в файл
        self.reader = Reader()
        self._load()

    def _load(self):
        try:
            text = self.file.read_text(encoding='utf-8', errors='surrogatepass')
            data = json.loads(text)
            sites = [Site(**item) for item in data['sites']]
        except FileNotFoundError:
            return
        except (ValueError, KeyError, TypeError):
            # файл испорчен: откладываем его в сторону и начинаем с пустого списка
            self.file.replace(self.file.with_suffix('.broken'))
            return
        self.port = data.get('port')
        self.theme = data.get('theme', '')
        self.sites = sites

    def save_again(self):
        """Повторить запись, если она не вышла. Ту, что идёт сейчас, дождаться."""
        with self.lock:
            if self.unsaved:
                self._save(again=True)

    def _save(self, again=False):
        """Записать настройки. Не вышло — unsaved: окно скажет и будет пробовать ещё.

        На Windows файл может ненадолго занять антивирус или синхронизация.
        """
        data = {
            'port': self.port,
            'theme': self.theme,
            'sites': [asdict(site) for site in self.sites],
        }
        text = json.dumps(data, ensure_ascii=False, indent=2)
        # сначала пишем рядом, потом подменяем: сбой посреди записи не испортит список
        draft = self.file.with_suffix('.tmp')
        written = False
        # уже знаем, что файл занят, — пробуем один раз: пачка не копит ожидание
        pauses = PAUSES if again or not self.unsaved else PAUSES[:1]
        for pause in pauses:
            time.sleep(pause)
            try:
                if not written:
                    self.file.parent.mkdir(parents=True, exist_ok=True)
                    # surrogatepass: в имени файла бывают буквы старой кодировки
                    draft.write_text(text, encoding='utf-8', errors='surrogatepass')
                    written = True   # заново не пишем: антивирус проверял бы его снова
                os.replace(draft, self.file)
            except OSError as problem:
                error = problem
            else:
                self.unsaved = False
                return
        if not self.unsaved:
            logging.error('Настройки не сохранились: %s', error)
        self.unsaved = True

    def add(self, path):
        """Добавить файл или папку. Возвращает текст ошибки или пустую строку."""
        path = Path(path).absolute()
        folder = os.path.isdir(path)
        if folder:
            if problem := too_much(path):
                return problem
            if not has_files(path):
                return f'В папке «{path.name}» нечего показать'
        elif not os.path.isfile(path):
            return f'Файл «{path.name}» не найден'
        elif is_hidden(path):
            return f'«{path.name}» — скрытый или служебный файл, такие не добавляем'
        # «index» ни о чём не говорит, берём имя папки
        named = path.parent if path.stem.lower() == 'index' else path
        label = named.name if named.is_dir() else named.stem
        with self.lock:
            if any(site.path == str(path) for site in self.sites):
                return f'«{path.name}» уже в списке'
            site = Site(uuid.uuid4().hex[:8], str(path), label or str(path), folder)
            # «Отчёт» DOCX и «Отчёт» PDF и так различаются пометкой
            if any((other.label, other.type()) == (label, site.type())
                   for other in self.sites):
                site.label = f'{label} — {named.parent.name}'
            self.sites.append(site)
            self._save()
        return ''

    def rename(self, site_id, label):
        site = self.find(site_id)
        label = ' '.join(label.split())[:60]
        if site and label:
            with self.lock:
                site.label = label
                self._save()

    def remove(self, site_ids):
        """Убрать из списка. Сами файлы остаются на месте."""
        with self.lock:
            self.sites = [site for site in self.sites if site.id not in site_ids]
            self._save()

    def find(self, site_id):
        return next((site for site in self.sites if site.id == site_id), None)

    def set(self, **values):
        """Сохранить настройку: port или theme."""
        with self.lock:
            for name, value in values.items():
                setattr(self, name, value)
            self._save()

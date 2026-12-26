"""Список добавленных страниц и настройки. Всё хранится в одном JSON-файле."""
import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from folders import PAGES, has_pages


@dataclass
class Site:
    id: str       # часть адреса: /s/<id>/
    path: str     # HTML-файл или папка со страницами
    label: str    # подпись на вкладке

    def problem(self):
        """Что не так с файлом. Пустая строка — всё в порядке."""
        # окно спрашивает каждые 3 секунды, поэтому внутрь папки не заглядываем
        if not Path(self.path).exists():
            return 'Файл или папку перенесли или удалили'
        return ''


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
        self.sites = []
        self._load()

    def _load(self):
        try:
            data = json.loads(self.file.read_text(encoding='utf-8'))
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

    def _save(self):
        data = {
            'port': self.port,
            'theme': self.theme,
            'sites': [asdict(site) for site in self.sites],
        }
        self.file.parent.mkdir(parents=True, exist_ok=True)
        # сначала пишем рядом, потом подменяем: сбой посреди записи не испортит список
        draft = self.file.with_suffix('.tmp')
        text = json.dumps(data, ensure_ascii=False, indent=2)
        draft.write_text(text, encoding='utf-8')
        os.replace(draft, self.file)

    def add(self, path):
        """Добавить файл или папку. Возвращает текст ошибки или пустую строку."""
        path = Path(path).absolute()
        if path.is_dir():
            if problem := too_much(path):
                return problem
            if not has_pages(path):
                return f'В папке «{path.name}» нет HTML-страниц'
        elif not path.is_file():
            return f'Файл «{path.name}» не найден'
        elif path.suffix.lower() not in PAGES:
            return f'«{path.name}» — не HTML-файл'
        if path.is_dir():
            label = path.name
        elif path.stem == 'index':
            label = path.parent.name   # «index» ни о чём не говорит
        else:
            label = path.stem
        with self.lock:
            if any(site.path == str(path) for site in self.sites):
                return f'«{path.name}» уже в списке'
            site = Site(uuid.uuid4().hex[:8], str(path), label or str(path))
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

    def remove(self, site_id):
        """Убрать из списка. Сам файл остаётся на месте."""
        with self.lock:
            self.sites = [site for site in self.sites if site.id != site_id]
            self._save()

    def find(self, site_id):
        return next((site for site in self.sites if site.id == site_id), None)

    def set(self, **values):
        """Сохранить настройку: port или theme."""
        with self.lock:
            for name, value in values.items():
                setattr(self, name, value)
            self._save()

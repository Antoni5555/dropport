"""Запуск программы: окно, где добавляют файлы, и раздача для планшета."""
import json
import logging
import os

import segno
import webview
from webview.dom import DOMEventHandler

import system
from config import NAME, WEB
from folders import count
from server import Sharing
from sites import Store


UNKNOWN_PLACE = ('Не получилось узнать, где лежит то, что вы перетащили. '
                 'Добавьте это кнопкой.')


class WindowApi:
    """Что умеет окно. Доступно только его странице, с планшета сюда не попасть."""

    def __init__(self, store, sharing):
        # с подчёркиванием — чтобы страница окна не видела эти объекты
        self._store = store
        self._sharing = sharing
        self._drops = system.Drops()
        self._window = None

    def state(self):
        self._store.save_again()
        self._sharing.check()
        url = self._sharing.url
        sites = self._store.sites[::-1]
        # в папке могло появиться новое. Большую не ждём: досчитается к следующему разу
        self._store.reader.read([site.path for site in sites if site.is_folder()], .2)
        return {
            'name': NAME,
            'theme': self._store.theme,
            'url': url,
            'qr': segno.make(url).svg_data_uri(border=3) if url else '',
            'port': self._store.port,
            'problem': self._sharing.problem,
            'unsaved': self._store.unsaved,
            'sites': [self._row(site) for site in sites],
        }

    def _row(self, site):
        tree = self._store.reader.tree(site.path)
        return {
            'id': site.id, 'label': site.label, 'path': site.path,
            'folder': site.is_folder(), 'problem': site.problem(),
            'type': site.type(),
            'amount': None if tree is None else count(tree),   # страницы, документы
        }

    def add_files(self):
        return self._add(self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True))

    def add_folder(self):
        return self._add(self._window.create_file_dialog(webview.FileDialog.FOLDER))

    def rename(self, site_id, label):
        self._store.rename(site_id, label)

    def remove(self, site_ids):
        self._store.remove(site_ids)

    def set_theme(self, theme):
        self._store.set(theme=theme)

    def change_port(self):
        self._sharing.change_port()

    def _add(self, paths):
        """Добавить всё, что получится. Вернуть, сколько добавлено и что помешало."""
        # новые встают наверх, поэтому идём с конца: порядок пачки сохранится
        answers = [self._store.add(path) if path else UNKNOWN_PLACE
                   for path in reversed(paths or ())]
        problems = [answer for answer in reversed(answers) if answer]
        return {'added': len(answers) - len(problems), 'problems': problems}

    def _on_drop(self, event):
        result = self._add(self._drops.take(event) or [None])
        self._window.evaluate_js(f'act({json.dumps(result)})')

    def _on_loaded(self):
        self._drops.watch(self._window)
        self._window.dom.document.events.drop += DOMEventHandler(
            self._on_drop, prevent_default=True)

    def _show(self):
        if self._window and self._window.native:   # окно уже нарисовано
            system.show_window(self._window)


def main():
    store = Store(system.settings_folder() / 'settings.json')
    sharing = Sharing(store)
    api = WindowApi(store, sharing)
    if not system.is_first_copy(api._show):
        return
    system.start_log()
    if not system.has_webview2():
        system.offer_webview2()
        return
    system.set_window_class()
    awake = system.keep_awake()    # noqa: F841 — держим, пока окно открыто
    api._window = webview.create_window(
        NAME, (WEB / 'window' / 'index.html').as_uri(), js_api=api,
        width=980, height=680, min_size=(760, 560), text_select=True,
        background_color='#0b0b0c' if store.theme == 'dark' else '#f3f3f1')
    api._window.events.loaded += api._on_loaded
    webview.start(icon=system.window_icon(), localization={
        'linux.openFiles': 'Добавить файлы',
        'linux.openFolder': 'Добавить папку',
        'windows.fileFilter.allFiles': 'Все файлы',
    })
    sharing.stop()
    store.save_again()             # вдруг файл настроек был занят до последнего
    # Окно могли закрыть посреди запроса. Не ждём ответа, которого уже не будет:
    # зависшая программа не дала бы открыть себя снова. Список терять нечему:
    # он сохраняется сразу при каждом изменении.
    os._exit(0)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        logging.exception('Программа не запустилась')
        raise

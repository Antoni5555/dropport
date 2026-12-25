"""Запуск программы: окно, где добавляют страницы, и раздача для планшета."""
import json
import os

import segno
import webview
from webview.dom import DOMEventHandler

import system
from config import NAME, WEB
from server import Sharing
from sites import Store


class WindowApi:
    """Что умеет окно. Доступно только его странице, с планшета сюда не попасть."""

    def __init__(self, store, sharing):
        # с подчёркиванием — чтобы страница окна не видела эти объекты
        self._store = store
        self._sharing = sharing
        self._drops = system.Drops()
        self._window = None

    def state(self):
        self._sharing.check()
        url = self._sharing.url
        return {
            'name': NAME,
            'theme': self._store.theme,
            'url': url,
            'qr': segno.make(url).svg_data_uri(border=3) if url else '',
            'port': self._store.port,
            'problem': self._sharing.problem,
            'sites': [
                {'id': site.id, 'label': site.label, 'path': site.path,
                 'problem': site.problem()}
                for site in self._store.sites
            ],
        }

    def add_files(self):
        return self._add(self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True,
            file_types=('Страницы (*.html;*.htm)',)))

    def add_folder(self):
        return self._add(self._window.create_file_dialog(webview.FileDialog.FOLDER))

    def rename(self, site_id, label):
        self._store.rename(site_id, label)

    def remove(self, site_id):
        self._store.remove(site_id)

    def set_theme(self, theme):
        self._store.set(theme=theme)

    def change_port(self):
        self._sharing.change_port()

    def _add(self, paths):
        """Добавить всё, что получится. Вернуть, что не получилось, для показа."""
        problems = [self._store.add(path) for path in paths or []]
        return '\n'.join(filter(None, problems))

    def _on_drop(self, event):
        paths = self._drops.take(event)
        problems = self._add(paths) if paths else (
            'Не получилось узнать, где лежит файл. Добавьте его кнопкой.')
        self._window.evaluate_js(f'act({json.dumps(problems)})')

    def _on_loaded(self):
        self._drops.watch(self._window)
        self._window.dom.document.events.drop += DOMEventHandler(
            self._on_drop, prevent_default=True)

    def _show(self):
        if self._window:
            self._window.restore()


def main():
    store = Store(system.settings_folder() / 'settings.json')
    sharing = Sharing(store)
    api = WindowApi(store, sharing)
    if not system.is_first_copy(api._show):
        return
    system.set_window_class()
    awake = system.keep_awake()    # noqa: F841 — держим, пока окно открыто
    api._window = webview.create_window(
        NAME, (WEB / 'window' / 'index.html').as_uri(), js_api=api,
        width=980, height=680, min_size=(760, 560), text_select=True,
        background_color='#0b0b0c' if store.theme == 'dark' else '#f3f3f1')
    api._window.events.loaded += api._on_loaded
    webview.start(icon=str(WEB / 'common' / 'icon.svg'), localization={
        'linux.openFiles': 'Добавить страницы',
        'linux.openFolder': 'Добавить папку с сайтом',
    })
    sharing.stop()
    # Окно могли закрыть посреди запроса. Не ждём ответа, которого уже не будет:
    # зависшая программа не дала бы открыть себя снова. Список терять нечему:
    # он сохраняется сразу при каждом изменении.
    os._exit(0)


if __name__ == '__main__':
    main()

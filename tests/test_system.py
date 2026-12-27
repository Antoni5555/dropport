"""Различия Linux и Windows. Проверки Windows работают и на Linux: реестр поддельный."""
import contextlib
import sys
import threading
from types import SimpleNamespace

import pytest

import system


def test_second_copy_shows_the_first(monkeypatch):
    monkeypatch.setattr(system, 'APP_ID', 'dropport-test')   # не задеть настоящую
    shown = threading.Event()
    assert system.is_first_copy(shown.set)
    assert not system.is_first_copy(shown.set)
    assert shown.wait(5)


def test_icon_exists():
    assert system.ICON.is_file()


@pytest.mark.parametrize('svg', [True, False])
def test_window_opens_without_an_icon(monkeypatch, svg):
    """Linux: SVG читает отдельный пакет, а его может и не быть."""
    def read(path):
        if not svg:
            raise OSError(path)

    monkeypatch.setattr(system, 'WINDOWS', False)
    monkeypatch.setitem(sys.modules, 'gi.repository', SimpleNamespace(
        GLib=SimpleNamespace(Error=OSError),
        GdkPixbuf=SimpleNamespace(Pixbuf=SimpleNamespace(new_from_file=read))))
    assert system.window_icon() == (str(system.ICON) if svg else None)


@pytest.mark.parametrize('name, marks, hidden', [
    ('index.html', 0, False),
    ('.env', 0, True),
    ('Thumbs.db', 0x2, True),        # отметка «скрытый» в свойствах файла
    ('photo.jpg', 0x20, False),      # обычная отметка «архивный»
])
def test_hidden_files(monkeypatch, name, marks, hidden):
    monkeypatch.setattr(system, 'WINDOWS', True)
    info = SimpleNamespace(st_file_attributes=marks)
    assert system.is_hidden(SimpleNamespace(name=name, stat=lambda: info)) == hidden


@pytest.mark.parametrize('versions, installed', [
    ({}, False),
    ({'machine': '0.0.0.0'}, False),
    ({'machine': ''}, False),
    ({'machine': '143.0.3650.96'}, True),
    ({'user': '143.0.3650.96'}, True),
    ({'machine': '0.0.0.0', 'user': '143.0.3650.96'}, True),
])
def test_webview2_is_found(monkeypatch, versions, installed):
    def open_key(root, path):
        if root not in versions or not path.endswith('4C5}'):
            raise FileNotFoundError(path)
        return contextlib.nullcontext(versions[root])

    monkeypatch.setattr(system, 'WINDOWS', True)
    monkeypatch.setitem(sys.modules, 'winreg', SimpleNamespace(
        HKEY_LOCAL_MACHINE='machine', HKEY_CURRENT_USER='user',
        OpenKey=open_key, QueryValueEx=lambda key, name: (key, 1)))
    assert system.has_webview2() == installed


def test_dropped_paths_on_windows(monkeypatch):
    monkeypatch.setattr(system, 'WINDOWS', True)
    files = [{'name': 'a.html', 'pywebviewFullPath': r'C:\a.html'}, {'name': 'site'}]
    event = {'dataTransfer': {'files': files}}
    assert system.Drops().take(event) == [r'C:\a.html', None]

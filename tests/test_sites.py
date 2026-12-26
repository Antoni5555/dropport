"""Список страниц: добавление, подписи и сохранение между запусками."""
from pathlib import Path

import pytest

from sites import Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / 'settings' / 'settings.json')


def test_list_is_kept_between_runs(store, tmp_path):
    page = tmp_path / 'Гайд.html'
    page.write_text('')
    assert store.add(page) == ''
    store.rename(store.sites[0].id, '  Мой   гайд ')
    store.set(port=8701, theme='dark')
    again = Store(store.file)
    assert again.sites == store.sites
    assert (again.sites[0].label, again.port, again.theme) == ('Мой гайд', 8701, 'dark')


def test_labels(store, tmp_path):
    site = tmp_path / 'my.site'
    site.mkdir()
    (site / 'index.html').write_text('')
    (site / 'Глава 1.html').write_text('')
    store.add(site)
    store.add(site / 'index.html')
    store.add(site / 'Глава 1.html')
    folder = f'my.site — {tmp_path.name}'        # одинаковые подписи различаем папкой
    assert [item.label for item in store.sites] == ['my.site', folder, 'Глава 1']
    store.rename(store.sites[0].id, '   ')       # пустая подпись не нужна
    assert store.sites[0].label == 'my.site'


def test_what_cannot_be_added(store, tmp_path):
    (tmp_path / 'empty' / 'node_modules').mkdir(parents=True)
    (tmp_path / 'empty' / 'node_modules' / 'demo.html').write_text('')
    (tmp_path / 'notes.txt').write_text('')
    page = tmp_path / 'page.html'
    page.write_text('')
    assert store.add(tmp_path / 'empty') == 'В папке «empty» нет HTML-страниц'
    assert 'не HTML-файл' in store.add(tmp_path / 'notes.txt')
    assert 'не найден' in store.add(tmp_path / 'gone.html')
    assert store.add(page) == ''
    assert 'уже в списке' in store.add(page)
    assert len(store.sites) == 1


def test_remove_keeps_the_file(store, tmp_path):
    page = tmp_path / 'page.html'
    page.write_text('text')
    store.add(page)
    store.remove([store.sites[0].id])
    assert Store(store.file).sites == []
    assert page.read_text() == 'text'


def test_problem_is_reported(store, tmp_path):
    site = tmp_path / 'site'
    site.mkdir()
    index = site / 'index.html'
    index.write_text('')
    store.add(site)
    assert store.sites[0].problem() == ''
    index.unlink()
    assert store.sites[0].problem() == ''      # без страниц, но папка на месте
    site.rmdir()
    assert store.sites[0].problem() == 'Папку перенесли или удалили'
    page = tmp_path / 'page.html'
    page.write_text('')
    store.add(page)
    page.unlink()
    assert store.sites[1].problem() == 'Файл перенесли или удалили'


def test_folder_without_index(store, tmp_path):
    deep = tmp_path / 'all' / 'part' / 'one'
    deep.mkdir(parents=True)
    (deep / 'Page.HTML').write_text('')
    assert store.add(tmp_path / 'all') == ''


def test_too_much_cannot_be_added(store, tmp_path, monkeypatch):
    home = tmp_path / 'users' / 'me'
    home.mkdir(parents=True)
    (home / 'index.html').write_text('')
    monkeypatch.setattr(Path, 'home', lambda: home)
    for path in (home, home.parent):
        assert 'Домашнюю папку' in store.add(path)
    assert 'Диск целиком' in store.add(Path(home.anchor))
    assert store.sites == []
    (home / 'site').mkdir()
    (home / 'site' / 'index.html').write_text('')
    assert store.add(home / 'site') == ''


def test_old_settings_are_kept(store):
    store.file.parent.mkdir()
    old = ('{"port": 8700, "theme": "dark", "sites": [{"id": "50de82ba", '
           '"path": "/no/such/site", "label": "Старый сайт"}]}')
    store.file.write_text(old, encoding='utf-8')
    again = Store(store.file)
    assert (again.port, again.theme) == (8700, 'dark')
    assert again.sites[0].label == 'Старый сайт'


def test_broken_settings_do_not_stop_the_program(store, tmp_path):
    store.file.parent.mkdir()
    store.file.write_text('{"sites": [')
    assert Store(store.file).sites == []
    assert store.file.with_suffix('.broken').exists()   # испорченный файл не потерян

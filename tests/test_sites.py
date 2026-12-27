"""Список добавленного: добавление, подписи и сохранение между запусками."""
import json
import os
from pathlib import Path

import pytest

from sites import Site, Store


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
    (tmp_path / 'empty' / 'notes.txt').write_text('')
    page = tmp_path / 'page.html'
    page.write_text('')
    assert store.add(tmp_path / 'empty') == ('В папке «empty» нечего показать')
    for name in ('.env', '~$Отчёт.docx'):
        (tmp_path / name).write_text('')
        assert 'скрытый или служебный файл' in store.add(tmp_path / name)
    assert 'не найден' in store.add(tmp_path / 'gone.html')
    assert store.add(page) == ''
    assert 'уже в списке' in store.add(page)
    assert len(store.sites) == 1


def test_documents_are_told_apart(store, tmp_path):
    for name in ('Отчёт.docx', 'Отчёт.pdf', 'Отчёт.html', 'Makefile', 'copy/Отчёт.PDF'):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text('')
        assert store.add(path) == ''
    store.add(tmp_path / 'copy')
    assert [(site.label, site.type()) for site in store.sites] == [
        ('Отчёт', 'DOCX'), ('Отчёт', 'PDF'), ('Отчёт', ''), ('Makefile', 'ФАЙЛ'),
        ('Отчёт — copy', 'PDF'), ('copy', '')]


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
    document = tmp_path / 'Отчёт.docx'
    document.write_text('')
    store.add(document)
    document.unlink()
    for lost in (store.sites[2], Store(store.file).sites[2]):   # и после перезапуска
        assert lost.problem() == 'Файл перенесли или удалили'
        assert (lost.is_folder(), lost.type()) == (False, 'DOCX')


def test_no_access_is_not_a_crash(store, tmp_path):
    """Иначе одна такая запись не дала бы показать весь список."""
    page = tmp_path / 'closed' / 'page.html'
    page.parent.mkdir()
    page.write_text('')
    store.add(page)
    page.parent.chmod(0)
    try:
        if os.path.exists(page):
            pytest.skip('здесь доступ к папке так не закрыть')
        lost = store.sites[0]
        assert lost.problem() == 'Файл перенесли или удалили'
        assert (lost.is_folder(), lost.type()) == (False, '')
        assert 'не найден' in store.add(page)
        assert not Site(lost.id, lost.path, lost.label).folder    # запись старой версии
    finally:
        page.parent.chmod(0o755)
    assert store.sites[0].problem() == ''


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


def test_old_settings_are_kept(store, tmp_path):
    """Раньше про папку в файле не записывали: добавить можно было HTML или папку."""
    (tmp_path / 'my.site').mkdir()
    (tmp_path / 'page.html').write_text('')
    paths = [tmp_path / 'my.site', tmp_path / 'page.html', '/no/such/v2.0', '/no/a.HTM']
    old = {'port': 8700, 'theme': 'dark', 'sites': [
        {'id': f'50de82b{number}', 'path': str(path), 'label': f'Запись {number}'}
        for number, path in enumerate(paths)]}
    store.file.parent.mkdir()
    store.file.write_text(json.dumps(old), encoding='utf-8')
    again = Store(store.file)
    assert (again.port, again.theme) == (8700, 'dark')
    kept = [{'id': site.id, 'path': site.path, 'label': site.label}
            for site in again.sites]
    assert kept == old['sites']
    assert [site.is_folder() for site in again.sites] == [True, False, True, False]
    again.set(theme='light')                     # записали заново — ничего не пропало
    assert Store(store.file).sites == again.sites


def test_broken_settings_do_not_stop_the_program(store, tmp_path):
    store.file.parent.mkdir()
    store.file.write_text('{"sites": [')
    assert Store(store.file).sites == []
    assert store.file.with_suffix('.broken').exists()   # испорченный файл не потерян

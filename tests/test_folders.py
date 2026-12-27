"""Что попадает в список из папки."""
import os
import time

import pytest

import folders
import system


@pytest.fixture
def folder(tmp_path):
    for name in ('page.html', '.hidden.html', 'photo.jpg', 'site/a/b/deep.html',
                 'images/1.png', 'node_modules/lib/demo.html', 'venv/doc.html',
                 '__pycache__/x.html', '.git/x.html', 'docs/Отчёт.docx',
                 'docs/~$Отчёт.docx', 'docs/.~lock.Отчёт.docx#', 'docs/notes.txt',
                 'docs/key.key', 'docs/data.csv', 'docs/app.py', 'docs/all.zip'):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('')
    (tmp_path / 'папка.html').mkdir()          # имя как у страницы, но это папка
    return tmp_path


@pytest.fixture
def looked(monkeypatch):
    """Какие папки читали с диска."""
    looked = []
    scandir = os.scandir
    monkeypatch.setattr(folders.os, 'scandir',
                        lambda path: looked.append(path) or scandir(path))
    return looked


def make_old(folder):
    """Папку меняли давно: только что изменённую читаем каждый раз."""
    hour_ago = time.time() - 3600
    for path in (folder, *folder.rglob('*')):
        os.utime(path, (hour_ago, hour_ago))


def tree(reader, folder):
    reader.read([str(folder)], 5)
    return reader.tree(str(folder))


def test_only_pages_documents_and_folders_with_them(folder):
    items = tree(folders.Reader(), folder)
    deep = {'name': 'b', 'items': [{'name': 'deep.html'}]}
    assert items == [{'name': 'page.html'},
                     {'name': 'docs', 'items': [{'name': 'Отчёт.docx'}]},
                     {'name': 'site', 'items': [{'name': 'a', 'items': [deep]}]}]
    assert folders.count(items) == (2, 1)      # две страницы, один документ
    assert tree(folders.Reader(), folder / 'images') == []


def test_only_changed_folders_are_read_again(folder, looked):
    make_old(folder)
    looked.clear()
    reader = folders.Reader()
    before = tree(reader, folder)
    # кроме скрытого и служебного: сама папка, site, a, b, docs, images, папка.html
    assert len(looked) == 7
    looked.clear()
    assert tree(reader, folder) == before and looked == []
    (folder / 'site' / 'a' / 'new.html').write_text('')
    assert folders.count(tree(reader, folder)) == (3, 1)
    assert looked == [str(folder / 'site' / 'a')]


def test_folder_changed_right_now_is_not_trusted(folder, looked):
    # у некоторых дисков время с точностью до двух секунд: второе изменение
    # подряд по нему не заметить
    reader = folders.Reader()
    tree(reader, folder)
    changed = folder.stat().st_mtime_ns
    (folder / 'second.html').write_text('')
    os.utime(folder, ns=(changed, changed))
    assert {'name': 'second.html'} in tree(reader, folder)


def test_search_stops_at_the_first_file(folder, looked):
    assert folders.has_files(folder)
    assert looked == [folder]                  # страница наверху, глубже не пошли
    assert folders.has_files(folder / 'docs')  # хватает и документа
    assert not folders.has_files(folder / 'images')


def test_links_are_not_followed(folder):
    try:
        os.symlink(folder, folder / 'images' / 'loop')
        os.symlink(folder / 'page.html', folder / 'images' / 'link.html')
    except OSError:
        pytest.skip('здесь нельзя создать символическую ссылку')
    assert not folders.has_files(folder / 'images')
    assert tree(folders.Reader(), folder / 'images') == []


def test_broken_links_do_not_hide_the_folder(folder, monkeypatch):
    try:
        os.symlink(folder / 'gone.html', folder / 'broken.html')
        os.symlink(folder / 'loop', folder / 'loop')
    except OSError:
        pytest.skip('здесь нельзя создать символическую ссылку')
    # как на Windows: скрыт файл или нет, видно только по его свойствам,
    # а у сломанной ссылки их не спросить
    monkeypatch.setattr(folders, 'is_hidden',
                        lambda entry: system.is_hidden(entry) or not entry.stat())
    assert folders.has_files(folder)
    assert folders.count(tree(folders.Reader(), folder)) == (2, 1)


def test_one_bad_file_does_not_hide_the_rest(folder, monkeypatch):
    def is_hidden(entry):
        if entry.name == 'page.html':
            raise PermissionError(entry.path)
        return system.is_hidden(entry)

    monkeypatch.setattr(folders, 'is_hidden', is_hidden)
    assert folders.has_files(folder)
    names = [item['name'] for item in tree(folders.Reader(), folder)]
    assert names == ['docs', 'site']


def test_folder_that_did_not_open_is_read_again(folder, monkeypatch):
    make_old(folder)                           # время папки потом не изменится
    reader = folders.Reader()

    def closed(path):
        raise PermissionError(path)

    with monkeypatch.context() as patch:
        patch.setattr(folders.os, 'scandir', closed)
        assert tree(reader, folder) == []
        assert not folders.has_files(folder)
    assert folders.count(tree(reader, folder)) == (2, 1)


def test_missing_folder_is_empty(folder):
    assert tree(folders.Reader(), folder / 'gone') == []

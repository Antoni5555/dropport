"""Что попадает в список страниц из папки."""
import os

import pytest

import folders


@pytest.fixture
def folder(tmp_path):
    for name in ('page.html', '.hidden.html', 'photo.jpg', 'site/a/b/deep.html',
                 'images/1.png', 'node_modules/lib/demo.html', 'venv/doc.html',
                 '__pycache__/x.html', '.git/x.html'):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('')
    (tmp_path / 'папка.html').mkdir()          # имя как у страницы, но это папка
    return tmp_path


def test_only_pages_and_folders_with_pages(folder):
    assert [item['name'] for item in folders.contents(folder)] == ['page.html', 'site']
    assert folders.contents(folder / 'images') == []


def test_search_stops_at_the_first_page(folder, monkeypatch):
    looked = []
    scandir = os.scandir
    monkeypatch.setattr(folders.os, 'scandir',
                        lambda path: looked.append(path) or scandir(path))
    assert folders.has_pages(folder)
    assert looked == [folder]                  # страница наверху, глубже не пошли
    assert not folders.has_pages(folder / 'images')


def test_links_are_not_followed(folder):
    try:
        os.symlink(folder, folder / 'images' / 'loop')
        os.symlink(folder / 'page.html', folder / 'images' / 'link.html')
    except OSError:
        pytest.skip('здесь нельзя создать символическую ссылку')
    assert not folders.has_pages(folder / 'images')


def test_missing_folder_is_empty(folder):
    assert folders.contents(folder / 'gone') == []


def test_order_is_natural():
    names = ['10. Б.html', '2. А.html', 'б.html', 'А.html', '1.html']
    assert sorted(names, key=folders.natural) == [
        '1.html', '2. А.html', '10. Б.html', 'А.html', 'б.html']

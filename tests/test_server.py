"""Раздача: нужное открывается, лишнее не отдаётся."""
import json
import os
import socket
import subprocess
import threading
from http.client import HTTPConnection
from urllib.parse import quote

import pytest

import server
import system
from config import NAME
from server import Sharing, TabletServer
from sites import Store


@pytest.fixture
def folder(tmp_path):
    """Папка с сайтом, а рядом с ней — то, что отдавать нельзя."""
    site = tmp_path / 'site'
    (site / 'css').mkdir(parents=True)
    (site / 'docs').mkdir()
    (site / 'empty').mkdir()
    (site / '.git').mkdir()
    (site / 'index.html').write_text('<h1>Сайт</h1>', encoding='utf-8')
    (site / 'css' / 'style.css').write_text('body{}')
    (site / 'docs' / 'index.html').write_text('docs')
    (site / 'video.mp4').write_bytes(bytes(range(100)))
    (site / '.env').write_text('SECRET')
    (site / '.git' / 'config').write_text('SECRET')
    (tmp_path / 'secret.txt').write_text('SECRET')
    return site


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / 'settings' / 'settings.json')


@pytest.fixture
def get(store):
    """Запрос к настоящему серверу. Возвращает ответ, тело лежит в .body"""
    tablet = TabletServer('127.0.0.1', 0, store)
    threading.Thread(target=tablet.serve_forever, args=[.01], daemon=True).start()

    def request(url, method='GET', **headers):
        connection = HTTPConnection(tablet.host, timeout=5)
        headers = {name.replace('_', '-'): value for name, value in headers.items()}
        connection.request(method, url, headers=headers)
        answer = connection.getresponse()
        answer.body = answer.read()
        connection.close()
        return answer

    request.host = tablet.host
    yield request
    tablet.shutdown()
    tablet.server_close()


def add(store, path):
    assert store.add(path) == ''
    return f'/s/{store.sites[-1].id}'


def test_home_page_and_list(get, store, folder):
    add(store, folder)
    assert NAME in get('/').body.decode()
    [site] = json.loads(get('/_/list').body)
    # пути на диске планшет не видит
    assert site == {'id': store.sites[0].id, 'label': 'site', 'folder': True}


def test_folder_opens_with_its_files(get, store, folder):
    base = add(store, folder)
    page = get(f'{base}/')
    assert page.status == 200
    assert page.headers['Content-Type'] == 'text/html; charset=utf-8'
    assert 'Сайт' in page.body.decode()
    style = get(f'{base}/css/style.css?v=2')
    assert style.headers['Content-Type'] == 'text/css; charset=utf-8'
    assert get(f'{base}/docs/').body == b'docs'


def test_folder_address_gets_slash(get, store, folder):
    base = add(store, folder)
    assert get(base).headers['Location'] == f'{base}/'
    assert get(f'{base}/docs?a=1').headers['Location'] == f'{base}/docs/?a=1'


@pytest.mark.parametrize('url', [
    '/.env', '/.git/config', '/%2eenv', '/css/../.env', '/css/%2e%2e/.env',
    '/../secret.txt', '/%2e%2e/secret.txt', '/..%2fsecret.txt', '/..%5csecret.txt',
    '//etc/passwd', '/%2fetc/passwd', '/empty/', '/no.html', '/%00', '/' + 'a' * 5000,
    '/C:/Windows/win.ini', '/C:%5cWindows%5cwin.ini', '/%5c%5cserver%5cshare', '/NUL',
])
def test_forbidden_paths(get, store, folder, url):
    answer = get(add(store, folder) + url)
    assert answer.status == 404
    assert b'SECRET' not in answer.body


def test_links_do_not_lead_outside(get, store, folder):
    try:
        os.symlink(folder.parent / 'secret.txt', folder / 'link.txt')
        os.symlink(folder.parent, folder / 'up')
        os.symlink(folder / '.env', folder / 'env.txt')
        os.symlink(folder / 'loop', folder / 'loop')
    except OSError:
        pytest.skip('здесь нельзя создать символическую ссылку')
    base = add(store, folder)
    for url in ('/link.txt', '/up/secret.txt', '/env.txt', '/loop'):
        assert get(base + url).status == 404


@pytest.mark.parametrize('name', [
    'app.py', 'db.sqlite3', 'dump.sql', 'backup.zip', 'server.log', 'README.md',
    'notes.txt', 'run.sh', 'key.pem', 'style.css.map', 'Makefile', 'id_rsa',
    'page.html.bak', 'config.yml', 'app.PY',
])
def test_only_parts_of_pages_are_served(get, store, folder, name):
    (folder / name).write_text('SECRET')
    (folder / 'docs' / name).write_text('SECRET')
    base = add(store, folder)                # есть index.html, но правило то же
    for url in (f'{base}/{name}', f'{base}/docs/{name}'):
        answer = get(url)
        assert answer.status == 404
        assert b'SECRET' not in answer.body


@pytest.mark.parametrize('name, kind', [
    ('a.JPG', 'image/jpeg'), ('a.woff2', 'font/woff2'), ('a.mp3', 'audio/mpeg'),
    ('a.vtt', 'text/vtt; charset=utf-8'), ('a.wasm', 'application/wasm'),
    ('a.js', 'text/javascript; charset=utf-8'), ('a.pdf', 'application/pdf'),
    ('a.json', 'application/json; charset=utf-8'), ('a.webp', 'image/webp'),
])
def test_types_of_files(get, store, folder, name, kind):
    (folder / name).write_text('x')
    answer = get(f'{add(store, folder)}/{name}')
    assert (answer.status, answer.headers['Content-Type']) == (200, kind)


def test_folder_level_by_level(get, store, folder):
    (folder / 'docs' / 'deep').mkdir()
    (folder / 'docs' / 'deep' / 'a.html').write_text('')
    (folder / 'Глава 10.html').write_text('')
    (folder / 'Глава 2.htm').write_text('')
    base = add(store, folder).replace('/s/', '/_/folder/')
    level = json.loads(get(f'{base}/').body)
    assert [(item['label'], item['folder']) for item in level] == [
        ('index', False), ('Глава 2', False), ('Глава 10', False), ('docs', True)]
    level = json.loads(get(f'{base}/docs/').body)
    assert [item['name'] for item in level] == ['index.html', 'deep']
    (folder / 'docs' / 'new.html').write_text('')     # заново добавлять папку не надо
    assert 'new.html' in get(f'{base}/docs/').body.decode()


@pytest.mark.parametrize('url', [
    '/no/', '/../', '/%2e%2e/', '/.git/', '/index.html', '//etc/',
])
def test_folder_outside_is_not_listed(get, store, folder, url):
    base = add(store, folder).replace('/s/', '/_/folder/')
    assert get(base + url).status == 404
    assert get('/_/folder/nope/').status == 404


def test_single_file_is_not_a_folder(get, store, folder):
    base = add(store, folder / 'index.html').replace('/s/', '/_/folder/')
    assert get(f'{base}/').status == 404


@pytest.mark.skipif(not system.WINDOWS, reason='такая отметка есть только на Windows')
def test_files_marked_hidden(get, store, folder):
    base = add(store, folder)
    assert get(f'{base}/docs/').status == 200
    subprocess.run(['attrib', '+h', str(folder / 'docs')], check=True)
    assert get(f'{base}/docs/').status == 404


def test_single_file_hides_its_neighbours(get, store, tmp_path):
    page = tmp_path / 'Мой гайд.html'
    page.write_text('guide')
    (tmp_path / 'other.html').write_text('SECRET')
    base = add(store, page)
    assert get(f'{base}/').body == b'guide'
    assert get(f'{base}/{quote(page.name)}').body == b'guide'
    assert get(f'{base}/other.html').status == 404
    assert get(f'{base}/settings/settings.json').status == 404


def test_nothing_else_is_visible(get, store, folder):
    add(store, folder)
    for url in ('/etc/passwd', '/main.py', '/_/../main.py', '/s/', '/s/nope/',
                '/_/window/window.js', '/_/common/../window/window.js'):
        assert get(url).status == 404, url


def test_only_viewing(get, store, folder):
    base = add(store, folder)
    for method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        assert get(f'{base}/index.html', method).status == 501
    head = get(f'{base}/index.html', 'HEAD')
    assert head.status == 200 and head.body == b''
    assert (folder / 'index.html').exists()


def test_foreign_host_is_refused(get, store, folder):
    base = add(store, folder)
    assert get(f'{base}/', Host='evil.example').status == 403


def test_paths_from_root(get, store, folder):
    base = add(store, folder)
    page = f'http://{get.host}{base}/index.html'
    answer = get('/css/style.css?v=1', Referer=page)
    assert answer.status == 302
    assert answer.headers['Location'] == f'{base}/css/style.css?v=1'
    assert get('/', Referer=page).headers['Location'] == f'{base}/'
    assert get('/css/style.css').status == 404
    assert get('/css/style.css', Referer=f'http://evil.example{base}/').status == 404


def test_paths_from_root_of_a_nested_site(get, store, tmp_path):
    site = tmp_path / 'all' / 'мой сайт'
    (site / 'css').mkdir(parents=True)
    (site / 'blog').mkdir()
    for name in ('index.html', 'css/style.css', 'blog/index.html'):
        (site / name).write_text('')
    base = add(store, tmp_path / 'all')
    nested = f'{base}/{quote(site.name)}'
    for page in ('/', '/index.html', '/blog/', '/blog/index.html'):
        referer = f'http://{get.host}{nested}{page}'
        answer = get('/css/style.css?v=1', Referer=referer)
        assert answer.headers['Location'] == f'{nested}/css/style.css?v=1'
        assert get('/', Referer=referer).headers['Location'] == f'{nested}/'
        # нет нигде — обычный ответ «нет файла», а не круг из перенаправлений
        lost = get('/no.css', Referer=referer).headers['Location']
        assert lost == f'{base}/no.css' and get(lost).status == 404


def test_edited_file_is_fresh(get, store, folder):
    base = add(store, folder)
    get(f'{base}/')
    (folder / 'index.html').write_text('new')
    answer = get(f'{base}/')
    assert answer.body == b'new'
    assert answer.headers['Cache-Control'] == 'no-cache'


@pytest.mark.parametrize('asked, status, body', [
    ('bytes=0-1', 206, bytes([0, 1])),
    ('bytes=98-', 206, bytes([98, 99])),
    ('bytes=-3', 206, bytes([97, 98, 99])),
    ('bytes=90-500', 206, bytes(range(90, 100))),
    ('bytes=100-', 416, b''),
    ('чепуха'.encode().decode('latin-1'), 200, bytes(range(100))),
])
def test_video_by_pieces(get, store, folder, asked, status, body):
    answer = get(add(store, folder) + '/video.mp4', Range=asked)
    assert (answer.status, answer.body) == (status, body)


def test_missing_and_removed(get, store, folder):
    base = add(store, folder)
    folder.rename(folder.parent / 'moved')
    answer = get(f'{base}/')
    assert answer.status == 404 and 'перенесли' in answer.body.decode()
    store.remove(store.sites[0].id)
    assert get(f'{base}/').status == 404


def test_port_is_kept(store, monkeypatch):
    monkeypatch.setattr(server.system, 'home_address', lambda: '127.0.0.1')
    sharing = Sharing(store)
    sharing.check()
    port = store.port
    assert sharing.url == f'http://127.0.0.1:{port}/'
    sharing.stop()
    with socket.socket() as other:             # порт заняла другая программа
        other.bind(('127.0.0.1', port))
        other.listen()
        again = Sharing(Store(store.file))
        again.check()
        assert (again.problem, again.url) == ('port', '')
        again.change_port()                    # номер меняется только по просьбе
        assert again.url and again.store.port != port
        again.stop()


def test_network_lost_and_found(store, monkeypatch):
    address = None
    monkeypatch.setattr(server.system, 'home_address', lambda: address)
    sharing = Sharing(store)
    sharing.check()
    assert (sharing.problem, sharing.url) == ('network', '')
    address = '127.0.0.1'
    sharing.check()
    assert sharing.problem == '' and sharing.url
    sharing.stop()

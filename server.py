"""Раздача для планшета: главная со списком, добавленные страницы и документы.

Только просмотр. Добавить, убрать или изменить что-то отсюда нельзя.

Адреса:
    /                  главная
    /_/tree            все добавленные файлы и папки, одним деревом
    /_/common/…        свои стили и шрифты, /_/tablet/… — скрипты главной
    /s/<id>/…          добавленный файл или папка, ?download — скачать
"""
import codecs
import html
import json
import logging
import re
import socketserver
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit

import system
from config import FIRST_PORT, NAME, WEB
from folders import DOCUMENTS

# Что отдаём из папки: документы и то, из чего состоят страницы. Файлы других типов —
# никогда: рядом могут лежать код, базы, архивы и журналы, а папку видно всему Wi-Fi.
TYPES = {
    **DOCUMENTS,
    # страницы, стили, скрипты, данные
    '.html': 'text/html; charset=utf-8',
    '.htm': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.mjs': 'text/javascript; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.webmanifest': 'application/manifest+json',
    '.wasm': 'application/wasm',
    # картинки и трёхмерные модели
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.apng': 'image/apng',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.avif': 'image/avif',
    '.bmp': 'image/bmp',
    '.ico': 'image/x-icon',
    '.glb': 'model/gltf-binary',
    '.gltf': 'model/gltf+json',
    # шрифты
    '.woff2': 'font/woff2',
    '.woff': 'font/woff',
    '.ttf': 'font/ttf',
    '.otf': 'font/otf',
    # видео, звук, субтитры
    '.mp4': 'video/mp4',
    '.m4v': 'video/mp4',
    '.mov': 'video/quicktime',
    '.webm': 'video/webm',
    '.ogv': 'video/ogg',
    '.mp3': 'audio/mpeg',
    '.m4a': 'audio/mp4',
    '.aac': 'audio/aac',
    '.wav': 'audio/wav',
    '.flac': 'audio/flac',
    '.ogg': 'audio/ogg',
    '.oga': 'audio/ogg',
    '.opus': 'audio/ogg',
    '.weba': 'audio/webm',
    '.vtt': 'text/vtt; charset=utf-8',
    '.srt': 'text/plain; charset=utf-8',
}
# Что ещё можно открыть, если файл добавили отдельно. Остальное браузер скачает
TEXT = 'text/plain'
SINGLE = {
    '.txt': TEXT, '.md': TEXT, '.csv': TEXT,
    '.key': 'application/vnd.apple.keynote',
}
UNKNOWN = 'application/octet-stream'


def find_file(folder, relative):
    """Путь внутри папки или None, если такое отдавать нельзя."""
    parts = [part for part in re.split(r'[\\/]', relative) if part]
    if any(part.startswith('.') for part in parts):
        return None                          # .env, .git, «..»
    try:
        folder = Path(folder).resolve()
        path = folder.joinpath(*parts).resolve()
        inside = path.relative_to(folder)    # ошибка, если ссылка увела наружу
        # сам файл и все папки над ним, кроме корневой: ссылка могла привести
        # к скрытому, а на Windows скрытое не обязано начинаться с точки
        way = [path, *path.parents][:len(inside.parts)]
        if not path.exists() or any(system.is_hidden(step) for step in way):
            return None
    except (OSError, ValueError, RuntimeError):
        return None
    return path


def charset(file):
    """Кодировка текста. Блокнот Windows мог сохранить и не в UTF-8."""
    if file.read(2) in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return 'utf-16'
    file.seek(0)
    decoder = codecs.getincrementaldecoder('utf-8')()
    try:
        while piece := file.read(1 << 20):
            decoder.decode(piece)
    except UnicodeDecodeError:
        return 'windows-1251'
    return 'utf-8'


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 60    # планшет уснул — не держать его соединение вечно

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.headers.get('Host') != self.server.host:
            # чужой сайт подставил наш адрес под своё имя, чтобы читать страницы
            self.send_page(403, 'Откройте адрес из окна программы')
            return
        url = unquote(urlsplit(self.path).path)
        if site_url := re.fullmatch(r'/s/(\w+)(/.*)?', url, re.DOTALL):
            if site := self.server.store.find(site_url[1]):
                self.send_site(site, site_url[2])
                return
        if own_url := re.fullmatch(r'/_/((?:common|tablet)/.+)', url):
            self.send_file(find_file(WEB, own_url[1]))
        elif url == '/_/tree':
            self.send_tree()
        elif self.redirect_to_referer(url):
            pass
        elif url == '/':
            page = (WEB / 'tablet' / 'index.html').read_text(encoding='utf-8')
            page = page.replace('{{name}}', html.escape(NAME))
            self.send_text(200, page, 'text/html')
        else:
            self.send_page(404, 'Такой страницы нет')

    def redirect_to_referer(self, url):
        """Страница просит «/css/style.css» и думает, что она одна на сервере.

        Отправляем браузер в добавленную папку: /s/<id>/css/style.css. Если там такого
        нет, спускаемся к странице: сайт мог лежать глубже, в /s/<id>/мой-сайт/.
        """
        referer = urlsplit(self.headers.get('Referer', ''))
        page = re.match(r'/s/(\w+)(/.*)', unquote(referer.path), re.DOTALL)
        site = page and self.server.store.find(page[1])
        if not site or referer.netloc != self.server.host:
            return False
        wanted = 'index.html' if url == '/' else url.lstrip('/')
        # «x» нужен адресам папок: у «/blog/x» папка — «/blog», а не корень
        folders = [str(folder).rstrip('/')
                   for folder in reversed(PurePosixPath(page[2] + 'x').parents)]
        found = (folder for folder in folders
                 if find_file(site.path, f'{folder}/{wanted}'))
        folder = next(found, '')             # нет нигде — ответим «нет файла»
        self.redirect(f'/s/{site.id}{quote(folder)}{self.path}')
        return True

    def send_site(self, site, relative):
        if relative is None:                 # /s/<id> без косой черты
            self.redirect(f'/s/{site.id}/')
            return
        root = Path(site.path)
        if not root.exists():
            self.send_page(404, 'Файл перенесли или удалили')
            return
        if root.is_file():                   # один файл: соседние не отдаём
            only = relative in ('/', f'/{root.name}')
            self.send_file(root if only else None, single=True)
            return
        path = find_file(root, relative)
        if path and path.is_dir():
            if not relative.endswith('/'):   # иначе собьются пути внутри страницы
                address, _, query = self.path.partition('?')
                self.redirect(f'{address}/' + (f'?{query}' if query else ''))
                return
            path = find_file(root, relative + 'index.html')
        self.send_file(path)

    def send_tree(self):
        """Имена страниц и папок, новые первыми. Полных путей на диске здесь нет."""
        store = self.server.store
        sites = [site for site in reversed(store.sites) if not site.problem()]
        folders = [site.path for site in sites if site.is_folder()]
        store.reader.read(folders)
        tree = []
        for site in sites:
            item = {'id': site.id, 'label': site.label}
            if site.path in folders:
                item['items'] = store.reader.tree(site.path)   # None — ещё читаем
                if item['items'] == []:
                    continue                 # показывать в папке больше нечего
            elif site.type():                # документ: тип и имя для «Скачать»
                item['name'] = Path(site.path).name
            tree.append(item)
        self.send_text(200, json.dumps(tree, ensure_ascii=False), 'application/json')

    def send_page(self, status, message):
        self.send_text(status, (
            '<!DOCTYPE html><html lang="ru"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width">'
            '<link rel="stylesheet" href="/_/common/base.css">'
            f'<title>{message}</title><p class="message">{message}</p></html>'
        ), 'text/html')

    def send_text(self, status, text, kind):
        body = text.encode(errors='replace')   # имя файла бывает в старой кодировке
        self.send_response(status)
        self.send_header('Content-Type', f'{kind}; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def redirect(self, address):
        self.send_response(302)
        self.send_header('Location', address)
        self.send_header('Content-Length', '0')
        # у другой страницы тот же «/css/style.css» ведёт в другую папку
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

    def send_file(self, path, single=False):
        """single — файл добавили отдельно, тогда отдаём любой тип."""
        suffix = path.suffix.lower() if path else ''
        kind = TYPES.get(suffix) or single and SINGLE.get(suffix, UNKNOWN)
        try:
            file = path.open('rb') if path and kind and path.is_file() else None
        except OSError:
            file = None                      # нет прав или файл только что убрали
        if file is None:
            self.send_page(404, 'Такого файла нет')
            return
        with file:
            if kind == TEXT:
                kind = f'{TEXT}; charset={charset(file)}'
            download = kind == UNKNOWN or urlsplit(self.path).query == 'download'
            self.send_opened(file, kind, path.name if download else '')

    def send_opened(self, file, kind, save_as):
        size = file.seek(0, 2)
        start, end, status = 0, size - 1, 200
        # Safari не играет видео, если сервер не отдаёт его кусками (Range)
        match = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
        if match and any(match.groups()):
            first, last = match.groups()
            if first:
                start, end = int(first), min(int(last or end), end)
            else:
                start = max(0, size - int(last))
            if start > end:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('X-Content-Type-Options', 'nosniff')   # тип не угадывать
        self.send_header('Accept-Ranges', 'bytes')
        if save_as:                          # русские буквы в заголовке — только так
            name = quote(save_as, safe='', errors='replace')
            self.send_header('Content-Disposition',
                             f"attachment; filename*=UTF-8''{name}")
        # браузер не показывает старую копию: правка видна после обновления
        self.send_header('Cache-Control', 'no-cache')
        if status == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        if self.command == 'HEAD':
            return
        file.seek(start)
        left = end - start + 1
        try:
            while left and (chunk := file.read(min(left, 1 << 18))):
                self.wfile.write(chunk)
                left -= len(chunk)
        except ConnectionError:
            left = 1            # планшет перемотал видео или закрыл страницу
        if left:                # отдали не всё, соединение уже не продолжить
            self.close_connection = True

    def log_message(self, *args):
        pass                    # терминала у программы нет, писать некуда


class TabletServer(ThreadingHTTPServer):
    # На Windows этот флаг позволил бы занять порт, где уже работает другая программа
    allow_reuse_address = not system.WINDOWS

    def __init__(self, address, port, store):
        super().__init__((address, port), Handler)
        self.store = store
        self.host = f'{address}:{self.server_address[1]}'

    def handle_error(self, *args):
        # обрыв связи с планшетом — обычное дело, остальное пишем в журнал
        if not isinstance(sys.exc_info()[1], ConnectionError):
            logging.exception('Ошибка при ответе планшету')

    # обычный HTTPServer ищет имя компьютера в сети и без интернета может зависнуть
    server_bind = socketserver.TCPServer.server_bind


class Sharing:
    """Включает раздачу и следит, чтобы адрес оставался верным."""

    def __init__(self, store):
        self.store = store
        self.server = None
        self.problem = ''       # network — нет сети, port — порт занят
        self.lock = threading.Lock()

    @property
    def url(self):
        return f'http://{self.server.host}/' if self.server else ''

    def check(self):
        """Окно вызывает это каждые несколько секунд: Wi-Fi мог смениться."""
        with self.lock:
            address = system.home_address()
            if self.server and self.server.server_address[0] == address:
                return
            self._stop()
            if address is None:
                self.problem = 'network'
            elif self.store.port:
                self._start(address, [self.store.port])
            else:
                self._start(address, range(FIRST_PORT, FIRST_PORT + 50))

    def change_port(self):
        """Только по просьбе человека: с портом планшет теряет память страниц."""
        with self.lock:
            self.store.set(port=None)
        self.check()

    def stop(self):
        with self.lock:
            self._stop()

    def _start(self, address, ports):
        for port in ports:
            try:
                self.server = TabletServer(address, port, self.store)
            except OSError:
                continue        # порт занят
            self.problem = ''
            if self.store.port != port:
                self.store.set(port=port)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            return
        self.problem = 'port'

    def _stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

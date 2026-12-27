"""Проверка установленной программы: окно открылось, планшет получил бы файл.

    python installers/check.py команда, которой запускается программа

Для сборки на GitHub. Настройки берутся временные, свои не пострадают. Но если
программа уже открыта, вторая копия не запустится, и проверка не пройдёт.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import system  # noqa: E402
from config import APP_ID, NAME  # noqa: E402

SECONDS = 90
TEXT = 'Проверка связи'


def check(settings, program):
    """Раздачу включает само окно, поэтому ответ значит, что работает и оно."""
    end = time.monotonic() + SECONDS
    while time.monotonic() < end:
        time.sleep(1)
        if program.poll() is not None:
            return f'программа закрылась, код {program.returncode}'
        port = json.loads(settings.read_text(encoding='utf-8'))['port']
        if not port:
            continue
        address = f'http://{system.home_address()}:{port}'
        with urlopen(f'{address}/', timeout=10) as home:
            if NAME not in home.read().decode():
                return 'главная страница не похожа на нашу'
        with urlopen(f'{address}/s/check/', timeout=10) as page:
            if TEXT not in page.read().decode():
                return 'файл открылся, но в нём не то'
        return ''
    return f'за {SECONDS} секунд окно не включило раздачу'


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        page = Path(temp) / 'page.html'
        page.write_text(f'<meta charset="utf-8">{TEXT}', encoding='utf-8')
        settings = Path(temp) / APP_ID / 'settings.json'
        settings.parent.mkdir()
        settings.write_text(json.dumps({'port': None, 'theme': '', 'sites': [
            {'id': 'check', 'path': str(page), 'label': 'Проверка', 'folder': False},
        ]}), encoding='utf-8')

        place = 'APPDATA' if system.WINDOWS else 'XDG_CONFIG_HOME'
        start = time.monotonic()
        program = subprocess.Popen(sys.argv[1:], env={**os.environ, place: temp})
        try:
            problem = check(settings, program)
            seconds = time.monotonic() - start
        finally:
            program.kill()
            program.wait()
        if problem:
            log = settings.with_name(f'{APP_ID}.log')
            print(log.read_text(encoding='utf-8') if log.exists() else 'Журнала нет')
            sys.exit(f'НЕ РАБОТАЕТ: {problem}')
    print(f'РАБОТАЕТ: {NAME} открыл окно и отдал файл за {seconds:.0f} с')


if __name__ == '__main__':
    main()

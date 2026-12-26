"""Сборка программы в один файл. На Windows запускается из build_windows.bat.

Всё временное лежит в папке build, готовая программа — в папке dist.
Всё, что печатается на экран, попадает и в журнал build-log.txt.
"""
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config import NAME  # noqa: E402

WINDOWS = sys.platform == 'win32'
LOG = ROOT / 'build-log.txt'
VENV = ROOT / 'build' / 'venv'
PYTHON = VENV / ('Scripts/python.exe' if WINDOWS else 'bin/python')
PROGRAM = ROOT / 'dist' / (f'{NAME}.exe' if WINDOWS else NAME)


class BuildError(Exception):
    """Сборка дальше не пойдёт. Текст ошибки показываем человеку."""


def say(text=''):
    print(text, flush=True)
    with LOG.open('a', encoding='utf-8') as log:
        log.write(f'{text}\n')


def run(title, *command):
    """Выполнить один шаг. True — всё получилось."""
    say(f'\n=== {title}')
    process = subprocess.Popen(
        [str(part) for part in command], cwd=ROOT,
        env={**os.environ, 'PYTHONUTF8': '1'},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace')
    for line in process.stdout:
        say(line.rstrip())
    return process.wait() == 0


def check_program_is_closed():
    """Открытую программу Windows не даст заменить, лучше узнать об этом сразу."""
    if PROGRAM.exists():
        try:
            PROGRAM.open('ab').close()
        except OSError:
            raise BuildError(f'Закройте {NAME}: файл {PROGRAM} сейчас занят.')


def build_anyway():
    """Тесты не прошли: собрать только если человек сам этого хочет."""
    say('\nТесты не прошли. Обычно это значит, что собирать рано: пришлите журнал.')
    try:
        return input('Введите 1, чтобы всё равно собрать для проверки, '
                     'или просто нажмите Enter: ').strip() == '1'
    except EOFError:
        return False


def build():
    check_program_is_closed()

    # на Linux окно рисует системный GTK, его видно только с этим параметром
    options = [] if WINDOWS else ['--system-site-packages']
    if not run('Готовлю окружение', sys.executable, '-m', 'venv', '--clear',
               *options, VENV):
        raise BuildError('Не получилось создать окружение.')

    if not run('Ставлю зависимости (нужен интернет, займёт несколько минут)',
               PYTHON, '-m', 'pip', 'install', '--disable-pip-version-check',
               '--progress-bar', 'off', '-r', 'requirements-build.txt'):
        raise BuildError('Не получилось поставить зависимости. Проверьте интернет.')

    if not run('Проверяю программу тестами', PYTHON, '-m', 'pytest', '-rs'):
        if not build_anyway():
            raise BuildError('Сборка остановлена: тесты не прошли.')

    if not run('Собираю программу', PYTHON, '-m', 'PyInstaller',
               '--onefile', '--windowed', '--noconfirm', '--clean', '--name', NAME,
               '--icon', ROOT / 'web' / 'common' / 'icon.ico',
               '--add-data', f'{ROOT / "web"}{os.pathsep}web',
               '--specpath', 'build', '--workpath', 'build/pyinstaller',
               '--distpath', 'dist', 'main.py'):
        raise BuildError('Не получилось собрать программу.')
    if not PROGRAM.exists():
        raise BuildError(f'Сборка прошла, но файла {PROGRAM} нет. '
                         'Возможно, его удалил антивирус.')


def main():
    LOG.write_text('', encoding='utf-8')
    say(f'{NAME}: {platform.platform()}, Python {sys.version}')
    try:
        build()
    except BuildError as error:
        say(f'\nНЕ ГОТОВО. {error}')
        say(f'Подробности в файле {LOG}')
        return 1
    say(f'\nГОТОВО: {PROGRAM}')
    say('Перенесите этот файл на рабочий стол и запускайте оттуда.')
    if WINDOWS:
        os.startfile(PROGRAM.parent)
    return 0


if __name__ == '__main__':
    sys.exit(main())

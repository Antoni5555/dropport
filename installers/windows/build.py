"""Сборка dist/DropPort-Setup.exe. На Windows запускается из build.bat.

Сначала PyInstaller собирает программу в папку dist/DropPort, потом Inno Setup
делает из неё установщик. Всё временное лежит в папке build. Всё, что печатается
на экран, попадает и в журнал build-log.txt.
"""
import os
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'installers')]
from config import APP_ID, NAME, VERSION  # noqa: E402
from licenses import collect  # noqa: E402

WINDOWS = sys.platform == 'win32'
LOG = ROOT / 'build-log.txt'
VENV = ROOT / 'build' / 'venv'
PYTHON = VENV / ('Scripts/python.exe' if WINDOWS else 'bin/python')
LIBRARIES = VENV / ('Lib' if WINDOWS else 'lib/python%d.%d' % sys.version_info[:2])
FOLDER = ROOT / 'dist' / NAME
PROGRAM = FOLDER / (f'{NAME}.exe' if WINDOWS else NAME)
SETUP = ROOT / 'dist' / f'{NAME}-Setup.exe'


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


def find_inno_setup():
    """Где лежит компилятор Inno Setup 6. None — его на компьютере нет."""
    for name, inside in (('ProgramFiles(x86)', ''), ('ProgramFiles', ''),
                         ('LOCALAPPDATA', 'Programs')):
        compiler = Path(os.environ.get(name, ''), inside, 'Inno Setup 6', 'ISCC.exe')
        if compiler.is_file():
            return compiler
    return None


def build():
    check_program_is_closed()
    inno_setup = find_inno_setup()
    if WINDOWS and not inno_setup:
        raise BuildError('Нет Inno Setup 6, он делает установщик. Поставьте его с '
                         'https://jrsoftware.org/isdl.php и начните сборку снова.')

    # на Linux окно рисует системный GTK, его видно только с этим параметром
    options = [] if WINDOWS else ['--system-site-packages']
    if not run('Готовлю окружение', sys.executable, '-m', 'venv', '--clear',
               *options, VENV):
        raise BuildError('Не получилось создать окружение.')

    if not run('Ставлю зависимости (нужен интернет, займёт несколько минут)',
               PYTHON, '-m', 'pip', 'install', '--disable-pip-version-check',
               '--progress-bar', 'off', '-r', HERE / 'requirements.txt'):
        raise BuildError('Не получилось поставить зависимости. Проверьте интернет.')

    if not run('Проверяю программу тестами', PYTHON, '-m', 'pytest', '-rs'):
        if not build_anyway():
            raise BuildError('Сборка остановлена: тесты не прошли.')

    if not run('Собираю программу', PYTHON, '-m', 'PyInstaller',
               '--onedir', '--windowed', '--noconfirm', '--clean', '--name', NAME,
               '--icon', ROOT / 'web' / 'common' / 'icon.ico',
               '--add-data', f'{ROOT / "web"}{os.pathsep}web',
               '--specpath', 'build', '--workpath', 'build/pyinstaller',
               '--distpath', 'dist', 'main.py'):
        raise BuildError('Не получилось собрать программу.')
    if not PROGRAM.exists():
        raise BuildError(f'Сборка прошла, но файла {PROGRAM} нет. '
                         'Возможно, его удалил антивирус.')
    collect(LIBRARIES / 'site-packages', FOLDER / 'licenses')

    if WINDOWS and not run('Делаю установщик', inno_setup, '/Qp', f'/DName={NAME}',
                           f'/DAppId={APP_ID}', f'/DVersion={VERSION}',
                           HERE / 'installer.iss'):
        raise BuildError('Не получилось сделать установщик.')


def main():
    LOG.write_text('', encoding='utf-8')
    say(f'{NAME} {VERSION}: {platform.platform()}, Python {sys.version}')
    try:
        build()
    except BuildError as error:
        say(f'\nНЕ ГОТОВО. {error}')
        say(f'Подробности в файле {LOG}')
        return 1
    # на Linux этот файл запускают только для проверки: установщика там не будет
    say(f'\nГОТОВО: {SETUP if WINDOWS else FOLDER}')
    return 0


if __name__ == '__main__':
    sys.exit(main())

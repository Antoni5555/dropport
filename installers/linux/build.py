"""Сборка dist/dropport.deb. Нужен интернет: библиотеки берутся с PyPI.

    python3 installers/linux/build.py

Пакет один на все процессоры: в наших библиотеках для Linux двоичных частей нет,
а Python, GTK и WebKit ставятся из самой системы по списку Depends.
Установочных скриптов в пакете нет: установка только раскладывает файлы.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'installers')]
from config import APP_ID, NAME, VERSION  # noqa: E402
from licenses import collect  # noqa: E402

PROGRAM = f'usr/share/{APP_ID}'
ABOUT = 'Открыть свои файлы на планшете по Wi-Fi'

CONTROL = f'''\
Package: {APP_ID}
Version: {VERSION}
Architecture: all
Maintainer: Antoni
Section: utils
Priority: optional
Installed-Size: {{size}}
Depends: python3 (>= 3.12), python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, \
librsvg2-common
Description: {ABOUT}
 Перетащите файлы и папки в окно программы и наведите камеру планшета или
 телефона на QR-код. Работает дома, без интернета и хостинга.
'''

# -s и PYTHONPATH: только наши библиотеки, а не те, что человек поставил себе сам
# -B: не писать рядом с программой свои файлы, иначе они остались бы после удаления
LAUNCHER = f'''\
#!/bin/sh
PYTHONPATH=/{PROGRAM}/lib exec /usr/bin/python3 -sB /{PROGRAM}/main.py
'''

DESKTOP = f'''\
[Desktop Entry]
Type=Application
Name={NAME}
Comment={ABOUT}
Exec={APP_ID}
Icon={APP_ID}
Terminal=false
StartupNotify=false
StartupWMClass={APP_ID}
Categories=Utility;
'''


def fill(tree):
    """Разложить всё так, как оно ляжет в системе."""
    program = tree / PROGRAM
    program.mkdir(parents=True)
    for file in ROOT.glob('*.py'):
        shutil.copyfile(file, program / file.name)
    shutil.copytree(ROOT / 'web', program / 'web')

    lib = program / 'lib'
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet',
                    '--disable-pip-version-check', '--no-compile', '--target', lib,
                    '-r', ROOT / 'requirements.txt'], check=True)
    # команды библиотек, их справка и части pywebview для Windows и Android
    for extra in ('bin', 'share', 'webview/lib'):
        shutil.rmtree(lib / extra)
    if strange := [*lib.rglob('*.so'), *lib.rglob('*.dll')]:
        sys.exit(f'Пакет — на все процессоры, двоичных файлов в нём быть не должно: '
                 f'{strange}')

    for name, text in (
        (f'usr/bin/{APP_ID}', LAUNCHER),
        (f'usr/share/applications/{APP_ID}.desktop', DESKTOP),
        (f'usr/share/icons/hicolor/scalable/apps/{APP_ID}.svg',
         (ROOT / 'web' / 'common' / 'icon.svg').read_text(encoding='utf-8')),
        (f'usr/share/doc/{APP_ID}/copyright',
         (ROOT / 'LICENSE').read_text(encoding='utf-8')
         + '\nЛицензии библиотек и шрифтов — рядом, в папке licenses.\n'),
    ):
        file = tree / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding='utf-8')
    collect(lib, tree / 'usr' / 'share' / 'doc' / APP_ID / 'licenses')


def main():
    package = ROOT / 'dist' / f'{APP_ID}.deb'
    package.parent.mkdir(exist_ok=True)
    # не в папке проекта: на диске Windows права файлов не сохранились бы
    with tempfile.TemporaryDirectory() as temp:
        tree = Path(temp) / APP_ID
        fill(tree)
        size = sum(file.stat().st_size for file in tree.rglob('*') if file.is_file())
        control = tree / 'DEBIAN' / 'control'
        control.parent.mkdir()
        control.write_text(CONTROL.format(size=size // 1024 + 1), encoding='utf-8')
        for path in (tree, *tree.rglob('*')):
            path.chmod(0o755 if path.is_dir() or path.parent.name == 'bin' else 0o644)
        subprocess.run(['dpkg-deb', '--root-owner-group', '-Zxz', '--build',
                        tree, package], check=True)
    print(f'ГОТОВО: {package}')


if __name__ == '__main__':
    main()

"""Лицензии всего, что попадает внутрь установщика: программы, шрифтов, библиотек."""
import re
import shutil
import sys
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MISSING = Path(__file__).parent / 'licenses'   # тексты, которых нет в самих библиотеках


def plain(name):
    return re.sub('[-_.]+', '-', name).lower()


def collect(site_packages, folder):
    """Сложить в folder по файлу на библиотеку. Без текста лицензии сборка встанет."""
    folder.mkdir(parents=True)
    shutil.copyfile(ROOT / 'LICENSE', folder / 'LICENSE.txt')
    shutil.copyfile(ROOT / 'web' / 'common' / 'fonts' / 'OFL.txt', folder / 'fonts.txt')
    if sys.platform == 'win32':
        shutil.copyfile(Path(sys.base_prefix) / 'LICENSE.txt', folder / 'Python.txt')
        shutil.copyfile(MISSING / 'WebView2.txt', folder / 'WebView2.txt')

    found = {plain(one.name): one for one in distributions(path=[str(site_packages)])}
    for line in (ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines():
        if line.startswith('#') or 'win32' in line and sys.platform != 'win32':
            continue
        name = re.match(r'[\w.-]+', line)[0]
        files = [file.locate() for file in found[plain(name)].files
                 if re.search('licen[cs]e|copying|notice', file.name, re.I)
                 and file.suffix != '.py']
        files = files or [MISSING / f'{name}.txt']
        text = '\n\n'.join(Path(file).read_text(encoding='utf-8') for file in files)
        (folder / f'{name}.txt').write_text(text, encoding='utf-8')

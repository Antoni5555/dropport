"""Всё, что зависит от системы: Linux или Windows."""
import ipaddress
import logging
import os
import socket
import stat
import sys
import threading
from multiprocessing.connection import Client, Listener
from pathlib import Path

from config import APP_ID, NAME, WEB

WINDOWS = sys.platform == 'win32'
ICON = WEB / 'common' / ('icon.ico' if WINDOWS else 'icon.svg')


def settings_folder():
    if WINDOWS:
        return Path(os.environ['APPDATA']) / APP_ID
    base = os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config'
    return Path(base) / APP_ID


def start_log():
    """Журнал ошибок рядом с настройками: терминала у программы нет."""
    folder = settings_folder()
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=folder / f'{APP_ID}.log', filemode='w',
                        encoding='utf-8', format='%(asctime)s %(message)s')


def is_hidden(path):
    """Скрытый файл: на Linux имя с точки, на Windows ещё и отметка в свойствах.

    «~$Отчёт.docx» — туда же: Word держит такой файл рядом, пока документ открыт.
    """
    if path.name.startswith(('.', '~$')):
        return True
    return WINDOWS and bool(
        path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)


def home_address():
    """Адрес компьютера в домашней сети или None, если сети нет."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            # ничего не отправляет, только спрашивает у системы, какая сеть основная
            probe.connect(('192.0.2.1', 9))
            address = ipaddress.ip_address(probe.getsockname()[0])
    except OSError:
        return None
    # не домашний адрес — компьютер подключён к интернету напрямую, там не раздаём
    if address.is_loopback or not address.is_private:
        return None
    return str(address)


def is_first_copy(show_window):
    """False — программа уже открыта, её окно попросили показаться."""
    # Имя живёт, пока работает программа, и двум копиям не достанется.
    if WINDOWS:
        name = rf'\\.\pipe\{APP_ID}-{os.environ["USERNAME"]}'
    else:
        name = f'\0{APP_ID}-{os.getuid()}'
    try:
        listener = Listener(name)
    except OSError:
        if WINDOWS:
            import ctypes
            # окно вперёд может вывести только программа, которую сейчас щёлкнули:
            # передаём это право той, что уже открыта (-1 — любой программе)
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        Client(name).close()   # само подключение и есть просьба показать окно
        return False
    if WINDOWS:
        import ctypes
        # по этой метке установщик узнаёт, что программа открыта, и просит её закрыть
        ctypes.windll.kernel32.CreateMutexW(None, False, APP_ID)

    def wait_for_others():
        while True:
            listener.accept().close()
            show_window()

    threading.Thread(target=wait_for_others, daemon=True).start()
    return True


def show_window(window):
    """Развернуть окно, если оно свёрнуто, и вывести вперёд."""
    if not WINDOWS:
        window.restore()
        return
    import ctypes
    user32 = ctypes.windll.user32
    handle = window.native.Handle.ToInt32()
    if user32.IsIconic(handle):
        user32.ShowWindow(handle, 9)       # SW_RESTORE: вернуть прежний размер
    user32.SetForegroundWindow(handle)


def has_webview2():
    """Windows: установлен ли WebView2 — часть Edge, которая рисует наше окно.

    Без него pywebview молча берёт старый Internet Explorer, и окно не работает.
    Где искать и что значит «не установлен» — из документации Microsoft.
    """
    if not WINDOWS:
        return True
    import winreg
    webview2 = r'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    for root, folder in (
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node'),
        (winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE'),
        (winreg.HKEY_CURRENT_USER, 'Software'),
    ):
        try:
            with winreg.OpenKey(root, rf'{folder}\{webview2}') as key:
                version = winreg.QueryValueEx(key, 'pv')[0]
        except OSError:
            continue                       # такой записи нет
        if version and version != '0.0.0.0':
            return True
    return False


def offer_webview2():
    """Объяснить, чего не хватает. Скачивает и ставит человек сам."""
    import ctypes
    import webbrowser
    text = (f'{NAME} показывает своё окно с помощью Microsoft Edge WebView2, '
            'а на этом компьютере его нет.\n\n'
            f'Это бесплатный компонент от Microsoft. Установите его и запустите {NAME} '
            'ещё раз.\n\nОткрыть страницу загрузки?')
    yes_no, warning, yes = 0x04, 0x30, 6
    if ctypes.windll.user32.MessageBoxW(None, text, NAME, yes_no | warning) == yes:
        webbrowser.open(
            'https://developer.microsoft.com/microsoft-edge/webview2/consumer/')


def keep_awake():
    """Не давать компьютеру уснуть. Вернуть то, что нужно держать до закрытия."""
    if WINDOWS:
        import ctypes
        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED: экран гаснет, компьютер не спит
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        return None
    from gi.repository import Gio, GLib
    service = 'org.gnome.SessionManager'
    forbid_sleep = 4
    request = (NAME, 0, 'Файлы открыты на планшете', forbid_sleep)
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        bus.call_sync(service, '/org/gnome/SessionManager', service, 'Inhibit',
                      GLib.Variant('(susu)', request), None,
                      Gio.DBusCallFlags.NONE, 3000, None)
    except GLib.Error:
        return None            # другой рабочий стол: программа работает и без этого
    return bus                 # запрет действует, пока открыто соединение


def window_icon():
    """Значок окна. None — GTK не прочитал SVG: пусть окно откроется хоть без значка."""
    if not WINDOWS:
        from gi.repository import GdkPixbuf, GLib
        try:
            GdkPixbuf.Pixbuf.new_from_file(str(ICON))
        except GLib.Error:
            return None
    return str(ICON)


def prepare_window():
    """Linux: связать окно со значком на панели и открыть его без ожидания.

    GTK при запуске будит службу рабочего стола xdg-desktop-portal, нам не нужную.
    На некоторых рабочих столах она не отвечает, и окна не было бы 25 секунд и дольше.
    Шину, по которой GTK её зовёт, прячем только на время запуска: дальше она нужна
    чтению с экрана и запрету сна. Поэтому вызывать раньше keep_awake.
    """
    if WINDOWS:
        return
    from gi.repository import GLib
    GLib.set_prgname(APP_ID)       # до загрузки GTK: имя окна он берёт отсюда
    from webview.platforms import gtk
    gtk.setup_app()
    bus = 'DBUS_SESSION_BUS_ADDRESS'
    address = os.environ.get(bus)
    os.environ[bus] = 'disabled:'
    try:
        gtk._app.register()
    finally:
        if address is None:
            del os.environ[bus]
        else:
            os.environ[bus] = address


class Drops:
    """Полные пути файлов, которые перетащили в окно."""

    def __init__(self):
        self.drag = None
        self.paths = []

    def watch(self, window):
        """Linux: здесь страница путей не видит, их знает только сам GTK."""
        if WINDOWS:
            return
        from gi.repository import GLib
        from webview.platforms.gtk import BrowserView

        def on_data(view, drag, x, y, data, info, time):
            if drag is not self.drag:      # начали тащить что-то новое
                self.drag, self.paths = drag, []
            if uris := data.get_uris():
                self.paths = [GLib.filename_from_uri(uri)[0] for uri in uris
                              if uri.startswith('file:///')]

        def connect():
            view = BrowserView.instances[window.uid].webview
            view.connect('drag-data-received', on_data)

        GLib.idle_add(connect)

    def take(self, event):
        """Пути из последнего перетаскивания. None — путь узнать не вышло."""
        if WINDOWS:
            files = event['dataTransfer']['files']
            return [file.get('pywebviewFullPath') for file in files]
        paths, self.paths = self.paths, []
        return paths

"""Всё, что зависит от системы: Linux или Windows."""
import ipaddress
import os
import socket
import sys
import threading
from multiprocessing.connection import Client, Listener
from pathlib import Path

from config import APP_ID, NAME

WINDOWS = sys.platform == 'win32'


def settings_folder():
    if WINDOWS:
        return Path(os.environ['APPDATA']) / APP_ID
    base = os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config'
    return Path(base) / APP_ID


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
        name = rf'\\.\pipe\{APP_ID}'
    else:
        name = f'\0{APP_ID}-{os.getuid()}'
    try:
        listener = Listener(name)
    except OSError:
        Client(name).close()   # само подключение и есть просьба показать окно
        return False

    def wait_for_others():
        while True:
            listener.accept().close()
            show_window()

    threading.Thread(target=wait_for_others, daemon=True).start()
    return True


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
    request = (NAME, 0, 'Страницы открыты на планшете', forbid_sleep)
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        bus.call_sync(service, '/org/gnome/SessionManager', service, 'Inhibit',
                      GLib.Variant('(susu)', request), None,
                      Gio.DBusCallFlags.NONE, 3000, None)
    except GLib.Error:
        return None            # другой рабочий стол: программа работает и без этого
    return bus                 # запрет действует, пока открыто соединение


def set_window_class():
    """Linux: связать окно со значком программы на панели."""
    if not WINDOWS:
        from gi.repository import GLib
        GLib.set_prgname(APP_ID)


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
        if WINDOWS:
            files = event['dataTransfer']['files']
            return [file['pywebviewFullPath'] for file in files
                    if file.get('pywebviewFullPath')]
        paths, self.paths = self.paths, []
        return paths

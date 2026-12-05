"""Background TCP reachability checks; no login or credentials are attempted."""
from threading import Event

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot

from app.services.ssh_service import check_host_availability


# Shared pool outlives windows, so closing a window never waits for network I/O.
_POOL = QThreadPool()
_POOL.setMaxThreadCount(4)


class CheckSignals(QObject):
    finished = Signal(object, str, str, str)


class HostCheck(QRunnable):
    def __init__(self, token, alias, config_path, signals):
        super().__init__()
        self.token, self.alias, self.config_path, self.signals = token, alias, config_path, signals

    def run(self):
        if self.token.is_set():
            return
        try:
            available = check_host_availability(self.alias, self.config_path)
            status, detail = (('available', 'Available — SSH port accepts connections.') if available else
                              ('unknown', 'Not checked — host uses ProxyJump or ProxyCommand.'))
        except (OSError, ValueError, RuntimeError, KeyError, IndexError) as error:
            status, detail = 'unavailable', f'Not available — {error}'
        if not self.token.is_set():
            self.signals.finished.emit(self.token, self.alias, status, detail)


class AvailabilityMonitor(QObject):
    changed = Signal(str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.token = Event()
        self.aliases = []
        self.pending = set()
        self.signals = CheckSignals()
        self.signals.finished.connect(self.receive)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(60_000)
        self.timer.timeout.connect(self.check)

    def stop(self):
        self.timer.stop()
        self.token.set()
        self.pending.clear()

    def configure(self, connections, config_path, enabled):
        self.stop()
        self.aliases = [host.alias for host in connections if not host.disabled] if enabled else []
        self.config_path = config_path
        self.check()

    def check(self):
        self.token.set()
        self.token = Event()
        self.pending = set(self.aliases)
        for alias in self.aliases:
            self.changed.emit(alias, 'checking', 'Checking SSH port…')
            _POOL.start(HostCheck(self.token, alias, self.config_path, self.signals))

    @Slot(object, str, str, str)
    def receive(self, token, alias, status, detail):
        if token is not self.token or token.is_set():
            return
        self.pending.discard(alias)
        self.changed.emit(alias, status, detail)
        if not self.pending:
            self.timer.start()

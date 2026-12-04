"""Local rotating diagnostics without exception values or connection data."""
import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler
from platformdirs import user_log_path
from app import APP_NAME


def setup_logging() -> logging.Logger:
    logger = logging.getLogger('ssh_manager')
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        directory = user_log_path(APP_NAME, appauthor=False)
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = directory / 'ssh-manager.log'
        handler = RotatingFileHandler(path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding='utf-8')
        if os.name != 'nt':
            path.chmod(0o600)
        handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)s | %(message)s'))
        logger.addHandler(handler)
    return logger


def log_failure(context: str, error: BaseException) -> None:
    # No exception message, source lines, locals, credentials or environment values.
    frames = traceback.extract_tb(error.__traceback__)
    locations = ' -> '.join(f'{frame.name}:{frame.lineno}' for frame in frames)
    logging.getLogger('ssh_manager').error('%s | %s | %s', context, type(error).__name__, locations)


def install_exception_hook() -> None:
    def handle_exception(error_type, error, tb):
        if issubclass(error_type, KeyboardInterrupt):
            sys.__excepthook__(error_type, error, tb)
            return
        log_failure('Unhandled application exception', error.with_traceback(tb))
        from PySide6.QtWidgets import QApplication, QMessageBox
        if QApplication.instance() is not None:
            QMessageBox.critical(None, 'SSH Manager Error',
                'An unexpected error occurred. Diagnostics were saved to the application log. Restart the app before making changes.')
    sys.excepthook = handle_exception

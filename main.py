import argparse
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QIcon
from app import APP_NAME, APP_VERSION, APP_ORGANIZATION
from app.services.logging_service import setup_logging, install_exception_hook, log_failure
from app.services.startup_service import get_startup_status
from app.utils.resources import icon_path
from app.config.ssh_paths import get_settings_file_path
from app.services.settings_service import load_settings
from app.ui.main_window import MainWindow


def main() -> int:
    parser = argparse.ArgumentParser(description='SSH Manager desktop application')
    parser.add_argument('--config', type=Path, help='Use a separate SSH config for testing')
    parser.add_argument('--read-only', action='store_true', help='Disable SSH config changes')
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_ORGANIZATION)
    app.setOrganizationDomain('ssh-manager.local')
    app.setWindowIcon(QIcon(str(icon_path())))
    try:
        logger = setup_logging()
        install_exception_hook()
        logger.info('Starting SSH Manager %s', APP_VERSION)
        if args.config is not None:
            config_path = args.config.expanduser().absolute()
            groups_path = config_path.with_name(config_path.name + '.groups.json')
        else:
            settings = load_settings(get_settings_file_path())
            config_path = Path(settings['ssh_config_path']).expanduser()
            groups_path = None
        window = MainWindow(config_path, groups_path, read_only=args.read_only,
                            require_edit_confirmation=args.config is None)
        window.show()
        status = get_startup_status(config_path)
        if not status['ssh_available']:
            QMessageBox.warning(window, 'OpenSSH Not Found',
                'Install or enable the OpenSSH Client before connecting. Connection records remain available.')
        if not status['config_exists']:
            window.statusBar().showMessage('No SSH config found. Add a connection to create one.')
        logger.info('Main window ready; OpenSSH available: %s', status['ssh_available'])
    except Exception as error:
        log_failure('Application startup failed', error)
        QMessageBox.critical(None, 'SSH Manager Startup Error', str(error))
        return 1
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())

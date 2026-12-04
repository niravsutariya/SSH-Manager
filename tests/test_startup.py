import logging
from app.services import startup_service as startup, logging_service as diagnostics


def test_discovery_never_creates_config(tmp_path, monkeypatch):
    monkeypatch.setattr(startup, 'find_openssh_executable', lambda: None)
    path = tmp_path / '.ssh' / 'config'
    status = startup.get_startup_status(path)
    assert not status['config_exists'] and not status['ssh_available']
    assert not path.parent.exists()


def test_system_ssh_fallback(monkeypatch):
    monkeypatch.setattr(startup.shutil, 'which', lambda name: None)
    monkeypatch.setattr(startup.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(startup.Path, 'is_file', lambda path: path == startup.Path('/usr/bin') / 'ssh')
    assert startup.find_openssh_executable() == str(startup.Path('/usr/bin') / 'ssh')
    assert startup.find_openssh_executable('ssh-add') is None


def test_windows_ssh_fallback(tmp_path, monkeypatch):
    executable = tmp_path / 'System32' / 'OpenSSH' / 'ssh.exe'
    executable.parent.mkdir(parents=True)
    executable.touch()
    monkeypatch.setenv('SystemRoot', str(tmp_path))
    monkeypatch.setattr(startup.shutil, 'which', lambda name: None)
    monkeypatch.setattr(startup.platform, 'system', lambda: 'Windows')
    assert startup.find_openssh_executable() == str(executable)


def test_diagnostics_omit_exception_contents(tmp_path, monkeypatch):
    logger = logging.getLogger('ssh_manager')
    old_handlers = logger.handlers[:]
    logger.handlers = []
    monkeypatch.setattr(diagnostics, 'user_log_path', lambda *a, **kw: tmp_path)
    try:
        diagnostics.setup_logging()
        diagnostics.setup_logging()
        assert len(logger.handlers) == 1
        try:
            raise ValueError('secret-key-material')
        except ValueError as error:
            diagnostics.log_failure('Operation failed', error)
        content = (tmp_path / 'ssh-manager.log').read_text()
        assert 'ValueError' in content and 'secret-key-material' not in content
    finally:
        for handler in logger.handlers:
            handler.close()
        logger.handlers = old_handlers

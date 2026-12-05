import plistlib
from app.services import login_service


def test_macos_login_registration(tmp_path, monkeypatch):
    monkeypatch.setattr(login_service.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(login_service.Path, 'home', lambda: tmp_path)
    login_service.set_start_at_login(True)
    path = tmp_path / 'Library/LaunchAgents/com.niravsutariya.ssh-manager.plist'
    data = plistlib.loads(path.read_bytes())
    assert data['RunAtLoad'] is True
    assert data['ProgramArguments'][0] == login_service.sys.executable
    login_service.set_start_at_login(False)
    assert not path.exists()

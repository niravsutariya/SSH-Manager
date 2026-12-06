<p align="center">
  <img src="assets/icons/app.png" alt="SSH Manager icon" width="112">
</p>

<h1 align="center">SSH Manager</h1>
<p align="center">A native desktop home for your SSH connections.</p>
<p align="center">
  <a href="https://github.com/niravsutariya/SSH-Manager/actions/workflows/build.yml"><img src="https://github.com/niravsutariya/SSH-Manager/actions/workflows/build.yml/badge.svg" alt="Build status"></a>
  <a href="https://github.com/niravsutariya/SSH-Manager/releases"><img src="https://img.shields.io/github/v/release/niravsutariya/SSH-Manager?include_prereleases" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-blue" alt="Python 3.12 or newer">
  <img src="https://img.shields.io/badge/UI-PySide6-green" alt="PySide6 native UI">
  <a href="https://github.com/sponsors/niravsutariya"><img src="https://img.shields.io/badge/Sponsor-Nirav%20Sutariya-ea4aaa?logo=githubsponsors&amp;logoColor=white" alt="Sponsor Nirav Sutariya on GitHub"></a>
  <a href="https://buymeacoffee.com/niravsutariya"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?logo=buymeacoffee&amp;logoColor=000000" alt="Buy Nirav Sutariya a coffee"></a>
</p>

SSH Manager organizes OpenSSH aliases with native Qt widgets on **macOS and Windows**. Browse connections, organize groups, inspect effective configuration, and launch your system SSH client in an external terminal.

**Early release:** the app asks permission before the first change to your normal SSH config in each session. Try editing with a separate config first. It deliberately refuses edits involving `Include`, `Match`, and ambiguous host entries.

[Support the project](#support-the-project) · [Download releases](https://github.com/niravsutariya/SSH-Manager/releases) · [Contribute](CONTRIBUTING.md) · [Report a bug](https://github.com/niravsutariya/SSH-Manager/issues/new/choose) · [Security](SECURITY.md)

## See it in action

![SSH Manager on macOS: browse groups, edit a host, save with Command+S, and search connections](website/assets/ssh-manager-demo.gif)

A short macOS walkthrough using fictional connections. [Watch the animated video (MP4, 28 seconds)](website/assets/ssh-manager-demo.mp4). [View the still image](website/assets/workspace.png).

## Features

- Search aliases, hostnames, and usernames; organize connections into groups.
- Add, edit, duplicate, rename, and delete supported single-alias entries.
- Preserve unrelated configuration, comments, and unknown options.
- Create backups before replacement, reject stale writes, and lock cooperating app instances.
- Browse for private keys and show availability and POSIX permission warnings.
- Check ssh-agent status; let OpenSSH handle passwords, passphrases, and host-key verification.
- Evaluate effective settings with `ssh -G`, including inherited defaults.
- Track **last launched**, without claiming authentication succeeded.
- Import/export connection records as JSON, without exporting private-key contents.
- Native menus, system appearance, and local rotating diagnostics.

## Download and install

SSH Manager is available through **Homebrew** on macOS, or as a downloadable installer for macOS and Windows.

### macOS — Homebrew (Recommended)

The easiest way to install SSH Manager on Apple Silicon Macs is using Homebrew:

```bash
brew tap niravsutariya/tap
brew install --cask ssh-manager
```

To upgrade to the latest version:

```bash
brew update
brew upgrade --cask ssh-manager
```

To uninstall:

```bash
brew uninstall --cask ssh-manager
```

**Requirements:**

- Apple Silicon (ARM64)
- macOS 14 (Sonoma) or later
- [Homebrew](https://brew.sh/) installed

**Homebrew tap:** [niravsutariya/homebrew-tap](https://github.com/niravsutariya/homebrew-tap)

### Direct downloads

You can also download the latest installers from [GitHub Releases](https://github.com/niravsutariya/SSH-Manager/releases).

| Platform             | Package       | Installation                                                                           |
| -------------------- | ------------- | -------------------------------------------------------------------------------------- |
| macOS, Apple Silicon | `.dmg`        | Open the disk image and copy `SSH Manager.app` to Applications.                        |
| Windows, x64         | `Setup-….exe` | Run the per-user installer; administrator access is not required.                      |
| Windows, x64         | `.zip`        | Extract the entire folder and launch `SSH Manager.exe`. Keep `_internal` alongside it. |

The first macOS build targets macOS 14+ on Apple Silicon. Intel Mac binaries are not provided. Windows builds are intended for Windows 10/11 x64.

Python is not required for packaged builds. The system OpenSSH client is required to connect.

**Note:** Packages are not currently Developer ID notarized or Windows code-signed. Your operating system may display a security warning. Review the release source and checksums before running a package. Building from source is also supported.

### First launch

1. Launch SSH Manager. It discovers the configured SSH file, normally `~/.ssh/config`.
2. Select an existing alias and use **Validate Config** to inspect OpenSSH's effective settings.
3. Choose **Connect** to open a new Terminal window on macOS or Windows Terminal/PowerShell on Windows.
4. Enter any password or key passphrase in that terminal. SSH Manager does not store it.

Starting the app does not create an empty SSH config. Missing OpenSSH produces a warning. Check its installation with `ssh -V` in Terminal or PowerShell.

## Run from source

Requires Git, Python **3.12+**, and the system OpenSSH client. Dependencies include PySide6 Essentials (the native widget modules), platformdirs, and Portalocker; the requirements file also includes test/build tools.

### macOS

```bash
git clone https://github.com/niravsutariya/SSH-Manager.git
cd SSH-Manager
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
```

Use your installed Python 3.12+ executable if it has a different name.

### Windows PowerShell

```powershell
git clone https://github.com/niravsutariya/SSH-Manager.git
cd SSH-Manager
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Using the interpreter directly avoids requiring a PowerShell activation-script policy change.

### Try editing safely

From the project root:

```bash
python main.py --config examples/ssh_config
```

On Windows, use `.\.venv\Scripts\python.exe` instead of `python` if the environment is not active. This edits only the demo configuration and stores groups as comments in that file and a history sidecar beside it. Demo addresses are examples, not working servers.

```bash
# Inspect any config without enabling edits
python main.py --config /path/to/config --read-only
```

Passing `--config` **without** `--read-only` enables supported edits to that file. Do not point it at your real config until you understand the limitations below. Normal startup enables supported edits after an in-app permission prompt. Use `--read-only` to explicitly disable SSH config changes; group changes are also disabled because they modify the SSH config. Launch history can still be saved.

## Data and safety

| Data                       | macOS                                        | Windows                            |
| -------------------------- | -------------------------------------------- | ---------------------------------- |
| SSH config                 | `~/.ssh/config`                              | `%USERPROFILE%\.ssh\config`        |
| Settings, history, backups | `~/Library/Application Support/SSH Manager/` | `%LOCALAPPDATA%\SSH Manager\`      |
| Diagnostics                | `~/Library/Logs/SSH Manager/`                | `%LOCALAPPDATA%\SSH Manager\Logs\` |

Groups and assignments live in SSH config comments. Settings and history remain separate from OpenSSH. JSON exports contain hostnames, usernames, aliases, and key paths: **treat them as private**. Logs stay local; there is no automatic crash-report upload or update service.

### Current limits

- Only unambiguous single-alias `Host` blocks are editable. `Include`/`Match` anywhere in the main file block mutations; included aliases are not listed recursively.
- OpenSSH interprets the complete configuration when connecting or validating. `Match exec` can execute local commands even during `ssh -G`; only evaluate configs you trust.
- Hash checks and a persistent `.ssh-manager.lock` file protect cooperating writers. They cannot eliminate the final race with an unrelated editor. Do not delete the lock file while the app is running.
- Rename replaces the SSH config atomically. Group comments are included in that transaction. History updates are separate.
- Batch import validates records first but writes them individually. Earlier imports remain if a later entry fails; the error reports progress. Existing aliases are skipped.
- Windows ACLs are not audited by the private-key permission indicator. The app does not automatically change existing key or config permissions.
- Finder-launched apps may see a different ssh-agent environment from your shell.

These safeguards make the tool useful for testing and simple configurations; they are not a claim of complete OpenSSH editing support or production readiness.

## Development and packaging

```bash
python -m pytest -v
python scripts/build.py --dmg   # macOS only
python scripts/build.py         # Windows: run on Windows
```

Build on the target OS. PyInstaller does not cross-compile these packages. Generated output goes to `dist/`; personal configs and application data are not included. See [CONTRIBUTING.md](CONTRIBUTING.md) for architecture, testing, and release instructions.

## Roadmap

Priorities are transactional batch import and metadata recovery, broader OpenSSH diagnostics, careful Include/Match support, and manual verification on clean macOS and Windows machines. Signing, notarization, and automatic updates are not implemented.

## Groups in SSH config

Group names appear as compact text headings above their connections in the sidebar. Click a group heading to see all its connections as cards in the right pane. Rename the group there or add a connection directly to it; click a card to open connection details. Use **+ New → New Host / New Group** to create entries. The **File** menu also provides group rename and delete actions. Drag group headings to reorder groups. Drag a host onto a group to move it there, or above/below another host to reorder it; dropping a host below the last row removes its group assignment. Host order is stored in `#SSHMOrder` comments; SSH directives stay in their original order. Dragging is disabled while searching, editing, or in read-only mode. Search also matches group names. Ungrouped connections remain visible without an extra heading.

```sshconfig
#SSHM_GROUP:4E27D118-F7B0-4288-A75C-9E9CAD67EFBC:::OTL

Host staging
    HostName staging.example.com
    #SSHMGroup 4E27D118-F7B0-4288-A75C-9E9CAD67EFBC
```

Definitions are recognized anywhere in the file, including between Host blocks; assignments belong inside simple Host blocks. New definitions are inserted before the first Host or Match section. UUIDs remain stable when a group is renamed. Empty groups are supported. OpenSSH ignores these comments. Unrelated comments, including existing `#SSHMIcon` markers, are preserved when editing.

For existing installations, choose **File → Migrate Legacy Groups…**. Migration copies `groups.json` into one backed-up, atomic SSH config update and leaves the JSON file unchanged for recovery. Conflicting assignments or missing aliases stop migration without partial changes; resolve these in the legacy data before retrying. Migration is never automatic on startup. Once migrated, SSH config comments are the source of truth; older app versions using JSON will not see subsequent group changes.

Group edits use the same permissions, lock, hash checks, and Include/Match restrictions as connection edits. Invalid or ambiguous group metadata is rejected. JSON connection export/import preserves group names; importing into a different config uses that config's existing UUID for the name, or generates a new one.

## Support the project

<a href="https://github.com/sponsors/niravsutariya"><img src="https://img.shields.io/badge/Sponsor-Nirav%20Sutariya-ea4aaa?logo=githubsponsors&amp;logoColor=white" alt="Sponsor Nirav Sutariya on GitHub"></a>
<a href="https://buymeacoffee.com/niravsutariya"><img src="https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?logo=buymeacoffee&amp;logoColor=000000" alt="Buy Nirav Sutariya a coffee"></a>

SSH Manager is free and open source, built and maintained by **Nirav Sutariya**. If it makes your daily work easier, help keep it improving for everyone.

**Contribute your time:** fix a bug, improve the interface, write documentation, or test a build on macOS or Windows. You don't need to be an SSH expert—clear bug reports and small improvements matter. Start with the [contribution guide](CONTRIBUTING.md) or [open issues](https://github.com/niravsutariya/SSH-Manager/issues).

**Support maintenance:** sponsorship helps fund ongoing development, cross-platform testing, and release maintenance. [Sponsor on GitHub](https://github.com/sponsors/niravsutariya) or [buy Nirav a coffee](https://buymeacoffee.com/niravsutariya) to support the project. Contributions are welcome whether or not you can provide financial support.

A GitHub star or sharing SSH Manager with someone who could use it also helps others discover the project. Thank you for helping maintain a useful tool for everyone.

## Author

Created and maintained by [Nirav Sutariya](https://github.com/niravsutariya).

## License and acknowledgements

SSH Manager is **MIT licensed**. See [LICENSE](LICENSE) for the application license and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for dependency notices. SSH Manager uses Python, Qt/PySide6, platformdirs, Portalocker, and PyInstaller. OpenSSH remains a system dependency and is not bundled.

## Landing page

The standalone HTML/CSS landing page is in [website/](website/README.md), with release download links, a sample app preview, and contribution and sponsorship information.

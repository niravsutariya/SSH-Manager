# Contributing to SSH Manager

Thanks for helping make SSH configuration management easier and safer. Bug reports, tests, documentation, accessibility improvements, and code contributions are welcome.

## Everyone can help

You don't need to contribute code to make a difference. Reproduce an issue, test a Windows or macOS build, improve an explanation, or suggest an accessibility fix. Small, focused contributions help keep this project maintainable. For financial support, see [Support the project](README.md#support-the-project).

## Start here

1. Read the [README](README.md), especially the safety limitations.
2. Check existing issues before opening a new one. Discuss larger behavior changes in an issue first.
3. Fork the repository, create a branch, and follow the README's virtual-environment setup.
4. Use `python main.py --config examples/ssh_config` for manual testing. Never use your real SSH config as a test fixture.

## Project map

| Path | Responsibility |
| --- | --- |
| `app/config/` | SSH parsing, reading, guarded mutations, and paths |
| `app/models/` | Connection records |
| `app/services/` | Terminal launching, locking, backups, metadata, import/export |
| `app/ui/` | Native Qt windows and dialogs |
| `tests/` | Temporary-file tests, UI tests, OpenSSH integration checks |
| `scripts/` | Icons, platform packaging, release validation |
| `installer/` | Windows installer and executable metadata |

Keep filesystem operations in services rather than Qt event handlers. Prefer standard-library tools and existing helpers. Use four-space indentation and small, explicit functions. Avoid introducing a general framework for a single feature.

## Tests

```bash
python -m pytest -v
```

UI tests use Qt's offscreen backend. Tests use temporary config files and isolated backup locations. A few integration checks call `ssh -G` without connecting to a server; macOS shell tests are skipped on Windows. The Windows Include fixture adjusts only its own temporary ACL so Windows OpenSSH accepts it.

For changes to writes, cover the applicable failure cases: stale snapshot, competing process, malformed config, backup failure, failed atomic replacement, and unchanged unrelated bytes. Do not weaken a safety check merely to make a fixture pass. Add focused regression tests for bugs.

CI runs Python 3.12 tests and native package builds on macOS and Windows. Local development can use newer supported Python versions. Passing CI does not replace desktop testing of terminals, password prompts, accessibility, or installation.

## Pull requests

- Keep each PR focused and explain the user-visible problem and resulting behavior.
- Include test results and the OS/Python version used. Mention anything you could not test.
- For UI changes, attach a screenshot using fake connection data.
- Never commit private keys, real SSH config, tokens, exports, logs with personal data, or generated packages.
- Preserve comments, unknown directives, and current Include/Match safeguards.
- Route every SSH config mutation through the shared lock and stale-version checks. Do not automatically retry a stale write.
- Use respectful, constructive discussion. Critique code and ideas, not people.

Contributions are submitted under the repository's license. Retain third-party notices when moving or packaging dependency code.

## Reporting issues

For ordinary bugs, use the GitHub issue templates. Include steps to reproduce, expected/actual behavior, app version, OS, and whether the problem occurs with the demo config. Replace real names, addresses, usernames, and paths with synthetic values before sharing examples.

For vulnerabilities or accidental credential disclosure, follow [SECURITY.md](SECURITY.md) instead of opening a public issue with sensitive details.

## Build packages

```bash
python scripts/build.py --dmg  # macOS
python scripts/build.py        # Windows
```

On Windows, compile `installer/windows-installer.iss` with Inno Setup 6 after the PyInstaller build. The installer is per-user and leaves application settings and SSH files outside the installation directory. CI produces both a portable ZIP and an installer.

## Maintainer release process

1. Update `APP_VERSION` in `app/__init__.py`, the Windows version resources, and `AppVersion` in the Inno Setup script.
2. Add `docs/releases/v<VERSION>.md` with features, supported architectures, verification, and known limitations.
3. Run tests, check package contents and third-party notices, and merge to `main`.
4. Create and push an annotated `v<VERSION>` tag at the reviewed commit.
5. Tag CI checks the version, builds both platforms, and publishes the packages, dependency license/source material, and SHA-256 checksums only after both jobs pass.
6. Releases are published as regular public releases; earlier previews remain marked as prereleases. Signing/notarization and clean-machine authentication checks remain separate manual work.

Do not move a published tag or replace released binaries silently. Fix problems in a new version and document the change. Never put signing certificates or credentials in the repository.

If a tag rebuild is delayed, maintainers can promote an already successful CI run for the **same tag commit**. Update `.github/release.json` with the tag and completed build-run ID. The promotion workflow checks the source SHA, workflow identity, and successful result before publishing, and refuses to replace an existing release's packages. It does not rebuild or mix artifacts from different commits.

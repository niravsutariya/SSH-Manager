# Security policy

SSH Manager is an early-stage tool. Only the latest release is currently maintained; there is no promised response-time or long-term-support schedule.

## Report a vulnerability

Use GitHub's **Security → Report a vulnerability** option if private vulnerability reporting is enabled for this repository. If that option is unavailable, open a public issue asking the maintainer for a private contact channel **without** exploit details, credentials, keys, server addresses, or personal config. Wait for a private channel before sharing sensitive material.

Include the affected version, platform, impact, and a minimal reproduction using synthetic data. Never send a private key or password.

## Security boundaries

- The app delegates authentication and host-key verification to system OpenSSH.
- Passwords and key contents are not stored by the app. Exported metadata and backups can still be sensitive.
- Config validation is not a sandbox: OpenSSH `Match exec` and other user-controlled directives can run commands. Only open and evaluate trusted configurations.
- Include/Match edits remain blocked. Cooperating-process locks do not stop unrelated editors from racing a write.
- Imports can partially complete, and JSON metadata is not transactional with the SSH config.
- Current binary releases are not publicly code-signed or notarized.

Keep independent backups before using a new configuration editor. Verify downloaded release checksums and use isolated configs when reproducing bugs.

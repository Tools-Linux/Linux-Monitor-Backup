# Linux-Monitor Backup

> 🇫🇷 **Français** : [Lire la documentation en français (README.fr.md)](README.fr.md)

Official **Linux-Monitor** module for scheduled backups and safe restoration of Linux files. The repository follows the standalone installer model of [Linux-monitor-SSH](https://github.com/Tools-Linux/Linux-monitor-SSH) and can be managed directly from the Dashboard's module catalog.

## Features

- `.tar.gz` archives of chosen paths, preserving file permissions and ownership.
- Daily or weekly `systemd` scheduling (02:00).
- Enable or disable automatic backups without blocking manual backups.
- Configurable retention from 1 to 365 backups.
- List, export to the user's device, run manually, and restore with confirmation from the Dashboard.
- **Discord webhook alerts**: notifications on backup creation, backup failure, or archive restoration (with optional dedicated webhook URL).
- Installed and available versions in the Dashboard match the latest published GitHub Release.
- Locking to prevent concurrent operations and strict archive path validation before restoration.
- Protected local configuration; existing archives are preserved on uninstall.

## Installation

From Linux-Monitor: **Modules → Linux-Monitor Backup → Install**.

Standalone installation on Debian/Ubuntu:

```bash
curl -fsSL https://raw.githubusercontent.com/Tools-Linux/Linux-Monitor-Backup/main/install.sh | sudo bash
```

The installer and catalog exclusively use the latest published GitHub Release (semantic tag, e.g. `v1.0.0`). A version present only in `main/version.txt` is not considered published.

By default, installation enables a daily backup at 02:00 and retains the last 7 archives.

## Commands

```bash
sudo linux-monitor-backup status
sudo linux-monitor-backup backup
sudo linux-monitor-backup list
sudo linux-monitor-backup restore backup-20261225T010000Z-a1b2c3d4.tar.gz --yes
```

The Dashboard also lets you configure source paths, destination directory, frequency, automatic scheduling, retention, and Discord alerts. Source paths must exist, be absolute, and cannot be root `/`. The destination directory cannot be inside a backed-up path.

Each archive is a local `.tar.gz` file containing only the selected source paths (by default `/etc` and `/home` if they exist). The module preserves ownership and permissions, excludes mounted filesystems under a source path, and does not encrypt or upload archives to remote services. The archive directory is private and files are restricted to root. The retention limit prunes the oldest archives.

Disabling scheduling stops and disables the systemd timer; the manual backup button and `linux-monitor-backup backup` command remain available. Exporting downloads a copy of the selected archive in the browser without removing the original on the server. Restoring writes files back to their original paths and may overwrite existing files.

## Locations

- Configuration: `/etc/linux-monitor-backup/config.json`
- Archives: `/var/backups/linux-monitor`
- Schedule logs: `journalctl -u linux-monitor-backup.service`
- Timer: `linux-monitor-backup.timer`

Backups contain data from the configured paths, which may include secrets (e.g. in `/etc`). Store them on a protected volume and regularly verify that archives can be restored.

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md).
---

## License

Copyright © 2026 **Tools-Linux**. Licensed under the [MIT License](LICENSE).

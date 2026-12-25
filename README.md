# Linux-Monitor Backup

Module Linux-Monitor de sauvegarde planifiée et de restauration de fichiers Linux. Le dépôt suit le modèle d'installation autonome de [SSH-Monitor](https://github.com/Tools-Linux/SSH-Monitor) et peut être géré depuis le catalogue de modules du Dashboard.

## Fonctionnalités

- Sauvegardes `.tar.gz` des chemins choisis, avec conservation des permissions et propriétaires.
- Planification systemd quotidienne ou hebdomadaire (02:00).
- Rétention configurable de 1 à 365 sauvegardes.
- Liste des archives, lancement manuel et restauration confirmée depuis le Dashboard.
- La version installée et proposée par le Dashboard correspond à la dernière Release GitHub publiée.
- Verrou pour éviter les opérations simultanées et validation des chemins d'archive avant restauration.
- Configuration locale protégée ; les archives restent conservées lors de la désinstallation.

## Installation

Depuis Linux-Monitor : **Modules → Linux-Monitor Backup → Installer**.

Installation autonome sur Debian/Ubuntu :

```bash
curl -fsSL https://raw.githubusercontent.com/Tools-Linux/Linux-Monitor-Backup/main/install.sh | sudo bash
```

L'installateur et le catalogue utilisent exclusivement la dernière Release GitHub publiée (tag sémantique, par exemple `v1.0.0`). Une version présente uniquement dans `main/version.txt` n'est pas considérée comme publiée.

L'installation active par défaut une sauvegarde quotidienne à 02:00 et conserve les 7 dernières archives.

## Commandes

```bash
sudo linux-monitor-backup status
sudo linux-monitor-backup backup
sudo linux-monitor-backup list
sudo linux-monitor-backup restore backup-20261225T010000Z-a1b2c3d4.tar.gz --yes
```

Le Dashboard permet également de choisir les chemins sources, le répertoire de destination, la fréquence et la rétention. Les chemins sources doivent exister, être absolus et ne peuvent pas être la racine `/`. La destination ne peut pas se trouver à l'intérieur d'un chemin sauvegardé.

## Emplacements

- Configuration : `/etc/linux-monitor-backup/config.json`
- Archives : `/var/backups/linux-monitor`
- Journaux de planification : `journalctl -u linux-monitor-backup.service`
- Minuteur : `linux-monitor-backup.timer`

Les sauvegardes contiennent les données des chemins configurés. Stockez-les sur un volume protégé et vérifiez régulièrement qu'une archive peut être restaurée.

# Linux-Monitor Backup

> 🇬🇧 **English**: [Read the English documentation (README.md)](README.md)

Module Linux-Monitor de sauvegarde planifiée et de restauration de fichiers Linux. Le dépôt suit le modèle d'installation autonome de [Linux-monitor-SSH](https://github.com/Tools-Linux/Linux-monitor-SSH) et peut être géré depuis le catalogue de modules du Dashboard.

## Fonctionnalités

- Sauvegardes `.tar.gz` des chemins choisis, avec conservation des permissions et propriétaires.
- Planification systemd quotidienne ou hebdomadaire (02:00).
- Activation ou désactivation des sauvegardes automatiques sans bloquer les sauvegardes manuelles.
- Rétention configurable de 1 à 365 sauvegardes.
- Liste, export vers l'appareil de l'utilisateur, lancement manuel et restauration confirmée depuis le Dashboard.
- **Alertes Discord (Webhook)** : notifications lors d'une sauvegarde réussie, d'un échec ou d'une restauration d'archive (avec webhook dédié optionnel).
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

Le Dashboard permet également de choisir les chemins sources, le répertoire de destination, la fréquence, l'activation automatique, la rétention et les alertes Discord. Les chemins sources doivent exister, être absolus et ne peuvent pas être la racine `/`. La destination ne peut pas se trouver à l'intérieur d'un chemin sauvegardé.

Chaque archive est un fichier `.tar.gz` local qui contient uniquement les chemins sources sélectionnés. Par défaut, il s'agit de `/etc` et `/home` s'ils existent. Le module conserve les propriétaires et permissions, n'inclut pas les systèmes de fichiers montés sous un chemin source, et ne chiffre ni n'envoie les archives vers un service distant. Le répertoire des archives est privé et les fichiers sont limités au compte root. La limite de rétention supprime les archives les plus anciennes.

Désactiver la planification arrête et désactive le minuteur systemd ; le bouton de sauvegarde manuelle et la commande `linux-monitor-backup backup` restent disponibles. L'export télécharge une copie de l'archive choisie dans le navigateur sans retirer l'original du serveur. Une restauration réécrit les fichiers aux chemins d'origine et peut remplacer les fichiers existants.

## Emplacements

- Configuration : `/etc/linux-monitor-backup/config.json`
- Archives : `/var/backups/linux-monitor`
- Journaux de planification : `journalctl -u linux-monitor-backup.service`
- Minuteur : `linux-monitor-backup.timer`

Les sauvegardes contiennent les données des chemins configurés, qui peuvent inclure des secrets (par exemple dans `/etc`). Stockez-les sur un volume protégé et vérifiez régulièrement qu'une archive peut être restaurée.

## Contribuer

Les contributions sont les bienvenues ! Consultez [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) et [SECURITY.md](SECURITY.md).
---

## Licence

Copyright © 2026 **Tools-Linux**. Distribué sous licence [MIT](LICENSE).

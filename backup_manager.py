#!/usr/bin/env python3
import argparse
import fcntl
import json
import os
import posixpath
import re
import subprocess
import tarfile
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

VERSION_FILE = Path("/opt/linux-monitor-backup/version.txt")
CONFIG_PATH = Path(os.environ.get("LINUX_MONITOR_BACKUP_CONFIG", "/etc/linux-monitor-backup/config.json"))
LOCK_PATH = Path("/run/lock/linux-monitor-backup.lock")
BACKUP_PATTERN = re.compile(r"^backup-(\d{8}T\d{6}Z)-([a-f0-9]{8})\.tar\.gz$")
SCHEDULES = {"daily": "*-*-* 02:00:00", "weekly": "Mon *-*-* 02:00:00"}


class BackupError(Exception):
    pass


def load_config():
    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BackupError("Configuration absente. Lancez d'abord la commande init.")
    except (OSError, json.JSONDecodeError) as exc:
        raise BackupError(f"Configuration illisible : {exc}") from exc

    sources = config.get("sources")
    destination = config.get("destination")
    retention = config.get("retention")
    schedule = config.get("schedule", "daily")
    enabled = config.get("enabled", True)
    if not isinstance(sources, list) or not sources:
        raise BackupError("La liste des chemins source est vide.")
    if not isinstance(enabled, bool):
        raise BackupError("L'activation des sauvegardes automatiques doit être un booléen.")
    if not isinstance(destination, str) or not Path(destination).is_absolute():
        raise BackupError("La destination doit être un chemin absolu.")
    if not isinstance(retention, int) or not 1 <= retention <= 365:
        raise BackupError("La rétention doit être comprise entre 1 et 365.")
    if schedule not in SCHEDULES:
        raise BackupError("La fréquence doit être daily ou weekly.")

    resolved_sources = []
    for raw in sources:
        if not isinstance(raw, str) or not Path(raw).is_absolute() or raw == "/":
            raise BackupError(f"Chemin source invalide (la racine est interdite) : {raw}")
        source = Path(raw).resolve(strict=True)
        if not source.exists():
            raise BackupError(f"Chemin source introuvable : {raw}")
        if source not in resolved_sources:
            resolved_sources.append(source)

    dest_path = Path(destination)
    if dest_path.is_symlink():
        raise BackupError("La destination ne peut pas être un lien symbolique.")
    dest = dest_path.resolve()
    if dest == Path("/"):
        raise BackupError("La racine ne peut pas servir de destination d'archives.")
    for source in resolved_sources:
        if dest == source or source in dest.parents:
            raise BackupError("La destination ne peut pas être incluse dans un chemin source.")

    config["sources"] = [str(path) for path in resolved_sources]
    config["destination"] = str(dest)
    config["retention"] = retention
    config["schedule"] = schedule
    config["enabled"] = enabled
    return config


def save_config(config):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = CONFIG_PATH.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    os.chmod(temp_path, 0o600)
    temp_path.replace(CONFIG_PATH)
    os.chmod(CONFIG_PATH, 0o600)


def ensure_destination_dir(path):
    if path.is_symlink():
        raise BackupError("La destination ne peut pas être un lien symbolique.")
    if not path.exists():
        path.mkdir(parents=True, mode=0o700)
    if not path.is_dir():
        raise BackupError("La destination doit être un dossier.")
    if path.stat().st_mode & 0o077:
        raise BackupError("Le dossier des archives doit être privé (permissions 700).")


def update_timer(enabled, schedule, timer_path=None):
    if schedule not in SCHEDULES:
        raise BackupError("Fréquence invalide : choisissez daily ou weekly.")
    timer = timer_path or Path("/etc/systemd/system/linux-monitor-backup.timer")
    if not timer.exists():
        return
    content = timer.read_text(encoding="utf-8")
    content = re.sub(r"(?m)^OnCalendar=.*$", f"OnCalendar={SCHEDULES[schedule]}", content)
    timer.write_text(content, encoding="utf-8")
    result = subprocess.run(["systemctl", "daemon-reload"], check=False, capture_output=True, text=True)
    if result.returncode:
        raise BackupError(result.stderr.strip() or "Impossible de recharger systemd.")
    action = "enable" if enabled else "disable"
    result = subprocess.run(
        ["systemctl", action, "--now", "linux-monitor-backup.timer"],
        check=False, capture_output=True, text=True,
    )
    if result.returncode:
        operation = "activer" if enabled else "désactiver"
        raise BackupError(result.stderr.strip() or f"Impossible de {operation} le timer.")


def initialize():
    if CONFIG_PATH.exists():
        print("Configuration déjà présente.")
        return
    config = {
        "sources": [path for path in ("/etc", "/home") if Path(path).exists()],
        "destination": "/var/backups/linux-monitor",
        "retention": 7,
        "schedule": "daily",
        "enabled": True,
    }
    save_config(config)
    ensure_destination_dir(Path(config["destination"]))
    print("Configuration initiale créée.")


def configure(args):
    previous = CONFIG_PATH.read_bytes() if CONFIG_PATH.exists() else None
    previous_enabled = True
    if previous is not None:
        previous_enabled = json.loads(previous).get("enabled", True)
    enabled = previous_enabled if args.enabled is None else args.enabled == "true"
    config = {
        "sources": json.loads(args.sources_json),
        "destination": args.destination,
        "retention": args.retention,
        "schedule": args.schedule,
        "enabled": enabled,
    }
    save_config(config)
    try:
        config = load_config()
        ensure_destination_dir(Path(config["destination"]))
        update_timer(config["enabled"], config["schedule"])
    except Exception:
        if previous is None:
            CONFIG_PATH.unlink(missing_ok=True)
        else:
            CONFIG_PATH.write_bytes(previous)
        raise
    print(json.dumps(config))


def list_backups(config):
    destination = Path(config["destination"])
    ensure_destination_dir(destination)
    backups = []
    for path in sorted(destination.iterdir(), reverse=True):
        match = BACKUP_PATTERN.fullmatch(path.name)
        if match and path.is_file() and not path.is_symlink():
            backups.append({
                "id": path.name,
                "createdAt": datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ")
                    .replace(tzinfo=timezone.utc).isoformat(),
                "sizeBytes": path.stat().st_size,
            })
    return backups


def prune(config):
    backups = list_backups(config)
    for backup in backups[config["retention"]:]:
        (Path(config["destination"]) / backup["id"]).unlink()


def run_backup(config):
    destination = Path(config["destination"])
    ensure_destination_dir(destination)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    import secrets
    name = f"backup-{stamp}-{secrets.token_hex(4)}.tar.gz"
    output = destination / name
    temp = destination / f".{name}.tmp"
    paths = [str(Path(source).relative_to("/")) or "." for source in config["sources"]]
    with LOCK_PATH.open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        command = [
            "tar", "--create", "--gzip", "--numeric-owner", "--one-file-system",
            "--file", str(temp), "--directory", "/", "--", *paths,
        ]
        try:
            result = subprocess.run(command, check=False, capture_output=True, text=True)
            if result.returncode:
                detail = result.stderr.strip().splitlines()
                raise BackupError(detail[-1] if detail else "tar a échoué.")
            os.chmod(temp, 0o600)
            temp.replace(output)
            prune(config)
        except Exception:
            temp.unlink(missing_ok=True)
            raise
    return {"id": name, "sizeBytes": output.stat().st_size}


def validate_archive(archive):
    try:
        with tarfile.open(archive, mode="r:gz") as stream:
            for member in stream:
                name = PurePosixPath(member.name)
                if name.is_absolute() or ".." in name.parts:
                    raise BackupError("Archive refusée : chemin absolu ou traversée détectée.")
                if not (member.isfile() or member.isdir() or member.issym() or member.islnk()):
                    raise BackupError("Archive refusée : type de fichier spécial détecté.")
                if member.issym() or member.islnk():
                    target = PurePosixPath(member.linkname)
                    if target.is_absolute():
                        raise BackupError("Archive refusée : lien absolu détecté.")
                    parent = name.parent if member.issym() else PurePosixPath(".")
                    normalized = PurePosixPath(posixpath.normpath(str(parent / target)))
                    if ".." in normalized.parts:
                        raise BackupError("Archive refusée : lien sortant des chemins sauvegardés.")
    except (tarfile.TarError, OSError) as exc:
        raise BackupError(f"Archive illisible ou invalide : {exc}") from exc


def restore(config, backup_id):
    if not BACKUP_PATTERN.fullmatch(backup_id):
        raise BackupError("Identifiant de sauvegarde invalide.")
    archive = Path(config["destination"]) / backup_id
    if archive.is_symlink() or not archive.is_file():
        raise BackupError("Sauvegarde introuvable.")
    validate_archive(archive)
    with LOCK_PATH.open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(
            ["tar", "--extract", "--gzip", "--file", str(archive), "--directory", "/",
             "--numeric-owner", "--same-owner", "--same-permissions", "--no-overwrite-dir"],
            check=False, capture_output=True, text=True,
        )
        if result.returncode:
            detail = result.stderr.strip().splitlines()
            raise BackupError(detail[-1] if detail else "La restauration a échoué.")
    return {"restored": backup_id}


def set_schedule(schedule):
    config = load_config()
    config["schedule"] = schedule
    save_config(config)
    update_timer(config["enabled"], schedule)
    print(f"Planification mise à jour : {schedule}")


def make_parser():
    parser = argparse.ArgumentParser(description="Linux-Monitor Backup & Restore")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("init")
    sub.add_parser("version")
    sub.add_parser("status")
    sub.add_parser("config")
    sub.add_parser("backup")
    sub.add_parser("list")
    configure_parser = sub.add_parser("configure")
    configure_parser.add_argument("--sources-json", required=True)
    configure_parser.add_argument("--destination", required=True)
    configure_parser.add_argument("--retention", required=True, type=int)
    configure_parser.add_argument("--schedule", required=True, choices=sorted(SCHEDULES))
    configure_parser.add_argument("--enabled", choices=("true", "false"))
    schedule_parser = sub.add_parser("schedule")
    schedule_parser.add_argument("value", choices=sorted(SCHEDULES))
    restore_parser = sub.add_parser("restore")
    restore_parser.add_argument("backup_id")
    restore_parser.add_argument("--yes", action="store_true")
    return parser


def main():
    os.umask(0o077)
    args = make_parser().parse_args()
    try:
        if args.action == "init":
            initialize()
        elif args.action == "version":
            print(VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "1.1.0")
        elif args.action == "status":
            result = subprocess.run(
                ["systemctl", "is-active", "linux-monitor-backup.timer"],
                check=False, capture_output=True, text=True,
            )
            print(json.dumps({"timer": result.stdout.strip() or "unavailable"}))
        elif args.action == "config":
            print(json.dumps(load_config()))
        elif args.action == "configure":
            configure(args)
        elif args.action == "schedule":
            set_schedule(args.value)
        elif args.action == "backup":
            print(json.dumps(run_backup(load_config())))
        elif args.action == "list":
            print(json.dumps(list_backups(load_config())))
        elif args.action == "restore":
            if not args.yes:
                raise BackupError("Confirmez explicitement la restauration avec --yes.")
            print(json.dumps(restore(load_config(), args.backup_id)))
    except (BackupError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

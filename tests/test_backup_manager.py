import argparse
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import call, patch

try:
    import fcntl
except ImportError:
    class FcntlStub:
        LOCK_EX = 1
        LOCK_NB = 2

    sys.modules["fcntl"] = FcntlStub()

SCRIPT = Path(__file__).resolve().parents[1] / "backup_manager.py"
SPEC = importlib.util.spec_from_file_location("backup_manager", SCRIPT)
backup_manager = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(backup_manager)


class BackupManagerTests(unittest.TestCase):
    def test_legacy_config_defaults_automatic_backups_to_enabled(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "source"
            destination = root / "archives"
            source.mkdir()
            config_path = root / "config.json"
            config_path.write_text(json.dumps({
                "sources": [str(source)],
                "destination": str(destination),
                "retention": 7,
                "schedule": "daily",
            }), encoding="utf-8")
            old_path = backup_manager.CONFIG_PATH
            backup_manager.CONFIG_PATH = config_path
            try:
                self.assertTrue(backup_manager.load_config()["enabled"])
            finally:
                backup_manager.CONFIG_PATH = old_path

    def test_disabled_schedule_disables_systemd_timer(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            timer_path = Path(temp_dir) / "linux-monitor-backup.timer"
            timer_path.write_text("OnCalendar=*-*-* 02:00:00\n", encoding="utf-8")
            completed = subprocess.CompletedProcess([], 0, "", "")
            with patch.object(backup_manager.subprocess, "run", return_value=completed) as run:
                backup_manager.update_timer(False, "weekly", timer_path)

            self.assertIn("OnCalendar=Mon *-*-* 02:00:00", timer_path.read_text(encoding="utf-8"))
            self.assertEqual(run.call_args_list, [
                call(["systemctl", "daemon-reload"], check=False, capture_output=True, text=True),
                call(["systemctl", "disable", "--now", "linux-monitor-backup.timer"],
                     check=False, capture_output=True, text=True),
            ])

    def test_enabled_schedule_enables_systemd_timer(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            timer_path = Path(temp_dir) / "linux-monitor-backup.timer"
            timer_path.write_text("OnCalendar=*-*-* 02:00:00\n", encoding="utf-8")
            completed = subprocess.CompletedProcess([], 0, "", "")
            with patch.object(backup_manager.subprocess, "run", return_value=completed) as run:
                backup_manager.update_timer(True, "daily", timer_path)

            self.assertEqual(run.call_args_list, [
                call(["systemctl", "daemon-reload"], check=False, capture_output=True, text=True),
                call(["systemctl", "enable", "--now", "linux-monitor-backup.timer"],
                     check=False, capture_output=True, text=True),
            ])

    def test_configure_keeps_disabled_state_when_enabled_option_is_omitted(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "source"
            source.mkdir()
            destination = root / "archives"
            config_path = root / "config.json"
            config_path.write_text(json.dumps({
                "sources": [str(source)],
                "destination": str(destination),
                "retention": 7,
                "schedule": "daily",
                "enabled": False,
            }), encoding="utf-8")
            old_path = backup_manager.CONFIG_PATH
            backup_manager.CONFIG_PATH = config_path
            args = argparse.Namespace(
                sources_json=json.dumps([str(source)]),
                destination=str(destination),
                retention=7,
                schedule="weekly",
                enabled=None,
            )
            try:
                with patch.object(backup_manager, "update_timer") as update_timer, \
                     redirect_stdout(StringIO()):
                    backup_manager.configure(args)
                self.assertFalse(json.loads(config_path.read_text(encoding="utf-8"))["enabled"])
                update_timer.assert_called_once_with(False, "weekly")
            finally:
                backup_manager.CONFIG_PATH = old_path

    def test_load_config_rejects_root_as_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"
            config_path.write_text(
                '{"sources":["/"],"destination":"/tmp/archives","retention":7,"schedule":"daily"}',
                encoding="utf-8",
            )
            old_path = backup_manager.CONFIG_PATH
            backup_manager.CONFIG_PATH = config_path
            try:
                with self.assertRaisesRegex(backup_manager.BackupError, "racine est interdite"):
                    backup_manager.load_config()
            finally:
                backup_manager.CONFIG_PATH = old_path

    def test_load_config_rejects_backup_destination_inside_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "source"
            destination = source / "backups"
            source.mkdir()
            config_path = root / "config.json"
            config_path.write_text(json.dumps({
                "sources": [str(source)],
                "destination": str(destination),
                "retention": 7,
                "schedule": "daily",
            }), encoding="utf-8")
            old_path = backup_manager.CONFIG_PATH
            backup_manager.CONFIG_PATH = config_path
            try:
                with self.assertRaisesRegex(backup_manager.BackupError, "ne peut pas être incluse"):
                    backup_manager.load_config()
            finally:
                backup_manager.CONFIG_PATH = old_path

    def test_backup_id_pattern_rejects_path_traversal(self):
        self.assertIsNone(backup_manager.BACKUP_PATTERN.fullmatch("../../etc/passwd"))

    @unittest.skipUnless(os.name == "posix" and shutil.which("tar"), "Requires Linux tar.")
    def test_creates_and_lists_a_compressed_backup(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "source"
            source.mkdir()
            (source / "sample.txt").write_text("backup content", encoding="utf-8")
            config = {
                "sources": [str(source)],
                "destination": str(root / "archives"),
                "retention": 2,
                "schedule": "daily",
            }
            result = backup_manager.run_backup(config)
            backups = backup_manager.list_backups(config)
            self.assertEqual([result["id"]], [backup["id"] for backup in backups])
            self.assertGreater(result["sizeBytes"], 0)

    def test_restore_validation_rejects_parent_traversal(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            archive = Path(temp_dir) / "unsafe.tar.gz"
            with tarfile.open(archive, "w:gz") as stream:
                member = tarfile.TarInfo("../outside")
                member.size = 0
                stream.addfile(member, io.BytesIO())
            with self.assertRaisesRegex(backup_manager.BackupError, "traversée"):
                backup_manager.validate_archive(archive)


if __name__ == "__main__":
    unittest.main()

import io
import json
import importlib.util
import os
import shutil
import sys
import tempfile
import tarfile
import unittest
from pathlib import Path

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

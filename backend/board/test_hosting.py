import json
import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from . import upgrade
from .hosting import configure, mail_environment
from .upgrade import backup_database, migrate_with_backup

MAIL = {"host": "mail.example.test", "port": "587", "user": "noreply@example.test", "password": "test-only",
        "from": "noreply@example.test", "reply_to": "kontakt@example.test"}


class Hosting(SimpleTestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.state = self.home / "join-private" / "state"
        self.state.mkdir(parents=True)
        (self.home / "join-release" / "board").mkdir(parents=True)
        (self.home / "join-release" / "board" / "wsgi.py").touch()
        (self.state / "secret").write_text("test-secret", encoding="ascii")
        self.database = self.state / "join.sqlite3"
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("create table t (x)"); db.execute("insert into t values (1)"); db.commit()

    def write_mail(self, **changes):
        path = self.state / "mail.json"
        path.write_text(json.dumps({**MAIL, **changes}), encoding="utf-8")
        return path

    def test_missing_or_incomplete_mail_settings_fail_closed(self):
        with self.assertRaisesRegex(RuntimeError, "Missing Join mail settings"):
            mail_environment(self.state / "mail.json")
        with self.assertRaisesRegex(RuntimeError, "password"):
            mail_environment(self.write_mail(password=" "))

    def test_mail_settings_readable_by_others_are_refused_on_posix(self):
        path = self.write_mail()
        loose = SimpleNamespace(st_mode=0o100644)
        with mock.patch.object(os, "name", "posix"), mock.patch.object(Path, "stat", return_value=loose):
            with self.assertRaisesRegex(RuntimeError, "chmod 600"):
                mail_environment(path)

    def test_configure_sets_mail_and_paths(self):
        self.write_mail()
        with mock.patch.dict("os.environ", {}, clear=False), mock.patch.object(sys, "path", list(sys.path)):
            database = configure(self.home)
            self.assertEqual(os.environ["JOIN_SMTP_HOST"], "mail.example.test")
            self.assertEqual(os.environ["JOIN_REPLY_TO"], "kontakt@example.test")
            self.assertEqual(database, self.database)

    def test_backup_is_verified_and_never_overwritten(self):
        target = self.state / "before-test.sqlite3"
        backup_database(self.database, target)
        with closing(sqlite3.connect(target)) as db:
            self.assertEqual(db.execute("select x from t").fetchone(), (1,))
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            backup_database(self.database, target)

    def test_failed_verification_leaves_no_temporary_file(self):
        target = self.state / "before-bad.sqlite3"
        with mock.patch.object(upgrade, "passes_quick_check", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "verification failed"):
                backup_database(self.database, target)
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["join.sqlite3", "secret"])

    def run_migration(self, label="release-test", pending=True):
        calls = []
        with mock.patch.object(upgrade, "exclusive_lock", side_effect=lambda handle: calls.append("lock")), \
                mock.patch.object(upgrade, "pending_migrations", return_value=["0013"] if pending else []), \
                mock.patch("django.core.management.call_command", side_effect=lambda *a, **k: calls.append("migrate")):
            result = migrate_with_backup(self.database, label)
        return result, calls

    def test_migration_locks_backs_up_then_migrates(self):
        result, calls = self.run_migration()
        self.assertEqual(calls, ["lock", "migrate"])
        self.assertIn("before-release-test.sqlite3", result)
        self.assertTrue((self.state / "before-release-test.sqlite3").is_file())

    def test_current_schema_needs_no_backup(self):
        result, calls = self.run_migration(pending=False)
        self.assertEqual((result, calls), ("already current", ["lock"]))
        self.assertFalse((self.state / "before-release-test.sqlite3").exists())

    def test_reused_or_invalid_label_is_refused_before_migrating(self):
        self.run_migration()
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            self.run_migration()
        with self.assertRaises(ValueError):
            self.run_migration(label="../x")

"""Apply pending migrations once, under a process lock, after a verified SQLite backup."""
from contextlib import closing
from pathlib import Path
import os
import re
import sqlite3


LABEL = re.compile(r"[a-z0-9][a-z0-9-]{2,40}")


def passes_quick_check(connection):
    return connection.execute("PRAGMA quick_check").fetchone() == ("ok",)


def backup_database(database, target):
    """Copy a live SQLite file consistently (backup API) and verify the copy. Never overwrites a backup."""
    if target.exists():
        raise RuntimeError(f"{target.name} already exists. Use a new label.")
    temporary = target.with_suffix(".tmp")
    try:
        with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(temporary)) as copy:
            source.backup(copy)
            if not passes_quick_check(copy):
                raise RuntimeError("Backup verification failed")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def pending_migrations():
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    return executor.migration_plan(executor.loader.graph.leaf_nodes())


def exclusive_lock(handle):
    import fcntl
    fcntl.flock(handle, fcntl.LOCK_EX)


def migrate_with_backup(database, label):
    """Back up to before-<label>.sqlite3, then migrate. One label per upgrade, so every run has a fresh backup."""
    from django.core.management import call_command

    if not LABEL.fullmatch(label):
        raise ValueError("Label: 3-41 lowercase letters, digits or hyphens, e.g. release-20261219")
    state = Path(database).parent
    with (state / "migrate.lock").open("a") as lock:
        exclusive_lock(lock)
        if not pending_migrations():
            return "already current"
        backup = state / f"before-{label}.sqlite3"
        backup_database(database, backup)
        call_command("migrate", interactive=False, verbosity=1)
        return f"migrated, backup at {backup.name}"

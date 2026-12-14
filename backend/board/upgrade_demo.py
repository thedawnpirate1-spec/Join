"""Migrate an existing Hetzner demo database once, under a private process lock."""
from contextlib import closing
from pathlib import Path
import os
import sqlite3


def prepare_demo(database):
    from django.db import connection

    if "board_demowindow" in connection.introspection.table_names():
        return
    import fcntl
    from django.core.management import call_command

    state = Path(database).parent
    with (state / "demo-0003.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if "board_demowindow" in connection.introspection.table_names():
            return
        backup = state / "before-demo-0003.sqlite3"
        if not backup.exists():
            temporary = backup.with_suffix(".tmp")
            with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(temporary)) as target:
                source.backup(target)
                if target.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise RuntimeError("Backup verification failed")
            os.replace(temporary, backup)
        call_command("migrate", "board", "0003_demowindow", interactive=False, verbosity=0)

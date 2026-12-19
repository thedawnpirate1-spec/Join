#!/usr/bin/python3
"""Run once on the server during the maintenance window: python3 ~/join-release/join-migrate.py <label>"""
import os
import sys
from pathlib import Path


def main():
    os.umask(0o077)
    sys.path.insert(0, str(Path.home() / "join-release"))
    from board.hosting import configure
    database = configure()
    import django
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "board.settings")
    django.setup()
    from board.upgrade import migrate_with_backup
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 ~/join-release/join-migrate.py <new-label>")
    print(migrate_with_backup(database, sys.argv[1]))


if __name__ == "__main__":
    main()

"""Exercise simultaneous guest logins against a real, disposable SQLite file."""
import os
import sqlite3
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

import django
from django.core.management import call_command
from django.db import connections
from django.test import Client
from django.utils import timezone


def main():
    with TemporaryDirectory() as tmp:
        os.environ.update(
            DJANGO_SETTINGS_MODULE="board.settings", JOIN_LOCAL="1",
            JOIN_HOSTS="testserver", JOIN_DATABASE=str(Path(tmp) / "race.sqlite3"),
        )
        django.setup()
        from board.models import DemoWindow, Task
        from board.upgrade_demo import prepare_demo

        call_command("migrate", interactive=False, verbosity=0)
        from django.db.migrations.executor import MigrationExecutor
        from board.release import require_current_schema
        call_command("migrate", "board", "0002_demo", interactive=False, verbosity=0)
        apps = MigrationExecutor(connections["default"]).loader.project_state([("board", "0002_demo")]).apps
        old_task = apps.get_model("board", "Task")
        member = old_task.objects.create(workspace="members", title="Before upgrade", priority="low")
        if os.name == "posix":
            # The Linux CGI host upgrades a populated installation with no shell access.
            prepare_demo(os.environ["JOIN_DATABASE"])
            prepare_demo(os.environ["JOIN_DATABASE"])
            member.refresh_from_db()
            with closing(sqlite3.connect(Path(tmp) / "before-demo-0003.sqlite3")) as backup:
                row = backup.execute("SELECT title FROM board_task WHERE workspace='members'").fetchone()
                if row != ("Before upgrade",):
                    raise AssertionError("Missing member data in the pre-upgrade backup")
        try:
            require_current_schema()
        except RuntimeError:
            pass
        else:
            raise AssertionError("Outdated board schema accepted")
        call_command("migrate", "board", "0006_task_version", interactive=False, verbosity=0)
        apps = MigrationExecutor(connections["default"]).loader.project_state([("board", "0006_task_version")]).apps
        users = [apps.get_model("auth", "User").objects.create(username=name) for name in ("Ada", "Ben")]
        for order in (users, users[::-1]):
            team = apps.get_model("board", "Team").objects.create(name="Legacy")
            for user in order:
                apps.get_model("board", "Membership").objects.create(team=team, user=user)
        call_command("migrate", interactive=False, verbosity=0)
        require_current_schema()
        from board.models import Membership
        if list(Membership.objects.values_list("role", flat=True)) != ["owner", "member"] * 2:
            raise AssertionError("Existing teams lost their original owners")
        if not Task.objects.filter(pk=member.pk, title="Before upgrade", version=1).exists():
            raise AssertionError("Archived data changed during upgrade")
        DemoWindow.objects.create(workspace="demo", started_at=timezone.now() - timedelta(days=2))
        initial_ids = set(Task.objects.values_list("pk", flat=True))
        barrier = Barrier(2, timeout=10)

        def login():
            try:
                client = Client()
                barrier.wait()
                response = client.post("/api/join/auth/guest/")
                if response.status_code != 200:
                    raise AssertionError(response.status_code)
                return {task["id"] for task in client.get("/api/join/tasks/").json()}
            finally:
                connections.close_all()

        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = [pool.submit(login) for _ in range(2)]
                first, second = [future.result() for future in results]
            if first != second or len(first) != 3 or first.intersection(map(str, initial_ids)):
                raise AssertionError("Guest sessions did not see the same fresh demo")
            print("Two concurrent guest logins saw the same three new tasks.")
        finally:
            connections.close_all()


if __name__ == "__main__":
    main()

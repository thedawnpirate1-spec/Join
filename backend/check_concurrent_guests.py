"""Exercise simultaneous guest logins against a real, disposable SQLite file."""
import os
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

        call_command("migrate", interactive=False, verbosity=0)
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

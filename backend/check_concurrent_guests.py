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


def check_catalog_races(user):
    """Use separate connections and the real file-backed SQLite transaction mode."""
    from board.models import Board, Project
    from board.workspaces import personal_key

    if connections["default"].settings_dict["OPTIONS"]["transaction_mode"] != "IMMEDIATE":
        raise AssertionError("Recheck catalog serialization if the transaction mode changes")

    def race(first, second):
        barrier = Barrier(2, timeout=10)

        def patch(path, data):
            try:
                client = Client()
                client.force_login(user)
                barrier.wait()
                return client.patch("/api/join/projects/" + path, data,
                                    content_type="application/json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(patch, *args) for args in (first, second)]
            return [job.result() for job in jobs]

    projects = Project.objects.filter(workspace=personal_key(user))
    a, b = [Project.objects.create(name=name, workspace=personal_key(user)) for name in ("One", "Two")]
    statuses = race((f"{a.pk}/", {"name": "Same"}), (f"{b.pk}/", {"name": "SAME"}))
    if sorted(statuses) != [200, 400] or projects.filter(name__iexact="same").count() != 1:
        raise AssertionError(f"Duplicate project name accepted: {statuses}")
    left, right = [Board.objects.create(project=a, name=name) for name in ("Left", "Right")]
    paths = [f"{a.pk}/boards/{row.pk}/" for row in (left, right)]
    statuses = race((paths[0], {"name": "New"}), (paths[1], {"name": "NEW"}))
    if sorted(statuses) != [200, 400] or a.boards.filter(name__iexact="new").count() != 1:
        raise AssertionError(f"Duplicate board name accepted: {statuses}")
    left.refresh_from_db()
    previous = left.name
    archive, rename = race((f"{a.pk}/", {"archived": True}), (paths[0], {"name": "Changed"}))
    left.refresh_from_db()
    a.refresh_from_db()
    if archive != 200 or not a.archived or (rename, left.name) not in [(200, "Changed"), (409, previous)]:
        raise AssertionError(f"Archive and rename were not serialized: {archive}, {rename}")
    print("Concurrent renames and project archival preserved catalog state.")


def check_comment_race(team_id, board_id, task, users):
    """Post to one upgraded project task from two independent sessions."""
    barrier = Barrier(2, timeout=10)

    def post(user, extra=None, last_slot=False):
        try:
            client = Client()
            client.force_login(user)
            barrier.wait()
            response = client.post(
                f"/api/join/tasks/{task.pk}/comments/", {"text": user.username, **(extra or {})},
                content_type="application/json", HTTP_X_JOIN_TEAM=str(team_id),
                HTTP_X_JOIN_BOARD=str(board_id),
            )
            if last_slot:
                if response.status_code == 429 and int(response["Retry-After"]) <= 0:
                    raise AssertionError("Missing retry delay")
                return response.status_code
            if response.status_code not in ((200, 201) if extra else (201,)):
                raise AssertionError(f"Comment failed: {response.status_code}")
            return response.json()["id"]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(post, users))
    rows = list(task.comments.values_list("id", "author_id", "text"))
    expected = [(pk, user.pk, user.username) for pk, user in zip(ids, users)]
    task.refresh_from_db()
    if rows != sorted(expected) or task.version != 3:
        raise AssertionError("Concurrent posts lost a comment, changed its author or edited the task")
    print("Both concurrent posts survived with the correct authors and unchanged task version.")

    from uuid import uuid4
    from board.models import Membership, Notification
    target = Membership.objects.get(team_id=team_id, user=users[1])
    payload = {"request_id": str(uuid4()), "mention_ids": [target.pk]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, retry = pool.map(post, [users[0]] * 2, [payload] * 2)
    if first != retry or task.comments.count() != 3:
        raise AssertionError("Simultaneous retries must return the same new comment")
    Notification.objects.get(comment_id=first, recipient=target)
    print("Two concurrent retries produced one comment and one delivery.")

    from board.models import CommentCharge
    from board.comment_limits import POST_LIMIT
    writer = users[0]
    charges = CommentCharge.objects.filter(author=writer)
    if charges.count() != 2:
        raise AssertionError("Concurrent retries consumed extra capacity")
    CommentCharge.objects.bulk_create([
        CommentCharge(author=writer, at=timezone.now(), deliveries=0)
        for _ in range(POST_LIMIT - 3)
    ])
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda user: post(user, last_slot=True), [writer] * 2))
    if sorted(results) != [201, 429] or charges.count() != POST_LIMIT or task.comments.count() != 4:
        raise AssertionError("Two simultaneous posts must compete for one final slot")
    print("Exactly one writer obtained the final comment slot.")


def check_inbox_snapshot(user):
    """A poll must hold a snapshot but leave the writer reservation available."""
    from unittest.mock import patch
    from board.notifications import visible_notifications

    client = Client()
    client.force_login(user)
    db = connections["default"]

    def probe(reader):
        visible = visible_notifications(reader)
        if not db.connection.in_transaction:
            raise AssertionError("Visibility and delivery must share one snapshot")
        with closing(sqlite3.connect(os.environ["JOIN_DATABASE"], timeout=0)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            writer.rollback()
        return visible

    with patch("board.notifications.visible_notifications", side_effect=probe) as checked:
        response = client.get("/api/join/notifications/")
        checked.assert_called_once()
    if response.json()["unread"] != 1 or db.transaction_mode != "IMMEDIATE":
        raise AssertionError("Poll lost the mention or changed subsequent write transactions")
    print("Inbox snapshot left the SQLite writer reservation available.")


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
        call_command("migrate", "board", "0007_team_roles", interactive=False, verbosity=0)
        apps = MigrationExecutor(connections["default"]).loader.project_state([("board", "0007_team_roles")]).apps
        expected = []
        for key in (f"user:{users[0].pk}", f"team:{team.pk}"):
            task = apps.get_model("board", "Task").objects.create(
                workspace=key, title="Original", priority="low", version=4, position=5)
            contact = apps.get_model("board", "Contact").objects.create(
                workspace=key, first_name="Ada", email="ada@example.com")
            task.contacts.add(contact)
            child = apps.get_model("board", "Subtask").objects.create(
                workspace=key, task=task, title="Check", done=True)
            expected.append((key, task.pk, contact.pk, child.pk))
        previous = "0008_projects_and_boards"
        call_command("migrate", "board", previous, interactive=False, verbosity=0)
        apps = MigrationExecutor(connections["default"]).loader.project_state([("board", previous)]).apps
        project = apps.get_model("board", "Project").objects.create(workspace=f"team:{team.pk}", name="Original")
        board = apps.get_model("board", "Board").objects.create(project=project, name="Original")
        original = apps.get_model("board", "Task").objects.create(
            workspace=f"board:{board.pk}", title="Existing", priority="low", version=3)
        previous = "0009_task_comments"
        call_command("migrate", "board", previous, interactive=False, verbosity=0)
        apps = MigrationExecutor(connections["default"]).loader.project_state([("board", previous)]).apps
        comments = apps.get_model("board", "Comment").objects
        if comments.exists():
            raise AssertionError("Unexpected comments after upgrading from 0008")
        saved = comments.create(task_id=expected[-1][1], author_id=users[0].pk, text="@Ada")
        previous = "0010_comment_mentions"
        call_command("migrate", "board", previous, interactive=False, verbosity=0)
        apps = MigrationExecutor(connections["default"]).loader.project_state([("board", previous)]).apps
        old = apps.get_model("board", "Comment").objects.create(
            task_id=saved.task_id, author_id=users[0].pk, text="Before inbox")
        recipient = apps.get_model("board", "Membership").objects.get(team_id=team.pk, user_id=users[1].pk)
        old.mentions.add(recipient)
        call_command("migrate", interactive=False, verbosity=0)
        require_current_schema()
        from board.models import Notification, TaskActivity
        if TaskActivity.objects.exists():
            raise AssertionError("Upgrade invented historical events")
        if Notification.objects.exists():
            raise AssertionError("Upgrade delivered a historical mention")
        from board.models import Board, Comment
        Board.objects.get(pk=board.pk, project__workspace=f"team:{team.pk}", project_id=project.pk)
        upgraded = Task.objects.get(pk=original.pk, workspace=f"board:{board.pk}", title="Existing", version=3)
        Comment.objects.get(pk=old.pk, mentions=recipient.pk, text="Before inbox")
        retained = Comment.objects.get(pk=saved.pk, task_id=saved.task_id, author_id=users[0].pk, text="@Ada")
        if retained.mentions.exists():
            raise AssertionError("Existing text generated mentions during upgrade")
        from board.models import Subtask
        for key, task_id, contact_id, child_id in expected:
            task = Task.objects.get(pk=task_id, workspace=key, title="Original", version=4, position=5)
            task.contacts.get(pk=contact_id, workspace=key)
            Subtask.objects.get(pk=child_id, workspace=key, task=task, done=True)
        print("Existing private and team boards retained task versions, positions and relations.")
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
            from django.contrib.auth.models import User
            writers = [User.objects.get(pk=user.pk) for user in users]
            check_comment_race(team.pk, board.pk, upgraded, writers)
            check_inbox_snapshot(writers[1])
            check_catalog_races(writers[0])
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

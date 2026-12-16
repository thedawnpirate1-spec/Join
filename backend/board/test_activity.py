from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase

from .models import Board, Membership, Project, Task, Team


class ActivityTests(TestCase):
    root = "/api/join/tasks/"

    def setUp(self):
        self.team = Team.objects.create(name="Studio")
        self.writer = User.objects.create_user("writer@example.com", first_name="Ada")
        self.viewer = User.objects.create_user("reader", first_name="Bo")
        Membership.objects.create(team=self.team, user=self.writer)
        Membership.objects.create(team=self.team, user=self.viewer, role="viewer")
        self.client.force_login(self.writer)
        self.headers = {"HTTP_X_JOIN_TEAM": str(self.team.pk)}
        self.task = self.create()
        self.url = self.root + str(self.task.pk) + "/"

    def create(self):
        response = self.client.post(self.root, {"title": "Private text", "priority": "low"},
                                    content_type="application/json", **self.headers)
        self.assertEqual(response.status_code, 201)
        return Task.objects.get(pk=response.json()["id"])

    def read(self, query="", status=200):
        response = self.client.get(self.url + "activity/" + query, **self.headers)
        self.assertEqual(response.status_code, status)
        if status == 200:
            self.assertEqual(response["Cache-Control"], "no-store")
            return response.json()

    def update(self, version, **data):
        return self.client.patch(self.url, {"version": version, **data},
                                 content_type="application/json", **self.headers).status_code

    def test_create_edit_move_and_anonymize(self):
        self.assertEqual(self.update(1, title="New title"), 200)
        self.assertEqual(self.update(2, status="done"), 200)
        self.assertEqual(self.update(2, status="todo"), 409)
        self.assertEqual(self.update(3, status="invalid"), 400)
        self.assertEqual(self.client.post(self.url + "comments/", {"text": "Hidden body"},
                                        content_type="application/json", **self.headers).status_code, 201)
        moved, created = self.read()["results"]
        self.assertEqual([created["kind"], moved["kind"]], ["created", "moved"])
        self.assertEqual((moved["from_status"], moved["status"]), ("todo", "done"))
        self.assertEqual(set(moved), {"id", "kind", "actor", "created_at", "from_status",
                                      "status", "from_position", "position"})
        self.assertEqual(created["actor"], "Ada")
        self.assertTrue(created["created_at"])
        self.client.force_login(self.viewer)
        self.assertEqual(self.update(3, status="todo"), 403)
        self.assertEqual(self.read()["results"], [moved, created])
        self.writer.delete()
        self.assertEqual([row["actor"] for row in self.read()["results"]], ["Deleted user"] * 2)

    def test_bulk_moves_rollback_and_unchanged_rows(self):
        other = self.create()

        def move(version, second_version, position):
            rows = [{"id": str(self.task.pk), "status": "in_progress", "position": position, "version": version},
                    {"id": str(other.pk), "status": "todo", "position": 0, "version": second_version}]
            return self.client.post(self.root + "positions/", rows, content_type="application/json",
                                    **self.headers).status_code

        self.assertEqual(move(1, 1, 0), 204)
        self.assertEqual(move(2, 1, 1), 409)
        self.task.refresh_from_db()
        self.assertEqual((self.task.version, self.task.position), (2, 0))
        self.assertEqual(len(self.read()["results"]), 2)
        self.assertEqual(move(2, 2, 1), 204)
        rows = self.read()["results"]
        self.assertEqual([row["kind"] for row in rows], ["moved", "moved", "created"])
        self.assertEqual((rows[0]["from_position"], rows[0]["position"]), (0, 1))
        self.assertEqual(other.activity.count(), 1)

    def test_bulk_rejects_repeated_task_even_with_consecutive_versions(self):
        other = self.create()
        rows = [
            {"id": str(other.pk), "status": "done", "position": 0, "version": 1},
            {"id": str(self.task.pk), "status": "in_progress", "position": 0, "version": 1},
            {"id": self.task.pk.hex, "status": "done", "position": 1, "version": 2},
        ]
        response = self.client.post(self.root + "positions/", rows, content_type="application/json",
                                    **self.headers)
        self.assertEqual(response.status_code, 400)
        for task in (self.task, other):
            task.refresh_from_db()
            self.assertEqual((task.version, task.status, task.position), (1, "todo", 0))
            self.assertEqual(task.activity.count(), 1)

    def test_history_failure_rolls_back_task(self):
        from .models import TaskActivity
        with patch.object(TaskActivity.objects, "create", side_effect=RuntimeError("storage")):
            with self.assertRaisesRegex(RuntimeError, "storage"):
                self.update(1, status="done")
            with self.assertRaisesRegex(RuntimeError, "storage"):
                self.create()
        self.task.refresh_from_db()
        self.assertEqual((self.task.version, self.task.status), (1, "todo"))
        self.assertEqual(Task.objects.filter(workspace=self.team.workspace).count(), 1)
        self.assertEqual(self.task.activity.count(), 1)

    def test_guest_has_no_history(self):
        guest = Client()
        self.assertEqual(guest.post("/api/join/auth/guest/").status_code, 200)
        result = guest.post(self.root, {"title": "Guest", "priority": "low"}, content_type="application/json")
        self.assertEqual(result.status_code, 201)
        task = Task.objects.get(pk=result.json()["id"])
        self.assertFalse(task.activity.exists())
        self.assertEqual(guest.get(f"{self.root}{task.pk}/activity/").status_code, 403)

    def test_project_scope_and_cleanup(self):
        from .models import TaskActivity
        project = Project.objects.create(name="Studio", workspace=self.team.workspace)
        board = Board.objects.create(project=project, name="Design")
        self.headers["HTTP_X_JOIN_BOARD"] = str(board.pk)
        self.read(status=404)
        task = self.create()
        self.url = self.root + str(task.pk) + "/"
        self.assertEqual(len(self.read()["results"]), 1)
        self.client.force_login(self.viewer)
        self.assertEqual(len(self.read()["results"]), 1)
        for parent in (project, board):
            parent.archived = True
            parent.save()
            self.read(status=403)
            parent.archived = False
            parent.save()
        Membership.objects.filter(user=self.viewer).delete()
        self.read(status=403)
        self.headers.clear()
        self.read(status=404)
        task_id = task.pk
        task.delete()
        self.assertFalse(TaskActivity.objects.filter(task_id=task_id).exists())
        self.assertEqual(TaskActivity.objects.count(), 1)

    def test_personal_scope_and_stable_pages(self):
        self.headers.clear()
        self.read(status=404)
        task = self.create()
        self.url = self.root + str(task.pk) + "/"
        for version in range(1, 21):
            self.assertEqual(self.update(version, position=version), 200)
        first = self.read()
        self.assertEqual(len(first["results"]), 20)
        self.assertEqual(self.update(21, position=21), 200)
        last = self.read(f"?before={first['next_before']}")
        self.assertIsNone(last["next_before"])
        self.assertEqual([row["position"] for row in first["results"] + last["results"]], list(range(20, -1, -1)))
        self.read("?before=-1", 400)
        self.client.force_login(self.viewer)
        self.read(status=404)
        self.assertEqual(Client().get(self.url + "activity/").status_code, 403)

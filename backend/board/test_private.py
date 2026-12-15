from django.contrib.auth.models import User
from django.test import TestCase

from .models import Contact, Subtask, Task


class PrivateBoards(TestCase):
    root = "/api/join/"

    def setUp(self):
        self.a = User.objects.create_user("a@example.com", first_name="Alice")
        self.b = User.objects.create_user("b@example.com", first_name="Bob")
        self.client.force_login(self.a)
        self.contact = self.create("contacts", first_name="Alice", email="alice@example.com")
        self.task = self.create("tasks", title="Private", priority="low", contact_ids=[self.contact])
        self.sub = self.create("subtasks", task_id=self.task, title="Private step")

    def create(self, resource, **data):
        response = self.client.post(self.root + resource + "/", data, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        return response.json()["id"]

    def test_isolation_and_atomic_positions(self):
        self.client.force_login(self.b)
        for resource, key in (("contacts", self.contact), ("tasks", self.task), ("subtasks", self.sub)):
            url = self.root + resource + "/"
            self.assertEqual(self.client.get(url).json(), [])
            detail = url + key + "/"
            self.assertEqual(self.client.get(detail).status_code, 404)
            self.assertEqual(self.client.patch(detail, {}, content_type="application/json").status_code, 404)
            self.assertEqual(self.client.delete(detail).status_code, 404)
        for resource, data in (
            ("tasks", {"title": "Bad", "priority": "low", "contact_ids": [self.contact]}),
            ("subtasks", {"title": "Bad", "task_id": self.task}),
        ):
            response = self.client.post(self.root + resource + "/", data, content_type="application/json")
            self.assertEqual(response.status_code, 400)
        own = self.create("tasks", title="Other", priority="low", workspace="members")
        moves = [{"id": key, "status": "done", "position": 1} for key in (own, self.task)]
        response = self.client.post(self.root + "tasks/positions/", moves, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Task.objects.get(pk=own).status, "todo")
        self.assertNotEqual(Task.objects.get(pk=own).workspace, "members")
        self.client.force_login(self.a)
        self.assertEqual([row["id"] for row in self.client.get(self.root + "tasks/").json()], [self.task])

    def test_legacy_session_never_selects_the_shared_archive(self):
        archived = Task.objects.create(workspace="members", title="Original", priority="medium")
        archived.contacts.add(Contact.objects.create(workspace="members", first_name="Original", email="old@example.com"))
        Subtask.objects.create(workspace="members", task=archived, title="Archived")
        session = self.client.session
        session["workspace"] = "members"
        session.save()
        self.assertEqual(self.client.get(self.root + f"tasks/{archived.pk}/").status_code, 404)
        self.client.force_login(self.b)
        for resource in ("tasks", "contacts", "subtasks"):
            self.assertEqual(self.client.get(self.root + resource + "/").json(), [])
        self.assertEqual(archived.contacts.count(), 1)
        self.assertEqual(archived.subtask_set.count(), 1)
        self.client.logout()
        session = self.client.session
        session.update({"workspace": "members", "display_name": "Old"})
        session.save()
        self.assertEqual(self.client.get(self.root + "tasks/").status_code, 403)
        self.assertIsNone(self.client.get(self.root + "auth/session/").json()["name"])

import re
from django.core import mail
from django.test import Client, TestCase


class JoinFlow(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.root = "/api/join/"
        self.client.get(self.root + "auth/session/")

    def send(self, path, body=None, method="post", status=200):
        response = getattr(self.client, method)(
            self.root + path, data=body, content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["join_csrf"].value,
        )
        self.assertEqual(response.status_code, status, response.content[:500])
        return response.json() if response.content else None

    def test_session_reads_do_not_consume_login_quota(self):
        for _ in range(65):
            response = self.client.get(self.root + "auth/session/")
            self.assertEqual(response.status_code, 200)
        self.send("auth/guest/")

    def test_guest_board_and_csrf(self):
        self.assertEqual(self.client.get(self.root + "tasks/").status_code, 403)
        self.assertEqual(self.client.post(self.root + "auth/guest/").status_code, 403)
        self.send("auth/guest/")
        self.assertEqual(self.client.post(self.root + "tasks/").status_code, 403)
        contact = self.send("contacts/", {"first_name": "Test", "email": "test@example.com"}, status=201)
        task = self.send("tasks/", {"title": "Plan", "priority": "low", "contact_ids": [contact["id"]]}, status=201)
        sub = self.send("subtasks/", {"task_id": task["id"], "title": "Review"}, status=201)
        self.send("subtasks/" + sub["id"] + "/", {"done": True}, "patch")
        change = {"id": task["id"], "version": task["version"], "status": "done", "position": 3}
        self.send("tasks/positions/", [change], status=204)
        change["version"] += 1
        self.send("tasks/positions/", [{**change, "status": "todo"}, {**change, "id": "00000000-0000-0000-0000-000000000000"}], status=400)
        detail = "tasks/" + task["id"] + "/"
        self.assertEqual(self.client.get(self.root + detail).json()["status"], "done")
        removed = self.send("subtasks/", {"task_id": task["id"], "title": "Already gone"}, status=201)
        self.send("subtasks/" + removed["id"] + "/", method="delete", status=204)
        self.send(detail + "?version=" + str(change["version"]), method="delete", status=204)
        self.assertEqual(self.client.get(self.root + "subtasks/" + sub["id"] + "/").status_code, 404)

    def test_registered_board_separate_from_guests(self):
        self.send("auth/guest/")
        contact = self.client.get(self.root + "contacts/").json()[0]
        self.send("auth/logout/", status=204)
        credentials = {"email": "dev@example.com", "password": "valid-password"}
        self.send("auth/signup/", {"email": credentials["email"], "name": "Dev"}, status=202)
        uid, token = re.search(r"#(\S+)", mail.outbox[-1].body).group(1).split("/")
        self.send("auth/verify/", {"uid": uid, "token": token, "password": credentials["password"]}, status=204)
        self.send("auth/login/", credentials)
        self.assertEqual(self.client.get(self.root + "auth/session/").json()["name"], "Dev")
        self.assertEqual(self.client.get(self.root + "contacts/" + contact["id"] + "/").status_code, 404)
        self.send("tasks/", {"title": "Invalid assignment", "priority": "low", "contact_ids": [contact["id"]]}, status=400)
        self.send("auth/logout/", status=204)
        self.assertEqual(self.client.get(self.root + "contacts/").status_code, 403)

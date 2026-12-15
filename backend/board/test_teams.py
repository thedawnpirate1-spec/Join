from django.contrib.auth.models import User
from django.test import TestCase
from django.core import mail
from django.utils import timezone
from unittest.mock import patch

from .models import Task



class Teams(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("a@example.com", email="a@example.com", first_name="Ada")
        self.other = User.objects.create_user("b@example.com", email="b@example.com", first_name="Ben")
        self.client.force_login(self.owner)
        self.url = "/api/join/teams/"
        self.tasks = "/api/join/tasks/"
        response = self.post("", name="Design")
        self.assertEqual(response.status_code, 201)
        self.team = response.json()["id"]
        self.headers = {"HTTP_X_JOIN_TEAM": self.team}

    def post(self, action, **data):
        return self.client.post(self.url + action, data, content_type="application/json")

    def test_workspace_selection(self):
        self.assertEqual(self.post("", name=" ").status_code, 400)
        self.assertEqual(self.client.get(self.url).json()[0]["members"], ["Ada"])
        data = {"title": "Shared", "priority": "low"}
        self.assertEqual(self.client.post(self.tasks, data, content_type="application/json", **self.headers).status_code, 201)
        self.assertEqual(self.client.get(self.tasks).json(), [])
        self.assertEqual(self.client.get(self.tasks, **self.headers).json()[0]["title"], "Shared")
        self.assertEqual(self.client.get(self.tasks, HTTP_X_JOIN_TEAM="members").status_code, 403)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).json(), [])
        self.assertEqual(self.client.get(self.tasks, **self.headers).status_code, 403)
        self.client.logout()
        self.client.post("/api/join/auth/guest/")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(self.tasks, **self.headers).status_code, 403)

    def invite(self):
        result = self.post(self.team + "/invite/", email=self.other.email.upper())
        self.assertEqual(result.status_code, 201)
        return mail.outbox[-1].body.split("#")[-1].strip()

    def test_invite(self):
        first = self.invite()
        self.assertEqual(self.post("accept/", token=first).status_code, 400)
        self.assertEqual(self.post(self.team + "/revoke/", email=self.other.email).status_code, 204)
        token = self.invite()
        self.client.force_login(self.other)
        self.assertEqual(self.post("accept/", token=first).status_code, 400)
        self.assertEqual(self.post("preview/", token=token).json(), {"name": "Design", "owner": "Ada"})
        self.assertEqual(self.client.get(self.tasks, **self.headers).status_code, 403)
        self.assertEqual(self.post("accept/", token=token).status_code, 200)
        self.assertEqual(self.post("accept/", token=token).status_code, 400)
        self.assertEqual(self.client.get(self.tasks, **self.headers).status_code, 200)
        self.assertEqual(self.post(self.team + "/invite/", email="new@example.com").status_code, 403)
        self.assertEqual(self.client.get(self.url).json()[0]["members"], ["Ada", "Ben"])

    def test_expired_invite(self):
        token = self.invite()
        self.client.force_login(self.other)
        future = timezone.now() + timezone.timedelta(days=8)
        with patch("django.utils.timezone.now", return_value=future):
            self.assertEqual(self.post("accept/", token=token).status_code, 400)

    def test_owner_exit_and_last_member_confirmation(self):
        token = self.invite()
        self.client.post(self.tasks, {"title": "Keep", "priority": "low"}, content_type="application/json", **self.headers)
        self.client.force_login(self.other)
        self.post("accept/", token=token)
        self.client.force_login(self.owner)
        leave = self.team + "/leave/"
        self.assertEqual(self.post(leave).status_code, 204)
        self.assertEqual(self.client.get(self.tasks, **self.headers).status_code, 403)
        self.client.force_login(self.other)
        self.assertTrue(self.client.get(self.url).json()[0]["owner"])
        self.assertEqual(self.client.get(self.tasks, **self.headers).json()[0]["title"], "Keep")
        self.assertEqual(self.post(leave).status_code, 409)
        self.assertEqual(self.post(leave, confirmation="DELETE").status_code, 204)
        self.assertFalse(Task.objects.filter(title="Keep").exists())

    def test_delete_owner_preserves_other_members(self):
        self.owner.set_password("example-test")
        self.owner.save()
        self.client.force_login(self.owner)
        def remove():
            return self.client.post("/api/join/auth/delete/", {"password": "example-test", "confirmation": "DELETE"},
                                    content_type="application/json")
        self.assertEqual(remove().status_code, 409)
        token = self.invite()
        self.client.force_login(self.other)
        self.post("accept/", token=token)
        self.client.force_login(self.owner)
        self.assertEqual(remove().status_code, 204)
        self.client.force_login(self.other)
        self.assertTrue(self.client.get(self.url).json()[0]["owner"])

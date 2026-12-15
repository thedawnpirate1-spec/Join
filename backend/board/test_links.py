from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase


class AccountLinks(TestCase):
    def setUp(self):
        cache.clear()
        self.email = "reader@example.com"

    def post(self, action, **data):
        return self.client.post(f"/api/join/auth/{action}/", data, content_type="application/json")

    def link(self, route):
        url = mail.outbox[-1].body.split()[-1]
        self.assertIn(f"/join/{route}#", url)
        uid, token = url.split("#")[1].split("/")
        return dict(uid=uid, token=token, password="new-password")

    def test_reset(self):
        user = User.objects.create_user(self.email, email=self.email, password="old-password")
        self.client.force_login(user)
        known = self.post("forgot", email=self.email)
        unknown = self.post("forgot", email="unknown@example.com")
        self.assertEqual((known.status_code, known.content), (202, unknown.content))
        self.assertEqual(unknown.status_code, 202)
        self.post("forgot", email=self.email)
        self.assertEqual(len(mail.outbox), 1)
        link = self.link("reset")
        with self.settings(PASSWORD_RESET_TIMEOUT=-1):
            self.assertEqual(self.post("reset", **link).status_code, 400)
        self.assertEqual(self.post("reset", **link).status_code, 204)
        self.assertEqual(self.client.get("/api/join/tasks/").status_code, 403)
        self.assertEqual(self.post("reset", **link).status_code, 400)
        self.assertTrue(self.client.login(username=self.email, password="new-password"))

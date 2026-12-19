import re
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
        url = re.search(r"https?://\S+#\S+", mail.outbox[-1].body).group()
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

    def test_confirm_and_resend(self):
        def signup():
            self.assertEqual(self.post("signup", name="Dev", email=self.email).status_code, 202)

        signup()
        old = self.link("verify")
        self.assertEqual(self.post("login", email=self.email, password=old["password"]).status_code, 403)
        self.assertEqual(self.post("reset", **old).status_code, 400)
        with self.settings(PASSWORD_RESET_TIMEOUT=-1):
            self.assertEqual(self.post("verify", **old).status_code, 400)
        cache.clear()
        signup()
        current = self.link("verify")
        self.assertEqual(self.post("verify", **old).status_code, 400)
        self.assertEqual(self.post("verify", **current).status_code, 204)
        self.assertEqual(self.post("verify", **current).status_code, 400)
        cache.clear()
        signup()
        self.assertEqual(len(mail.outbox), 2)
        self.assertTrue(self.client.login(username=self.email, password=current["password"]))

    def test_weak_password_is_rejected_on_the_password_field(self):
        self.assertEqual(self.post("signup", name="Dev", email=self.email).status_code, 202)
        link = self.link("verify")
        for weak in ("password123", "1234567890123", "reader@example.com"):
            response = self.post("verify", **{**link, "password": weak})
            self.assertEqual(response.status_code, 400)
            self.assertIn("password", response.json())
        self.assertEqual(self.post("verify", **{**link, "password": "orange-bicycle-42"}).status_code, 204)

    def test_mail_names_controller_and_reply_address(self):
        self.post("signup", name="Dev", email=self.email)
        message = mail.outbox[-1]
        self.assertIn("Join is operated by", message.body)
        self.assertIn("https://leonlammerich.com/datenschutz", message.body)
        self.assertEqual(message.reply_to, ["kontakt@leonlammerich.com"])

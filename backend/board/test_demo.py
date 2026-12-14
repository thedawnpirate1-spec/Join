from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from .models import Contact, Subtask, Task


class DemoResetTests(TestCase):
    def setUp(self):
        self.start = timezone.now()
        self.guest()
        self.marker = Task.objects.create(workspace="demo", title="Guest change", priority="low")
        self.member = Task.objects.create(workspace="members", title="Keep", priority="low")
        self.person = Contact.objects.create(workspace="members", first_name="Pat", email="pat@example.com")
        self.member.contacts.add(self.person)
        self.sub = Subtask.objects.create(workspace="members", title="Keep too", task=self.member)

    def guest(self, **elapsed):
        with patch("board.demo.timezone.now", return_value=self.start + timedelta(**elapsed)):
            self.assertEqual(self.client.post("/api/join/auth/guest/").status_code, 200)

    def test_only_guest_login_after_24_hours_resets(self):
        self.guest(hours=23, minutes=59, seconds=59)
        with patch("board.demo.timezone.now", return_value=self.start + timedelta(hours=24)):
            self.client.get("/api/join/auth/session/")
            self.client.get("/api/join/tasks/")
        self.assertTrue(Task.objects.filter(pk=self.marker.pk).exists())
        self.guest(hours=24)
        self.assertFalse(Task.objects.filter(pk=self.marker.pk).exists())
        demo = Task.objects.filter(workspace="demo")
        self.assertCountEqual(demo.values_list("status", flat=True), ["todo", "in_progress", "done"])
        self.assertEqual(Contact.objects.filter(workspace="demo").count(), 1)
        self.assertEqual(Subtask.objects.filter(workspace="demo").count(), 3)
        for task in demo:
            self.assertEqual(task.contacts.get().email, "alex@example.com")
            self.assertEqual(task.subtask_set.get().done, task.status == "done")
        self.assertEqual(self.member.contacts.get(), self.person)
        self.assertEqual(self.member.subtask_set.get(), self.sub)
        fresh = list(demo.values_list("pk", flat=True))
        self.guest(hours=24, seconds=1)
        self.assertCountEqual(Task.objects.filter(workspace="demo").values_list("pk", flat=True), fresh)

    def test_failure_rolls_back_and_next_login_retries(self):
        with patch("board.demo.seed_demo", side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                self.guest(hours=30)
        self.assertTrue(Task.objects.filter(pk=self.marker.pk).exists())
        self.guest(hours=30, seconds=1)
        self.assertFalse(Task.objects.filter(pk=self.marker.pk).exists())

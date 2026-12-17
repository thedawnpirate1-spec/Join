from datetime import timedelta
from unittest.mock import patch

from django.utils.timezone import now
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import Client, TestCase
from rest_framework.exceptions import NotAuthenticated

from .models import Board, Comment, CommentCharge, Membership, Notification, Project, Task, Team
from .workspaces import board_key


class NotificationTests(TestCase):
    inbox = "/api/join/notifications/"

    def setUp(self):
        self.team = Team.objects.create(name="Studio")
        self.author = User.objects.create_user("writer", first_name="Ada")
        self.owner = Membership.objects.create(team=self.team, user=self.author, role="owner")
        self.user = User.objects.create_user("reader")
        self.reader = Membership.objects.create(team=self.team, user=self.user, role="viewer")
        self.task = Task.objects.create(workspace=self.team.workspace, title="Review", priority="low")
        self.client.force_login(self.author)
        self.tab = Client()
        self.tab.force_login(self.user)
        self.payload = {"text": "Ready", "mention_ids": [self.reader.pk, self.reader.pk, self.owner.pk],
                        "request_id": str(uuid4())}
        self.headers = {"HTTP_X_JOIN_TEAM": str(self.team.pk)}

    def post(self):
        return self.client.post(f"/api/join/tasks/{self.task.pk}/comments/", self.payload,
                                content_type="application/json", **self.headers)

    def test_author_budget_replay_validation_and_other_boards(self):
        first = self.post()
        replay = self.payload.copy()
        self.payload = {"text": "No request id"}
        for _ in range(19):
            self.assertEqual(self.post().status_code, 201)
        self.assertEqual(self.post().status_code, 429)
        self.payload = replay
        retry = self.post()
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json(), first.json())
        self.assertEqual(self.client.get(f"/api/join/tasks/{self.task.pk}/comments/", **self.headers).status_code, 200)
        self.assertEqual(CommentCharge.objects.filter(author=self.author).count(), 20)
        self.payload["text"] = "Conflict"
        self.assertEqual(self.post().status_code, 400)
        self.payload = {"text": "New", "mention_ids": [self.reader.pk]}
        self.assertEqual(self.tab.post(f"/api/join/tasks/{self.task.pk}/comments/", self.payload,
                                       content_type="application/json", **self.headers).status_code, 403)
        self.assertFalse(CommentCharge.objects.filter(author=self.user).exists())
        self.reader.role = "member"
        self.reader.save()
        self.client.force_login(self.user)
        self.assertEqual(self.post().status_code, 201)
        self.client.force_login(self.author)
        project = Project.objects.create(workspace=self.team.workspace, name="Client")
        board = Board.objects.create(project=project, name="Planning")
        self.task = Task.objects.create(workspace=board_key(board.pk), title="Other", priority="low")
        self.headers["HTTP_X_JOIN_BOARD"] = str(board.pk)
        response = self.post()
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response["Retry-After"]), 0)
        self.assertFalse(self.task.comments.exists())
        self.assertEqual(Notification.objects.count(), 1)
        board.archived = True
        board.save()
        self.assertEqual(self.post().status_code, 403)

    def test_task_deletion_does_not_refund_and_revocation_blocks_replay(self):
        self.assertEqual(self.post().status_code, 201)
        self.owner.role = "viewer"
        self.owner.save()
        self.assertEqual(self.post().status_code, 403)
        self.task.delete()
        self.assertEqual(CommentCharge.objects.get().deliveries, 1)
        self.author.delete()
        self.assertFalse(CommentCharge.objects.exists())

    def test_atomic_delivery_limit_and_exact_expiry(self):
        members = [self.reader.pk] + [
            Membership.objects.create(team=self.team, user=User.objects.create_user(f"user{i}")).pk
            for i in range(99)
        ]
        start = now()
        with patch("board.api.comment_time", return_value=start) as clock:
            self.payload = {"text": "Full", "mention_ids": members}
            for _ in range(2):
                self.assertEqual(self.post().status_code, 201)
            self.payload = {"text": "Plain"}
            self.assertEqual(self.post().status_code, 201)
            self.payload = {"text": "Wait", "mention_ids": [self.reader.pk, self.reader.pk, self.owner.pk]}
            clock.return_value = start + timedelta(seconds=59.9)
            response = self.post()
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response["Retry-After"], "1")
            self.assertEqual(Comment.objects.count(), 3)
            self.assertEqual(Comment.mentions.through.objects.count(), 200)
            self.assertEqual(Notification.objects.count(), 200)
            self.assertEqual(CommentCharge.objects.count(), 3)
            clock.return_value = start + timedelta(seconds=60)
            self.assertEqual(self.post().status_code, 201)
            self.assertEqual(CommentCharge.objects.get().deliveries, 1)
            self.assertEqual(Notification.objects.count(), 201)

    def test_delivery_retry_and_recipient_only_reads(self):
        created = self.post()
        self.assertEqual(created.status_code, 201)
        retry = self.post()
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(created.json(), retry.json())
        self.payload["text"] = "Changed"
        self.assertEqual(self.post().status_code, 400)
        self.assertEqual(Comment.objects.count(), 1)
        item = Notification.objects.get()
        self.assertEqual(item.recipient, self.reader)
        url = f"{self.inbox}{item.pk}/read/"
        self.assertEqual(Client().get(self.inbox).status_code, 403)
        self.assertEqual(self.client.get(self.inbox).json()["results"], [])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertEqual(self.tab.get(self.inbox).json()["unread"], 1)
        self.assertEqual(self.tab.get(self.inbox).json()["results"][0]["title"], "Review")
        self.assertEqual(self.tab.get(url).status_code, 405)
        other = Client()
        other.force_login(self.user)
        for tab in (self.tab, other):
            result = tab.post(url)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json(), {"team": str(self.team.pk), "board": None, "task": str(self.task.pk),
                                             "comment": item.comment_id})
        self.assertEqual(self.tab.get(self.inbox).json()["unread"], 0)
        self.assertTrue(other.get(self.inbox).json()["results"][0]["read"])
        self.payload["text"] = "Ready"
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(other.get(self.inbox).json()["unread"], 0)

    def test_active_guest_cannot_list_or_acknowledge_member_notifications(self):
        self.assertEqual(self.post().status_code, 201)
        item = Notification.objects.get(recipient=self.reader, read=False)
        url = f"{self.inbox}{item.pk}/read/"
        tab = Client(enforce_csrf_checks=True)

        def post_with_csrf(path):
            return tab.post(path, HTTP_X_CSRFTOKEN=tab.cookies["join_csrf"].value)

        tab.get("/api/join/auth/session/")
        self.assertEqual(post_with_csrf("/api/join/auth/guest/").status_code, 200)
        self.assertEqual(tab.get("/api/join/auth/session/").json(), {"name": "Guest", "member": False})
        self.assertEqual(tab.get("/api/join/tasks/").status_code, 200)

        for response in (tab.get(self.inbox), post_with_csrf(url)):
            with self.subTest(method=response.request["REQUEST_METHOD"]):
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json(), {"detail": str(NotAuthenticated.default_detail)})
        item.refresh_from_db()
        self.assertFalse(item.read)

        tab.force_login(self.user)
        tab.get("/api/join/auth/session/")
        page = tab.get(self.inbox).json()
        self.assertEqual(page["unread"], 1)
        self.assertEqual(page["results"][0]["id"], item.pk)
        self.assertEqual(post_with_csrf(url).status_code, 200)
        item.refresh_from_db()
        self.assertTrue(item.read)
        self.assertEqual(tab.get(self.inbox).json()["unread"], 0)

    def test_mark_read_requires_csrf(self):
        self.assertEqual(self.post().status_code, 201)
        item = Notification.objects.get()
        url = f"{self.inbox}{item.pk}/read/"
        tab = Client(enforce_csrf_checks=True)
        tab.force_login(self.user)
        tab.get("/api/join/auth/session/")
        self.assertEqual(tab.post(url).status_code, 403)
        item.refresh_from_db()
        self.assertFalse(item.read)
        self.assertEqual(tab.post(url, HTTP_X_CSRFTOKEN=tab.cookies["join_csrf"].value).status_code, 200)
        item.refresh_from_db()
        self.assertTrue(item.read)

    def test_delivery_failure_rolls_back_comment_and_mentions(self):
        with patch.object(Notification.objects, "bulk_create", side_effect=RuntimeError("delivery")):
            with self.assertRaisesRegex(RuntimeError, "delivery"):
                self.post()
        self.assertFalse(CommentCharge.objects.exists())
        self.assertFalse(Comment.objects.exists())
        self.assertFalse(Comment.mentions.through.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertEqual(self.post().status_code, 201)

    def test_board_and_project_archive_restore_and_task_deletion(self):
        project = Project.objects.create(workspace=self.team.workspace, name="Client")
        board = Board.objects.create(project=project, name="Planning")
        self.task.workspace = board_key(board.pk)
        self.task.save()
        self.headers["HTTP_X_JOIN_BOARD"] = str(board.pk)
        self.assertEqual(self.post().status_code, 201)
        url = f"{self.inbox}{Notification.objects.get().pk}/read/"
        preview = self.tab.get(self.inbox).json()["results"][0]
        self.assertEqual((preview["team"], preview["board"]), (str(self.team.pk), str(board.pk)))
        for parent in (project, board):
            parent.archived = True
            parent.save()
            page = self.tab.get(self.inbox).json()
            self.assertEqual((page["unread"], page["results"]), (0, []))
            self.assertEqual(self.tab.post(url).status_code, 404)
            parent.archived = False
            parent.save()
            self.assertEqual(self.tab.get(self.inbox).json()["unread"], 1)
        self.assertEqual(self.tab.post(url).json()["board"], str(board.pk))
        self.task.delete()
        self.assertFalse(Notification.objects.exists())
        self.assertEqual(self.tab.post(url).status_code, 404)

    def test_rejoining_does_not_restore_deliveries(self):
        self.assertEqual(self.post().status_code, 201)
        url = f"{self.inbox}{Notification.objects.get().pk}/read/"
        self.reader.delete()
        Membership.objects.create(user=self.user, team=self.team)
        self.assertEqual(self.tab.get(self.inbox).json()["unread"], 0)
        self.assertEqual(self.tab.post(url).status_code, 404)
        self.assertFalse(Notification.objects.exists())

    def test_other_mentions_are_unaffected_and_pages_do_not_overlap(self):
        second = Membership.objects.create(team=self.team, user=User.objects.create_user("second"))
        self.payload["mention_ids"].append(second.pk)
        start = now()
        for i in range(21):
            self.payload["request_id"] = str(uuid4())
            with patch("board.api.comment_time", return_value=start + timedelta(seconds=4 * i)):
                self.assertEqual(self.post().status_code, 201)
        page = self.tab.get(self.inbox).json()
        self.assertEqual(page["unread"], 21)
        self.assertEqual(len(page["results"]), 20)
        last = self.tab.get(self.inbox, {"before": page["next_before"]}).json()
        self.assertEqual(len(last["results"]), 1)
        self.assertNotIn(last["results"][0]["id"], [row["id"] for row in page["results"]])
        self.assertEqual(self.tab.post(f"{self.inbox}{last['results'][0]['id']}/read/").status_code, 200)
        self.assertEqual(self.tab.get(self.inbox).json()["unread"], 20)
        self.assertEqual(Notification.objects.filter(recipient=second, read=False).count(), 21)

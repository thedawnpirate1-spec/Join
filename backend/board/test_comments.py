from django.contrib.auth.models import User
from django.test import Client, TestCase

from .models import Board, Comment, Membership, Project, Task, Team
from .workspaces import board_key


class CommentLifecycleTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", first_name="Ada")
        self.team = Team.objects.create(name="Design")
        Membership.objects.create(team=self.team, user=self.owner, role="owner")
        self.task = Task.objects.create(workspace=self.team.workspace, title="Design", priority="low")
        self.client.force_login(self.owner)

    def test_removing_task_removes_only_its_comments(self):
        Comment.objects.create(task=self.task, author=self.owner, text="Delete me")
        other = Task.objects.create(workspace=self.team.workspace, title="Other", priority="low")
        kept = Comment.objects.create(task=other, author=self.owner, text="Keep me")
        response = self.client.delete(f"/api/join/tasks/{self.task.pk}/?version=1",
                                      HTTP_X_JOIN_TEAM=str(self.team.pk))
        self.assertEqual(response.status_code, 204)
        self.assertEqual(list(Comment.objects.all()), [kept])

    def test_team_removal_includes_archived_boards(self):
        project = Project.objects.create(workspace=self.team.workspace, name="Old", archived=True)
        board = Board.objects.create(project=project, name="Board", archived=True)
        archived = Task.objects.create(workspace=board_key(board.pk), title="Old", priority="low")
        for task in (archived, self.task):
            Comment.objects.create(task=task, author=self.owner, text="Delete me")
        roster = self.client.get("/api/join/teams/").json()[0]["roster"]
        response = self.client.post(f"/api/join/teams/{self.team.pk}/leave/",
                                    {"roster": roster, "confirmation": "DELETE"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Comment.objects.exists())

    def test_account_removal_detaches_author_without_losing_discussion(self):
        member = User.objects.create_user("member", password="example-test", first_name="Ben")
        Membership.objects.create(team=self.team, user=member)
        comment = Comment.objects.create(task=self.task, author=member, text="Agreed")
        self.client.force_login(member)
        response = self.client.post("/api/join/auth/delete/",
                                    {"password": "example-test", "confirmation": "DELETE"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 204)
        comment.refresh_from_db()
        self.assertIsNone(comment.author_id)
        self.assertEqual(comment.text, "Agreed")
        self.client.force_login(self.owner)
        response = self.client.get(f"/api/join/tasks/{self.task.pk}/comments/",
                                   HTTP_X_JOIN_TEAM=str(self.team.pk))
        self.assertEqual(response.json()["results"][0]["author"], "Deleted user")


class CommentApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("writer@example.com", first_name="Ada")
        self.team = Team.objects.create(name="Design")
        self.membership = Membership.objects.create(user=self.user, team=self.team, role="owner")
        self.task = Task.objects.create(workspace=self.team.workspace, title="Design", priority="low")
        self.url = f"/api/join/tasks/{self.task.pk}/comments/"
        self.headers = {"HTTP_X_JOIN_TEAM": str(self.team.pk)}
        self.client.force_login(self.user)

    def post(self, data):
        return self.client.post(self.url, data, content_type="application/json", **self.headers)

    def read(self, query=""):
        return self.client.get(self.url + query, **self.headers)

    def denied(self, status=403):
        self.assertEqual(self.read().status_code, status)
        self.assertEqual(self.post({"text": "Forbidden"}).status_code, status)

    def test_mentions_use_membership_not_name_and_skip_self(self):
        same = User.objects.create_user("other", first_name="Ada")
        target = Membership.objects.create(user=same, team=self.team)
        twin = Membership.objects.create(user=User.objects.create_user("twin", first_name="Ada"), team=self.team)
        target.role = "viewer"
        target.save()
        payload = {"text": "Review", "mention_ids": [target.pk, self.membership.pk, target.pk]}
        response = self.post(payload)
        self.assertEqual(response.status_code, 201)
        expected = [{"id": target.pk, "name": "Ada"}]
        self.assertEqual(response.json()["mentions"], expected)
        self.assertEqual(list(self.task.comments.get().mentions.all()), [target])
        self.client.force_login(same)
        self.assertEqual(self.read().json()["results"][0]["mentions"], expected)
        self.assertEqual(self.post({"text": "Reply", "mention_ids": [twin.pk]}).status_code, 403)

    def test_stale_and_foreign_mentions_reject_the_whole_comment(self):
        other = Team.objects.create(name="Other")
        foreign = Membership.objects.create(user=self.user, team=other, role="owner")
        user = User.objects.create_user("other", first_name="Ada")
        target = Membership.objects.create(user=user, team=self.team)
        valid = target.pk
        project = Project.objects.create(workspace=self.team.workspace, name="Design")
        board = Board.objects.create(project=project, name="Review")
        self.task.workspace = board_key(board.pk)
        self.task.save()
        self.headers["HTTP_X_JOIN_BOARD"] = str(board.pk)
        payload = {"text": "Review", "mention_ids": [valid, foreign.pk]}
        self.assertEqual(self.post(payload).status_code, 409)
        payload["mention_ids"] = [valid]
        self.assertEqual(self.post(payload).status_code, 201)
        target.delete()
        Membership.objects.create(user=user, team=self.team)
        self.assertEqual(self.post(payload).status_code, 409)
        self.assertEqual(self.task.comments.count(), 1)
        self.assertEqual(self.read().json()["results"][0]["mentions"], [])

    def test_mention_ids_are_strict_and_text_never_selects_recipients(self):
        for ids in (None, {}, "1", [True], [1.0], ["1"], [0], [-1], [2**63], [[]], [1] * 101):
            with self.subTest(ids=ids):
                self.assertEqual(self.post({"text": "Review", "mention_ids": ids}).status_code, 400)
        self.assertFalse(Comment.objects.exists())
        self.assertEqual(self.post({"text": "@Ada"}).json()["mentions"], [])

    def test_roles_author_plain_text_and_task_version(self):
        for role in ("owner", "admin", "member"):
            self.membership.role = role
            self.membership.save()
            response = self.post({"text": "  <b>One</b>\nTwo  "})
            self.assertEqual(response.status_code, 201)
            data = response.json()
            self.assertEqual(set(data), {"id", "author", "text", "created_at", "mentions"})
            self.assertEqual(data["author"], "Ada")
            self.assertEqual(data["text"], "<b>One</b>\nTwo")
            self.assertEqual(self.task.comments.get(pk=data["id"]).author, self.user)
        self.membership.role = "viewer"
        self.membership.save()
        self.assertEqual(self.post({"text": "Forbidden"}).status_code, 403)
        items = self.read().json()["results"]
        self.assertEqual(len(items), 3)
        self.assertEqual(items[-1], data)
        self.task.refresh_from_db()
        self.assertEqual(self.task.version, 1)
        self.assertNotIn("comments", self.client.get(f"/api/join/tasks/{self.task.pk}/", **self.headers).json())
        self.membership.delete()
        self.denied()

    def test_project_and_default_boards_are_isolated(self):
        project = Project.objects.create(workspace=self.team.workspace, name="New")
        board = Board.objects.create(project=project, name="Development")
        task = Task.objects.create(workspace=board_key(board.pk), title="Plan", priority="low")
        self.headers["HTTP_X_JOIN_BOARD"] = str(board.pk)
        self.denied(404)
        self.url = f"/api/join/tasks/{task.pk}/comments/"
        self.assertEqual(self.post({"text": "Project only"}).status_code, 201)
        self.assertEqual(self.read().json()["results"][0]["text"], "Project only")
        for item in (board, project):
            item.archived = True
            item.save()
            self.denied()
            item.archived = False
            item.save()
        other = Team.objects.create(name="Other")
        Membership.objects.create(user=self.user, team=other)
        self.headers["HTTP_X_JOIN_TEAM"] = str(other.pk)
        self.denied()
        del self.headers["HTTP_X_JOIN_BOARD"]
        self.denied(404)
        self.assertEqual(task.comments.count(), 1)

    def test_private_and_guest_boards_have_no_comments(self):
        self.headers = {}
        self.task.workspace = f"user:{self.user.pk}"
        self.task.save()
        self.denied()
        project = Project.objects.create(workspace=self.task.workspace, name="Private")
        board = Board.objects.create(project=project, name="Personal")
        self.task.workspace = board_key(board.pk)
        self.task.save()
        self.headers["HTTP_X_JOIN_BOARD"] = str(board.pk)
        self.denied()
        self.headers.clear()
        self.client.logout()
        self.client.post("/api/join/auth/guest/")
        demo = Task.objects.filter(workspace="demo").first()
        self.url = f"/api/join/tasks/{demo.pk}/comments/"
        self.denied()
        self.headers["HTTP_X_JOIN_TEAM"] = str(self.team.pk)
        self.denied()

    def test_session_post_requires_csrf(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.assertEqual(self.read().status_code, 200)
        self.assertEqual(self.post({"text": "Missing token"}).status_code, 403)
        self.assertFalse(Comment.objects.exists())

    def test_invalid_input_and_spoofing(self):
        for data in ([], {}, {"text": "ok", "author": 1, "workspace": "demo", "task": "other"}):
            self.assertEqual(self.post(data).status_code, 400)
        for value in (None, [], {}, True, 12, "", " \n ", "a\x00b", "x" * 2001):
            self.assertEqual(self.post({"text": value}).status_code, 400)
        for cursor in ("", "-1", "1.5", "bad", "9" * 30):
            self.assertEqual(self.read("?after=" + cursor).status_code, 400)
        self.assertFalse(Comment.objects.exists())
        self.assertEqual(self.post({"text": "x" * 2000}).status_code, 201)
        self.url = "/api/join/tasks/invalid/comments/"
        self.denied(404)

    def test_pagination_across_inserts_and_deleted_author(self):
        Comment.objects.bulk_create([Comment(task=self.task, text=str(i)) for i in range(31)])
        first = self.read().json()
        self.assertEqual([row["text"] for row in first["results"]], [str(i) for i in range(30)])
        self.assertEqual(first["results"][0]["author"], "Deleted user")
        self.assertEqual(first["next_after"], first["results"][-1]["id"])
        self.assertEqual(self.post({"text": "31"}).status_code, 201)
        last = self.read(f"?after={first['next_after']}").json()
        self.assertEqual([row["text"] for row in last["results"]], ["30", "31"])
        self.assertIsNone(last["next_after"])
        cursor = last["results"][-1]["id"]
        previous = self.read(f"?before={cursor}").json()
        self.assertEqual([row["text"] for row in previous["results"]], [str(i) for i in range(1, 31)])
        oldest = self.read(f"?before={previous['previous_before']}").json()
        self.assertEqual([row["text"] for row in oldest["results"]], ["0"])
        self.assertIsNone(oldest["previous_before"])
        self.assertEqual(self.read("?before=1&after=2").status_code, 400)
        self.assertEqual(self.read("?before=-1").status_code, 400)

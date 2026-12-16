from django.contrib.auth.models import User
from django.test import TestCase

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

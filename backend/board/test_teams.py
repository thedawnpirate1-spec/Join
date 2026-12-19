import re
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.utils import timezone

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

    def post(self, path, **data):
        return self.client.post(self.url + path, data, content_type="application/json")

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
        return re.search(r"#(\S+)", mail.outbox[-1].body).group(1)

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

    def test_failed_resend_preserves_previous_link(self):
        token = self.invite()
        with patch("board.teams.send_account_mail", side_effect=OSError("Mail unavailable")):
            response = self.post(self.team + "/invite/", email=self.other.email)
            self.assertEqual(response.status_code, 503)
        self.client.force_login(self.other)
        self.assertEqual(self.post("accept/", token=token).status_code, 200)

    def test_revoke_during_resend_wins(self):
        self.invite()

        def revoke(*args):
            self.post(self.team + "/revoke/", email=self.other.email)
            return 1

        with patch("board.teams.send_account_mail", side_effect=revoke):
            response = self.post(self.team + "/invite/", email=self.other.email)
            self.assertEqual(response.status_code, 409)
        self.assertEqual(self.client.get(self.url).json()[0]["pending"], [])

    def test_pending_addresses_are_hidden_from_members(self):
        token = self.invite()
        self.client.force_login(self.other)
        self.post("accept/", token=token)
        self.client.force_login(self.owner)
        self.post(self.team + "/invite/", email="new@example.com")
        self.assertEqual(self.client.get(self.url).json()[0]["pending"], ["new@example.com"])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).json()[0]["pending"], [])

    def test_expired_invite(self):
        token = self.invite()
        self.client.force_login(self.other)
        future = timezone.now() + timezone.timedelta(days=8)
        with patch("django.utils.timezone.now", return_value=future):
            self.assertEqual(self.post("accept/", token=token).status_code, 400)

    def test_owner_exit_and_last_member_confirmation(self):
        snapshot = self.client.get(self.url).json()[0].get("roster")
        token = self.invite()
        self.client.post(self.tasks, {"title": "Keep", "priority": "low"}, content_type="application/json", **self.headers)
        self.client.force_login(self.other)
        self.post("accept/", token=token)
        self.client.force_login(self.owner)
        leave = self.team + "/leave/"
        self.assertEqual(self.post(leave, confirmation="DELETE", roster=snapshot).status_code, 409)
        self.assertEqual(self.post(leave, roster=snapshot).status_code, 409)
        current = self.client.get(self.url).json()[0]
        self.assertTrue(current["owner"])
        self.assertEqual(self.post(leave, roster=current["roster"]).status_code, 204)
        self.assertEqual(self.client.get(self.tasks, **self.headers).status_code, 403)
        self.client.force_login(self.other)
        self.assertTrue(self.client.get(self.url).json()[0]["owner"])
        self.assertEqual(self.client.get(self.tasks, **self.headers).json()[0]["title"], "Keep")
        self.assertEqual(self.post(leave).status_code, 409)
        final = self.client.get(self.url).json()[0]["roster"]
        self.assertEqual(self.post(leave, roster=final).status_code, 409)
        self.assertEqual(self.post(leave, confirmation="DELETE", roster=final).status_code, 204)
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

    def test_related_records_do_not_cross_teams_even_with_dual_membership(self):
        second = self.post("", name="Other").json()["id"]

        def create(resource, team, **fields):
            return self.client.post(f"/api/join/{resource}/", fields, content_type="application/json",
                                    HTTP_X_JOIN_TEAM=team)

        contact = create("contacts", self.team, first_name="Ada", email=self.owner.email).json()["id"]
        task = create("tasks", self.team, title="Design", priority="low", contact_ids=[contact]).json()["id"]
        self.assertEqual(create("subtasks", self.team, title="Review", task_id=task).status_code, 201)
        self.assertEqual(create("subtasks", second, title="Other", task_id=task).status_code, 400)
        bad = create("tasks", second, title="Other", priority="low", contact_ids=[contact])
        self.assertEqual(bad.status_code, 400)
        for resource in ("tasks", "contacts", "subtasks"):
            self.assertEqual(self.client.get(f"/api/join/{resource}/", HTTP_X_JOIN_TEAM=second).json(), [])
        token = self.invite()
        self.client.force_login(self.other)
        self.post("accept/", token=token)
        for resource in ("tasks", "contacts", "subtasks"):
            url = f"/api/join/{resource}/"
            self.assertEqual(len(self.client.get(url, **self.headers).json()), 1)
            self.assertEqual(self.client.get(url).json(), [])
        result = self.client.patch(self.tasks + task + "/", {"title": "Revised", "version": 1},
                                   content_type="application/json", **self.headers)
        self.assertEqual(result.status_code, 200)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.tasks, **self.headers).json()[0]["title"], "Revised")

    def test_create_with_subtasks(self):
        def create(titles):
            return self.client.post(self.tasks, {"title": "Plan", "priority": "low", "subtask_titles": titles},
                                    content_type="application/json", **self.headers)
        self.assertEqual(create(["Valid", " "]).status_code, 400)
        self.assertEqual(self.client.get(self.tasks, **self.headers).json(), [])
        result = create(["Write", "Review"])
        self.assertEqual(result.status_code, 201)
        rows = self.client.get("/api/join/subtasks/", **self.headers).json()
        self.assertEqual({row["title"] for row in rows}, {"Write", "Review"})
        self.assertTrue(all(row["task_id"] == result.json()["id"] for row in rows))

    def test_conflicting_edits_and_reorder(self):
        def create(title):
            return self.client.post(self.tasks, {"title": title, "priority": "low"},
                                    content_type="application/json", **self.headers).json()
        a, b = create("First"), create("Second")
        token = self.invite()
        self.client.force_login(self.other)
        self.post("accept/", token=token)
        detail = self.tasks + a["id"] + "/"
        initial = a["version"]
        update = self.client.patch(detail, {"version": initial, "status": "done"},
                                   content_type="application/json", **self.headers)
        self.assertEqual(update.status_code, 200)
        self.client.force_login(self.owner)
        with self.subTest("edit"):
            stale = self.client.patch(detail, {"version": initial, "title": "Stale"},
                                      content_type="application/json", **self.headers)
            self.assertEqual(stale.status_code, 409)
        with self.subTest("move"):
            rows = [{"id": t["id"], "version": initial, "status": "todo", "position": i}
                    for i, t in enumerate([b, a], start=1)]
            move = self.client.post(self.tasks + "positions/", rows, content_type="application/json", **self.headers)
            self.assertEqual(move.status_code, 409)
            self.assertEqual(Task.objects.get(pk=b["id"]).position, 0)
        self.assertEqual(self.client.delete(detail + f"?version={initial}", **self.headers).status_code, 409)
        task = Task.objects.get(pk=a["id"])
        self.assertEqual((task.status, task.title), ("done", "First"))

    def test_viewer_reads_but_cannot_write_any_board_resource(self):
        from .models import Membership
        row = Membership.objects.create(team_id=self.team, user=self.other, role="viewer")
        self.client.force_login(self.other)
        for resource in ("tasks", "contacts", "subtasks"):
            base = f"/api/join/{resource}/"
            self.assertEqual(self.client.get(base, **self.headers).status_code, 200)
            for method in ("post", "put", "patch", "delete"):
                with self.subTest(resource=resource, method=method):
                    url = base if method == "post" else base + "1/"
                    self.assertEqual(getattr(self.client, method)(url, **self.headers).status_code, 403)
        self.assertEqual(self.client.post(self.tasks + "positions/", **self.headers).status_code, 403)
        data = {"title": "Plan", "priority": "low"}
        self.assertEqual(self.client.post(self.tasks, data, content_type="application/json").status_code, 201)
        row.role = "member"
        row.save()
        self.assertEqual(self.client.post(self.tasks, data, content_type="application/json",
                                          **self.headers).status_code, 201)

    def test_management_boundaries(self):
        from .models import Membership
        admin = Membership.objects.create(team_id=self.team, user=self.other, role="admin")
        peer = Membership.objects.create(team_id=self.team, user=User.objects.create_user("peer"), role="admin")
        target = Membership.objects.create(team_id=self.team, user=User.objects.create_user("target"))
        owner = Membership.objects.get(team_id=self.team, role="owner")
        foreign = Membership.objects.get(team_id=self.post("", name="Other").json()["id"])
        self.client.force_login(self.other)
        url = self.team + "/manage/"
        roster = self.client.get(self.url).json()[0]["roster"]
        for row, action in [(admin, "transfer"), (peer, "member"), (owner, "remove"),
                            (target, "admin"), (target, "transfer"), (foreign, "viewer")]:
            self.assertEqual(self.post(url, target=row.pk, action=action, roster=roster).status_code, 403)
        self.assertEqual(self.post(url, target=target.pk, action="viewer", roster=roster).status_code, 204)
        self.assertEqual(self.post(url, target=target.pk, action="remove", roster=roster).status_code, 409)
        self.assertEqual(self.post(self.team + "/invite/", email="new@example.com").status_code, 201)
        team = self.client.get(self.url).json()[0]
        self.assertEqual(team["pending"], ["new@example.com"])
        self.assertEqual(self.post(url, target=target.pk, action="remove", roster=team["roster"]).status_code, 204)
        self.client.force_login(target.user)
        self.assertEqual(self.client.get(self.tasks, **self.headers).status_code, 403)
        self.client.force_login(self.owner)
        team = self.client.get(self.url).json()[0]
        self.assertEqual(self.post(url, target=admin.pk, action="transfer", roster=team["roster"]).status_code, 204)
        self.assertEqual(self.client.get(self.url).json()[0]["role"], "member")
        self.client.force_login(self.other)
        team = self.client.get(self.url).json()[0]
        self.assertEqual((team["role"], team["pending"]), ("owner", []))
        self.assertEqual(self.post(url, target=owner.pk, action="admin", roster=team["roster"]).status_code, 204)

    def test_no_implicit_viewer_promotion(self):
        from .models import Membership
        Membership.objects.create(team_id=self.team, user=self.other, role="viewer")
        team = self.client.get(self.url).json()[0]
        self.assertEqual(self.post(self.team + "/leave/", roster=team["roster"]).status_code, 409)
        self.assertTrue(self.client.get(self.url).json()[0]["owner"])

    def test_admin_losing_access_during_delivery_cannot_create_invitation(self):
        from .models import Membership
        admin = Membership.objects.create(team_id=self.team, user=self.other, role="admin")
        self.client.force_login(self.other)

        def demote(*args):
            admin.role = "member"
            admin.save()
            return 1

        with patch("board.teams.send_account_mail", side_effect=demote):
            self.assertEqual(self.post(self.team + "/invite/", email="new@example.com").status_code, 409)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url).json()[0]["pending"], [])

from django.contrib.auth.models import User
from django.test import TestCase

from .models import Membership, Team


class Projects(TestCase):
    url = "/api/join/projects/"

    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.other = User.objects.create_user("other")
        self.team = Team.objects.create(name="Studio")
        self.owner = Membership.objects.create(team=self.team, user=self.user, role="owner")
        self.headers = {"HTTP_X_JOIN_TEAM": str(self.team.pk)}
        self.client.force_login(self.user)

    def send(self, path="", method="post", status=201, headers=None, **data):
        response = getattr(self.client, method)(self.url + path, data, content_type="application/json",
                                                **(self.headers if headers is None else headers))
        self.assertEqual(response.status_code, status, response.content)
        return response.json() if response.content else None

    def test_catalog(self):
        project = self.send(name=" Studio ")["id"]
        self.send(name="studio", status=400)
        self.send(name=" ", status=400)
        path = project + "/boards/"
        board = self.send(path, name="Design")["id"]
        self.send(path, name="Design", status=400)
        detail = path + board + "/"
        self.send(detail, "patch", 200, name="Web", archived=True)
        self.send(project + "/", "patch", 200, archived=True)
        self.send(path, name="App", status=409)
        self.send(detail, "patch", 409, archived=False)
        row = self.client.get(self.url, **self.headers).json()[0]
        self.assertEqual(row["name"], "Studio")
        self.assertTrue(row["archived"])
        self.assertEqual(row["boards"], [{"id": board, "name": "Web", "archived": True}])
        self.send(project + "/", "patch", 200, archived=False, name="Client")
        self.send(detail, "patch", 200, archived=False)
        second = self.send(name="Second")["id"]
        self.send(second + "/boards/" + board + "/", "patch", 404, name="Wrong")
        self.send(second + "/boards/", name="Web")

    def test_roles_and_scope(self):
        project = self.send(name="Shared")["id"]
        self.send(name="Shared", headers={})
        self.send(project + "/boards/", headers={}, name="Wrong", status=404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).json(), [])
        self.assertEqual(self.client.get(self.url, **self.headers).status_code, 403)
        row = Membership.objects.create(team=self.team, user=self.other)
        for role in ("viewer", "member"):
            row.role = role
            row.save()
            self.assertEqual(self.client.get(self.url, **self.headers).json()[0]["id"], project)
            self.send(name="New", status=403)
            self.send(project + "/", "patch", 403, archived=True)
            self.send(project + "/boards/", name="Wrong", status=403)
        row.role = "admin"
        row.save()
        self.send(project + "/boards/", name="Allowed")
        self.client.logout()
        self.assertEqual(self.client.post("/api/join/auth/guest/").status_code, 200)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.send(headers={}, name="Guest", status=403)
        self.send(project + "/", "patch", 403, headers={}, archived=True)
        self.send(project + "/boards/", headers={}, name="Guest", status=403)

    def board(self, name="Design", scope=None):
        project = self.send(name=name, headers=scope)["id"]
        board = self.send(project + "/boards/", name="Web", headers=scope)["id"]
        headers = self.headers if scope is None else scope
        return project, {**headers, "HTTP_X_JOIN_BOARD": board}

    def create(self, resource, headers, status=201, **values):
        response = self.client.post(f"/api/join/{resource}/", values, content_type="application/json", **headers)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_isolation_and_restore(self):
        project, first = self.board()
        path = project + "/boards/"
        second = {**self.headers, "HTTP_X_JOIN_BOARD": self.send(path, name="App")["id"]}
        contact = self.create("contacts", first, first_name="Ada", email="a@example.com")["id"]
        task = self.create("tasks", first, title="Design", contact_ids=[contact], priority="low",
                           subtask_titles=["Review"])["id"]
        for resource in ("tasks", "contacts", "subtasks"):
            url = f"/api/join/{resource}/"
            self.assertEqual(len(self.client.get(url, **first).json()), 1)
            for headers in (second, self.headers, {}):
                self.assertEqual(self.client.get(url, **headers).json(), [])
        self.create("tasks", second, 400, title="Wrong", priority="low", contact_ids=[contact])
        self.create("subtasks", second, 400, title="Wrong", task_id=task)
        url = "/api/join/tasks/"
        self.assertEqual(self.client.delete(url + task + "/?version=1", **second).status_code, 404)
        move = [{"id": task, "version": 1, "position": 1, "status": "done"}]
        self.assertEqual(self.client.post(url + "positions/", move, content_type="application/json",
                                          **second).status_code, 400)
        for target in (path + first["HTTP_X_JOIN_BOARD"] + "/", project + "/"):
            self.send(target, "patch", 200, archived=True)
            self.assertEqual(self.client.get(url, **first).status_code, 403)
            self.assertEqual(self.client.post(url, **first).status_code, 403)
            self.send(target, "patch", 200, archived=False)
            self.assertEqual(self.client.get(url, **first).json()[0]["id"], task)

    def test_board_requires_correct_scope_and_current_membership(self):
        _, headers = self.board()
        url = "/api/join/tasks/"
        selection = {"HTTP_X_JOIN_BOARD": headers["HTTP_X_JOIN_BOARD"]}
        second = Team.objects.create(name="Other team")
        Membership.objects.create(team=second, user=self.user, role="owner")
        wrong = {**selection, "HTTP_X_JOIN_TEAM": str(second.pk)}
        self.assertEqual(self.client.get(url, **wrong).status_code, 403)
        self.assertEqual(self.client.post(url, **wrong).status_code, 403)
        self.assertEqual(self.client.get(url, **selection).status_code, 403)
        self.assertEqual(self.client.get(url, HTTP_X_JOIN_BOARD="invalid").status_code, 403)
        self.assertEqual(self.client.get(url, HTTP_X_JOIN_BOARD="").status_code, 403)
        row = Membership.objects.create(team=self.team, user=self.other)
        self.client.force_login(self.other)
        self.create("tasks", headers, title="First", priority="low")
        row.role = "viewer"
        row.save()
        self.assertEqual(self.client.get(url, **headers).status_code, 200)
        self.assertEqual(self.client.post(url, **headers).status_code, 403)
        row.delete()
        self.assertEqual(self.client.get(url, **headers).status_code, 403)
        self.client.logout()
        self.client.post("/api/join/auth/guest/")
        self.assertEqual(self.client.get(url, **selection).status_code, 403)

    def test_cleanup_includes_archived_boards_only_in_deleted_workspace(self):
        from .models import Board, Contact, Project, Subtask, Task
        self.user.set_password("test-owner")
        self.user.save()
        self.client.force_login(self.user)
        for scope in (self.headers, {}):
            project, headers = self.board(scope=scope)
            self.create("tasks", headers, title="Keep", priority="low", subtask_titles=["Review"])
            self.create("contacts", headers, first_name="Ben", email="b@example.com")
            self.send(project + "/", "patch", 200, headers=scope, archived=True)
        team = self.client.get("/api/join/teams/").json()[0]
        result = self.client.post("/api/join/teams/" + team["id"] + "/leave/",
                                  {"roster": team["roster"], "confirmation": "DELETE"},
                                  content_type="application/json")
        self.assertEqual(result.status_code, 204)
        def remaining():
            return [model.objects.filter(workspace__startswith="board:").count()
                    for model in (Task, Subtask, Contact)] + [Board.objects.count(), Project.objects.count()]

        self.assertEqual(remaining(), [1] * 5)
        result = self.client.post("/api/join/auth/delete/", {"password": "test-owner", "confirmation": "DELETE"},
                                  content_type="application/json")
        self.assertEqual(result.status_code, 204)
        self.assertEqual(remaining(), [0] * 5)

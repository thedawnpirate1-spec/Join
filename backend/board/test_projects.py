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
        self.client.post("/api/join/auth/guest/")
        self.assertEqual(self.client.get(self.url).status_code, 403)

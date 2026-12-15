from django.contrib.auth.models import User
from django.test import TestCase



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

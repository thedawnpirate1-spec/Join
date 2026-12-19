from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.utils import timezone

from .models import Invitation, Team
from .retention import purge_expired


class Retention(TestCase):
    def test_purges_only_expired_records(self):
        now = timezone.now()
        team = Team.objects.create(name="Crew")
        Invitation.objects.create(team=team, email="old@example.com", digest="a" * 64, expires=now - timedelta(seconds=1))
        Invitation.objects.create(team=team, email="new@example.com", digest="b" * 64, expires=now + timedelta(days=1))
        stale = User.objects.create(username="pending:stale", email="s@example.com", is_active=False,
                                    date_joined=now - timedelta(days=2))
        fresh = User.objects.create(username="pending:fresh", email="f@example.com", is_active=False)
        member = User.objects.create(username="m@example.com", email="m@example.com",
                                     date_joined=now - timedelta(days=400))
        expired, live = SessionStore(), SessionStore()
        expired.create()
        Session.objects.filter(pk=expired.session_key).update(expire_date=now - timedelta(seconds=1))
        live.create()
        purge_expired(now)
        self.assertEqual(list(Invitation.objects.values_list("email", flat=True)), ["new@example.com"])
        self.assertFalse(User.objects.filter(pk=stale.pk).exists())
        self.assertEqual(User.objects.filter(pk__in=[fresh.pk, member.pk]).count(), 2)
        self.assertFalse(Session.objects.filter(pk=expired.session_key).exists())
        self.assertTrue(Session.objects.filter(pk=live.session_key).exists())


class RetentionFailure(TestCase):
    def test_purge_failure_does_not_break_login(self):
        from unittest.mock import patch
        from django.core.cache import cache
        cache.clear()
        User.objects.create_user("p@example.com", email="p@example.com", password="orange-bicycle-42")
        with patch("board.retention.purge_expired", side_effect=RuntimeError("locked")), self.assertLogs("board.retention"):
            response = self.client.post("/api/join/auth/login/", {"email": "p@example.com", "password": "orange-bicycle-42"},
                                        content_type="application/json")
        self.assertEqual(response.status_code, 200)


class RetentionDatabaseFailure(TestCase):
    def test_sqlite_error_rolls_back_only_the_purge(self):
        from unittest.mock import patch
        from django.db import OperationalError
        from django.core.cache import cache
        cache.clear()
        with patch("board.retention.Session.objects.filter", side_effect=OperationalError("database is locked")), \
                self.assertLogs("board.retention"):
            from .retention import purge_expired_occasionally
            purge_expired_occasionally()
        self.assertEqual(User.objects.count(), 0)
        User.objects.create_user("q@example.com")
        self.assertEqual(User.objects.count(), 1)

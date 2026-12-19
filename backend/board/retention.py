"""Delete data that has outlived its purpose (GDPR Art. 5(1)(e)). Runs at most once per hour, on sign-in or signup."""
import logging
from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from .models import Invitation

UNVERIFIED_SIGNUP_LIFETIME = timedelta(days=1)
PURGE_INTERVAL_SECONDS = 3600


def purge_expired(now=None):
    """Remove expired invitations, unconfirmed signups and expired sessions."""
    now = now or timezone.now()
    with transaction.atomic():
        _delete_expired(now)


def _delete_expired(now):
    Invitation.objects.filter(expires__lte=now).delete()
    User.objects.filter(is_active=False, username__startswith="pending:",
                        date_joined__lte=now - UNVERIFIED_SIGNUP_LIFETIME).delete()
    Session.objects.filter(expire_date__lte=now).delete()


def purge_expired_occasionally():
    """Housekeeping must never fail the sign-in or signup that triggered it; the next hour retries."""
    if not cache.add("retention:purge", True, timeout=PURGE_INTERVAL_SECONDS):
        return
    try:
        purge_expired()
    except Exception:
        logging.getLogger(__name__).exception("Join retention purge failed")

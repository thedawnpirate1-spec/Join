"""Resolve a board from the authenticated identity, never from a client-supplied key."""


from uuid import UUID

from rest_framework.permissions import SAFE_METHODS

from .models import Membership


def personal_key(user):
    return f"user:{user.pk}"


def current_workspace(request, *, manage=False):
    selected = request.headers.get("X-Join-Team")
    if selected is not None:
        if not request.user.is_authenticated:
            return None
        try:
            team_id = UUID(selected)
        except ValueError:
            return None
        membership = Membership.objects.select_related("team").filter(team_id=team_id, user=request.user).first()
        if not membership or (request.method not in SAFE_METHODS and membership.role == "viewer"):
            return None
        if manage and request.method not in SAFE_METHODS and membership.role not in ("owner", "admin"):
            return None
        return membership.team.workspace
    if request.user.is_authenticated:
        return personal_key(request.user)
    if request.session.get("workspace") == "demo":
        return "demo"
    return None

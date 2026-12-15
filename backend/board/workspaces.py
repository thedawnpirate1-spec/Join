"""Resolve a board from the authenticated identity, never from a client-supplied key."""


from uuid import UUID

from .models import Team


def personal_key(user):
    return f"user:{user.pk}"


def current_workspace(request):
    selected = request.headers.get("X-Join-Team")
    if selected is not None:
        if not request.user.is_authenticated:
            return None
        try:
            team_id = UUID(selected)
        except ValueError:
            return None
        team = Team.objects.filter(pk=team_id, memberships__user=request.user).first()
        return team.workspace if team else None
    if request.user.is_authenticated:
        return personal_key(request.user)
    if request.session.get("workspace") == "demo":
        return "demo"
    return None

"""Resolve a board from the authenticated identity, never from a client-supplied key."""


from uuid import UUID

from rest_framework.permissions import SAFE_METHODS

from .models import Board, Contact, Membership, Project, Task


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


def board_key(board_id):
    return f"board:{board_id}"


def current_board(request):
    workspace = current_workspace(request)
    selected = request.headers.get("X-Join-Board")
    if selected is None:
        return workspace
    if not workspace or workspace == "demo":
        return None
    try:
        board_id = UUID(selected)
    except ValueError:
        return None
    if Board.objects.filter(pk=board_id, project__workspace=workspace,
                            archived=False, project__archived=False).exists():
        return board_key(board_id)
    return None


def delete_workspace(workspace):
    """Include archived projects and boards in the caller's deletion transaction."""
    ids = Board.objects.filter(project__workspace=workspace).values_list("pk", flat=True)
    keys = [workspace, *(board_key(pk) for pk in ids)]
    Task.objects.filter(workspace__in=keys).delete()
    Contact.objects.filter(workspace__in=keys).delete()
    Project.objects.filter(workspace=workspace).delete()

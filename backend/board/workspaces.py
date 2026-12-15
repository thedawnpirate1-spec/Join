"""Resolve a board from the authenticated identity, never from a client-supplied key."""


def personal_key(user):
    return f"user:{user.pk}"


def current_workspace(request):
    if request.user.is_authenticated:
        return personal_key(request.user)
    if request.session.get("workspace") == "demo":
        return "demo"
    return None

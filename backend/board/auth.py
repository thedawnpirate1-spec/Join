from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed, NotFound
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .links import redeem, request_link, signup
from .demo import refresh_guest_board
from .retention import purge_expired_occasionally
from .models import Contact, Invitation, Team
from .teams import leave_shared, successor_for
from .workspaces import current_workspace, delete_workspace, personal_key


class Credentials(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True)


@method_decorator(csrf_protect, name="dispatch")
class SessionView(APIView):
    throttle_scope = "join_auth"
    throttle_classes = [ScopedRateThrottle]

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request, operation):
        if operation != "session":
            raise NotFound()
        get_token(request)
        workspace = current_workspace(request)
        name = request.user.first_name if request.user.is_authenticated else None
        return Response({"name": "Guest" if workspace == "demo" else name,
                         "member": request.user.is_authenticated}, headers={"Cache-Control": "no-store"})

    def post(self, request, operation):
        # Consume optional JSON even for guest login and logout. CGI closes
        # the connection early if the request body is still in the input pipe.
        data = request.data
        if operation == "forgot":
            return request_link(data)
        if operation in ("reset", "verify"):
            return redeem(data, operation)
        if operation == "signup":
            purge_expired_occasionally()
            return signup(data)
        if operation in ("profile", "delete"):
            return manage_account(request, operation)
        if operation == "logout":
            logout(request)
            get_token(request)
            return Response(status=204)
        if operation == "guest":
            refresh_guest_board()
            logout(request)
            name, workspace = "Guest", "demo"
        elif operation == "login":
            form = Credentials(data=data)
            form.is_valid(raise_exception=True)
            data = form.validated_data
            user = authenticate(request, username=data["email"].lower(), password=data["password"])
            if user is None:
                raise AuthenticationFailed("Invalid credentials")
            login(request, user)
            purge_expired_occasionally()
            name, workspace = user.first_name, personal_key(user)
        else:
            raise NotFound()
        request.session.update({"workspace": workspace, "display_name": name})
        return Response({"name": name, "member": workspace != "demo"})


class Profile(serializers.Serializer):
    name = serializers.CharField(max_length=150)


class Removal(serializers.Serializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    confirmation = serializers.ChoiceField(choices=["DELETE"])


@transaction.atomic
def manage_account(request, operation):
    if not request.user.is_authenticated:
        raise AuthenticationFailed()
    user = User.objects.select_for_update().get(pk=request.user.pk)
    if operation == "profile":
        form = Profile(data=request.data)
        form.is_valid(raise_exception=True)
        user.first_name = form.validated_data["name"]
        user.save(update_fields=["first_name"])
        return Response({"name": user.first_name})

    form = Removal(data=request.data)
    form.is_valid(raise_exception=True)
    if not user.check_password(form.validated_data["password"]):
        raise AuthenticationFailed()
    teams = list(Team.objects.filter(memberships__user=user))
    for team in teams:
        if team.memberships.filter(user=user, role="owner").exists() and not successor_for(team.memberships.all()):
            return Response({"detail": "Transfer ownership or delete solo teams first."}, status=409)
    for team in teams:
        leave_shared(team, user)
    Invitation.objects.filter(email=user.email.lower()).delete()
    # Sprint 1 listed every member in a shared directory; remove that legacy entry too.
    Contact.objects.filter(workspace="members", email__iexact=user.email).delete()
    end_sessions(user)
    workspace = personal_key(user)
    delete_workspace(workspace)
    user.delete()
    logout(request)
    get_token(request)
    return Response(status=204)


def end_sessions(user):
    """Sign the deleted account out on every other device as well."""
    user_id = str(user.pk)
    live = Session.objects.filter(expire_date__gt=timezone.now())
    Session.objects.filter(pk__in=[s.pk for s in live if s.get_decoded().get("_auth_user_id") == user_id]).delete()

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed, NotFound
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .links import redeem, request_link
from .demo import refresh_guest_board
from .models import Contact, Task
from .workspaces import current_workspace, personal_key


class Credentials(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True)


class Registration(Credentials):
    name = serializers.CharField(max_length=150)
    password = serializers.CharField(min_length=6, max_length=256, trim_whitespace=False, write_only=True)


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
        if operation == "reset":
            return redeem(data)
        if operation in ("profile", "delete"):
            return manage_account(request, operation)
        if operation == "signup":
            form = Registration(data=data)
            form.is_valid(raise_exception=True)
            data = form.validated_data
            email = data["email"].lower()
            try:
                with transaction.atomic():
                    user = User.objects.create_user(username=email, email=email, first_name=data["name"], password=data["password"])
                    first, _, last = data["name"].partition(" ")
                    Contact.objects.create(workspace=personal_key(user), first_name=first, last_name=last, email=email)
            except IntegrityError:
                return Response({"detail": "EMAIL_EXISTS"}, status=409)
            return Response(status=201)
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
    workspace = personal_key(user)
    Task.objects.filter(workspace=workspace).delete()
    Contact.objects.filter(workspace=workspace).delete()
    user.delete()
    logout(request)
    return Response(status=204)

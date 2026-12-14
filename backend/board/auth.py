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

from .models import Contact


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
        return Response({"name": request.session.get("display_name")}, headers={"Cache-Control": "no-store"})

    def post(self, request, operation):
        if operation == "signup":
            form = Registration(data=request.data)
            form.is_valid(raise_exception=True)
            data = form.validated_data
            email = data["email"].lower()
            try:
                with transaction.atomic():
                    User.objects.create_user(username=email, email=email, first_name=data["name"], password=data["password"])
                    first, _, last = data["name"].partition(" ")
                    Contact.objects.create(workspace="members", first_name=first, last_name=last, email=email)
            except IntegrityError:
                return Response({"detail": "EMAIL_EXISTS"}, status=409)
            return Response(status=201)
        if operation == "logout":
            logout(request)
            get_token(request)
            return Response(status=204)
        if operation == "guest":
            logout(request)
            name, workspace = "Guest", "demo"
        elif operation == "login":
            form = Credentials(data=request.data)
            form.is_valid(raise_exception=True)
            data = form.validated_data
            user = authenticate(request, username=data["email"].lower(), password=data["password"])
            if user is None:
                raise AuthenticationFailed("Invalid credentials")
            login(request, user)
            name, workspace = user.first_name, "members"
        else:
            raise NotFound()
        request.session.update({"workspace": workspace, "display_name": name})
        return Response({"name": name})


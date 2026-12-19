"""Account links use a configured origin and never include credentials in the request path."""
import hashlib
import logging

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.db import transaction
from rest_framework import serializers
from rest_framework.response import Response


class Address(serializers.Serializer):
    email = serializers.EmailField(max_length=150)


class Redeem(serializers.Serializer):
    uid = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    token = serializers.CharField(max_length=128)
    password = serializers.CharField(min_length=10, max_length=256, trim_whitespace=False)

    def validate_password(self, value):
        if len(value.strip()) < 10:
            raise serializers.ValidationError("Use at least 10 characters.")
        return value


def deliver(user, route, generator, subject):
    token = generator.make_token(user)
    link = f"{settings.JOIN_PUBLIC_URL}/{route}#{user.pk}/{token}"
    try:
        send_account_mail(subject, f"Open this link within an hour to continue. Ignore this email if you did not request it.\n\n{link}",
                          user.email)
    except Exception:
        # Keep the public response identical. Never log the link or address.
        logging.getLogger(__name__).error("Join account mail delivery failed for %s", route)


def request_link(data):
    form = Address(data=data)
    form.is_valid(raise_exception=True)
    email = form.validated_data["email"].lower()
    digest = hashlib.sha256(email.encode()).hexdigest()
    if cache.add("reset:" + digest, True, timeout=60):
        user = User.objects.filter(username=email, email=email, is_active=True).first()
        if user and user.has_usable_password():
            deliver(user, "reset", default_token_generator, "Reset your Join password")
    return Response(status=202)


class Signup(Address):
    name = serializers.CharField(max_length=150)


class Verification(PasswordResetTokenGenerator):
    key_salt = "board.verify"


verification = Verification()


def pending_key(email):
    return "pending:" + hashlib.sha256(email.encode()).hexdigest()


def signup(data):
    form = Signup(data=data)
    form.is_valid(raise_exception=True)
    email = form.validated_data["email"].lower()
    key = pending_key(email)
    if cache.add(key, True, timeout=60):
        with transaction.atomic():
            if User.objects.filter(username=email).exists():
                return Response(status=202)
            user, _ = User.objects.get_or_create(username=key, defaults={"is_active": False, "email": email})
            user.first_name = form.validated_data["name"]
            # A fresh unusable password invalidates previous verification links.
            user.set_unusable_password()
            user.save(update_fields=["first_name", "password"])
        deliver(user, "verify", verification, "Confirm your Join email")
    return Response(status=202)


@transaction.atomic
def redeem(data, operation):
    form = Redeem(data=data)
    form.is_valid(raise_exception=True)
    values = form.validated_data
    activating = operation == "verify"
    generator = verification if activating else default_token_generator
    user = User.objects.select_for_update().filter(pk=values["uid"], is_active=not activating).first()
    if not user or not generator.check_token(user, values["token"]):
        return Response({"detail": "Invalid or expired link"}, status=400)
    if activating:
        if user.username != pending_key(user.email) or User.objects.filter(username=user.email).exists():
            return Response({"detail": "Invalid or expired link"}, status=400)
        user.username = user.email
        user.is_active = True
    try:
        validate_password(values["password"], user=user)
    except ValidationError as error:
        return Response({"password": error.messages}, status=400)
    user.set_password(values["password"])
    user.save(update_fields=["password", "username", "is_active"])
    return Response(status=204)

def send_account_mail(subject, body, recipient):
    """Every Join mail names the controller and links the privacy policy (Art. 13/14 GDPR)."""
    footer = (f"\n\n--\nJoin is operated by {settings.JOIN_CONTROLLER}. Contact: {settings.JOIN_REPLY_TO}\n"
              f"Privacy policy: {settings.JOIN_PRIVACY_URL}")
    return EmailMessage(subject, body + footer, settings.DEFAULT_FROM_EMAIL, [recipient],
                        reply_to=[settings.JOIN_REPLY_TO]).send()

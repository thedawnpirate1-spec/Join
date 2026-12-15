import hashlib
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.throttling import ScopedRateThrottle
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .links import Address
from .models import Contact, Invitation, Membership, Task, Team


class TeamName(serializers.Serializer):
    name = serializers.CharField(max_length=80)


def roster_version(members):
    return digest(",".join(f"{member.pk}:{member.role}" for member in members))


def describe(team, user, members=None, pending=None):
    if members is None:
        members = list(team.memberships.select_related("user"))
    owner = next(m for m in members if m.user_id == user.pk).role == "owner"
    if owner and pending is None:
        pending = list(team.invitations.filter(expires__gt=timezone.now()).values_list("email", flat=True))
    return {
        "id": str(team.pk), "name": team.name,
        "owner": owner,
        "roster": roster_version(members),
        "pending": pending if owner else [],
        "members": [m.user.first_name for m in members],
    }


class TeamsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Each read checks membership itself, without taking SQLite's IMMEDIATE write lock.
        visible = Membership.objects.filter(user=request.user).values("team_id")
        rows = Membership.objects.filter(team_id__in=visible).select_related("team", "user")
        groups = {}
        for member in rows.order_by("team__name", "team_id", "id"):
            groups.setdefault(member.team_id, []).append(member)
        owner = Membership.objects.filter(team_id=OuterRef("team_id"), role="owner").values("user_id")[:1]
        invitations = Invitation.objects.filter(team_id__in=groups.keys(), expires__gt=timezone.now())
        pending = {}
        for team_id, email in invitations.annotate(owner=Subquery(owner)).filter(
            owner=request.user.pk
        ).values_list("team_id", "email"):
            pending.setdefault(team_id, []).append(email)
        return Response([describe(members[0].team, request.user, members, pending.get(key, []))
                         for key, members in groups.items()], headers={"Cache-Control": "no-store"})

    @transaction.atomic
    def post(self, request):
        form = TeamName(data=request.data)
        form.is_valid(raise_exception=True)
        team = Team.objects.create(**form.validated_data)
        Membership.objects.create(team=team, user=request.user, role="owner")
        return Response(describe(team, request.user), status=201)


class Token(serializers.Serializer):
    token = serializers.CharField(max_length=64)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class InvitationView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "join_invite"

    def post(self, request, team_id, action):
        form = Address(data=request.data)
        form.is_valid(raise_exception=True)
        email = form.validated_data["email"].lower()
        with transaction.atomic():
            owner = Membership.objects.filter(team_id=team_id, role="owner").first()
            if not owner or owner.user_id != request.user.pk:
                raise PermissionDenied()
            if action == "revoke":
                Invitation.objects.filter(team_id=team_id, email=email).delete()
                return Response(status=204)
            if Membership.objects.filter(team_id=team_id, user__email__iexact=email).exists():
                return Response({"detail": "Already a team member."}, status=400)
            invitations = Invitation.objects.filter(team_id=team_id, email=email)
            previous = invitations.values_list("digest", flat=True).first()
        # Do not hold a SQLite write lock while waiting for the mail service.
        token = secrets.token_urlsafe(32)
        url = f"{settings.JOIN_PUBLIC_URL}/workspaces#{token}"
        try:
            sent = send_mail("Join team invitation",
                f"Sign in or register with this address. Open the link within 7 days and confirm to join the team.\n\n{url}",
                settings.DEFAULT_FROM_EMAIL, [email])
        except (OSError, ValueError):
            sent = 0
        if not sent:
            return Response({"detail": "Could not send invitation."}, status=503)
        with transaction.atomic():
            members = Membership.objects.filter(team_id=team_id)
            if (not members.filter(pk=owner.pk, role="owner").exists() or members.filter(user__email__iexact=email).exists()
                    or invitations.values_list("digest", flat=True).first() != previous):
                return Response({"detail": "The invitation changed during delivery. Review the team."}, status=409)
            Invitation.objects.update_or_create(team_id=team_id, email=email, defaults={
                "digest": digest(token), "expires": timezone.now() + timezone.timedelta(days=7),
            })
        return Response(status=201)


class AcceptView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, preview=False):
        form = Token(data=request.data)
        form.is_valid(raise_exception=True)
        invitation = Invitation.objects.filter(
            digest=digest(form.validated_data["token"]), email=request.user.email.lower(),
            expires__gt=timezone.now(),
        ).first()
        if not invitation:
            return Response({"detail": "Check the link, expiration and signed-in email."}, status=400)
        team = invitation.team
        if preview:
            return Response({"name": team.name, "owner": team.memberships.get(role="owner").user.first_name})
        Membership.objects.get_or_create(team=team, user=request.user)
        invitation.delete()
        return Response(describe(team, request.user))


def leave_shared(team, user):
    departing = team.memberships.get(user=user)
    departing.delete()
    if departing.role == "owner":
        team.invitations.all().delete()
        successor = team.memberships.first()
        successor.role = "owner"
        successor.save(update_fields=["role"])


class LeaveView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, team_id):
        team = Team.objects.filter(pk=team_id, memberships__user=request.user).first()
        if not team:
            raise PermissionDenied()
        members = list(team.memberships.all())
        data = request.data if isinstance(request.data, dict) else {}
        if data.get("roster") != roster_version(members):
            return Response({"detail": "The team changed. Review its members before confirming again."}, status=409)
        deleting = data.get("confirmation") == "DELETE"
        if deleting != (len(members) == 1):
            return Response({"detail": "Review the team before confirming this action."}, status=409)
        if not deleting:
            leave_shared(team, request.user)
        else:
            Task.objects.filter(workspace=team.workspace).delete()
            Contact.objects.filter(workspace=team.workspace).delete()
            team.delete()
        return Response(status=204)

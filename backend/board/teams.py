from django.db import transaction
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Membership, Team


class TeamName(serializers.Serializer):
    name = serializers.CharField(max_length=80)


def describe(team, user):
    members = list(team.memberships.all())
    return {
        "id": str(team.pk), "name": team.name,
        "owner": members[0].user_id == user.pk,
        "members": [m.user.first_name for m in members],
    }


class TeamsView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def get(self, request):
        teams = Team.objects.filter(memberships__user=request.user).prefetch_related("memberships__user")
        return Response([describe(team, request.user) for team in teams.order_by("name", "id")],
                        headers={"Cache-Control": "no-store"})

    @transaction.atomic
    def post(self, request):
        form = TeamName(data=request.data)
        form.is_valid(raise_exception=True)
        team = Team.objects.create(**form.validated_data)
        Membership.objects.create(team=team, user=request.user)
        return Response(describe(team, request.user), status=201)

"""In-app mention delivery is tied to one membership, including for viewers."""
from contextlib import contextmanager

from django.db import connection, transaction
from django.db.models import Q
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Board, Membership, Notification
from .workspaces import board_key


def visible_notifications(user):
    """Match the recipient and the task workspace together, even for multi-team users."""
    teams = {f"team:{team_id}": pk for pk, team_id in
             Membership.objects.filter(user=user).values_list("pk", "team_id")}
    keys = {pk: [key] for key, pk in teams.items()}
    active = Board.objects.filter(project__workspace__in=teams.keys(), project__archived=False, archived=False)
    for board_id, workspace in active.values_list("pk", "project__workspace"):
        keys[teams[workspace]].append(board_key(board_id))

    allowed = Q(pk__in=[])
    for recipient, workspaces in keys.items():
        allowed |= Q(recipient_id=recipient, comment__task__workspace__in=workspaces)
    return Notification.objects.filter(allowed, recipient__user=user).select_related(
        "recipient__team", "comment__task", "comment__author"
    )


def destination_scope(item):
    key = item.comment.task.workspace
    return {
        "team": item.recipient.team_id,
        "board": key.removeprefix("board:") if key.startswith("board:") else None,
    }


def describe(item):
    comment = item.comment
    return {
        **destination_scope(item),
        "id": item.pk, "read": item.read, "team_name": item.recipient.team.name,
        "title": comment.task.title, "created_at": comment.created_at,
        "author": (comment.author.first_name or "Team member") if comment.author_id else "Deleted user",
    }


@contextmanager
def inbox_snapshot():
    """Keep access checks, count and page consistent without reserving a SQLite write."""
    if connection.vendor != "sqlite" or connection.in_atomic_block:
        with transaction.atomic():
            yield
        return

    # Django reads this connection-local option when entering atomic(). Never
    # change DATABASES or relax IMMEDIATE for mark-read and other writes.
    previous = connection.transaction_mode
    connection.transaction_mode = "DEFERRED"
    try:
        with transaction.atomic():
            yield
    finally:
        connection.transaction_mode = previous


class InboxView(APIView):
    permission_classes = [IsAuthenticated]

    @inbox_snapshot()
    def get(self, request):
        visible = visible_notifications(request.user)
        unread = visible.filter(read=False).count()
        if "before" in request.query_params:
            before = serializers.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(
                request.query_params["before"]
            )
            visible = visible.filter(pk__lt=before)
        rows = list(visible.order_by("-pk")[:21])
        return Response({
            "unread": unread, "results": [describe(item) for item in rows[:20]],
            "next_before": rows[19].pk if len(rows) > 20 else None,
        }, headers={"Cache-Control": "no-store"})


class ReadNotificationView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, pk):
        if pk >= 2**63:
            raise NotFound()
        item = visible_notifications(request.user).filter(pk=pk).first()
        if not item:
            raise NotFound()
        if not item.read:
            item.read = True
            item.save(update_fields=["read"])
        return Response({
            **destination_scope(item), "task": item.comment.task_id, "comment": item.comment_id,
        }, headers={"Cache-Control": "no-store"})

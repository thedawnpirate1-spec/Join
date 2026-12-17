from uuid import UUID

from django.db import transaction
from django.db.models import Prefetch, prefetch_related_objects
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, Throttled
from rest_framework.response import Response

from django.utils.timezone import now as comment_time

from .comment_limits import MENTION_LIMIT, WINDOW, retry_seconds
from .models import Comment, CommentCharge, Contact, Membership, Notification, Task, TaskActivity, Subtask
from .workspaces import current_board


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        exclude = ["workspace"]
        read_only_fields = ["color_index"]


class TaskSerializer(serializers.ModelSerializer):
    subtask_titles = serializers.ListField(
        child=serializers.CharField(max_length=255), required=False, write_only=True,
    )

    def validate_subtask_titles(self, titles):
        if self.instance is not None:
            raise serializers.ValidationError("Only supported during creation.")
        return titles

    def create(self, validated_data):
        titles = validated_data.pop("subtask_titles", [])
        task = super().create(validated_data)
        Subtask.objects.bulk_create([
            Subtask(task=task, title=title, workspace=task.workspace) for title in titles
        ])
        return task

    contact_ids = serializers.PrimaryKeyRelatedField(source="contacts", many=True, queryset=Contact.objects.none(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contact_ids"].child_relation.queryset = Contact.objects.filter(workspace=self.context["view"].workspace)

    class Meta:
        model = Task
        exclude = ["workspace", "contacts"]


class SubtaskSerializer(serializers.ModelSerializer):
    task_id = serializers.PrimaryKeyRelatedField(source="task", queryset=Task.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["task_id"].queryset = Task.objects.filter(workspace=self.context["view"].workspace)

    class Meta:
        model = Subtask
        exclude = ["workspace", "task"]


class BoardView(viewsets.ModelViewSet):
    def dispatch(self, request, *args, **kwargs):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return super().dispatch(request, *args, **kwargs)
        # Keep the membership check and write together under SQLite IMMEDIATE.
        with transaction.atomic():
            response = super().dispatch(request, *args, **kwargs)
            if response.status_code >= 400:
                transaction.set_rollback(True)
            return response

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.workspace = current_board(request)
        if self.workspace is None:
            raise PermissionDenied()

    def get_queryset(self):
        return self.serializer_class.Meta.model.objects.filter(workspace=self.workspace).order_by("created_at")

    def perform_create(self, serializer):
        serializer.save(workspace=self.workspace)


class Contacts(BoardView):
    serializer_class = ContactSerializer


class Conflict(APIException):
    status_code = 409
    default_detail = "Task changed. Refresh before trying again."


class Position(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=Task._meta.get_field("status").choices)
    position = serializers.IntegerField(min_value=0, max_value=2147483647)


class StaleMention(APIException):
    status_code = 409
    default_detail = "Team membership changed. Select mentions again."


class CommentSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()
    mentions = serializers.SerializerMethodField()
    request_id = serializers.UUIDField(write_only=True, required=False)
    mention_ids = serializers.ListField(source="mentions", required=False, write_only=True, max_length=MENTION_LIMIT)

    def validate_mention_ids(self, ids):
        if any(type(pk) is not int or not 1 <= pk < 2**63 for pk in ids):
            raise serializers.ValidationError("Expected membership IDs.")
        # BoardView holds the write transaction and has authorized this exact team header.
        request = self.context["request"]
        unique = set(ids)
        members = list(Membership.objects.filter(team_id=UUID(request.headers["X-Join-Team"]), pk__in=unique))
        if len(members) != len(unique):
            raise StaleMention()
        return [member for member in members if member.user_id != request.user.pk]

    def get_mentions(self, comment):
        return [{"id": member.pk, "name": member.user.first_name or "Team member"}
                for member in comment.mentions.all()]

    class Meta:
        model = Comment
        fields = ["id", "text", "author", "created_at", "mentions", "mention_ids", "request_id"]

    def get_author(self, comment):
        if comment.author_id is None:
            return "Deleted user"
        return comment.author.first_name or "Team member"

    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - {"text", "mention_ids", "request_id"} or not isinstance(data.get("text"), str):
            raise serializers.ValidationError({"text": "Supply text and optional membership IDs or request ID."})
        return super().to_internal_value(data)


def deliver_comment(form, task, user):
    """BoardView serializes retries and delivery in the same SQLite write transaction."""
    data = form.validated_data
    recipients = data.get("mentions", [])
    if request_id := data.get("request_id"):
        previous = task.comments.filter(author=user, request_id=request_id).first()
        if previous:
            ids = set(previous.mentions.values_list("pk", flat=True))
            if previous.text != data["text"] or ids != {member.pk for member in recipients}:
                raise serializers.ValidationError("Request ID already used for a different comment.")
            return previous, 200
    # BoardView holds the SQLite IMMEDIATE transaction through notification delivery.
    now = comment_time()
    charges = CommentCharge.objects.filter(author=user)
    charges.filter(at__lte=now - WINDOW).delete()
    wait = retry_seconds(charges.values_list("at", "deliveries"), len(recipients), now)
    if wait:
        raise Throttled(wait=wait)
    CommentCharge.objects.create(author=user, at=now, deliveries=len(recipients))
    comment = form.save(task=task, author=user)
    Notification.objects.bulk_create([
        Notification(comment=comment, recipient=member) for member in recipients
    ])
    return comment, 201


class Tasks(BoardView):
    serializer_class = TaskSerializer

    def get_serializer_class(self):
        return CommentSerializer if self.action == "comments" else super().get_serializer_class()

    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        # BoardView already verified membership, write role and the active board.
        if "X-Join-Team" not in request.headers or not request.user.is_authenticated:
            raise PermissionDenied()
        task = self.get_object()
        team_id = UUID(request.headers["X-Join-Team"])
        mentions = Prefetch("mentions", queryset=Membership.objects.filter(team_id=team_id).select_related("user"))
        if request.method == "POST":
            form = self.get_serializer(data=request.data)
            form.is_valid(raise_exception=True)
            comment, status = deliver_comment(form, task, request.user)
            prefetch_related_objects([comment], mentions)
            return Response(self.get_serializer(comment).data, status=status, headers={"Cache-Control": "no-store"})

        backwards = "before" in request.query_params
        if backwards and "after" in request.query_params:
            raise serializers.ValidationError("Choose one comment cursor.")
        cursor = serializers.IntegerField(min_value=1 if backwards else 0, max_value=2**63 - 1).run_validation(
            request.query_params.get("before" if backwards else "after", "0")
        )
        size = 30
        comments = task.comments.select_related("author")
        if backwards:
            query = comments.filter(pk__lt=cursor).order_by("-pk")
        else:
            query = comments.filter(pk__gt=cursor).order_by("pk")
        rows = list(query[:size + 1])
        more = len(rows) > size
        rows = rows[:size]
        if backwards:
            rows.reverse()
        prefetch_related_objects(rows, mentions)
        # A notification can start the forward page in the middle of a thread.
        earlier = more if backwards else cursor > 0 and comments.filter(pk__lte=cursor).exists()
        return Response({
            "results": self.get_serializer(rows, many=True).data,
            "next_after": rows[-1].pk if more and not backwards else None,
            "previous_before": rows[0].pk if rows and earlier else None,
        }, headers={"Cache-Control": "no-store"})

    def record_activity(self, task, previous=None):
        # BoardView keeps the task and event in the same write transaction.
        if not self.request.user.is_authenticated or previous == (task.status, task.position):
            return
        old_status, old_position = previous or (None, None)
        TaskActivity.objects.create(
            task=task, actor=self.request.user, from_status=old_status, from_position=old_position,
            status=task.status, position=task.position,
        )

    def perform_create(self, serializer):
        super().perform_create(serializer)
        self.record_activity(serializer.instance)

    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        if not request.user.is_authenticated:
            raise PermissionDenied()
        events = self.get_object().activity.select_related("actor")
        if "before" in request.query_params:
            before = serializers.IntegerField(min_value=1, max_value=2**63 - 1).run_validation(
                request.query_params["before"]
            )
            events = events.filter(pk__lt=before)
        rows = list(events.order_by("-pk")[:21])
        return Response({
            "results": [{
                "id": row.pk, "kind": "created" if row.from_status is None else "moved",
                "actor": (row.actor.first_name or "Member") if row.actor_id else "Deleted user",
                "created_at": row.created_at, "from_status": row.from_status, "status": row.status,
                "from_position": row.from_position, "position": row.position,
            } for row in rows[:20]],
            "next_before": rows[19].pk if len(rows) > 20 else None,
        }, headers={"Cache-Control": "no-store"})

    def perform_update(self, serializer):
        task = serializer.instance
        if self.request.data.get("version") != task.version:
            raise Conflict()
        previous = task.status, task.position
        serializer.save(version=task.version + 1)
        self.record_activity(task, previous)

    def perform_destroy(self, instance):
        if self.request.query_params.get("version") != str(instance.version):
            raise Conflict()
        instance.delete()

    @action(detail=False, methods=["post"])
    @transaction.atomic
    def positions(self, request):
        changes = Position(data=request.data, many=True)
        changes.is_valid(raise_exception=True)
        ids = [row["id"] for row in changes.validated_data]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Each task may appear only once per move.")
        tasks = self.get_queryset().only("status", "position", "version").in_bulk(ids)
        for row in changes.validated_data:
            task = tasks.get(row["id"])
            if task is None:
                raise serializers.ValidationError("Unknown task")
            if task.version != row["version"]:
                raise Conflict()
            previous = task.status, task.position
            task.status, task.position = row["status"], row["position"]
            task.version += 1
            if not self.get_queryset().filter(pk=task.pk, version=row["version"]).update(
                status=task.status, position=task.position, version=task.version
            ):
                raise Conflict()
            self.record_activity(task, previous)
        return Response(status=204)


class Subtasks(BoardView):
    serializer_class = SubtaskSerializer

    def get_queryset(self):
        rows = super().get_queryset()
        if task_id := self.request.query_params.get("task_id"):
            return rows.filter(task_id=serializers.UUIDField().run_validation(task_id))
        return rows

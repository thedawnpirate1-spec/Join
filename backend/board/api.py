from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.response import Response

from .models import Contact, Task, Subtask
from .workspaces import current_workspace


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
        self.workspace = current_workspace(request)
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


class Tasks(BoardView):
    serializer_class = TaskSerializer

    def perform_update(self, serializer):
        task = serializer.instance
        if self.request.data.get("version") != task.version:
            raise Conflict()
        serializer.save(version=task.version + 1)

    def perform_destroy(self, instance):
        if self.request.query_params.get("version") != str(instance.version):
            raise Conflict()
        instance.delete()

    @action(detail=False, methods=["post"])
    @transaction.atomic
    def positions(self, request):
        changes = Position(data=request.data, many=True)
        changes.is_valid(raise_exception=True)
        for row in changes.validated_data:
            task = self.get_queryset().filter(pk=row["id"])
            if not task.filter(version=row["version"]).update(
                status=row["status"], position=row["position"], version=row["version"] + 1
            ):
                if task.exists():
                    raise Conflict()
                raise serializers.ValidationError("Unknown task")
        return Response(status=204)


class Subtasks(BoardView):
    serializer_class = SubtaskSerializer

    def get_queryset(self):
        rows = super().get_queryset()
        if task_id := self.request.query_params.get("task_id"):
            return rows.filter(task_id=serializers.UUIDField().run_validation(task_id))
        return rows

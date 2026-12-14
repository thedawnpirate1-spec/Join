from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .models import Contact, Task, Subtask


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        exclude = ["workspace"]
        read_only_fields = ["color_index"]


class TaskSerializer(serializers.ModelSerializer):
    contact_ids = serializers.PrimaryKeyRelatedField(source="contacts", many=True, queryset=Contact.objects.none(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contact_ids"].child_relation.queryset = Contact.objects.filter(workspace=self.context["request"].session["workspace"])

    class Meta:
        model = Task
        exclude = ["workspace", "contacts"]


class SubtaskSerializer(serializers.ModelSerializer):
    task_id = serializers.PrimaryKeyRelatedField(source="task", queryset=Task.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["task_id"].queryset = Task.objects.filter(workspace=self.context["request"].session["workspace"])

    class Meta:
        model = Subtask
        exclude = ["workspace", "task"]


class BoardView(viewsets.ModelViewSet):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not request.session.get("workspace"):
            raise PermissionDenied()

    def get_queryset(self):
        return self.serializer_class.Meta.model.objects.filter(workspace=self.request.session["workspace"]).order_by("created_at")

    def perform_create(self, serializer):
        serializer.save(workspace=self.request.session["workspace"])


class Contacts(BoardView):
    serializer_class = ContactSerializer


class Position(serializers.Serializer):
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=Task._meta.get_field("status").choices)
    position = serializers.IntegerField(min_value=0, max_value=2147483647)


class Tasks(BoardView):
    serializer_class = TaskSerializer

    @action(detail=False, methods=["post"])
    @transaction.atomic
    def positions(self, request):
        changes = Position(data=request.data, many=True)
        changes.is_valid(raise_exception=True)
        for row in changes.validated_data:
            if not self.get_queryset().filter(pk=row["id"]).update(status=row["status"], position=row["position"]):
                raise serializers.ValidationError("Unknown task")
        return Response(status=204)


class Subtasks(BoardView):
    serializer_class = SubtaskSerializer

    def get_queryset(self):
        rows = super().get_queryset()
        if task_id := self.request.query_params.get("task_id"):
            return rows.filter(task_id=serializers.UUIDField().run_validation(task_id))
        return rows

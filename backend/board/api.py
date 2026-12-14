from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied

from .models import Contact


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        exclude = ["workspace"]
        read_only_fields = ["color_index"]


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

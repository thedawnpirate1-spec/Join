import uuid
import secrets
from django.db import models


class BoardRow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


def contact_color():
    return secrets.randbelow(15)


class Contact(BoardRow):
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150, blank=True)
    email = models.EmailField()
    phone = models.CharField(max_length=64, blank=True)
    color_index = models.PositiveSmallIntegerField(default=contact_color)


class Task(BoardRow):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    due_date = models.DateField(null=True, blank=True)
    priority = models.CharField(max_length=8, choices={x: x for x in ("urgent", "medium", "low")})
    status = models.CharField(max_length=20, default="todo", choices={x: x for x in ("todo", "in_progress", "await_feedback", "done")})
    category = models.CharField(max_length=20, blank=True, null=True, choices={x: x for x in ("user_story", "technical_task")})
    contacts = models.ManyToManyField(Contact, blank=True)
    position = models.PositiveIntegerField(default=0)


class Subtask(BoardRow):
    task = models.ForeignKey(Task, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    done = models.BooleanField(default=False)

class DemoWindow(models.Model):
    """One persistent timestamp for the shared guest workspace."""

    workspace = models.CharField(max_length=64, primary_key=True)
    started_at = models.DateTimeField()

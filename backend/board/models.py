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
    version = models.PositiveBigIntegerField(default=1, editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    due_date = models.DateField(null=True, blank=True)
    priority = models.CharField(max_length=8, choices={x: x for x in ("urgent", "medium", "low")})
    status = models.CharField(max_length=20, default="todo", choices={x: x for x in ("todo", "in_progress", "await_feedback", "done")})
    category = models.CharField(max_length=20, blank=True, null=True, choices={x: x for x in ("user_story", "technical_task")})
    contacts = models.ManyToManyField(Contact, blank=True)
    position = models.PositiveIntegerField(default=0)


class TaskActivity(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="activity")
    actor = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    from_status = models.CharField(max_length=20, null=True)
    from_position = models.PositiveIntegerField(null=True)
    status = models.CharField(max_length=20)
    position = models.PositiveIntegerField()

    class Meta:
        indexes = [models.Index(fields=["task", "id"])]


class Comment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    request_id = models.UUIDField(null=True, editable=False)
    mentions = models.ManyToManyField("Membership", blank=True)
    text = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["task", "id"])]
        constraints = [
            models.UniqueConstraint(fields=["author", "task", "request_id"], name="one_comment_request"),
        ]


class CommentCharge(models.Model):
    """Keep usage independent of later task and membership deletion."""
    author = models.ForeignKey("auth.User", on_delete=models.CASCADE)
    at = models.DateTimeField()
    deliveries = models.PositiveSmallIntegerField()


class Notification(models.Model):
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE)
    recipient = models.ForeignKey("Membership", on_delete=models.CASCADE)
    read = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["recipient", "comment"], name="one_mention_delivery"),
        ]


class Subtask(BoardRow):
    task = models.ForeignKey(Task, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    done = models.BooleanField(default=False)

class DemoWindow(models.Model):
    """One persistent timestamp for the shared guest workspace."""

    workspace = models.CharField(max_length=64, primary_key=True)
    started_at = models.DateTimeField()


class Team(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80)

    @property
    def workspace(self):
        return f"team:{self.pk}"


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner"
        ADMIN = "admin"
        MEMBER = "member"
        VIEWER = "viewer"

    role = models.CharField(max_length=8, choices=Role, default=Role.MEMBER)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="memberships")

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["team", "user"], name="one_membership"),
            models.UniqueConstraint(fields=["team"], condition=models.Q(role="owner"), name="one_team_owner"),
            models.CheckConstraint(condition=models.Q(role__in=["owner", "admin", "member", "viewer"]),
                                   name="valid_team_role"),
        ]


class Invitation(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField(max_length=150)
    digest = models.CharField(max_length=64, unique=True)
    expires = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "email"], name="one_pending_invite")]


class NamedItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=80)
    archived = models.BooleanField(default=False)

    class Meta:
        abstract = True
        ordering = ["name", "id"]


class Project(NamedItem):
    workspace = models.CharField(max_length=64, db_index=True)


class Board(NamedItem):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="boards")

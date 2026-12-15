from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Contact, DemoWindow, Subtask, Task


def seed_demo():
    contact = Contact.objects.create(workspace="demo", first_name="Alex", email="alex@example.com")
    for status, title in (
        ("todo", "Plan the portfolio relaunch"),
        ("in_progress", "Test the mobile board"),
        ("done", "Connect the Join API"),
    ):
        task = Task.objects.create(
            workspace="demo", title=title, priority="medium", status=status,
            category="technical_task", due_date=timezone.localdate() + timedelta(days=7),
        )
        task.contacts.add(contact)
        Subtask.objects.create(
            workspace="demo", title="Review with the team", task=task, done=status == "done",
        )


@transaction.atomic
def refresh_guest_board():
    # SQLite BEGIN IMMEDIATE serializes simultaneous logins before reading the clock.
    now = timezone.now()
    window, created = DemoWindow.objects.select_for_update().get_or_create(
        workspace="demo", defaults={"started_at": now},
    )
    if created or now - window.started_at < timedelta(hours=24):
        return False

    Task.objects.filter(workspace="demo").delete()
    Contact.objects.filter(workspace="demo").delete()
    seed_demo()
    window.started_at = now
    window.save(update_fields=["started_at"])
    return True

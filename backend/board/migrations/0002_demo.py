from django.db import migrations


def seed_demo(apps, schema_editor):
    Contact = apps.get_model("board", "Contact")
    Task = apps.get_model("board", "Task")
    Subtask = apps.get_model("board", "Subtask")
    contact = Contact.objects.create(workspace="demo", first_name="Alex", email="alex@example.com")
    for status, title in [("todo", "Plan the portfolio relaunch"), ("in_progress", "Test the mobile board"), ("done", "Connect the Join API")]:
        task = Task.objects.create(workspace="demo", title=title, priority="medium", status=status,
                                   category="technical_task", due_date="2031-02-14")
        task.contacts.add(contact)
        Subtask.objects.create(workspace="demo", title="Review with the team", task=task, done=status == "done")


class Migration(migrations.Migration):
    dependencies = [("board", "0001_initial")]
    operations = [migrations.RunPython(seed_demo, migrations.RunPython.noop)]


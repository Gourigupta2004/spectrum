"""Queue every existing event cover for processing, so each gets its blurred
variant. Status is left as it is: covers stay listed while the worker runs.
Until an event's blurred cover is made, the public lists show it without one."""

from django.db import migrations
from django.utils import timezone


def queue_covers(apps, schema_editor):
    Event = apps.get_model("catalog", "Event")
    Task = apps.get_model("core", "Task")
    now = timezone.now()
    Task.objects.bulk_create(
        Task(name="core.process_image", args=["catalog.event", pk], max_attempts=3, run_after=now)
        for pk in Event.objects.exclude(original="").exclude(image_status="empty").values_list("pk", flat=True)
    )


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0013_parent_access"),
        ("core", "0003_upload_file_created"),
    ]

    operations = [migrations.RunPython(queue_covers, migrations.RunPython.noop)]

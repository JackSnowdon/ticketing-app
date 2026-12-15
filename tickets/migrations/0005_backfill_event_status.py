from django.db import migrations


def backfill_status(apps, schema_editor):
    Event = apps.get_model("tickets", "Event")
    Event.objects.filter(is_published=True).update(status="published")


def reverse_backfill(apps, schema_editor):
    Event = apps.get_model("tickets", "Event")
    Event.objects.filter(status="published").update(is_published=True)
    Event.objects.exclude(status="published").update(is_published=False)


class Migration(migrations.Migration):
    dependencies = [("tickets", "0004_event_status_and_created_by")]
    operations = [migrations.RunPython(backfill_status, reverse_backfill)]
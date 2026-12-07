import uuid

from django.db import migrations, models
from django.utils import timezone


def prepare_passes(apps, schema_editor):
    entry_pass = apps.get_model("visits", "VisitPass")
    visits = apps.get_model("visits", "VisitRequest").objects.using(schema_editor.connection.alias)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
        roles = ["PUBLIC", *(schema_editor.quote_name(row[0]) for row in cursor.fetchall())]
        cursor.execute("REVOKE ALL ON TABLE visits_visitpass FROM " + ", ".join(roles))
    for visit_id in visits.filter(status="APPROVED", expected_end_at__gt=timezone.now()).values_list("pk", flat=True).iterator():
        entry_pass.objects.using(schema_editor.connection.alias).create(visit_id=visit_id)


class Migration(migrations.Migration):
    dependencies = [("visits", "0004_private_id_storage")]
    operations = [
        migrations.CreateModel(
            name="VisitPass",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("issued_at", models.DateTimeField(auto_now_add=True)),
                ("visit", models.OneToOneField(on_delete=models.PROTECT, related_name="entry_pass", to="visits.visitrequest")),
            ],
        ),
        migrations.RunPython(prepare_passes, migrations.RunPython.noop),
    ]

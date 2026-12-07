from hashlib import sha256

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.db import migrations, models

from visits.models import private_id_path
from visits.storage import PrivateIDStorage


def import_private_files(apps, schema_editor):
    db = schema_editor.connection.alias
    files = apps.get_model("visits", "PrivateIDFile").objects.using(db)
    documents = apps.get_model("visits", "IDDocument").objects.using(db)
    disk = FileSystemStorage(location=settings.MEDIA_ROOT)
    if schema_editor.connection.vendor == "postgresql":
        quote = schema_editor.quote_name
        with schema_editor.connection.cursor() as cursor:
            cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
            roles = ", ".join(["PUBLIC", *[quote(role) for (role,) in cursor.fetchall()]])
            cursor.execute(f"REVOKE ALL PRIVILEGES ON TABLE visits_privateidfile FROM {roles}")
    for name in documents.order_by().values_list("file", flat=True).distinct().iterator():
        try:
            with disk.open(name, "rb") as source:
                data = source.read()
                files.create(name=name, content=data, digest=sha256(data).hexdigest())
        except FileNotFoundError as error:
            raise RuntimeError(
                "A PD2 ID image is missing. Restore media/private from the original "
                "host's backup and rerun migrate. The import has been rolled back."
            ) from error


def restore_private_files(apps, schema_editor):
    files = apps.get_model("visits", "PrivateIDFile").objects.using(schema_editor.connection.alias)
    disk = FileSystemStorage(location=settings.MEDIA_ROOT)
    for name, content in files.values_list("name", "content").iterator(chunk_size=8):
        if disk.exists(name):
            with disk.open(name, "rb") as existing:
                if existing.read() != bytes(content):
                    raise RuntimeError("An existing private file differs. Resolve the conflict before rollback.")
        elif disk.save(name, ContentFile(bytes(content)), max_length=255) != name:
            raise RuntimeError("A legacy file appeared during rollback. Check private storage and retry.")


class Migration(migrations.Migration):
    dependencies = [("visits", "0003_visit_creator")]
    operations = [
        migrations.CreateModel(
            name="PrivateIDFile",
            fields=[
                ("name", models.CharField(max_length=255, primary_key=True, serialize=False)),
                ("content", models.BinaryField()),
                ("digest", models.CharField(db_index=True, max_length=64)),
            ],
        ),
        migrations.RunPython(import_private_files, restore_private_files),
        migrations.AlterField(
            model_name="iddocument",
            name="file",
            field=models.FileField(max_length=255, storage=PrivateIDStorage(), upload_to=private_id_path),
        ),
    ]

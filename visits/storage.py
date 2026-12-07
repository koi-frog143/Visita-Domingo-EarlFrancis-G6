from hashlib import sha256

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateIDStorage(Storage):
    """Keep ID bytes inside the same database transaction as the review record."""

    def _open(self, name, mode="rb"):
        from .models import PrivateIDFile

        try:
            content = PrivateIDFile.objects.values_list("content", flat=True).get(pk=name)
        except PrivateIDFile.DoesNotExist:
            raise FileNotFoundError(name) from None
        return ContentFile(bytes(content), name=name)

    def _save(self, name, content):
        from .models import PrivateIDFile

        content.seek(0)
        data = content.read()
        PrivateIDFile.objects.create(name=name, content=data, digest=sha256(data).hexdigest())
        return name

    def exists(self, name):
        from .models import PrivateIDFile

        return PrivateIDFile.objects.filter(pk=name).exists()

    def size(self, name):
        with self.open(name) as source:
            return source.size

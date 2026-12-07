import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .storage import PrivateIDStorage


def private_id_path(instance, filename):
    # Never retain a visitor-supplied name or expose a public media URL.
    suffix = filename.rsplit(".", 1)[-1].lower()
    return f"ids/{instance.visitor_id}/{uuid.uuid4().hex}.{suffix}"


class PrivateIDFile(models.Model):
    name = models.CharField(max_length=255, primary_key=True)
    content = models.BinaryField()
    digest = models.CharField(max_length=64, db_index=True)


class IDDocument(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    visitor = models.ForeignKey("accounts.VisitorProfile", on_delete=models.PROTECT, related_name="id_documents")
    document_type = models.CharField(max_length=40)
    file = models.FileField(upload_to=private_id_path, storage=PrivateIDStorage(), max_length=255)
    review_status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(review_status__in=["PENDING", "VERIFIED", "REJECTED"]), name="valid_id_review_status"),
            models.CheckConstraint(
                condition=(models.Q(review_status="PENDING", reviewed_at__isnull=True, reviewed_by__isnull=True)
                           | models.Q(review_status__in=["VERIFIED", "REJECTED"], reviewed_at__isnull=False, reviewed_by__isnull=False)),
                name="consistent_id_review",
            ),
        ]


class VisitRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    visitor = models.ForeignKey("accounts.VisitorProfile", on_delete=models.PROTECT, related_name="visits")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_visits", editable=False)
    resident = models.ForeignKey("accounts.ResidentProfile", on_delete=models.PROTECT, related_name="visit_requests")
    purpose = models.CharField(max_length=255)
    expected_start_at = models.DateTimeField()
    expected_end_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-requested_at"]
        indexes = [models.Index(fields=["status", "expected_start_at"])]
        constraints = [
            models.CheckConstraint(condition=models.Q(expected_end_at__gt=models.F("expected_start_at")), name="visit_end_after_start"),
            models.CheckConstraint(condition=models.Q(status__in=["PENDING", "APPROVED", "REJECTED", "CANCELLED"]), name="valid_visit_status"),
            models.CheckConstraint(
                condition=(models.Q(status="PENDING", decided_at__isnull=True)
                           | models.Q(status__in=["APPROVED", "REJECTED"], decided_at__isnull=False)
                           | models.Q(status="CANCELLED")),
                name="consistent_visit_decision",
            ),
        ]

    def clean(self):
        super().clean()
        if self.created_by_id and self.visitor_id and self.created_by_id != self.visitor.user_id:
            raise ValidationError("The creator must be the visitor account linked to this request.")
        if self.expected_start_at and self.expected_end_at and self.expected_end_at <= self.expected_start_at:
            raise ValidationError({"expected_end_at": "Departure must be later than arrival."})
        if not self.purpose.strip():
            raise ValidationError({"purpose": "Tell your host the purpose of your visit."})

    @property
    def can_edit(self):
        return self.status == self.Status.PENDING and self.expected_start_at > timezone.now()

    @property
    def can_cancel(self):
        return self.status == self.Status.PENDING or (
            self.status == self.Status.APPROVED and not GateEvent.objects.filter(entry_pass__visit=self).exists()
        )


class VisitPass(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    visit = models.OneToOneField(VisitRequest, on_delete=models.PROTECT, related_name="entry_pass")
    issued_at = models.DateTimeField(auto_now_add=True)


class GateEvent(models.Model):
    class Kind(models.TextChoices):
        ENTRY = "ENTRY", "Check-in"
        EXIT = "EXIT", "Check-out"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entry_pass = models.ForeignKey(VisitPass, on_delete=models.PROTECT, related_name="events")
    kind = models.CharField(max_length=5, choices=Kind.choices)
    guard = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["recorded_at"]
        constraints = [
            models.UniqueConstraint(fields=["entry_pass", "kind"], name="one_gate_event_per_kind"),
            models.CheckConstraint(condition=models.Q(kind__in=["ENTRY", "EXIT"]), name="valid_gate_event_kind"),
        ]


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    entity_type = models.CharField(max_length=40)
    entity_id = models.UUIDField()
    action = models.CharField(max_length=40)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]

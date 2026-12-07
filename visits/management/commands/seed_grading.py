"""Populate the dedicated grading installation with public, fictional examples."""
import os
from datetime import timedelta
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from accounts.models import CustomUser, ResidentProfile, VisitorProfile
from visits.models import GateEvent, IDDocument, VisitPass, VisitRequest
from visits.passes import pass_signer, scan_pass
from visits.services import record_action, review_document


class Command(BaseCommand):
    help = "Seed four public test accounts and sample visits on a dedicated grading database."

    @transaction.atomic
    def handle(self, *args, **options):
        if os.getenv("VISITA_GRADING_DEMO") != "true":
            raise CommandError("Enable VISITA_GRADING_DEMO=true only on the dedicated fictional grading database.")
        users = {}
        for role in CustomUser.Role:
            email = f"grade.{role.value.lower()}@visita.example"
            password = f"Visita-{role.value.title()}-Demo!"
            user = CustomUser.objects.select_for_update().filter(email=email).first()
            if user is None:
                user = CustomUser.objects.create_user(
                    email=email, full_name=f"Demo {role.label}", password=password, role=role,
                )
            elif not user.is_active or user.is_staff or user.is_superuser or user.role != role or not user.check_password(password):
                raise CommandError(f"Demo account collision for {role.label}. Existing account preserved.")
            users[role] = user
        visitor, _ = VisitorProfile.objects.get_or_create(user=users["VISITOR"])
        resident, _ = ResidentProfile.objects.get_or_create(user=users["RESIDENT"], defaults={"unit_number": "G6-201"})

        if not visitor.id_documents.filter(review_status="VERIFIED").exists():
            image = Image.new("RGB", (480, 240), "#ecf3e9")
            ImageDraw.Draw(image).text((32, 96), "VISITA / FICTIONAL CLASSROOM ID", fill="#184a30")
            data = BytesIO()
            image.save(data, format="PNG")
            doc = IDDocument.objects.create(visitor=visitor, document_type="School ID", file=ContentFile(data.getvalue(), "demo.png"))
            record_action(users["VISITOR"], doc, "ID_SUBMITTED")
            review_document(actor=users["ADMIN"], document_id=doc.pk, decision="VERIFIED", note="Fictional grading example")

        now = timezone.now()
        visits = VisitRequest.objects.filter(visitor=visitor, resident=resident)
        def make_visit(purpose, start, end, approved=False):
            visit = VisitRequest.objects.create(
                visitor=visitor, resident=resident, created_by=users["VISITOR"], purpose=purpose,
                expected_start_at=start, expected_end_at=end,
                status="APPROVED" if approved else "PENDING",
                decided_at=start - timedelta(minutes=10) if approved else None,
            )
            if approved:
                VisitRequest.objects.filter(pk=visit.pk).update(requested_at=visit.decided_at - timedelta(minutes=10))
            record_action(users["VISITOR"], visit, "VISIT_CREATED")
            if approved:
                record_action(users["RESIDENT"], visit, "VISIT_APPROVED")
                entry_pass = VisitPass.objects.create(visit=visit)
                record_action(users["RESIDENT"], entry_pass, "PASS_ISSUED")
            return visit

        if not visits.filter(purpose="Grading: resident decision", status="PENDING", expected_start_at__gt=now).exists():
            make_visit("Grading: resident decision", now + timedelta(days=2), now + timedelta(days=2, hours=1))
        if not visits.filter(purpose="Grading: scan at the gate", status="APPROVED", expected_start_at__lte=now,
                            expected_end_at__gt=now, entry_pass__events__isnull=True).exists():
            make_visit("Grading: scan at the gate", now - timedelta(minutes=5), now + timedelta(hours=6), True)
        if not visits.filter(purpose="Grading: completed visit", entry_pass__events__kind=GateEvent.Kind.EXIT).exists():
            completed = make_visit("Grading: completed visit", now - timedelta(hours=1), now + timedelta(minutes=5), True)
            token = pass_signer().sign(completed.entry_pass.pk.hex)
            for kind in [GateEvent.Kind.ENTRY, GateEvent.Kind.EXIT]:
                scan_pass(actor=users["GUARD"], token=token, kind=kind, confirm=True)
        self.stdout.write(self.style.SUCCESS("Grading accounts and sample visits are ready."))

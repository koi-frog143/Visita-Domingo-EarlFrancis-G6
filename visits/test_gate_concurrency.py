from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.core.exceptions import ValidationError
from django.db import connections
from django.test import TransactionTestCase
from django.utils import timezone

from accounts.models import CustomUser, ResidentProfile, VisitorProfile
from .models import GateEvent, VisitPass, VisitRequest
from .passes import pass_signer, scan_pass


class GateConcurrencyTests(TransactionTestCase):
    def test_two_guards_confirm_the_same_entry(self):
        def account(name, role):
            return CustomUser.objects.create_user(email=f"{name}@example.test", full_name=name, role=role)

        visitor = account("visitor", "VISITOR")
        host = account("resident", "RESIDENT")
        guards = [account("first", "GUARD"), account("second", "GUARD")]
        now = timezone.now()
        visit = VisitRequest.objects.create(
            visitor=VisitorProfile.objects.create(user=visitor), created_by=visitor,
            resident=ResidentProfile.objects.create(user=host, unit_number="101"),
            status="APPROVED", decided_at=now - timedelta(days=1), purpose="Gate test",
            expected_start_at=now - timedelta(minutes=5), expected_end_at=now + timedelta(hours=1),
        )
        token = pass_signer().sign(VisitPass.objects.create(visit=visit).pk.hex)
        ready = Barrier(2)

        def confirm(guard):
            try:
                ready.wait(timeout=10)
                scan_pass(actor=guard, token=token, kind=GateEvent.Kind.ENTRY, confirm=True)
                return "saved"
            except ValidationError as error:
                return error.messages[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(confirm, guards))
        self.assertCountEqual(results, ["saved", "This gate action has already been recorded."])
        self.assertEqual(GateEvent.objects.count(), 1)

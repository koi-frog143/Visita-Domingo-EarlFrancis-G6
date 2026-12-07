from io import BytesIO

import qrcode
from django.core.signing import Signer
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from accounts.decorators import role_required
from accounts.models import CustomUser
from .models import VisitPass, VisitRequest


def pass_signer():
    return Signer(salt="visita.gate.pass.v1")


@role_required(CustomUser.Role.VISITOR)
@require_GET
@never_cache
def pass_image(request, pk):
    entry_pass = get_object_or_404(
        VisitPass, visit_id=pk, visit__visitor__user=request.user,
        visit__status=VisitRequest.Status.APPROVED, visit__expected_end_at__gt=timezone.now(),
    )
    token = pass_signer().sign(entry_pass.pk.hex)
    output = BytesIO()
    qrcode.make(token).save(output, format="PNG")
    response = HttpResponse(output.getvalue(), content_type="image/png")
    response["Content-Disposition"] = 'inline; filename="visita-pass.png"'
    return response

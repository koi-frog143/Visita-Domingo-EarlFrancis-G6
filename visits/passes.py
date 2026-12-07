from io import BytesIO
from uuid import UUID

import qrcode
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.signing import BadSignature, Signer
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods

from accounts.decorators import role_required
from accounts.models import CustomUser
from .models import GateEvent, VisitPass, VisitRequest
from .services import record_action


def pass_signer():
    return Signer(salt="visita.gate.pass.v1")


def pass_available(visit, events):
    return (
        visit.status == VisitRequest.Status.APPROVED and GateEvent.Kind.EXIT not in events
        and (GateEvent.Kind.ENTRY in events or timezone.now() < visit.expected_end_at)
    )


@transaction.atomic
def scan_pass(*, actor, token, kind, confirm=False):
    if not actor.is_active or actor.role != CustomUser.Role.GUARD:
        raise PermissionDenied
    if kind not in GateEvent.Kind.values:
        raise ValidationError("Choose a gate action.")
    try:
        if len(token) > 128:
            raise ValueError
        pass_id = UUID(hex=pass_signer().unsign(token))
        visit = VisitRequest.objects.select_for_update(of=("self",)).select_related(
            "visitor__user", "resident__user",
        ).get(entry_pass__pk=pass_id)
    except (ValueError, BadSignature, VisitRequest.DoesNotExist):
        raise ValidationError("This QR is not a valid Visita pass.") from None
    events = set(GateEvent.objects.filter(entry_pass_id=pass_id).values_list("kind", flat=True))
    if visit.status != VisitRequest.Status.APPROVED:
        raise ValidationError("This visit no longer has approval.")
    if kind in events:
        raise ValidationError("This gate action has already been recorded.")
    if kind == GateEvent.Kind.ENTRY:
        if not visit.visitor.user.is_active or not visit.resident.user.is_active:
            raise ValidationError("This visit involves an inactive account.")
        if not visit.expected_start_at <= timezone.now() < visit.expected_end_at:
            raise ValidationError("Check-in is available only during the scheduled visit.")
    elif GateEvent.Kind.ENTRY not in events:
        raise ValidationError("The visitor must check in before checking out.")
    if confirm:
        event = GateEvent.objects.create(entry_pass_id=pass_id, kind=kind, guard=actor)
        record_action(actor, event, f"GATE_{kind}")
    return visit


@role_required(CustomUser.Role.GUARD)
@require_http_methods(["GET", "POST"])
@never_cache
@sensitive_post_parameters("token")
def gate_scan(request, kind):
    context = {"action": GateEvent.Kind(kind).label, "checking_in": kind == GateEvent.Kind.ENTRY}
    if request.method == "POST":
        token = request.POST.get("token", "")
        confirm = request.POST.get("step") == "confirm"
        try:
            visit = scan_pass(actor=request.user, token=token, kind=kind, confirm=confirm)
        except ValidationError as error:
            context["error"] = " ".join(error.messages)
        else:
            if confirm:
                messages.success(request, f"{context['action']} recorded for {visit.visitor.user.full_name}.")
                return redirect(request.path)
            context.update(visit=visit, token=token)
    return render(request, "visits/gate.html", context)


@role_required(CustomUser.Role.VISITOR)
@require_GET
@never_cache
def pass_image(request, pk):
    entry_pass = get_object_or_404(
        VisitPass, visit_id=pk, visit__visitor__user=request.user,
        visit__status=VisitRequest.Status.APPROVED,
    )
    if not pass_available(entry_pass.visit, set(entry_pass.events.values_list("kind", flat=True))):
        raise Http404
    token = pass_signer().sign(entry_pass.pk.hex)
    output = BytesIO()
    qrcode.make(token).save(output, format="PNG")
    response = HttpResponse(output.getvalue(), content_type="image/png")
    response["Content-Disposition"] = 'inline; filename="visita-pass.png"'
    return response

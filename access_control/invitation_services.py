
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import (
    AccessRecord,
    Invitation,
    InvitationDurationChange,
    InvitationSettings,
    PersonRole,
    Role,
)
from .permissions import get_active_assignments, get_person_for_user


MAX_DURATION = 1440
DEFAULT_DURATION = 30


def can_manage_invitations(user, terrain_id):
    if not user or not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    return get_active_assignments(user).filter(
        role__scope=Role.Scope.TERRAIN,
        role__can_manage_invitations=True,
        terrain_id=terrain_id,
    ).exists()


def can_view_invitation(user, invitation):
    if not user or not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    person = get_person_for_user(user)

    if person is None:
        return False

    return (
        invitation.requested_by_id == person.pk
        or can_manage_invitations(
            user, invitation.access_point.terrain_id
        )
    )


def expire_invitation(invitation):
    if (
        invitation.status == Invitation.Status.ACTIVE
        and invitation.expires_at <= timezone.now()
    ):
        invitation.status = Invitation.Status.EXPIRED
        invitation.save(update_fields=["status"])

    return invitation


@transaction.atomic
def create_invitation(*, user, guest_name, access_point):
    person = get_person_for_user(user)

    if person is None:
        raise PermissionDenied(
            "La cuenta no está vinculada a una persona."
        )

    if not can_manage_invitations(
        user, access_point.terrain_id
    ):
        raise PermissionDenied(
            "No tienes permiso para crear invitaciones en este terreno."
        )

    if (
        access_point.status != "ACTIVO"
        or access_point.terrain.status != "ACTIVO"
    ):
        raise ValidationError(
            "El punto de acceso y el terreno deben estar activos."
        )

    settings, _ = InvitationSettings.objects.get_or_create(
        terrain_id=access_point.terrain_id,
        defaults={"default_duration_minutes": DEFAULT_DURATION},
    )

    duration = settings.default_duration_minutes
    issued_at = timezone.now()

    invitation = Invitation.objects.create(
        guest_name=guest_name.strip(),
        code=secrets.token_urlsafe(32),
        requested_by=person,
        access_point=access_point,
        duration_minutes=duration,
        issued_at=issued_at,
        expires_at=issued_at + timedelta(minutes=duration),
        status=Invitation.Status.ACTIVE,
    )

    return invitation


@transaction.atomic
def change_default_duration(*, user, terrain, new_duration):
    if not can_manage_invitations(user, terrain.pk):
        raise PermissionDenied(
            "No tienes permiso para modificar la duración."
        )

    if not 1 <= new_duration <= MAX_DURATION:
        raise ValidationError(
            "La duración debe estar entre 1 y 1440 minutos."
        )

    settings, _ = InvitationSettings.objects.select_for_update().get_or_create(
        terrain=terrain,
        defaults={"default_duration_minutes": DEFAULT_DURATION},
    )

    previous = settings.default_duration_minutes

    settings.default_duration_minutes = new_duration
    settings.updated_by = user
    settings.save()

    if previous != new_duration:
        InvitationDurationChange.objects.create(
            terrain=terrain,
            changed_by=user,
            change_type=InvitationDurationChange.ChangeType.DEFAULT,
            previous_duration_minutes=previous,
            new_duration_minutes=new_duration,
        )

    return settings


@transaction.atomic
def change_invitation_duration(*, user, invitation, new_duration):
    invitation = Invitation.objects.select_for_update().select_related(
        "access_point"
    ).get(pk=invitation.pk)

    if not can_manage_invitations(
        user, invitation.access_point.terrain_id
    ):
        raise PermissionDenied(
            "No tienes permiso para modificar esta invitación."
        )

    if not 1 <= new_duration <= MAX_DURATION:
        raise ValidationError(
            "La duración debe estar entre 1 y 1440 minutos."
        )

    expire_invitation(invitation)

    if invitation.status != Invitation.Status.ACTIVE:
        raise ValidationError(
            "Solo se puede modificar una invitación vigente."
        )

    previous = invitation.duration_minutes

    invitation.duration_minutes = new_duration
    invitation.expires_at = (
        invitation.issued_at + timedelta(minutes=new_duration)
    )
    invitation.save(update_fields=[
        "duration_minutes",
        "expires_at",
    ])

    if previous != new_duration:
        InvitationDurationChange.objects.create(
            terrain_id=invitation.access_point.terrain_id,
            invitation=invitation,
            changed_by=user,
            change_type=InvitationDurationChange.ChangeType.INVITATION,
            previous_duration_minutes=previous,
            new_duration_minutes=new_duration,
        )

    return invitation


@transaction.atomic
def revoke_invitation(*, user, invitation):
    invitation = Invitation.objects.select_for_update().select_related(
        "access_point"
    ).get(pk=invitation.pk)

    person = get_person_for_user(user)

    is_requester = (
        person is not None
        and invitation.requested_by_id == person.pk
    )

    is_manager = can_manage_invitations(
        user, invitation.access_point.terrain_id
    )

    if not (is_requester or is_manager or user.is_superuser):
        raise PermissionDenied(
            "No tienes permiso para revocar esta invitación."
        )

    expire_invitation(invitation)

    if invitation.status != Invitation.Status.ACTIVE:
        raise ValidationError(
            "La invitación ya no está vigente."
        )

    invitation.status = Invitation.Status.REVOKED
    invitation.revoked_at = timezone.now()
    invitation.revoked_by = user

    invitation.save(update_fields=[
        "status",
        "revoked_at",
        "revoked_by",
    ])

    return invitation


def register_qr_attempt(
    *,
    access_point,
    allowed,
    reason,
    invitation=None,
):
    return AccessRecord.objects.create(
        medium=AccessRecord.Medium.QR,
        result=(
            AccessRecord.Result.ALLOWED
            if allowed
            else AccessRecord.Result.DENIED
        ),
        description=reason,
        uid_received="",
        person=None,
        invitation=invitation,
        invited_guest_name=(
            invitation.guest_name if invitation else ""
        ),
        invitation_requested_by=(
            invitation.requested_by if invitation else None
        ),
        access_point=access_point,
        credential=None,
    )


@transaction.atomic
def redeem_invitation(*, code, access_point):
    now = timezone.now()

    invitation = (
        Invitation.objects.select_for_update()
        .select_related("access_point", "access_point__terrain")
        .filter(code=code)
        .first()
    )

    if invitation is None:
        reason = "El código QR no existe."

        record = register_qr_attempt(
            access_point=access_point,
            allowed=False,
            reason=reason,
        )

        return {
            "allowed": False,
            "reason": reason,
            "record": record,
        }

    expire_invitation(invitation)

    if invitation.status == Invitation.Status.USED:
        reason = "La invitación ya fue utilizada."
        allowed = False

    elif invitation.status == Invitation.Status.REVOKED:
        reason = "La invitación fue revocada."
        allowed = False

    elif invitation.status == Invitation.Status.EXPIRED:
        reason = "La invitación está vencida."
        allowed = False

    elif invitation.access_point_id != access_point.pk:
        reason = "La invitación no autoriza este punto de acceso."
        allowed = False

    elif (
        access_point.status != "ACTIVO"
        or access_point.terrain.status != "ACTIVO"
    ):
        reason = "El punto de acceso o terreno está inactivo."
        allowed = False

    else:
        reason = "Invitación válida. Acceso autorizado."
        allowed = True

    if allowed:
        invitation.status = Invitation.Status.USED
        invitation.used_at = now
        invitation.save(update_fields=["status", "used_at"])

    record = register_qr_attempt(
        access_point=access_point,
        allowed=allowed,
        reason=reason,
        invitation=invitation,
    )

    return {
        "allowed": allowed,
        "reason": reason,
        "record": record,
        "invitation": invitation,
    }

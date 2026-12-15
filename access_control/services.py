
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Role, PersonRole, Credential, AccessRecord


@transaction.atomic
def evaluate_and_register_access(person, uid_rfid, access_point, medium):
    """
    Identifica a la persona desde el usuario autenticado.
    El UID debe pertenecer a esa persona.
    Siempre registra el intento, permitido o denegado.
    """
    uid_rfid = (uid_rfid or "").strip()
    today = timezone.localdate()

    # Nunca se identifica a otra persona usando solamente el UID.
    credential = (
        Credential.objects
        .select_related("person")
        .filter(uid_rfid=uid_rfid, person=person)
        .first()
    )

    allowed = False

    if not uid_rfid:
        reason = "No se recibió una credencial."

    elif credential is None:
        reason = (
            "Credencial desconocida o no pertenece "
            "a la persona autenticada."
        )

    elif credential.status != Credential.Status.ACTIVE:
        reason = "La credencial está inactiva o bloqueada."

    elif access_point.status != "ACTIVO":
        reason = "El punto de acceso está inactivo."

    elif access_point.terrain.status != "ACTIVO":
        reason = "El terreno está inactivo."

    else:
        assignments = PersonRole.objects.filter(
            person=person,
            status=PersonRole.Status.ACTIVE,
            role__status=Role.Status.ACTIVE,
            start_date__lte=today,
        ).filter(
            Q(end_date__isnull=True) |
            Q(end_date__gte=today)
        ).filter(
            Q(
                role__scope=Role.Scope.TERRAIN,
                terrain_id=access_point.terrain_id,
                dwelling__isnull=True,
            ) |
            Q(
                role__scope=Role.Scope.DWELLING,
                dwelling__terrain_id=access_point.terrain_id,
                dwelling__status="ACTIVO",
                terrain__isnull=True,
            )
        )

        if assignments.exists():
            allowed = True
            reason = (
                "Acceso autorizado por asignación "
                "de rol vigente."
            )
        else:
            reason = (
                "La persona no tiene autorización vigente "
                "para este terreno."
            )

    # Registrar siempre el intento, incluso si fue denegado.
    record = AccessRecord.objects.create(
        medium=medium,
        result=(
            AccessRecord.Result.ALLOWED
            if allowed
            else AccessRecord.Result.DENIED
        ),
        description=reason,
        uid_received=uid_rfid,
        person=person,
        access_point=access_point,
        credential=credential,
    )

    return {
        "allowed": allowed,
        "result": record.result,
        "description": reason,
        "record": record,
        "credential": credential,
        "person": person,
    }

@transaction.atomic
def evaluate_mobile_access(*, person, access_point):
    """
    Evalúa un acceso solicitado desde la aplicación móvil.
    La identidad de la persona proviene del JWT.
    No utiliza UID RFID.
    """

    today = timezone.localdate()
    allowed = False

    if access_point.status != "ACTIVO":
        reason = "El punto de acceso está inactivo."

    elif access_point.terrain.status != "ACTIVO":
        reason = "El terreno está inactivo."

    else:
        assignments = PersonRole.objects.filter(
            person=person,
            status=PersonRole.Status.ACTIVE,
            role__status=Role.Status.ACTIVE,
            start_date__lte=today,
        ).filter(
            Q(end_date__isnull=True)
            | Q(end_date__gte=today)
        ).filter(
            Q(
                role__scope=Role.Scope.TERRAIN,
                terrain_id=access_point.terrain_id,
                dwelling__isnull=True,
            )
            |
            Q(
                role__scope=Role.Scope.DWELLING,
                dwelling__terrain_id=access_point.terrain_id,
                dwelling__status="ACTIVO",
                terrain__isnull=True,
            )
        )

        if assignments.exists():
            allowed = True
            reason = "Acceso móvil autorizado."

        else:
            reason = (
                "La persona no tiene autorización vigente "
                "para este terreno."
            )

    record = AccessRecord.objects.create(
        medium=AccessRecord.Medium.APP,
        result=(
            AccessRecord.Result.ALLOWED
            if allowed
            else AccessRecord.Result.DENIED
        ),
        description=reason,
        uid_received="",
        person=person,
        access_point=access_point,
        credential=None,
    )

    return {
        "allowed": allowed,
        "reason": reason,
        "record": record,
    }

@transaction.atomic
def evaluate_rfid_device_access(*, uid_rfid, reader):
    """
    Evalúa un intento RFID realizado por un lector autenticado.
    El punto de acceso se obtiene desde el lector registrado.
    Registra intentos permitidos y denegados.
    """

    uid_rfid = (uid_rfid or "").strip()
    access_point = reader.access_point
    today = timezone.localdate()

    credential = (
        Credential.objects
        .select_related("person")
        .filter(uid_rfid=uid_rfid)
        .first()
    )

    person = credential.person if credential else None
    allowed = False

    if not uid_rfid:
        reason = "No se recibió una credencial."

    elif credential is None:
        reason = "Credencial RFID desconocida."

    elif credential.status != Credential.Status.ACTIVE:
        reason = "La credencial está inactiva o bloqueada."

    elif access_point.status != "ACTIVO":
        reason = "El punto de acceso está inactivo."

    elif access_point.terrain.status != "ACTIVO":
        reason = "El terreno está inactivo."

    else:
        assignments = PersonRole.objects.filter(
            person=person,
            status=PersonRole.Status.ACTIVE,
            role__status=Role.Status.ACTIVE,
            start_date__lte=today,
        ).filter(
            Q(end_date__isnull=True)
            | Q(end_date__gte=today)
        ).filter(
            Q(
                role__scope=Role.Scope.TERRAIN,
                terrain_id=access_point.terrain_id,
                dwelling__isnull=True,
            )
            |
            Q(
                role__scope=Role.Scope.DWELLING,
                dwelling__terrain_id=access_point.terrain_id,
                dwelling__status="ACTIVO",
                terrain__isnull=True,
            )
        )

        if assignments.exists():
            allowed = True
            reason = "Acceso RFID autorizado."
        else:
            reason = (
                "La persona no tiene autorización vigente "
                "para este terreno."
            )

    record = AccessRecord.objects.create(
        medium=AccessRecord.Medium.RFID,
        result=(
            AccessRecord.Result.ALLOWED
            if allowed
            else AccessRecord.Result.DENIED
        ),
        description=reason,
        uid_received=uid_rfid,
        person=person,
        access_point=access_point,
        credential=credential,
    )

    return {
        "allowed": allowed,
        "reason": reason,
        "record": record,
    }
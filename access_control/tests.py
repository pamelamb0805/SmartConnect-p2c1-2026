from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rest_framework.test import APIClient

from people.models import Person
from infrastructure.models import Terrain, AccessPoint, Dwelling

from .services import evaluate_and_register_access

from .models import (
    Role,
    PersonRole,
    Credential,
    AccessRecord,
    Invitation,
    InvitationSettings,
    InvitationDurationChange,
    RFIDReader,
)
from .invitation_services import (
    create_invitation,
    redeem_invitation,
    change_default_duration,
    change_invitation_duration,
    revoke_invitation,
)
from rest_framework.exceptions import PermissionDenied, ValidationError
import hashlib

from .models import RFIDReader
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections
from django.test import TransactionTestCase


class AccessControlServiceTests(TestCase):
    """Pruebas del servicio que evalúa y registra intentos de acceso."""

    def setUp(self):
        self.today = timezone.localdate()

        self.person = Person.objects.create(
            rut="11111111-1",
            first_name="Persona",
            last_name="Prueba",
            email="persona@example.com",
            phone="912345678",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno de prueba",
            address="Dirección de prueba",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso principal",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.role = Role.objects.create(
            name="Propietario de prueba",
            description="Rol para pruebas automatizadas",
            scope=Role.Scope.TERRAIN,
            status=Role.Status.ACTIVE,
        )

        self.assignment = PersonRole.objects.create(
            person=self.person,
            role=self.role,
            start_date=self.today - timedelta(days=10),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=self.terrain,
            dwelling=None,
        )

        self.credential = Credential.objects.create(
            uid_rfid="UID-TEST-001",
            status=Credential.Status.ACTIVE,
            person=self.person,
        )

    def evaluate(self, uid="UID-TEST-001", access_point=None):
        return evaluate_and_register_access(
            person=self.person,
            uid_rfid=uid,
            access_point=access_point or self.access_point,
            medium=AccessRecord.Medium.RFID,
        )

    def test_active_credential_and_valid_role_allow_access(self):
        result = self.evaluate()

        self.assertTrue(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.ALLOWED,
        )
        self.assertIsNotNone(result["record"])
        self.assertEqual(AccessRecord.objects.count(), 1)

    def test_unknown_uid_denies_and_records_received_uid(self):
        result = self.evaluate(uid="UID-DESCONOCIDO")

        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.DENIED,
        )
        self.assertIsNone(result["credential"])
        self.assertEqual(
            result["record"].uid_received,
            "UID-DESCONOCIDO",
        )
        self.assertEqual(AccessRecord.objects.count(), 1)

    def test_blocked_credential_denies_access(self):
        self.credential.status = Credential.Status.BLOCKED
        self.credential.save()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.DENIED,
        )
        self.assertIn("inactiva o bloqueada", result["description"])

    def test_inactive_credential_denies_access(self):
        self.credential.status = Credential.Status.INACTIVE
        self.credential.save()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.DENIED,
        )

    def test_expired_role_assignment_denies_access(self):
        self.assignment.end_date = self.today - timedelta(days=1)
        self.assignment.save()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.DENIED,
        )

    def test_inactive_role_denies_access(self):
        self.role.status = Role.Status.INACTIVE
        self.role.save()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.DENIED,
        )

    def test_inactive_access_point_denies_access(self):
        self.access_point.status = "INACTIVO"
        self.access_point.save()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertIn("punto de acceso está inactivo", result["description"])

    def test_inactive_terrain_denies_access(self):
        self.terrain.status = "INACTIVO"
        self.terrain.save()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertIn("terreno está inactivo", result["description"])

    def test_person_without_assignment_denies_access(self):
        self.assignment.delete()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.DENIED,
        )

    def test_future_assignment_does_not_allow_access(self):
        self.assignment.start_date = self.today + timedelta(days=1)
        self.assignment.save()

        result = self.evaluate()

        self.assertFalse(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.DENIED,
        )

    def test_access_by_dwelling_role_in_same_terrain_is_allowed(self):
        self.assignment.delete()

        dwelling = Dwelling.objects.create(
            identifier_number="CASA-01",
            dwelling_type="CASA",
            address="Dirección casa 1",
            status="ACTIVO",
            terrain=self.terrain,
        )

        dwelling_role = Role.objects.create(
            name="Residente de prueba",
            description="Rol asociado a vivienda",
            scope=Role.Scope.DWELLING,
            status=Role.Status.ACTIVE,
        )

        PersonRole.objects.create(
            person=self.person,
            role=dwelling_role,
            start_date=self.today - timedelta(days=1),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=None,
            dwelling=dwelling,
        )

        result = self.evaluate()

        self.assertTrue(result["allowed"])
        self.assertEqual(
            result["result"],
            AccessRecord.Result.ALLOWED,
        )

    def test_every_attempt_is_registered(self):
        self.evaluate()
        self.evaluate(uid="UID-DESCONOCIDO")

        self.assertEqual(AccessRecord.objects.count(), 2)

        results = set(
            AccessRecord.objects.values_list("result", flat=True)
        )

        self.assertIn(AccessRecord.Result.ALLOWED, results)
        self.assertIn(AccessRecord.Result.DENIED, results)


class AccessRecordPaginationOrderingTests(TestCase):
    """
    Comprueba paginación y ordenamiento del historial de accesos.
    """

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_superuser(
            username="admin_paginacion_test",
            email="admin.paginacion@test.cl",
            password="TestPassword123!",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

        self.person = Person.objects.create(
            rut="77777777-7",
            first_name="Prueba",
            last_name="Paginacion",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno paginacion",
            address="Direccion paginacion",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso paginacion",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        # Crear 11 registros para obtener dos páginas
        # con el tamaño predeterminado de 10.
        for number in range(11):
            AccessRecord.objects.create(
                medium=AccessRecord.Medium.RFID,
                result=(
                    AccessRecord.Result.ALLOWED
                    if number % 2 == 0
                    else AccessRecord.Result.DENIED
                ),
                description=f"Registro de prueba {number}",
                uid_received=f"UID-PAG-{number}",
                person=self.person,
                access_point=self.access_point,
            )

        self.url = reverse("access-record-list")

    def test_historial_entrega_dos_paginas(self):
        primera = self.client.get(self.url)
        segunda = self.client.get(
            self.url,
            {"page": 2},
        )

        self.assertEqual(primera.status_code, 200)
        self.assertEqual(segunda.status_code, 200)

        self.assertEqual(
            primera.data["count"],
            11,
        )
        self.assertEqual(
            len(primera.data["results"]),
            10,
        )
        self.assertEqual(
            len(segunda.data["results"]),
            1,
        )

        self.assertIsNotNone(
            primera.data["next"],
        )
        self.assertIsNone(
            segunda.data["next"],
        )

    def test_orden_ascendente_y_descendente(self):
        ascendente = self.client.get(
            self.url,
            {"ordering": "id_access_record"},
        )

        descendente = self.client.get(
            self.url,
            {"ordering": "-id_access_record"},
        )

        self.assertEqual(ascendente.status_code, 200)
        self.assertEqual(descendente.status_code, 200)

        ids_ascendentes = [
            item["id_access_record"]
            for item in ascendente.data["results"]
        ]

        ids_descendentes = [
            item["id_access_record"]
            for item in descendente.data["results"]
        ]

        self.assertEqual(
            ids_ascendentes,
            sorted(ids_ascendentes),
        )

        self.assertEqual(
            ids_descendentes,
            sorted(ids_descendentes, reverse=True),
        )

    def test_paginacion_no_repite_registros(self):
        primera = self.client.get(
            self.url,
            {"page": 1},
        )

        segunda = self.client.get(
            self.url,
            {"page": 2},
        )

        ids_primera = {
            item["id_access_record"]
            for item in primera.data["results"]
        }

        ids_segunda = {
            item["id_access_record"]
            for item in segunda.data["results"]
        }

        self.assertTrue(
            ids_primera.isdisjoint(ids_segunda)
        )


class InvitationBusinessTests(TestCase):
    """Pruebas de reglas de negocio de invitaciones QR."""

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="admin_invitaciones_test",
            email="admin.invitaciones@test.cl",
            password="TestPassword123!",
        )

        self.person = Person.objects.create(
            user=self.user,
            rut="88888888-8",
            first_name="Admin",
            last_name="Invitaciones",
            email="admin.invitaciones@test.cl",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno invitaciones",
            address="Dirección de prueba",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso principal QR",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.second_access_point = AccessPoint.objects.create(
            name="Acceso peatonal QR",
            point_type="ENTRADA",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.role = Role.objects.create(
            name="Administrador invitaciones test",
            description="Rol para pruebas QR",
            scope=Role.Scope.TERRAIN,
            status=Role.Status.ACTIVE,
            can_manage_invitations=True,
        )

        PersonRole.objects.create(
            person=self.person,
            role=self.role,
            start_date=timezone.localdate() - timedelta(days=1),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=self.terrain,
            dwelling=None,
        )

    def create_test_invitation(self):
        return create_invitation(
            user=self.user,
            guest_name="Invitado de prueba",
            access_point=self.access_point,
        )

    def test_invitation_uses_default_30_minutes(self):
        invitation = self.create_test_invitation()

        self.assertEqual(invitation.duration_minutes, 30)
        self.assertEqual(invitation.status, Invitation.Status.ACTIVE)

        self.assertAlmostEqual(
            (invitation.expires_at - invitation.issued_at).total_seconds(),
            30 * 60,
            delta=2,
        )

    def test_valid_qr_is_allowed_and_registered(self):
        invitation = self.create_test_invitation()

        result = redeem_invitation(
            code=invitation.code,
            access_point=self.access_point,
        )

        self.assertTrue(result["allowed"])
        self.assertEqual(
            invitation.__class__.objects.get(
                pk=invitation.pk
            ).status,
            Invitation.Status.USED,
        )

        record = result["record"]

        self.assertEqual(record.medium, AccessRecord.Medium.QR)
        self.assertEqual(record.result, AccessRecord.Result.ALLOWED)
        self.assertIsNone(record.person)
        self.assertEqual(record.invitation_id, invitation.pk)
        self.assertEqual(record.invited_guest_name, invitation.guest_name)
        self.assertEqual(record.invitation_requested_by_id, self.person.pk)

    def test_used_qr_cannot_be_reused(self):
        invitation = self.create_test_invitation()

        first = redeem_invitation(
            code=invitation.code,
            access_point=self.access_point,
        )

        second = redeem_invitation(
            code=invitation.code,
            access_point=self.access_point,
        )

        self.assertTrue(first["allowed"])
        self.assertFalse(second["allowed"])
        self.assertIn("utilizada", second["reason"].lower())
        self.assertEqual(AccessRecord.objects.count(), 2)

    def test_wrong_access_does_not_consume_invitation(self):
        invitation = self.create_test_invitation()

        denied = redeem_invitation(
            code=invitation.code,
            access_point=self.second_access_point,
        )

        invitation.refresh_from_db()

        self.assertFalse(denied["allowed"])
        self.assertEqual(invitation.status, Invitation.Status.ACTIVE)

        allowed = redeem_invitation(
            code=invitation.code,
            access_point=self.access_point,
        )

        self.assertTrue(allowed["allowed"])

    def test_expired_invitation_is_denied(self):
        invitation = self.create_test_invitation()
        invitation.expires_at = timezone.now() - timedelta(minutes=1)
        invitation.save(update_fields=["expires_at"])

        result = redeem_invitation(
            code=invitation.code,
            access_point=self.access_point,
        )

        invitation.refresh_from_db()

        self.assertFalse(result["allowed"])
        self.assertEqual(invitation.status, Invitation.Status.EXPIRED)
        self.assertEqual(result["record"].result, AccessRecord.Result.DENIED)

    def test_revoked_invitation_is_denied(self):
        invitation = self.create_test_invitation()

        revoke_invitation(
            user=self.user,
            invitation=invitation,
        )

        result = redeem_invitation(
            code=invitation.code,
            access_point=self.access_point,
        )

        invitation.refresh_from_db()

        self.assertFalse(result["allowed"])
        self.assertEqual(invitation.status, Invitation.Status.REVOKED)
        self.assertEqual(result["record"].result, AccessRecord.Result.DENIED)

    def test_default_duration_change_is_audited(self):
        settings = change_default_duration(
            user=self.user,
            terrain=self.terrain,
            new_duration=60,
        )

        self.assertEqual(settings.default_duration_minutes, 60)
        self.assertEqual(settings.updated_by_id, self.user.pk)

        change = InvitationDurationChange.objects.get(
            change_type=InvitationDurationChange.ChangeType.DEFAULT,
        )

        self.assertEqual(change.changed_by_id, self.user.pk)
        self.assertEqual(change.previous_duration_minutes, 30)
        self.assertEqual(change.new_duration_minutes, 60)

        new_invitation = self.create_test_invitation()
        self.assertEqual(new_invitation.duration_minutes, 60)

    def test_individual_duration_change_is_audited(self):
        invitation = self.create_test_invitation()
        original_issued_at = invitation.issued_at

        changed = change_invitation_duration(
            user=self.user,
            invitation=invitation,
            new_duration=45,
        )

        self.assertEqual(changed.duration_minutes, 45)
        self.assertEqual(changed.issued_at, original_issued_at)

        self.assertAlmostEqual(
            (changed.expires_at - original_issued_at).total_seconds(),
            45 * 60,
            delta=2,
        )

        change = InvitationDurationChange.objects.get(
            invitation=invitation,
            change_type=InvitationDurationChange.ChangeType.INVITATION,
        )

        self.assertEqual(change.changed_by_id, self.user.pk)
        self.assertEqual(change.previous_duration_minutes, 30)
        self.assertEqual(change.new_duration_minutes, 45)


class InvitationAPITests(TestCase):
    """Pruebas de integración de los endpoints de invitaciones QR."""

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="admin_qr_api",
            email="admin.qr.api@test.cl",
            password="TestPassword123!",
        )

        self.person = Person.objects.create(
            user=self.user,
            rut="99999999-9",
            first_name="Admin",
            last_name="QR API",
            email="admin.qr.api@test.cl",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno QR API",
            address="Dirección QR API",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso QR API",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.other_access_point = AccessPoint.objects.create(
            name="Otro acceso QR API",
            point_type="ENTRADA",
            status="ACTIVO",
            terrain=self.terrain,
        )

        role = Role.objects.create(
            name="Administrador QR API",
            description="Permisos para pruebas de API QR",
            scope=Role.Scope.TERRAIN,
            status=Role.Status.ACTIVE,
            can_manage_invitations=True,
        )

        PersonRole.objects.create(
            person=self.person,
            role=role,
            start_date=timezone.localdate() - timedelta(days=1),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=self.terrain,
            dwelling=None,
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

        self.create_url = reverse("invitation-list-create")
        self.redeem_url = reverse("invitation-redeem-public")

    def create_invitation_through_api(self):
        response = self.client.post(
            self.create_url,
            {
                "nombre_invitado": "Invitado API",
                "acceso": self.access_point.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        return response.data

    def test_authenticated_user_can_create_invitation(self):
        data = self.create_invitation_through_api()

        self.assertIn("codigo_qr", data)
        self.assertIn("link_qr", data)
        self.assertEqual(data["nombre_invitado"], "Invitado API")
        self.assertEqual(data["duracion_minutos"], 30)

    def test_public_qr_redemption_does_not_require_jwt(self):
        data = self.create_invitation_through_api()

        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.redeem_url,
            {
                "codigo_qr": data["codigo_qr"],
                "acceso": self.access_point.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "permitido")
        self.assertIn("persona", response.data)
        self.assertEqual(
            response.data["persona"]["nombre"],
            "Invitado API",
        )

        self.assertEqual(
            AccessRecord.objects.filter(
                medium=AccessRecord.Medium.QR,
                result=AccessRecord.Result.ALLOWED,
            ).count(),
            1,
        )

    def test_unknown_qr_is_denied_and_registered_without_personal_data(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.redeem_url,
            {
                "codigo_qr": "CODIGO-QR-INEXISTENTE",
                "acceso": self.access_point.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "denegado")
        self.assertNotIn("persona", response.data)

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.medium, AccessRecord.Medium.QR)
        self.assertEqual(record.result, AccessRecord.Result.DENIED)
        self.assertIsNone(record.person)
        self.assertIsNone(record.invitation)

    @patch(
        "access_control.invitation_views.PublicInvitationThrottle.rate",
        "1000/minute",
    )
    def test_wrong_access_is_denied_without_consuming_qr(self):
        data = self.create_invitation_through_api()

        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.redeem_url,
            {
                "codigo_qr": data["codigo_qr"],
                "acceso": self.other_access_point.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "denegado")
        self.assertNotIn("persona", response.data)

        invitation = Invitation.objects.get(
            code=data["codigo_qr"]
        )

        self.assertEqual(
            invitation.status,
            Invitation.Status.ACTIVE,
        )

        # El intento debe quedar registrado como denegado.
        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(
            record.result,
            AccessRecord.Result.DENIED,
        )
        self.assertEqual(
            record.medium,
            AccessRecord.Medium.QR,
        )

    def test_qr_image_endpoint_returns_png(self):
        data = self.create_invitation_through_api()

        invitation = Invitation.objects.get(
            code=data["codigo_qr"]
        )

        url = reverse(
            "invitation-qr",
            kwargs={"pk": invitation.pk},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertTrue(response.content)


class InvitationPermissionAndDurationTests(TestCase):
    """Prueba permisos y límites de duración de invitaciones."""

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_user(
            username="admin_duracion_test",
            email="admin.duracion@test.cl",
            password="TestPassword123!",
        )

        self.person_admin = Person.objects.create(
            user=self.admin,
            rut="66666666-6",
            first_name="Admin",
            last_name="Duracion",
            email="admin.duracion@test.cl",
        )

        self.unauthorized_user = User.objects.create_user(
            username="usuario_sin_permiso_qr",
            email="sin.permiso.qr@test.cl",
            password="TestPassword123!",
        )

        self.person_unauthorized = Person.objects.create(
            user=self.unauthorized_user,
            rut="55555555-5",
            first_name="Usuario",
            last_name="Sin Permiso",
            email="sin.permiso.qr@test.cl",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno permisos QR",
            address="Dirección permisos QR",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso permisos QR",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        role = Role.objects.create(
            name="Administrador duración QR",
            description="Administra invitaciones del terreno",
            scope=Role.Scope.TERRAIN,
            status=Role.Status.ACTIVE,
            can_manage_invitations=True,
        )

        PersonRole.objects.create(
            person=self.person_admin,
            role=role,
            start_date=timezone.localdate() - timedelta(days=1),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=self.terrain,
            dwelling=None,
        )

    def create_invitation(self):
        return create_invitation(
            user=self.admin,
            guest_name="Invitado duración",
            access_point=self.access_point,
        )

    def test_user_without_permission_cannot_create_invitation(self):
        with self.assertRaises(PermissionDenied):
            create_invitation(
                user=self.unauthorized_user,
                guest_name="Invitado no autorizado",
                access_point=self.access_point,
            )

        self.assertEqual(Invitation.objects.count(), 0)

    def test_user_without_permission_cannot_change_default_duration(self):
        with self.assertRaises(PermissionDenied):
            change_default_duration(
                user=self.unauthorized_user,
                terrain=self.terrain,
                new_duration=60,
            )

        self.assertFalse(
            InvitationSettings.objects.filter(
                terrain=self.terrain
            ).exists()
        )

    def test_user_without_permission_cannot_change_invitation_duration(self):
        invitation = self.create_invitation()

        with self.assertRaises(PermissionDenied):
            change_invitation_duration(
                user=self.unauthorized_user,
                invitation=invitation,
                new_duration=60,
            )

        invitation.refresh_from_db()
        self.assertEqual(invitation.duration_minutes, 30)

    def test_duration_must_be_between_one_and_1440_minutes(self):
        for invalid_duration in (0, -1, 1441):
            with self.subTest(duration=invalid_duration):
                with self.assertRaises(ValidationError):
                    change_default_duration(
                        user=self.admin,
                        terrain=self.terrain,
                        new_duration=invalid_duration,
                    )

    def test_used_invitation_cannot_change_duration(self):
        invitation = self.create_invitation()

        redeem_invitation(
            code=invitation.code,
            access_point=self.access_point,
        )

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.USED,
        )

        with self.assertRaises(ValidationError):
            change_invitation_duration(
                user=self.admin,
                invitation=invitation,
                new_duration=60,
            )

        invitation.refresh_from_db()
        self.assertEqual(invitation.duration_minutes, 30)

    def test_revoked_invitation_cannot_change_duration(self):
        invitation = self.create_invitation()

        revoke_invitation(
            user=self.admin,
            invitation=invitation,
        )

        with self.assertRaises(ValidationError):
            change_invitation_duration(
                user=self.admin,
                invitation=invitation,
                new_duration=60,
            )

        invitation.refresh_from_db()
        self.assertEqual(
            invitation.status,
            Invitation.Status.REVOKED,
        )

    def test_expired_invitation_cannot_change_duration(self):
        invitation = self.create_invitation()

        invitation.expires_at = timezone.now() - timedelta(minutes=1)
        invitation.save(update_fields=["expires_at"])

        with self.assertRaises(ValidationError):
            change_invitation_duration(
                user=self.admin,
                invitation=invitation,
                new_duration=60,
            )

        invitation.refresh_from_db()
        self.assertEqual(
            invitation.status,
            Invitation.Status.EXPIRED,
        )


class MobileAndRFIDEndpointTests(TestCase):
    """Pruebas de integración de acceso móvil y lector RFID."""

    def setUp(self):
        User = get_user_model()

        self.user_allowed = User.objects.create_user(
            username="usuario_acceso_ok",
            email="acceso.ok@test.cl",
            password="TestPassword123!",
        )
        self.person_allowed = Person.objects.create(
            user=self.user_allowed,
            rut="44444444-4",
            first_name="Persona",
            last_name="Autorizada",
            email="acceso.ok@test.cl",
        )

        self.user_denied = User.objects.create_user(
            username="usuario_acceso_denegado",
            email="acceso.denegado@test.cl",
            password="TestPassword123!",
        )
        self.person_denied = Person.objects.create(
            user=self.user_denied,
            rut="33333333-3",
            first_name="Persona",
            last_name="NoAutorizada",
            email="acceso.denegado@test.cl",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno pruebas medios",
            address="Dirección pruebas medios",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso pruebas medios",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        role = Role.objects.create(
            name="Rol acceso medios autorizado",
            description="Permite ingresar al terreno",
            scope=Role.Scope.TERRAIN,
            status=Role.Status.ACTIVE,
        )

        PersonRole.objects.create(
            person=self.person_allowed,
            role=role,
            start_date=timezone.localdate() - timedelta(days=1),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=self.terrain,
            dwelling=None,
        )

        self.credential_allowed = Credential.objects.create(
            uid_rfid="UID-MEDIOS-OK",
            status=Credential.Status.ACTIVE,
            person=self.person_allowed,
        )

        self.credential_blocked = Credential.objects.create(
            uid_rfid="UID-MEDIOS-BLOQUEADO",
            status=Credential.Status.BLOCKED,
            person=self.person_allowed,
        )

        self.credential_without_permission = Credential.objects.create(
            uid_rfid="UID-MEDIOS-SIN-PERMISO",
            status=Credential.Status.ACTIVE,
            person=self.person_denied,
        )

        self.device_key = "clave-secreta-lector-pruebas"

        self.reader = RFIDReader.objects.create(
            name="Lector pruebas medios",
            access_point=self.access_point,
            key_hash=hashlib.sha256(
                self.device_key.encode("utf-8")
            ).hexdigest(),
            status=RFIDReader.Status.ACTIVE,
        )

        self.mobile_url = reverse("mobile-access")
        self.rfid_url = reverse("rfid-device-access")

    def test_mobile_access_allowed_with_jwt(self):
        client = APIClient()
        client.force_authenticate(user=self.user_allowed)

        response = client.post(
            self.mobile_url,
            {"acceso": self.access_point.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "permitido")

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.medium, AccessRecord.Medium.APP)
        self.assertEqual(record.result, AccessRecord.Result.ALLOWED)
        self.assertEqual(record.person_id, self.person_allowed.pk)
        self.assertEqual(record.access_point_id, self.access_point.pk)

    def test_mobile_access_denied_without_assignment(self):
        client = APIClient()
        client.force_authenticate(user=self.user_denied)

        response = client.post(
            self.mobile_url,
            {"acceso": self.access_point.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "denegado")

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.medium, AccessRecord.Medium.APP)
        self.assertEqual(record.result, AccessRecord.Result.DENIED)
        self.assertEqual(record.person_id, self.person_denied.pk)

    def test_rfid_device_access_allowed_with_valid_device_key(self):
        client = APIClient()

        response = client.post(
            self.rfid_url,
            {"uid_rfid": "UID-MEDIOS-OK"},
            format="json",
            HTTP_X_DEVICE_KEY=self.device_key,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "permitido")

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.medium, AccessRecord.Medium.RFID)
        self.assertEqual(record.result, AccessRecord.Result.ALLOWED)
        self.assertEqual(record.person_id, self.person_allowed.pk)
        self.assertEqual(
            record.credential_id,
            self.credential_allowed.pk,
        )
        self.assertEqual(record.access_point_id, self.access_point.pk)

    def test_rfid_device_access_denied_for_blocked_credential(self):
        client = APIClient()

        response = client.post(
            self.rfid_url,
            {"uid_rfid": "UID-MEDIOS-BLOQUEADO"},
            format="json",
            HTTP_X_DEVICE_KEY=self.device_key,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "denegado")

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.medium, AccessRecord.Medium.RFID)
        self.assertEqual(record.result, AccessRecord.Result.DENIED)
        self.assertEqual(record.person_id, self.person_allowed.pk)

    def test_rfid_device_access_denied_without_permission(self):
        client = APIClient()

        response = client.post(
            self.rfid_url,
            {"uid_rfid": "UID-MEDIOS-SIN-PERMISO"},
            format="json",
            HTTP_X_DEVICE_KEY=self.device_key,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "denegado")

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.result, AccessRecord.Result.DENIED)
        self.assertEqual(record.person_id, self.person_denied.pk)

    def test_rfid_device_access_requires_device_key(self):
        client = APIClient()

        response = client.post(
            self.rfid_url,
            {"uid_rfid": "UID-MEDIOS-OK"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(AccessRecord.objects.count(), 0)

    def test_rfid_device_access_rejects_invalid_device_key(self):
        client = APIClient()

        response = client.post(
            self.rfid_url,
            {"uid_rfid": "UID-MEDIOS-OK"},
            format="json",
            HTTP_X_DEVICE_KEY="clave-incorrecta",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(AccessRecord.objects.count(), 0)

    #pruebas de APP y RFID
    def test_mobile_access_requires_jwt(self):
        client = APIClient()

        response = client.post(
            self.mobile_url,
            {"acceso": self.access_point.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(AccessRecord.objects.count(), 0)

    def test_mobile_access_returns_404_for_unknown_access_point(self):
        client = APIClient()
        client.force_authenticate(user=self.user_allowed)

        response = client.post(
            self.mobile_url,
            {"acceso": 999999},
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(AccessRecord.objects.count(), 0)

    def test_inactive_rfid_reader_cannot_authenticate(self):
        self.reader.status = RFIDReader.Status.INACTIVE
        self.reader.save(update_fields=["status"])

        client = APIClient()

        response = client.post(
            self.rfid_url,
            {"uid_rfid": "UID-MEDIOS-OK"},
            format="json",
            HTTP_X_DEVICE_KEY=self.device_key,
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(AccessRecord.objects.count(), 0)

    def test_rfid_device_rejects_empty_uid(self):
        client = APIClient()

        response = client.post(
            self.rfid_url,
            {"uid_rfid": ""},
            format="json",
            HTTP_X_DEVICE_KEY=self.device_key,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(AccessRecord.objects.count(), 0)


#test checkpoint
class CheckAccessEndpointTests(TestCase):
    """Pruebas de integración y seguridad del endpoint check-access."""

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="usuario_check_access",
            email="check.access@test.cl",
            password="TestPassword123!",
        )

        self.person = Person.objects.create(
            user=self.user,
            rut="12121212-1",
            first_name="Persona",
            last_name="Principal",
            email="check.access@test.cl",
        )

        self.other_user = User.objects.create_user(
            username="usuario_check_otro",
            email="check.otro@test.cl",
            password="TestPassword123!",
        )

        self.other_person = Person.objects.create(
            user=self.other_user,
            rut="13131313-1",
            first_name="Otra",
            last_name="Persona",
            email="check.otro@test.cl",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno endpoint check",
            address="Dirección endpoint check",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso endpoint check",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.role = Role.objects.create(
            name="Rol endpoint check",
            description="Permiso de acceso para pruebas",
            scope=Role.Scope.TERRAIN,
            status=Role.Status.ACTIVE,
        )

        PersonRole.objects.create(
            person=self.person,
            role=self.role,
            start_date=timezone.localdate() - timedelta(days=1),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=self.terrain,
            dwelling=None,
        )

        self.credential = Credential.objects.create(
            uid_rfid="UID-CHECK-PRINCIPAL",
            status=Credential.Status.ACTIVE,
            person=self.person,
        )

        self.other_credential = Credential.objects.create(
            uid_rfid="UID-CHECK-OTRO",
            status=Credential.Status.ACTIVE,
            person=self.other_person,
        )

        self.url = reverse("check-access")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def payload(self, uid="UID-CHECK-PRINCIPAL"):
        return {
            "uid_rfid": uid,
            "access_point_id": self.access_point.pk,
            "medium": "RFID",
        }

    def test_authenticated_person_with_own_uid_is_allowed(self):
        response = self.client.post(
            self.url,
            self.payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["resultado"],
            AccessRecord.Result.ALLOWED,
        )

        record = AccessRecord.objects.get(
            pk=response.data["registro"]
        )

        self.assertEqual(record.person_id, self.person.pk)
        self.assertEqual(
            record.credential_id,
            self.credential.pk,
        )
        self.assertEqual(
            record.access_point_id,
            self.access_point.pk,
        )
        self.assertEqual(record.medium, AccessRecord.Medium.RFID)
        self.assertEqual(record.result, AccessRecord.Result.ALLOWED)

    def test_user_cannot_use_another_person_uid(self):
        response = self.client.post(
            self.url,
            self.payload("UID-CHECK-OTRO"),
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["resultado"],
            AccessRecord.Result.DENIED,
        )

        record = AccessRecord.objects.get(
            pk=response.data["registro"]
        )

        # El registro queda asociado al usuario autenticado,
        # nunca a la persona dueña del UID ajeno.
        self.assertEqual(record.person_id, self.person.pk)
        self.assertIsNone(record.credential_id)
        self.assertEqual(record.uid_received, "UID-CHECK-OTRO")
        self.assertEqual(record.result, AccessRecord.Result.DENIED)

    def test_unknown_uid_is_denied_and_registered(self):
        response = self.client.post(
            self.url,
            self.payload("UID-INEXISTENTE-CHECK"),
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["resultado"],
            AccessRecord.Result.DENIED,
        )

        record = AccessRecord.objects.get(
            pk=response.data["registro"]
        )

        self.assertEqual(record.person_id, self.person.pk)
        self.assertIsNone(record.credential_id)
        self.assertEqual(
            record.uid_received,
            "UID-INEXISTENTE-CHECK",
        )

    def test_check_access_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.url,
            self.payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(AccessRecord.objects.count(), 0)

    def test_check_access_rejects_invalid_payload(self):
        response = self.client.post(
            self.url,
            {
                "uid_rfid": "",
                "access_point_id": "no-es-un-id",
                "medium": "INVALIDO",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(AccessRecord.objects.count(), 0)

    def test_check_access_returns_404_for_unknown_access_point(self):
        response = self.client.post(
            self.url,
            {
                "uid_rfid": "UID-CHECK-PRINCIPAL",
                "access_point_id": 999999,
                "medium": "RFID",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(AccessRecord.objects.count(), 0)

    def test_account_without_linked_person_is_rejected(self):
        User = get_user_model()

        unlinked_user = User.objects.create_user(
            username="usuario_sin_persona_check",
            email="sin.persona.check@test.cl",
            password="TestPassword123!",
        )

        self.client.force_authenticate(user=unlinked_user)

        response = self.client.post(
            self.url,
            self.payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(AccessRecord.objects.count(), 0)


#pruebas de filtros del historial
class AccessRecordFilterEndpointTests(TestCase):
    """Prueba filtros del historial de accesos desde la API."""

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_superuser(
            username="admin_filtros_historial",
            email="admin.filtros@test.cl",
            password="TestPassword123!",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

        self.person = Person.objects.create(
            rut="14141414-1",
            first_name="Persona",
            last_name="Filtros",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno filtros",
            address="Dirección filtros",
            status="ACTIVO",
        )

        self.other_terrain = Terrain.objects.create(
            name="Otro terreno filtros",
            address="Otra dirección filtros",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso filtros",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.other_access_point = AccessPoint.objects.create(
            name="Otro acceso filtros",
            point_type="ENTRADA",
            status="ACTIVO",
            terrain=self.other_terrain,
        )

        self.record_allowed = AccessRecord.objects.create(
            medium=AccessRecord.Medium.RFID,
            result=AccessRecord.Result.ALLOWED,
            description="Acceso permitido filtros",
            uid_received="UID-FILTRO-1",
            person=self.person,
            access_point=self.access_point,
        )

        self.record_denied = AccessRecord.objects.create(
            medium=AccessRecord.Medium.APP,
            result=AccessRecord.Result.DENIED,
            description="Acceso denegado filtros",
            person=self.person,
            access_point=self.access_point,
        )

        self.record_other_terrain = AccessRecord.objects.create(
            medium=AccessRecord.Medium.QR,
            result=AccessRecord.Result.ALLOWED,
            description="Acceso QR otro terreno",
            access_point=self.other_access_point,
        )

        self.url = reverse("access-record-list")

    def get_ids(self, params):
        response = self.client.get(self.url, params)

        self.assertEqual(response.status_code, 200)

        return {
            item["id_access_record"]
            for item in response.data["results"]
        }

    def test_filter_by_person(self):
        ids = self.get_ids({"person": self.person.pk})

        self.assertIn(self.record_allowed.pk, ids)
        self.assertIn(self.record_denied.pk, ids)
        self.assertNotIn(self.record_other_terrain.pk, ids)

    def test_filter_by_terrain(self):
        ids = self.get_ids({"terrain": self.terrain.pk})

        self.assertIn(self.record_allowed.pk, ids)
        self.assertIn(self.record_denied.pk, ids)
        self.assertNotIn(self.record_other_terrain.pk, ids)

    def test_filter_by_access_point(self):
        ids = self.get_ids({
            "access_point": self.access_point.pk,
        })

        self.assertIn(self.record_allowed.pk, ids)
        self.assertIn(self.record_denied.pk, ids)
        self.assertNotIn(self.record_other_terrain.pk, ids)

    def test_filter_by_result(self):
        ids = self.get_ids({
            "result": AccessRecord.Result.DENIED,
        })

        self.assertIn(self.record_denied.pk, ids)
        self.assertNotIn(self.record_allowed.pk, ids)
        self.assertNotIn(self.record_other_terrain.pk, ids)

    def test_filter_by_medium(self):
        ids = self.get_ids({
            "medium": AccessRecord.Medium.RFID,
        })

        self.assertIn(self.record_allowed.pk, ids)
        self.assertNotIn(self.record_denied.pk, ids)
        self.assertNotIn(self.record_other_terrain.pk, ids)

    def test_invalid_date_range_returns_400(self):
        response = self.client.get(
            self.url,
            {
                "date_from": "2026-12-20",
                "date_to": "2026-12-10",
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_result_filter_returns_400(self):
        response = self.client.get(
            self.url,
            {"result": "RESULTADO_INVALIDO"},
        )

        self.assertEqual(response.status_code, 400)

#pruebas de canje QR desde el endpoint
class InvitationAPIEdgeCaseTests(InvitationAPITests):
    """Pruebas adicionales de los casos límite del canje QR por API."""

    def redeem_public(self, code, access_point=None):
        self.client.force_authenticate(user=None)

        return self.client.post(
            self.redeem_url,
            {
                "codigo_qr": code,
                "acceso": (
                    access_point or self.access_point
                ).pk,
            },
            format="json",
        )

    def test_qr_cannot_be_reused_through_public_endpoint(self):
        data = self.create_invitation_through_api()

        first = self.redeem_public(data["codigo_qr"])
        second = self.redeem_public(data["codigo_qr"])

        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data["resultado"], "permitido")

        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.data["resultado"], "denegado")

        invitation = Invitation.objects.get(
            code=data["codigo_qr"]
        )

        self.assertEqual(
            invitation.status,
            Invitation.Status.USED,
        )

        self.assertEqual(
            AccessRecord.objects.filter(
                invitation=invitation,
                medium=AccessRecord.Medium.QR,
            ).count(),
            2,
        )

    def test_expired_qr_is_denied_through_public_endpoint(self):
        data = self.create_invitation_through_api()

        invitation = Invitation.objects.get(
            code=data["codigo_qr"]
        )

        invitation.expires_at = timezone.now() - timedelta(minutes=1)
        invitation.save(update_fields=["expires_at"])

        response = self.redeem_public(data["codigo_qr"])

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "denegado")

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.EXPIRED,
        )

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.result, AccessRecord.Result.DENIED)
        self.assertEqual(record.medium, AccessRecord.Medium.QR)

    def test_revoked_qr_is_denied_through_public_endpoint(self):
        data = self.create_invitation_through_api()

        invitation = Invitation.objects.get(
            code=data["codigo_qr"]
        )

        revoke_invitation(
            user=self.user,
            invitation=invitation,
        )

        response = self.redeem_public(data["codigo_qr"])

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["resultado"], "denegado")

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.REVOKED,
        )

        record = AccessRecord.objects.get(
            pk=response.data["intento_id"]
        )

        self.assertEqual(record.result, AccessRecord.Result.DENIED)
        self.assertEqual(record.medium, AccessRecord.Medium.QR)

    def test_public_qr_rejects_missing_data(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.redeem_url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(AccessRecord.objects.count(), 0)


class InvitationConcurrentRedemptionTests(TransactionTestCase):
    """
    Verifica que una invitación QR solo permita un canje
    autorizado cuando llegan dos solicitudes simultáneas.

    Ejecutar con la misma base de datos MySQL utilizada
    por el proyecto, ya que se comprueba el bloqueo de filas.
    """

    reset_sequences = True

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="admin_qr_concurrente",
            email="qr.concurrente@test.cl",
            password="TestPassword123!",
        )

        self.person = Person.objects.create(
            user=self.user,
            rut="66666666-6",
            first_name="Admin",
            last_name="Concurrente",
            email="qr.concurrente@test.cl",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno concurrente",
            address="Dirección concurrente",
            status="ACTIVO",
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso concurrente",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.role = Role.objects.create(
            name="Administrador QR concurrente",
            description="Permiso de invitación",
            scope=Role.Scope.TERRAIN,
            status=Role.Status.ACTIVE,
            can_manage_invitations=True,
        )

        PersonRole.objects.create(
            person=self.person,
            role=self.role,
            start_date=timezone.localdate() - timedelta(days=1),
            end_date=None,
            status=PersonRole.Status.ACTIVE,
            terrain=self.terrain,
            dwelling=None,
        )

        self.invitation = create_invitation(
            user=self.user,
            guest_name="Invitado concurrente",
            access_point=self.access_point,
        )

    def redeem_in_separate_connection(self, barrier):
        close_old_connections()

        try:
            barrier.wait(timeout=10)

            access_point = AccessPoint.objects.get(
                pk=self.access_point.pk
            )

            result = redeem_invitation(
                code=self.invitation.code,
                access_point=access_point,
            )

            return result["allowed"]

        finally:
            close_old_connections()

    def test_only_one_simultaneous_qr_redemption_is_allowed(self):
        barrier = Barrier(2)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    self.redeem_in_separate_connection,
                    barrier,
                )
                for _ in range(2)
            ]

            results = [
                future.result(timeout=30)
                for future in futures
            ]

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 1)

        self.invitation.refresh_from_db()

        self.assertEqual(
            self.invitation.status,
            Invitation.Status.USED,
        )

        self.assertEqual(
            AccessRecord.objects.filter(
                invitation=self.invitation,
                result=AccessRecord.Result.ALLOWED,
            ).count(),
            1,
        )

        self.assertEqual(
            AccessRecord.objects.filter(
                invitation=self.invitation,
                result=AccessRecord.Result.DENIED,
            ).count(),
            1,
        )
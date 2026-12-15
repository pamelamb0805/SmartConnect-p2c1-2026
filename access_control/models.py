
from django.db import models
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.conf import settings
from django.utils import timezone


class Role(models.Model):
    class Scope(models.TextChoices):
        TERRAIN = "TERRENO", "Terreno"
        DWELLING = "VIVIENDA", "Vivienda"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVO", "Activo"
        INACTIVE = "INACTIVO", "Inactivo"

    id_role = models.AutoField(
        primary_key=True,
        db_column="id_rol",
        verbose_name="ID de rol",
    )
    name = models.CharField(
        max_length=80,
        db_column="nombre",
        unique=True,
        verbose_name="Nombre",
    )
    description = models.TextField(
        db_column="descripcion",
        blank=True,
        verbose_name="Descripción",
    )
    scope = models.CharField(
        max_length=20,
        db_column="ambito",
        choices=Scope.choices,
        verbose_name="Ámbito",
    )
    status = models.CharField(
        max_length=20,
        db_column="estado",
        choices=Status.choices,
        default=Status.ACTIVE,
        verbose_name="Estado",
    )
    can_manage_invitations = models.BooleanField(
        default=False,
        db_column="puede_gestionar_invitaciones",
        verbose_name="Puede gestionar invitaciones",
    )
    can_manage_assignments = models.BooleanField(
        default=False,
        db_column="puede_gestionar_asignaciones",
        verbose_name="Puede gestionar asignaciones",
    )

    class Meta:
        db_table = "rol"
        verbose_name = "Rol"
        verbose_name_plural = "Roles"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_scope_display()})"


class PersonRole(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVO", "Activo"
        INACTIVE = "INACTIVO", "Inactivo"

    id_person_role = models.AutoField(
        primary_key=True,
        db_column="id_persona_rol",
        verbose_name="ID de relación persona-rol",
    )
    person = models.ForeignKey(
        "people.Person",
        on_delete=models.PROTECT,
        related_name="role_assignments",
        db_column="id_persona",
        verbose_name="Persona",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="person_assignments",
        db_column="id_rol",
        verbose_name="Rol",
    )
    start_date = models.DateField(
        db_column="fecha_inicio",
        verbose_name="Fecha de inicio",
    )
    end_date = models.DateField(
        db_column="fecha_fin",
        null=True,
        blank=True,
        verbose_name="Fecha de término",
    )
    status = models.CharField(
        max_length=20,
        db_column="estado",
        choices=Status.choices,
        default=Status.ACTIVE,
        verbose_name="Estado",
    )
    terrain = models.ForeignKey(
        "infrastructure.Terrain",
        on_delete=models.PROTECT,
        related_name="person_role_assignments",
        db_column="id_terreno",
        null=True,
        blank=True,
        verbose_name="Terreno",
    )
    dwelling = models.ForeignKey(
        "infrastructure.Dwelling",
        on_delete=models.PROTECT,
        related_name="person_role_assignments",
        db_column="id_vivienda",
        null=True,
        blank=True,
        verbose_name="Vivienda",
    )

    class Meta:
        db_table = "persona_rol"
        verbose_name = "Asignación de rol"
        verbose_name_plural = "Asignaciones de roles"
        ordering = ["-start_date"]

    def clean(self):
        errors = {}

        if self.end_date and self.start_date and self.end_date < self.start_date:
            errors["end_date"] = "La fecha de término no puede ser anterior a la fecha de inicio."

        if self.role_id:
            if self.role.scope == Role.Scope.TERRAIN:
                if not self.terrain_id or self.dwelling_id:
                    errors["terrain"] = "Este rol debe estar asociado a un terreno y no a una vivienda."
            elif self.role.scope == Role.Scope.DWELLING:
                if not self.dwelling_id or self.terrain_id:
                    errors["dwelling"] = "Este rol debe estar asociado a una vivienda y no a un terreno."

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.person} - {self.role}"


class Credential(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVO", "Activa"
        INACTIVE = "INACTIVO", "Inactiva"
        BLOCKED = "BLOQUEADO", "Bloqueada"

    id_credential = models.AutoField(
        primary_key=True,
        db_column="id_credencial",
        verbose_name="ID de credencial",
    )
    uid_rfid = models.CharField(
        max_length=100,
        db_column="uid_rfid",
        unique=True,
        verbose_name="UID RFID",
    )
    status = models.CharField(
        max_length=20,
        db_column="estado",
        choices=Status.choices,
        default=Status.ACTIVE,
        verbose_name="Estado",
    )
    person = models.ForeignKey(
        "people.Person",
        on_delete=models.PROTECT,
        related_name="credentials",
        db_column="id_persona",
        verbose_name="Titular",
    )

    class Meta:
        db_table = "credencial"
        verbose_name = "Credencial"
        verbose_name_plural = "Credenciales"
        ordering = ["uid_rfid"]

    def __str__(self):
        return f"{self.uid_rfid} - {self.person}"


class AccessRecord(models.Model):
    class Medium(models.TextChoices):
        RFID = "RFID", "RFID"
        APP = "APP", "Aplicación"
        OTHER = "OTRO", "Otro"
        QR = "QR", "Código QR"

    class Result(models.TextChoices):
        ALLOWED = "PERMITIDO", "Permitido"
        DENIED = "DENEGADO", "Denegado"

    id_access_record = models.AutoField(
        primary_key=True,
        db_column="id_registro_acceso",
        verbose_name="ID de registro",
    )
    date_time = models.DateTimeField(
        db_column="fecha_hora",
        auto_now_add=True,
        verbose_name="Fecha y hora",
    )
    medium = models.CharField(
        max_length=20,
        db_column="medio",
        choices=Medium.choices,
        verbose_name="Medio",
    )
    result = models.CharField(
        max_length=20,
        db_column="resultado",
        choices=Result.choices,
        verbose_name="Resultado",
    )
    description = models.TextField(
        db_column="descripcion",
        blank=True,
        verbose_name="Descripción",
    )
    uid_received = models.CharField(
        max_length=100,
        db_column="uid_recibido",
        blank=True,
        verbose_name="UID recibido",
    )
    person = models.ForeignKey(
        "people.Person",
        on_delete=models.SET_NULL,
        related_name="access_records",
        db_column="id_persona",
        null=True,
        blank=True,
        verbose_name="Persona que realizó el intento",
    )

    #Registrar intentos QR sin asociar al invitado a una cuenta de usuario
    invitation = models.ForeignKey(
        "Invitation",
        on_delete=models.PROTECT,
        related_name="access_records",
        db_column="id_invitacion",
        null=True,
        blank=True,
        verbose_name="Invitación utilizada",
    )

    invited_guest_name = models.CharField(
        max_length=120,
        db_column="nombre_invitado",
        blank=True,
        verbose_name="Nombre del invitado",
    )

    invitation_requested_by = models.ForeignKey(
        "people.Person",
        on_delete=models.SET_NULL,
        related_name="requested_invitation_access_records",
        db_column="id_solicitante_invitacion",
        null=True,
        blank=True,
        verbose_name="Solicitante de la invitación",
    )

    access_point = models.ForeignKey(
        "infrastructure.AccessPoint",
        on_delete=models.PROTECT,
        related_name="access_records",
        db_column="id_punto_acceso",
        verbose_name="Punto de acceso",
    )
    credential = models.ForeignKey(
        Credential,
        on_delete=models.SET_NULL,
        related_name="access_records",
        db_column="id_credencial",
        null=True,
        blank=True,
        verbose_name="Credencial identificada",
    )

    class Meta:
        db_table = "registro_acceso"
        verbose_name = "Registro de acceso"
        verbose_name_plural = "Registros de acceso"
        ordering = ["-date_time"]

    def clean(self):
        if self.credential_id and self.uid_received:
            if self.credential.uid_rfid != self.uid_received:
                raise ValidationError({
                    "uid_received": "El UID recibido no coincide con la credencial seleccionada."
                })

    def __str__(self):
        return f"{self.date_time} - {self.result} - {self.access_point}"

#invitacion, configuracion predeterminada por terreno, auditoria de cada cambio de duracion
class Invitation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVA", "Activa"
        USED = "UTILIZADA", "Utilizada"
        REVOKED = "REVOCADA", "Revocada"
        EXPIRED = "VENCIDA", "Vencida"

    id_invitation = models.AutoField(
        primary_key=True,
        db_column="id_invitacion",
    )

    guest_name = models.CharField(
        max_length=120,
        db_column="nombre_invitado",
    )

    code = models.CharField(
        max_length=128,
        unique=True,
        db_column="codigo_qr",
    )

    requested_by = models.ForeignKey(
        "people.Person",
        on_delete=models.PROTECT,
        related_name="sent_invitations",
        db_column="id_solicitante",
    )

    access_point = models.ForeignKey(
        "infrastructure.AccessPoint",
        on_delete=models.PROTECT,
        related_name="invitations",
        db_column="id_punto_acceso",
    )

    duration_minutes = models.PositiveSmallIntegerField(
        default=30,
        db_column="duracion_minutos",
    )

    issued_at = models.DateTimeField(
        default=timezone.now,
        db_column="fecha_emision",
    )

    expires_at = models.DateTimeField(
        db_column="vence_en",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_column="estado",
    )

    used_at = models.DateTimeField(
        null=True,
        blank=True,
        db_column="fecha_uso",
    )

    revoked_at = models.DateTimeField(
        null=True,
        blank=True,
        db_column="fecha_revocacion",
    )

    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="revoked_invitations",
        db_column="id_usuario_revocacion",
    )

    class Meta:
        db_table = "invitacion"
        verbose_name = "Invitación"
        verbose_name_plural = "Invitaciones"
        ordering = ["-issued_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(duration_minutes__gte=1)
                    & Q(duration_minutes__lte=1440)
                ),
                name="ck_invitacion_duracion_positiva",
            )
        ]

    def __str__(self):
        return f"{self.guest_name} - {self.get_status_display()}"


class InvitationSettings(models.Model):
    terrain = models.OneToOneField(
        "infrastructure.Terrain",
        on_delete=models.CASCADE,
        related_name="invitation_settings",
        db_column="id_terreno",
    )

    default_duration_minutes = models.PositiveSmallIntegerField(
        default=30,
        db_column="duracion_predeterminada_minutos",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        db_column="ultima_actualizacion",
    )

    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_invitation_settings",
        db_column="id_usuario_actualizacion",
    )

    class Meta:
        db_table = "configuracion_invitacion"
        verbose_name = "Configuración de invitaciones"
        verbose_name_plural = "Configuraciones de invitaciones"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(default_duration_minutes__gte=1)
                    & Q(default_duration_minutes__lte=1440)
                ),
                name="ck_config_invitacion_duracion_positiva",
            )
        ]

    def __str__(self):
        return f"{self.terrain} - {self.default_duration_minutes} minutos"


class InvitationDurationChange(models.Model):
    class ChangeType(models.TextChoices):
        DEFAULT = "PREDETERMINADA", "Duración predeterminada"
        INVITATION = "INVITACION", "Invitación individual"

    id_duration_change = models.AutoField(
        primary_key=True,
        db_column="id_cambio_duracion",
    )

    terrain = models.ForeignKey(
        "infrastructure.Terrain",
        on_delete=models.PROTECT,
        related_name="invitation_duration_changes",
        db_column="id_terreno",
    )

    invitation = models.ForeignKey(
        Invitation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="duration_changes",
        db_column="id_invitacion",
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="invitation_duration_changes",
        db_column="id_usuario",
    )

    change_type = models.CharField(
        max_length=20,
        choices=ChangeType.choices,
        db_column="tipo_cambio",
    )

    previous_duration_minutes = models.PositiveSmallIntegerField(
        db_column="duracion_anterior",
    )

    new_duration_minutes = models.PositiveSmallIntegerField(
        db_column="duracion_nueva",
    )

    changed_at = models.DateTimeField(
        auto_now_add=True,
        db_column="fecha_cambio",
    )

    class Meta:
        db_table = "historial_duracion_invitacion"
        verbose_name = "Cambio de duración de invitación"
        verbose_name_plural = "Historial de duración de invitaciones"
        ordering = ["-changed_at"]

    def __str__(self):
        return (
            f"{self.terrain}: "
            f"{self.previous_duration_minutes} → "
            f"{self.new_duration_minutes} minutos"
        )

#Class RFID Reader
class RFIDReader(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVO", "Activo"
        INACTIVE = "INACTIVO", "Inactivo"

    id_reader = models.AutoField(
        primary_key=True,
        db_column="id_lector",
    )

    name = models.CharField(
        max_length=100,
        db_column="nombre",
    )

    access_point = models.ForeignKey(
        "infrastructure.AccessPoint",
        on_delete=models.PROTECT,
        related_name="rfid_readers",
        db_column="id_punto_acceso",
    )

    key_hash = models.CharField(
        max_length=64,
        unique=True,
        db_column="clave_hash",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_column="estado",
    )

    class Meta:
        db_table = "lector_rfid"
        verbose_name = "Lector RFID"
        verbose_name_plural = "Lectores RFID"

    @property
    def is_authenticated(self):
        return True

    def __str__(self):
        return f"{self.name} - {self.access_point}"
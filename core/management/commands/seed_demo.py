
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from people.models import Person
from infrastructure.models import Terrain, Dwelling, AccessPoint
from access_control.models import (
    Role,
    PersonRole,
    Credential,
    AccessRecord,
)


class Command(BaseCommand):
    help = "Genera 100 registros de demostración para cada tabla del modelo E-R."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        hoy = timezone.localdate()
        ahora = timezone.now()

        self.stdout.write("Iniciando semilla de demostración SmartConnect...")

        # =====================================================
        # 1. PERSONA: 100 registros
        # =====================================================
        personas = []

        for numero in range(1, 101):
            rut = f"9900{numero:04d}-K"

            persona, _ = Person.objects.get_or_create(
                rut=rut,
                defaults={
                    "first_name": f"Persona Demo {numero:03d}",
                    "last_name": "SmartConnect",
                    "email": f"persona{numero:03d}@smartconnect.demo",
                    "phone": f"+5699000{numero:04d}",
                },
            )
            personas.append(persona)

        self.stdout.write(self.style.SUCCESS("PERSONA: 100 comprobadas."))

        # =====================================================
        # 2. TERRENO: 100 registros
        # =====================================================
        terrenos = []

        for numero in range(1, 101):
            terreno, _ = Terrain.objects.get_or_create(
                name=f"Terreno Demo {numero:03d}",
                defaults={
                    "address": f"Avenida Demostración {numero}, La Serena",
                    "status": "ACTIVO" if numero % 10 else "INACTIVO",
                },
            )
            terrenos.append(terreno)

        self.stdout.write(self.style.SUCCESS("TERRENO: 100 comprobados."))

        # =====================================================
        # 3. VIVIENDA: 100 registros
        # =====================================================
        viviendas = []

        for numero in range(1, 101):
            terreno = terrenos[numero - 1]

            vivienda, _ = Dwelling.objects.get_or_create(
                terrain=terreno,
                identifier_number=f"VIV-DEMO-{numero:03d}",
                defaults={
                    "dwelling_type": (
                        "CASA" if numero % 2 else "DEPARTAMENTO"
                    ),
                    "address": f"Pasaje Demo {numero}, La Serena",
                    "status": "ACTIVO" if numero % 10 else "INACTIVO",
                },
            )
            viviendas.append(vivienda)

        self.stdout.write(self.style.SUCCESS("VIVIENDA: 100 comprobadas."))

        # =====================================================
        # 4. PUNTO_ACCESO: 100 registros
        # =====================================================
        puntos = []

        for numero in range(1, 101):
            terreno = terrenos[numero - 1]

            punto, _ = AccessPoint.objects.get_or_create(
                terrain=terreno,
                name=f"Punto de acceso Demo {numero:03d}",
                defaults={
                    "point_type": (
                        "ENTRADA" if numero % 2 else "SALIDA"
                    ),
                    "status": "ACTIVO" if numero % 10 else "INACTIVO",
                },
            )
            puntos.append(punto)

        self.stdout.write(
            self.style.SUCCESS("PUNTO_ACCESO: 100 comprobados.")
        )

        # Segundo acceso para probar dos puertas en un mismo terreno.
        AccessPoint.objects.get_or_create(
            terrain=terrenos[2],
            name="Punto peatonal Demo 003",
            defaults={
                "point_type": "ENTRADA",
                "status": "ACTIVO",
            },
        )
        # =====================================================
        # 5. ROL: 100 registros
        # =====================================================
        roles = []

        for numero in range(1, 101):
            ambito = (
                Role.Scope.TERRAIN
                if numero % 2
                else Role.Scope.DWELLING
            )

            rol, _ = Role.objects.get_or_create(
                name=f"Rol Demo {numero:03d}",
                defaults={
                    "description": (
                        f"Rol ficticio de demostración número {numero}."
                    ),
                    "scope": ambito,
                    "status": (
                        Role.Status.ACTIVE
                        if numero % 10
                        else Role.Status.INACTIVE
                    ),
                },
            )
            roles.append(rol)

        self.stdout.write(self.style.SUCCESS("ROL: 100 comprobados."))
        # Habilitar gestión de invitaciones y asignaciones
        # para el administrador de demostración.
        roles[2].can_manage_invitations = True
        roles[2].can_manage_assignments = True
        roles[2].save(
            update_fields=[
                "can_manage_invitations",
                "can_manage_assignments",
            ]
        )
        
        # =====================================================
        # 6. PERSONA_ROL: 100 registros
        # =====================================================
        asignaciones = []

        for numero in range(1, 101):
            indice = numero - 1
            persona = personas[indice]

            # Escenario 1: residente autorizado por vivienda.
            if indice == 0:
                rol = roles[1]
                terreno = None
                vivienda = viviendas[0]

            # Escenario 2: trabajador autorizado por terreno.
            elif indice == 1:
                rol = roles[0]
                terreno = terrenos[0]
                vivienda = None

            # Resto de las asignaciones.
            else:
                rol = roles[indice]

                if rol.scope == Role.Scope.TERRAIN:
                    terreno = terrenos[indice]
                    vivienda = None
                else:
                    terreno = None
                    vivienda = viviendas[indice]

            fecha_inicio = (
                hoy - timedelta(days=30)
                if indice in (0, 1)
                else hoy - timedelta(days=numero * 3)
            )

            fecha_fin = (
                None
                if indice in (0, 1) or numero % 10 != 0
                else hoy - timedelta(days=1)
            )

            estado = (
                PersonRole.Status.ACTIVE
                if indice in (0, 1) or numero % 10 != 0
                else PersonRole.Status.INACTIVE
            )

            # Eliminar asignaciones anteriores de esta persona
            # para mantener una sola asignación por escenario.
            if indice in (0, 1):
                PersonRole.objects.filter(
                    person=persona
                ).exclude(
                    role=rol,
                    terrain=terreno,
                    dwelling=vivienda,
                ).delete()

            asignacion, _ = PersonRole.objects.get_or_create(
                person=persona,
                role=rol,
                terrain=terreno,
                dwelling=vivienda,
                defaults={
                    "start_date": fecha_inicio,
                    "end_date": fecha_fin,
                    "status": estado,
                },
            )

            # Mantener actualizados los escenarios de demostración.
            asignacion.start_date = fecha_inicio
            asignacion.end_date = fecha_fin
            asignacion.status = estado
            asignacion.full_clean()
            asignacion.save()

            # Eliminar duplicados de esta misma relación,
            # conservando la asignación principal.
            PersonRole.objects.filter(
                person=persona,
                role=rol,
                terrain=terreno,
                dwelling=vivienda,
            ).exclude(
                pk=asignacion.pk
            ).delete()

            asignaciones.append(asignacion)

        self.stdout.write(
            self.style.SUCCESS("PERSONA_ROL: 100 comprobadas.")
        )


        # =====================================================
        # 7. CREDENCIAL: 100 registros
        # =====================================================
        credenciales = []

        for numero in range(1, 101):
            persona = personas[numero - 1]

            estado = (
                Credential.Status.ACTIVE
                if numero % 10 not in (0, 9)
                else (
                    Credential.Status.INACTIVE
                    if numero % 10 == 0
                    else Credential.Status.BLOCKED
                )
            )

            credencial, _ = Credential.objects.get_or_create(
                uid_rfid=f"RFID-DEMO-{numero:04d}",
                defaults={
                    "person": persona,
                    "status": estado,
                },
            )
            credenciales.append(credencial)

        self.stdout.write(
            self.style.SUCCESS("CREDENCIAL: 100 comprobadas.")
        )

        # Garantizar credenciales activas para los escenarios.
        Credential.objects.filter(
            uid_rfid__in=[
                "RFID-DEMO-0001",
                "RFID-DEMO-0002",
                "RFID-DEMO-0003",
            ]
        ).update(status=Credential.Status.ACTIVE)

        # =====================================================
        # 8. USUARIOS DE PRUEBA
        # =====================================================
        usuarios_demo = [
            {
                "username": "demo_residente",
                "person": personas[0],
                "email": "residente@smartconnect.demo",
            },
            {
                "username": "demo_trabajador",
                "person": personas[1],
                "email": "trabajador@smartconnect.demo",
            },
            {
                "username": "demo_admin",
                "person": personas[2],
                "email": "administrador@smartconnect.demo",
            },
        ]

        for datos in usuarios_demo:
            usuario, creado = User.objects.get_or_create(
                username=datos["username"],
                defaults={
                    "email": datos["email"],
                    "first_name": datos["username"],
                    "is_active": True,
                },
            )

            usuario.set_password("SmartConnectDemo2026!")
            usuario.is_active = True
            usuario.save(update_fields=["password", "is_active"])

            persona = datos["person"]

            if persona.user_id is None:
                persona.user = usuario
                persona.save(update_fields=["user"])
            elif persona.user_id != usuario.pk:
                self.stdout.write(
                    self.style.WARNING(
                        f"La persona {persona.rut} ya tiene otra cuenta. "
                        "No se modificó su asociación."
                    )
                )

        self.stdout.write(
            self.style.SUCCESS("Cuentas de demostración comprobadas.")
        )

        # =====================================================
        # 9. REGISTRO_ACCESO: 100 registros
        # =====================================================
        for numero in range(1, 101):
            indice = numero - 1

            persona = personas[indice]
            credencial = credenciales[indice]
            punto = puntos[indice]

            if numero % 4 == 0 or numero % 10 == 0:
                resultado = AccessRecord.Result.DENIED
            else:
                resultado = AccessRecord.Result.ALLOWED

            if numero % 10 == 0:
                uid = f"UID-DESCONOCIDO-{numero:04d}"
                credencial_registro = None
            else:
                uid = credencial.uid_rfid
                credencial_registro = credencial

            registro, creado = AccessRecord.objects.get_or_create(
                description=f"SEMILLA_SMARTCONNECT_DEMO_{numero:03d}",
                defaults={
                    "medium": (
                        AccessRecord.Medium.RFID
                        if numero % 2
                        else AccessRecord.Medium.APP
                    ),
                    "result": resultado,
                    "uid_received": uid,
                    "person": persona,
                    "access_point": punto,
                    "credential": credencial_registro,
                },
            )

            if registro.person_id != persona.pk:
                registro.person = persona
                registro.save(update_fields=["person"])

            fecha_registro = ahora - timedelta(
                days=numero % 30,
                hours=numero % 24,
            )

            AccessRecord.objects.filter(pk=registro.pk).update(
                date_time=fecha_registro
            )

        # =====================================================
        # RESUMEN
        # =====================================================
        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS("SEMILLA SMARTCONNECT COMPLETADA.")
        )

        modelos = [
            ("PERSONA", Person),
            ("TERRENO", Terrain),
            ("VIVIENDA", Dwelling),
            ("PUNTO_ACCESO", AccessPoint),
            ("ROL", Role),
            ("PERSONA_ROL", PersonRole),
            ("CREDENCIAL", Credential),
            ("REGISTRO_ACCESO", AccessRecord),
        ]

        total = 0

        for nombre, modelo in modelos:
            cantidad = modelo.objects.filter(
                **self.filtro_demo(nombre)
            ).count()

            total += cantidad

            self.stdout.write(
                f"{nombre}: {cantidad} registros de demostración."
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"TOTAL: {total} registros de demostración."
            )
        )

    @staticmethod
    def filtro_demo(nombre):
        filtros = {
            "PERSONA": {"rut__startswith": "9900"},
            "TERRENO": {"name__startswith": "Terreno Demo"},
            "VIVIENDA": {
                "identifier_number__startswith": "VIV-DEMO-"
            },
            "PUNTO_ACCESO": {
                "name__startswith": "Punto de acceso Demo"
            },
            "ROL": {"name__startswith": "Rol Demo"},
            "PERSONA_ROL": {
                "role__name__startswith": "Rol Demo"
            },
            "CREDENCIAL": {
                "uid_rfid__startswith": "RFID-DEMO-"
            },
            "REGISTRO_ACCESO": {
                "description__startswith": "SEMILLA_SMARTCONNECT_DEMO_"
            },
        }
        return filtros[nombre]
        #comentario de prueba

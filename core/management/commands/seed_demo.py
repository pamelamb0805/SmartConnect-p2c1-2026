from django.core.management.base import BaseCommand
from core.models import Terreno


class Command(BaseCommand):

    def handle(self, *args, **options):
        for numero in range(1, 101):
            Terreno.objects.get_or_create(
                nombre=f"Terreno demo {numero:03d}"
            )

        self.stdout.write(
            self.style.SUCCESS("Carga lista")
        )

# Ejecutar: python manage.py seed_demo
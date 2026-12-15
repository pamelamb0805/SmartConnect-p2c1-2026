from django.contrib.auth import get_user_model
from django.urls import reverse
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Terrain, Dwelling, AccessPoint


class InfrastructureCRUDTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_superuser(
            username="admin_infra_test",
            email="admin_infra@test.cl",
            password="TestPassword123!",
        )

        self.user = User.objects.create_user(
            username="usuario_infra_test",
            email="usuario_infra@test.cl",
            password="TestPassword123!",
        )

        self.terrain = Terrain.objects.create(
            name="Terreno principal",
            address="Dirección principal",
            status="ACTIVO",
        )

        self.dwelling = Dwelling.objects.create(
            identifier_number="CASA-TEST-01",
            dwelling_type="CASA",
            address="Dirección casa",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.access_point = AccessPoint.objects.create(
            name="Acceso principal",
            point_type="PORTON",
            status="ACTIVO",
            terrain=self.terrain,
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_terrain_crud(self):
        url = reverse("terreno-list")

        # CREATE
        response = self.client.post(
            url,
            {
                "name": "Terreno nuevo",
                "address": "Dirección nueva",
                "status": "ACTIVO",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        terrain_id = response.data["id_terrain"]

        # READ
        response = self.client.get(
            reverse("terreno-detail", kwargs={"pk": terrain_id})
        )
        self.assertEqual(response.status_code, 200)

        # UPDATE
        response = self.client.patch(
            reverse("terreno-detail", kwargs={"pk": terrain_id}),
            {"name": "Terreno actualizado"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        # DELETE
        response = self.client.delete(
            reverse("terreno-detail", kwargs={"pk": terrain_id})
        )
        self.assertEqual(response.status_code, 204)

        self.assertFalse(
            Terrain.objects.filter(pk=terrain_id).exists()
        )

    def test_dwelling_crud(self):
        url = reverse("vivienda-list")

        # CREATE
        response = self.client.post(
            url,
            {
                "identifier_number": "CASA-NUEVA-01",
                "dwelling_type": "CASA",
                "address": "Dirección nueva",
                "status": "ACTIVO",
                "terrain": self.terrain.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        dwelling_id = response.data["id_dwelling"]

        # READ
        response = self.client.get(
            reverse("vivienda-detail", kwargs={"pk": dwelling_id})
        )
        self.assertEqual(response.status_code, 200)

        # UPDATE
        response = self.client.patch(
            reverse("vivienda-detail", kwargs={"pk": dwelling_id}),
            {"address": "Dirección modificada"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        # DELETE
        response = self.client.delete(
            reverse("vivienda-detail", kwargs={"pk": dwelling_id})
        )
        self.assertEqual(response.status_code, 204)

        self.assertFalse(
            Dwelling.objects.filter(pk=dwelling_id).exists()
        )

    def test_access_point_crud(self):
        url = reverse("punto-acceso-list")

        # CREATE
        response = self.client.post(
            url,
            {
                "name": "Acceso nuevo",
                "point_type": "ENTRADA",
                "status": "ACTIVO",
                "terrain": self.terrain.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        access_point_id = response.data["id_access_point"]

        # READ
        response = self.client.get(
            reverse(
                "punto-acceso-detail",
                kwargs={"pk": access_point_id},
            )
        )
        self.assertEqual(response.status_code, 200)

        # UPDATE
        response = self.client.patch(
            reverse(
                "punto-acceso-detail",
                kwargs={"pk": access_point_id},
            ),
            {"name": "Acceso modificado"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        # DELETE
        response = self.client.delete(
            reverse(
                "punto-acceso-detail",
                kwargs={"pk": access_point_id},
            )
        )
        self.assertEqual(response.status_code, 204)

        self.assertFalse(
            AccessPoint.objects.filter(pk=access_point_id).exists()
        )

    def test_regular_user_cannot_create_terrain(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse("terreno-list"),
            {
                "name": "Terreno no autorizado",
                "address": "Dirección",
                "status": "ACTIVO",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_regular_user_cannot_create_dwelling(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse("vivienda-list"),
            {
                "identifier_number": "CASA-403",
                "dwelling_type": "CASA",
                "address": "Dirección",
                "status": "ACTIVO",
                "terrain": self.terrain.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_regular_user_cannot_create_access_point(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse("punto-acceso-list"),
            {
                "name": "Acceso no autorizado",
                "point_type": "ENTRADA",
                "status": "ACTIVO",
                "terrain": self.terrain.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_duplicate_dwelling_identifier_is_rejected(self):
        response = self.client.post(
            reverse("vivienda-list"),
            {
                "identifier_number": self.dwelling.identifier_number,
                "dwelling_type": "CASA",
                "address": "Otra dirección",
                "status": "ACTIVO",
                "terrain": self.terrain.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_terrain_status_is_rejected(self):
        response = self.client.post(
            reverse("terreno-list"),
            {
                "name": "Terreno inválido",
                "address": "Dirección",
                "status": "DESCONOCIDO",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
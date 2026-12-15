from django.contrib.auth import get_user_model
from django.urls import reverse
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Person


class PersonCRUDTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.admin = User.objects.create_superuser(
            username="admin_personas_test",
            email="admin_personas@test.cl",
            password="TestPassword123!",
        )

        self.user = User.objects.create_user(
            username="usuario_personas_test",
            email="usuario_personas@test.cl",
            password="TestPassword123!",
        )

        self.person = Person.objects.create(
            user=self.user,
            rut="11111111-1",
            first_name="Usuario",
            last_name="Prueba",
            email="usuario@test.cl",
            phone="912345678",
        )

        self.other_person = Person.objects.create(
            rut="22222222-2",
            first_name="Otra",
            last_name="Persona",
            email="otra@test.cl",
            phone="987654321",
        )

        self.client = APIClient()
        self.url = reverse("persona-list")

    def test_admin_can_list_people(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data["count"], 2)

    def test_admin_can_create_person(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            self.url,
            {
                "rut": "33333333-3",
                "first_name": "Persona",
                "last_name": "Nueva",
                "email": "nueva@test.cl",
                "phone": "911111111",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(
            Person.objects.filter(rut="33333333-3").exists()
        )

    def test_admin_can_update_person(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.patch(
            reverse(
                "persona-detail",
                kwargs={"pk": self.person.pk},
            ),
            {"first_name": "Nombre Actualizado"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.person.refresh_from_db()
        self.assertEqual(
            self.person.first_name,
            "Nombre Actualizado",
        )

    def test_admin_can_delete_person(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.delete(
            reverse(
                "persona-detail",
                kwargs={"pk": self.other_person.pk},
            )
        )

        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            Person.objects.filter(pk=self.other_person.pk).exists()
        )

    def test_user_only_sees_own_person(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        ids = [
            item["id_person"]
            for item in response.data["results"]
        ]

        self.assertEqual(ids, [self.person.pk])

    def test_user_cannot_create_person(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            self.url,
            {
                "rut": "44444444-4",
                "first_name": "Persona",
                "last_name": "No Autorizada",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_user_cannot_delete_person(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.delete(
            reverse(
                "persona-detail",
                kwargs={"pk": self.person.pk},
            )
        )

        self.assertEqual(response.status_code, 403)

    def test_user_cannot_view_another_person(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse(
                "persona-detail",
                kwargs={"pk": self.other_person.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_invalid_name_is_rejected(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            self.url,
            {
                "rut": "55555555-5",
                "first_name": "AB",
                "last_name": "Persona",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
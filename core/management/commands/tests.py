from django.test import TestCase, override_settings
from django.urls import reverse


class APIErrorHandlerTests(TestCase):

    @override_settings(DEBUG=False)
    def test_unknown_route_returns_json_404(self):
        response = self.client.get("/ruta-que-no-existe/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json()["status"],
            404,
        )
        self.assertEqual(
            response.json()["error"],
            "Recurso no encontrado.",
        )

    @override_settings(DEBUG=False)
    def test_api_info_is_public(self):
        response = self.client.get(
            reverse("api-info")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["proyecto"],
            "SmartConnect",
        )
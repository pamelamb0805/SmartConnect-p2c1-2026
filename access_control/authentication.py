
import hashlib

from django.contrib.auth.models import AnonymousUser

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import RFIDReader


class RFIDDeviceAuthentication(BaseAuthentication):
    """
    Autentica lectores RFID mediante X-Device-Key.
    """

    def authenticate(self, request):
        device_key = request.headers.get("X-Device-Key")

        if not device_key:
            raise AuthenticationFailed(
                "Falta la clave de autenticación del lector RFID."
            )

        key_hash = hashlib.sha256(
            device_key.encode("utf-8")
        ).hexdigest()

        reader = (
            RFIDReader.objects
            .select_related(
                "access_point",
                "access_point__terrain",
            )
            .filter(
                key_hash=key_hash,
                status=RFIDReader.Status.ACTIVE,
            )
            .first()
        )

        if reader is None:
            raise AuthenticationFailed(
                "Clave RFID inválida o lector inactivo."
            )

        return AnonymousUser(), reader

    def authenticate_header(self, request):
        return "X-Device-Key"

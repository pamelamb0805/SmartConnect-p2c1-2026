
import base64
from io import BytesIO

import qrcode

from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.exceptions import PermissionDenied
from rest_framework.throttling import AnonRateThrottle

from infrastructure.models import AccessPoint, Terrain

from .models import Invitation
from .permissions import get_person_for_user
from .invitation_services import (
    can_manage_invitations,
    can_view_invitation,
    create_invitation,
    change_default_duration,
    change_invitation_duration,
    revoke_invitation,
    redeem_invitation,
    expire_invitation,
)
from .invitation_serializers import (
    InvitationCreateSerializer,
    InvitationDurationSerializer,
    DefaultInvitationDurationSerializer,
    InvitationSerializer,
)
from django.http import HttpResponse
from django.urls import reverse
from .pagination import GlobalPagination

def qr_image_base64(content):
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(content)
    qr.make(fit=True)

    image = qr.make_image(
        fill_color="black",
        back_color="white",
    )

    buffer = BytesIO()
    image.save(buffer, format="PNG")

    return base64.b64encode(buffer.getvalue()).decode("utf-8")


class InvitationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        invitations = Invitation.objects.select_related(
            "requested_by",
            "access_point",
            "access_point__terrain",
        ).all()

        visible = []

        # Primero se aplican los permisos.
        for invitation in invitations:
            expire_invitation(invitation)

            if can_view_invitation(request.user, invitation):
                visible.append(invitation)

        # Ordenamiento permitido.
        campos_ordenables = {
            "id_invitation",
            "guest_name",
            "issued_at",
            "expires_at",
            "status",
        }

        ordering = request.query_params.get(
            "ordering",
            "-issued_at",
        )

        descending = ordering.startswith("-")
        campo = ordering.lstrip("-")

        if campo not in campos_ordenables:
            campo = "issued_at"
            descending = True

        # El ID funciona como desempate estable.
        visible.sort(
            key=lambda invitation: (
                getattr(invitation, campo),
                invitation.pk,
            ),
            reverse=descending,
        )

        # Paginación.
        paginator = GlobalPagination()
        page = paginator.paginate_queryset(
            visible,
            request,
            view=self,
        )

        data = InvitationSerializer(
            page,
            many=True,
        ).data

        return paginator.get_paginated_response(data)   

    def post(self, request):
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        access_point = serializer.context["access_point"]

        invitation = create_invitation(
            user=request.user,
            guest_name=serializer.validated_data["nombre_invitado"],
            access_point=access_point,
        )

        # El QR contiene solamente el código aleatorio.
        qr_base64 = qr_image_base64(invitation.code)

        # link_qr apunta a la imagen PNG.
        link_qr = request.build_absolute_uri(
            reverse(
                "invitation-qr",
                kwargs={"pk": invitation.pk},
            )
        )

        return Response(
            {
                "id": invitation.pk,
                "nombre_invitado": invitation.guest_name,
                "acceso": invitation.access_point_id,
                "duracion_minutos": invitation.duration_minutes,
                "vence_en": invitation.expires_at,
                "link_qr": link_qr,
                "codigo_qr": invitation.code,
            },
            status=status.HTTP_201_CREATED,
        )

class InvitationQRImageView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        invitation = get_object_or_404(
            Invitation.objects.select_related(
                "requested_by",
                "access_point",
            ),
            pk=pk,
        )

        if not can_view_invitation(request.user, invitation):
            raise PermissionDenied(
                "No tienes permiso para descargar este código QR."
            )

        expire_invitation(invitation)

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )

        # El contenido del QR es el mismo codigo_qr.
        qr.add_data(invitation.code)
        qr.make(fit=True)

        image = qr.make_image(
            fill_color="black",
            back_color="white",
        )

        buffer = BytesIO()
        image.save(buffer, format="PNG")

        return HttpResponse(
            buffer.getvalue(),
            content_type="image/png",
        )

class InvitationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, pk):
        return get_object_or_404(
            Invitation.objects.select_related(
                "requested_by",
                "access_point",
                "access_point__terrain",
            ),
            pk=pk,
        )


    def get(self, request, pk):
        invitation = self.get_object(pk)

        if not can_view_invitation(request.user, invitation):
            raise PermissionDenied(
                "No tienes permiso para consultar esta invitación."
            )

        expire_invitation(invitation)

        data = InvitationSerializer(invitation).data

        data["link_qr"] = request.build_absolute_uri(
            reverse(
                "invitation-qr",
                kwargs={"pk": invitation.pk},
            )
        )

        return Response(data)


    def patch(self, request, pk):
        invitation = self.get_object(pk)

        serializer = InvitationDurationSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        invitation = change_invitation_duration(
            user=request.user,
            invitation=invitation,
            new_duration=serializer.validated_data[
                "duration_minutes"
            ],
        )

        return Response(InvitationSerializer(invitation).data)

    def delete(self, request, pk):
        invitation = self.get_object(pk)

        invitation = revoke_invitation(
            user=request.user,
            invitation=invitation,
        )

        return Response({
            "mensaje": "Invitación revocada correctamente.",
            "id_invitation": invitation.pk,
            "estado": invitation.status,
        })


class DefaultInvitationDurationView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        serializer = DefaultInvitationDurationSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        terrain = get_object_or_404(
            Terrain,
            pk=serializer.validated_data["terrain_id"],
        )

        settings = change_default_duration(
            user=request.user,
            terrain=terrain,
            new_duration=serializer.validated_data[
                "duration_minutes"
            ],
        )

        return Response({
            "terreno": terrain.pk,
            "duracion_predeterminada_minutos": (
                settings.default_duration_minutes
            ),
            "actualizada_por": request.user.username,
            "actualizada_en": settings.updated_at,
        })

class PublicInvitationThrottle(AnonRateThrottle):
    """
    Limita los intentos de canje QR por dirección IP.
    """
    rate = "10/minute"

class PublicInvitationRedeemView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PublicInvitationThrottle]

    def post(self, request, code=None):
        codigo_qr = (
            code or request.data.get("codigo_qr", "")
        ).strip()

        acceso = request.data.get("acceso")

        if not codigo_qr or not acceso:
            return Response(
                {
                    "error": (
                        "Debes indicar codigo_qr y acceso."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            acceso = int(acceso)
            if acceso <= 0:
                raise ValueError
        except (ValueError, TypeError):
            return Response(
                {"error": "El acceso debe ser un ID válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            access_point = AccessPoint.objects.select_related(
                "terrain"
            ).get(pk=acceso)
        except AccessPoint.DoesNotExist:
            return Response(
                {"error": "El punto de acceso no existe."},
                status=status.HTTP_404_NOT_FOUND,
            )

        evaluation = redeem_invitation(
            code=codigo_qr,
            access_point=access_point,
        )

        record = evaluation["record"]

        respuesta = {
            "intento_id": record.pk,
            "resultado": (
                "permitido"
                if evaluation["allowed"]
                else "denegado"
            ),
            "motivo": evaluation["reason"],
            "acceso": {
                "id": access_point.pk,
                "nombre": access_point.name,
            },
        }

        # No se entregan datos personales si el acceso fue denegado.
        if evaluation["allowed"]:
            invitation = evaluation["invitation"]

            respuesta["persona"] = {
                "nombre": invitation.guest_name,
                "tipo": "invitado",
            }

            respuesta["invitacion_estado"] = invitation.status

        # Todo intento válido que genera registro devuelve 201,
        # incluso cuando el resultado del negocio es denegado.
        return Response(
            respuesta,
            status=status.HTTP_201_CREATED,
        )
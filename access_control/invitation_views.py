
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

        for invitation in invitations:
            expire_invitation(invitation)

            if can_view_invitation(request.user, invitation):
                visible.append(invitation)

        return Response(
            InvitationSerializer(visible, many=True).data
        )


    def post(self, request):
        serializer = InvitationCreateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        access_point = serializer.context["access_point"]

        invitation = create_invitation(
            user=request.user,
            guest_name=serializer.validated_data["guest_name"],
            access_point=access_point,
        )

        link_qr = request.build_absolute_uri(
            f"/api/invitations/canjear/{invitation.code}/"
        )

        qr_base64 = qr_image_base64(link_qr)

        data = InvitationSerializer(invitation).data
        data["link_qr"] = link_qr
        data["qr_image_base64"] = qr_base64
        data["qr_image_data_url"] = (
            f"data:image/png;base64,{qr_base64}"
        )

        return Response(
            data,
            status=status.HTTP_201_CREATED,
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
            f"/api/invitations/canjear/{invitation.code}/"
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


class PublicInvitationRedeemView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, code):
        access_point_id = request.data.get("access_point_id")

        if not access_point_id:
            return Response(
                {"error": "Debes indicar access_point_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            access_point = AccessPoint.objects.select_related(
                "terrain"
            ).get(pk=access_point_id)
        except (AccessPoint.DoesNotExist, ValueError, TypeError):
            return Response(
                {"error": "El punto de acceso no existe."},
                status=status.HTTP_404_NOT_FOUND,
            )

        evaluation = redeem_invitation(
            code=code,
            access_point=access_point,
        )

        record = evaluation["record"]

        return Response(
            {
                "autorizado": evaluation["allowed"],
                "resultado": record.result,
                "mensaje": evaluation["reason"],
                "registro": record.pk,
                "fecha_hora": record.date_time,
                "punto_acceso": access_point.name,
                "terreno": access_point.terrain.name,
            },
            status=(
                status.HTTP_201_CREATED
                if evaluation["allowed"]
                else status.HTTP_200_OK
            ),
        )

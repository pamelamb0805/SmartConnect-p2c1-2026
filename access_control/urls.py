
from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    RoleViewSet,
    PersonRoleViewSet,
    CredentialViewSet,
    AccessRecordViewSet,
    CheckAccessView,
    MobileAccessView,
    RFIDDeviceAccessView
)

from .invitation_views import (
    InvitationListCreateView,
    InvitationDetailView,
    InvitationQRImageView,
    DefaultInvitationDurationView,
    PublicInvitationRedeemView,
)


router = DefaultRouter()

router.register("roles", RoleViewSet, basename="role")
router.register("person-roles", PersonRoleViewSet, basename="person-role")
router.register("credentials", CredentialViewSet, basename="credential")
router.register("access-records", AccessRecordViewSet, basename="access-record")


urlpatterns = [
    path(
        "check-access/",
        CheckAccessView.as_view(),
        name="check-access",
    ),

    path(
        "intentos-acceso/",
        AccessRecordViewSet.as_view({
            "get": "list",
            "post": "create",
        }),
        name="intentos-acceso",
    ),

    # Crear y listar invitaciones
    path(
        "invitations/",
        InvitationListCreateView.as_view(),
        name="invitation-list-create",
    ),

    # Consultar, modificar duración y revocar
    path(
        "invitations/<int:pk>/",
        InvitationDetailView.as_view(),
        name="invitation-detail",
    ),

    # Configuración de duración predeterminada
    path(
        "invitations/configuracion/duracion/",
        DefaultInvitationDurationView.as_view(),
        name="invitation-duration-settings",
    ),

    # Canje público: NO requiere JWT
    path(
        "invitations/canjear/<str:code>/",
        PublicInvitationRedeemView.as_view(),
        name="invitation-redeem",
    ),
    #Rutas QR:
    # Imagen QR: protegida con JWT y permisos de la invitación.
    path(
        "invitations/<int:pk>/qr/",
        InvitationQRImageView.as_view(),
        name="invitation-qr",
    ),

    # Canje público: no requiere JWT.
    path(
        "accesos/invitacion/",
        PublicInvitationRedeemView.as_view(),
        name="invitation-redeem-public",
    ),

    path(
    "accesos/movil/",
    MobileAccessView.as_view(),
    name="mobile-access",
    ),

    path(
    "accesos/rfid/",
    RFIDDeviceAccessView.as_view(),
    name="rfid-device-access",
    ),
    
]
# =====================================================
# RUTAS EN ESPAÑOL: CONTRATO EVA 4
# =====================================================

path(
    "invitaciones/",
    InvitationListCreateView.as_view(),
    name="invitacion-list-create",
),

path(
    "invitaciones/<int:pk>/",
    InvitationDetailView.as_view(),
    name="invitacion-detail",
),

path(
    "invitaciones/<int:pk>/qr/",
    InvitationQRImageView.as_view(),
    name="invitacion-qr",
),

path(
    "invitaciones/configuracion/duracion/",
    DefaultInvitationDurationView.as_view(),
    name="invitacion-duracion",
),

urlpatterns += router.urls

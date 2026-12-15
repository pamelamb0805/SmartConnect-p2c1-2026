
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
    path("check-access/", CheckAccessView.as_view(), name="check-access"),

    path(
        "intentos-acceso/",
        AccessRecordViewSet.as_view({"get": "list", "post": "create"}),
        name="intentos-acceso",
    ),

    # Invitaciones: rutas originales
    path(
        "invitations/",
        InvitationListCreateView.as_view(),
        name="invitation-list-create",
    ),
    path(
        "invitations/<int:pk>/",
        InvitationDetailView.as_view(),
        name="invitation-detail",
    ),
    path(
        "invitations/configuracion/duracion/",
        DefaultInvitationDurationView.as_view(),
        name="invitation-duration-settings",
    ),
    path(
        "invitations/canjear/<str:code>/",
        PublicInvitationRedeemView.as_view(),
        name="invitation-redeem",
    ),
    path(
        "invitations/<int:pk>/qr/",
        InvitationQRImageView.as_view(),
        name="invitation-qr",
    ),
    path(
        "accesos/invitacion/",
        PublicInvitationRedeemView.as_view(),
        name="invitation-redeem-public",
    ),

    # Invitaciones: rutas en español
    path(
        "invitaciones/",
        InvitationListCreateView.as_view(),
        name="invitacion-list-create",
    ),
    path(
        "invitaciones/configuracion/duracion/",
        DefaultInvitationDurationView.as_view(),
        name="invitacion-duracion",
    ),
    path(
        "invitaciones/<int:pk>/qr/",
        InvitationQRImageView.as_view(),
        name="invitacion-qr",
    ),
    path(
        "invitaciones/<int:pk>/",
        InvitationDetailView.as_view(),
        name="invitacion-detail",
    ),

    # Acceso móvil y lector RFID
    path("accesos/movil/", MobileAccessView.as_view(), name="mobile-access"),
    path("accesos/rfid/", RFIDDeviceAccessView.as_view(), name="rfid-device-access"),
]

urlpatterns += router.urls


urlpatterns += router.urls

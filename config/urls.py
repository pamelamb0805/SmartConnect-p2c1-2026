
from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse

from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)


def api_home(request):
    return JsonResponse({
        "proyecto": "SmartConnect API",
        "mensaje": "API funcionando correctamente.",
        "endpoints": {
            "personas": "/api/personas/",
            "terrenos": "/api/terrenos/",
            "viviendas": "/api/viviendas/",
            "puntos_acceso": "/api/puntos-acceso/",
            "roles": "/api/access-control/roles/",
            "asignaciones_roles": "/api/access-control/person-roles/",
            "credenciales": "/api/access-control/credentials/",
            "registros_acceso": "/api/access-control/access-records/",
            "token": "/api/token/",
            "renovar_token": "/api/token/refresh/",
            "administracion": "/admin/",
        },
    })

def api_info(request):
    """
    Información general del proyecto.
    Endpoint público, sin JWT y sin paginación.
    """
    return JsonResponse({
        "autor": [
            "Pamela Mejía",
        ],
        "asignatura": "Programación Back End",
        "proyecto": "SmartConnect",
        "descripcion": (
            "API REST para administrar personas, terrenos, "
            "viviendas, puntos de acceso y controlar ingresos "
            "mediante RFID, móvil y códigos QR."
        ),
        "version": "1.0",
    })

#error 404

def api_not_found(request, exception):
    return JsonResponse(
        {
            "error": "Recurso no encontrado.",
            "detalle": "La ruta solicitada no existe.",
            "status": 404,
        },
        status=404,
    )


urlpatterns = [
    # Inicio de la API
    path("", api_home, name="api-home"),

    path(
    "api/info/",
    api_info,
    name="api-info",
    ),

    # Administración Django
    path("admin/", admin.site.urls),

    # API de personas
    path("api/", include("people.urls")),

    # API de infraestructura
    path("api/", include("infrastructure.urls")),

    # API de control de acceso
    path(
        "api/",include("access_control.urls"),
    ),

    # Autenticación JWT
    path(
        "api/token/",
        TokenObtainPairView.as_view(),
        name="token_obtain_pair",
    ),
    path(
        "api/token/refresh/",
        TokenRefreshView.as_view(),
        name="token_refresh",
    ),

    
]

handler404 = "config.urls.api_not_found"
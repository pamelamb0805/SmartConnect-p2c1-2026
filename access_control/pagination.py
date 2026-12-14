
from rest_framework.pagination import PageNumberPagination
from rest_framework.filters import OrderingFilter


class GlobalPagination(PageNumberPagination):
    """
    Paginación para todos los listados de la API.
    """
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
    page_query_param = "page"


class StableOrderingFilter(OrderingFilter):
    """
    Agrega el ID como desempate para mantener
    un orden estable entre páginas.
    """

    def filter_queryset(self, request, queryset, view):
        ordering = self.get_ordering(
            request,
            queryset,
            view,
        )

        if not ordering:
            return queryset.order_by(queryset.model._meta.pk.name)

        pk_name = queryset.model._meta.pk.name

        ordered_fields = {
            field.lstrip("-")
            for field in ordering
        }

        if pk_name not in ordered_fields:
            ordering.append(pk_name)

        return queryset.order_by(*ordering)

class AccessRecordPagination(GlobalPagination):
    """
    Mantiene la paginación del historial de accesos.
    """
    pass
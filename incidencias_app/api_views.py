from django.db import transaction
from rest_framework import permissions, viewsets
from rest_framework.authentication import SessionAuthentication

from .models import Categoria, Estado, HistorialEstado, Incidencia
from .serializers import (
    CategoriaSerializer,
    EstadoSerializer,
    HistorialEstadoSerializer,
    IncidenciaSerializer,
)


class DjangoModelPermissionsConLectura(permissions.DjangoModelPermissions):
    """Exige también el permiso `view_<modelo>` para solicitudes GET."""
    perms_map = {
        'GET': ['%(app_label)s.view_%(model_name)s'],
        'OPTIONS': [],
        'HEAD': ['%(app_label)s.view_%(model_name)s'],
        'POST': ['%(app_label)s.add_%(model_name)s'],
        'PUT': ['%(app_label)s.change_%(model_name)s'],
        'PATCH': ['%(app_label)s.change_%(model_name)s'],
        'DELETE': ['%(app_label)s.delete_%(model_name)s'],
    }


class CategoriaViewSet(viewsets.ModelViewSet):
    """CRUD REST de categorías urbanas (Baches, Luminarias, Basura, etc.)."""
    queryset = Categoria.objects.all()
    serializer_class = CategoriaSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [DjangoModelPermissionsConLectura]


class EstadoViewSet(viewsets.ModelViewSet):
    """CRUD REST de estados del ciclo de vida de una incidencia."""
    queryset = Estado.objects.all()
    serializer_class = EstadoSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [DjangoModelPermissionsConLectura]


class IncidenciaViewSet(viewsets.ModelViewSet):
    """CRUD REST de incidencias urbanas con registro automático de historial."""
    queryset = Incidencia.objects.select_related('categoria', 'estado').all()
    serializer_class = IncidenciaSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [DjangoModelPermissionsConLectura]

    @transaction.atomic
    def perform_create(self, serializer):
        incidencia = serializer.save()
        HistorialEstado.objects.create(
            incidencia=incidencia,
            estado_nuevo=incidencia.estado,
            observacion=f'Estado inicial registrado mediante API REST por {self.request.user.username}',
        )

    @transaction.atomic
    def perform_update(self, serializer):
        actual = self.get_object()
        estado_anterior_id = actual.estado_id
        incidencia = serializer.save()
        if estado_anterior_id != incidencia.estado_id:
            HistorialEstado.objects.create(
                incidencia=incidencia,
                estado_anterior_id=estado_anterior_id,
                estado_nuevo=incidencia.estado,
                observacion=f'Cambio registrado mediante API REST por {self.request.user.username}',
            )


class HistorialEstadoViewSet(viewsets.ReadOnlyModelViewSet):
    """Consulta de solo lectura del historial de auditoría de cambios de estado."""
    queryset = HistorialEstado.objects.select_related(
        'incidencia', 'estado_anterior', 'estado_nuevo'
    ).all()
    serializer_class = HistorialEstadoSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [DjangoModelPermissionsConLectura]
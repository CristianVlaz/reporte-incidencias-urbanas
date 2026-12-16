from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path, re_path
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions

from incidencias_app.views import LoginSeguroView

vista_esquema = get_schema_view(
    openapi.Info(
        title='API Sistema de Reporte de Incidencias Urbanas',
        default_version='v1.0.0',
        description=(
            'Documentación OpenAPI del Sistema de Reporte de Incidencias Urbanas '
            '(Proyecto Municipal N.° 30). Permite gestionar incidencias urbanas, '
            'categorías, estados y consultar el historial de auditoría de cambios. '
            'Requiere sesión autenticada de Django y permisos de modelo.'
        ),
        contact=openapi.Contact(
            name='Cristian Valencia',
            email='cristian.valencia@inacapmail.cl',
        ),
        license=openapi.License(name='MIT License'),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)

urlpatterns = [
    path('admin/', admin.site.urls),

    # Autenticación con sesiones de Django y protección anti fuerza bruta
    path('accounts/login/', LoginSeguroView.as_view()),
    path('accounts/', include('django.contrib.auth.urls')),
    path('login/', LoginSeguroView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),

    # API REST
    path('api/', include('incidencias_app.api_urls')),

    # Documentación OpenAPI (Swagger y ReDoc)
    re_path(
        r'^swagger(?P<format>\.json|\.yaml)$',
        vista_esquema.without_ui(cache_timeout=0),
        name='schema-json',
    ),
    path('swagger/', vista_esquema.with_ui('swagger', cache_timeout=0), name='swagger'),
    path('redoc/', vista_esquema.with_ui('redoc', cache_timeout=0), name='redoc'),

    # Vistas web de la aplicación
    path('', include('incidencias_app.urls')),
]
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from .forms import CategoriaForm, EstadoForm, GrupoForm, IncidenciaForm
from .models import Categoria, Estado, HistorialEstado, Incidencia


def home(request):
    """Vista pública de bienvenida con seguimiento básico de sesión."""
    visitas = request.session.get('visitas_inicio', 0) + 1
    request.session['visitas_inicio'] = visitas

    grupos_usuario = (
        list(request.user.groups.values_list('name', flat=True))
        if request.user.is_authenticated
        else []
    )

    contexto = {
        'nombre_proyecto': 'Sistema de Reporte de Incidencias Urbanas',
        'descripcion': (
            'Plataforma que permite a ciudadanos y gestores municipales '
            'registrar, dar seguimiento y auditar incidencias urbanas '
            '(baches, luminarias, basura, semáforos, etc.), centralizando '
            'la información histórica con control de acceso basado en sesiones, '
            'grupos y permisos.'
        ),
        'total_incidencias': Incidencia.objects.count(),
        'total_categorias': Categoria.objects.count(),
        'total_estados': Estado.objects.count(),
        'total_historial': HistorialEstado.objects.count(),
        'visitas_sesion': visitas,
        'grupos_usuario': grupos_usuario,
    }
    return render(request, 'home.html', contexto)


def acerca(request):
    """Vista informativa sobre el proyecto municipal."""
    return render(request, 'acerca.html', {
        'nombre_proyecto': 'Sistema de Reporte de Incidencias Urbanas',
    })


class LoginSeguroView(auth_views.LoginView):
    """Login con protección contra ataques de fuerza bruta por usuario e IP."""
    template_name = 'registration/login.html'
    redirect_authenticated_user = True

    def _obtener_ip(self, request):
        xff = request.META.get('HTTP_X_FORWARDED_FOR')
        if xff:
            return xff.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', 'desconocida')

    def _claves_cache(self, request):
        username = request.POST.get('username', '').strip().lower() or 'anonimo'
        ip = self._obtener_ip(request)
        return f'login_intentos:{username}:{ip}', f'login_bloqueo:{username}:{ip}'

    def _formatear_tiempo(self, segundos):
        minutos, segs = divmod(max(1, int(segundos)), 60)
        if minutos > 0:
            return f'{minutos} min {segs} s' if segs else f'{minutos} min'
        return f'{segs} s'

    def post(self, request, *args, **kwargs):
        _, clave_bloqueo = self._claves_cache(request)
        bloqueado_hasta = cache.get(clave_bloqueo)

        if bloqueado_hasta:
            restante = bloqueado_hasta - time.time()
            if restante > 0:
                form = self.get_form_class()(
                    request,
                    initial={'username': request.POST.get('username', '')},
                )
                error_bloqueo = (
                    'Demasiados intentos fallidos. El acceso está bloqueado '
                    f'temporalmente. Intenta nuevamente en {self._formatear_tiempo(restante)}.'
                )
                return self.render_to_response(
                    self.get_context_data(form=form, error_bloqueo=error_bloqueo),
                    status=429,
                )

        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        clave_intentos, clave_bloqueo = self._claves_cache(self.request)
        cache.delete_many([clave_intentos, clave_bloqueo])
        return super().form_valid(form)

    def form_invalid(self, form):
        clave_intentos, clave_bloqueo = self._claves_cache(self.request)
        max_intentos = getattr(settings, 'MAX_LOGIN_ATTEMPTS', 5)
        segundos_bloqueo = getattr(settings, 'LOGIN_LOCKOUT_SECONDS', 300)

        intentos = cache.get(clave_intentos, 0) + 1
        if intentos >= max_intentos:
            cache.set(clave_bloqueo, time.time() + segundos_bloqueo, timeout=segundos_bloqueo)
            cache.delete(clave_intentos)
            error_bloqueo = (
                f'Se superó el límite de {max_intentos} intentos fallidos. '
                f'El acceso quedó bloqueado por {self._formatear_tiempo(segundos_bloqueo)}.'
            )
            return self.render_to_response(
                self.get_context_data(form=form, error_bloqueo=error_bloqueo),
                status=429,
            )

        cache.set(clave_intentos, intentos, timeout=segundos_bloqueo)
        restantes = max_intentos - intentos
        return self.render_to_response(
            self.get_context_data(form=form, intentos_restantes=restantes)
        )


# =============================================================================
# CRUD CBV — GRUPOS Y PERMISOS (auth.Group)
# =============================================================================

class GrupoBaseMixin(LoginRequiredMixin, PermissionRequiredMixin):
    model = Group
    context_object_name = 'grupo'


class GrupoListView(GrupoBaseMixin, ListView):
    permission_required = 'auth.view_group'
    template_name = 'incidencias_app/grupo/listado_grupos.html'
    context_object_name = 'grupos'
    queryset = Group.objects.prefetch_related('permissions', 'user_set').order_by('name')


class GrupoDetailView(GrupoBaseMixin, DetailView):
    permission_required = 'auth.view_group'
    template_name = 'incidencias_app/grupo/detalle_grupo.html'
    queryset = Group.objects.prefetch_related(
        'permissions__content_type',
        'user_set',
    )


class GrupoCreateView(GrupoBaseMixin, CreateView):
    permission_required = 'auth.add_group'
    form_class = GrupoForm
    template_name = 'incidencias_app/grupo/formulario_grupo.html'
    success_url = reverse_lazy('incidencias_app:grupo_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Grupo "{self.object.name}" creado correctamente.',
        )
        return response


class GrupoUpdateView(GrupoBaseMixin, UpdateView):
    permission_required = 'auth.change_group'
    form_class = GrupoForm
    template_name = 'incidencias_app/grupo/formulario_grupo.html'
    success_url = reverse_lazy('incidencias_app:grupo_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Grupo "{self.object.name}" actualizado correctamente.',
        )
        return response


class GrupoDeleteView(GrupoBaseMixin, DeleteView):
    permission_required = 'auth.delete_group'
    template_name = 'incidencias_app/grupo/eliminar_grupo.html'
    success_url = reverse_lazy('incidencias_app:grupo_list')

    def form_valid(self, form):
        nombre = self.object.name
        response = super().form_valid(form)
        messages.success(self.request, f'Grupo "{nombre}" eliminado correctamente.')
        return response


# =============================================================================
# CRUD CBV — INCIDENCIAS
# =============================================================================

class IncidenciaListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    permission_required = 'incidencias_app.view_incidencia'
    model = Incidencia
    template_name = 'incidencias_app/incidencia/listado_incidencias.html'
    context_object_name = 'incidencias'

    def get_queryset(self):
        return Incidencia.objects.select_related('categoria', 'estado').all()


class IncidenciaDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    permission_required = 'incidencias_app.view_incidencia'
    model = Incidencia
    template_name = 'incidencias_app/incidencia/detalle_incidencia.html'
    context_object_name = 'incidencia'

    def get_queryset(self):
        return Incidencia.objects.select_related('categoria', 'estado').prefetch_related(
            'historial_estados__estado_anterior',
            'historial_estados__estado_nuevo',
        )


class IncidenciaCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    permission_required = 'incidencias_app.add_incidencia'
    model = Incidencia
    form_class = IncidenciaForm
    template_name = 'incidencias_app/incidencia/formulario_incidencia.html'
    success_url = reverse_lazy('incidencias_app:incidencia_list')

    @transaction.atomic
    def form_valid(self, form):
        self.object = form.save()
        HistorialEstado.objects.create(
            incidencia=self.object,
            estado_nuevo=self.object.estado,
            observacion=f'Estado inicial registrado por {self.request.user.username} (web)',
        )
        messages.success(
            self.request,
            f'Incidencia "{self.object.titulo}" creada correctamente.',
        )
        return HttpResponseRedirect(self.get_success_url())


class IncidenciaUpdateView(LoginRequiredMixin, PermissionRequiredMixin, UpdateView):
    permission_required = 'incidencias_app.change_incidencia'
    model = Incidencia
    form_class = IncidenciaForm
    template_name = 'incidencias_app/incidencia/formulario_incidencia.html'
    success_url = reverse_lazy('incidencias_app:incidencia_list')

    @transaction.atomic
    def form_valid(self, form):
        estado_anterior_id = Incidencia.objects.get(pk=self.object.pk).estado_id
        self.object = form.save()
        if estado_anterior_id != self.object.estado_id:
            HistorialEstado.objects.create(
                incidencia=self.object,
                estado_anterior_id=estado_anterior_id,
                estado_nuevo=self.object.estado,
                observacion=f'Cambio de estado registrado por {self.request.user.username} (web)',
            )
        messages.success(
            self.request,
            f'Incidencia "{self.object.titulo}" actualizada correctamente.',
        )
        return HttpResponseRedirect(self.get_success_url())


class IncidenciaDeleteView(LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    permission_required = 'incidencias_app.delete_incidencia'
    model = Incidencia
    template_name = 'incidencias_app/incidencia/eliminar_incidencia.html'
    context_object_name = 'incidencia'
    success_url = reverse_lazy('incidencias_app:incidencia_list')

    def form_valid(self, form):
        titulo = self.object.titulo
        response = super().form_valid(form)
        messages.success(self.request, f'Incidencia "{titulo}" eliminada correctamente.')
        return response


# =============================================================================
# CRUD CBV — CATEGORÍAS
# =============================================================================

class CategoriaListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    permission_required = 'incidencias_app.view_categoria'
    model = Categoria
    template_name = 'incidencias_app/categoria/listado_categorias.html'
    context_object_name = 'categorias'


class CategoriaDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    permission_required = 'incidencias_app.view_categoria'
    model = Categoria
    template_name = 'incidencias_app/categoria/detalle_categoria.html'
    context_object_name = 'categoria'

    def get_queryset(self):
        return Categoria.objects.prefetch_related('incidencias__estado')


class CategoriaCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    permission_required = 'incidencias_app.add_categoria'
    model = Categoria
    form_class = CategoriaForm
    template_name = 'incidencias_app/categoria/formulario_categoria.html'
    success_url = reverse_lazy('incidencias_app:categoria_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Categoría "{self.object.nombre}" creada correctamente.',
        )
        return response


class CategoriaUpdateView(LoginRequiredMixin, PermissionRequiredMixin, UpdateView):
    permission_required = 'incidencias_app.change_categoria'
    model = Categoria
    form_class = CategoriaForm
    template_name = 'incidencias_app/categoria/formulario_categoria.html'
    success_url = reverse_lazy('incidencias_app:categoria_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Categoría "{self.object.nombre}" actualizada correctamente.',
        )
        return response


class CategoriaDeleteView(LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    permission_required = 'incidencias_app.delete_categoria'
    model = Categoria
    template_name = 'incidencias_app/categoria/eliminar_categoria.html'
    context_object_name = 'categoria'
    success_url = reverse_lazy('incidencias_app:categoria_list')

    def form_valid(self, form):
        nombre = self.object.nombre
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                f'No se puede eliminar la categoría "{nombre}" porque tiene incidencias asociadas.',
            )
            return redirect('incidencias_app:categoria_list')
        messages.success(self.request, f'Categoría "{nombre}" eliminada correctamente.')
        return response


# =============================================================================
# CRUD CBV — ESTADOS
# =============================================================================

class EstadoListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    permission_required = 'incidencias_app.view_estado'
    model = Estado
    template_name = 'incidencias_app/estado/listado_estados.html'
    context_object_name = 'estados'


class EstadoDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    permission_required = 'incidencias_app.view_estado'
    model = Estado
    template_name = 'incidencias_app/estado/detalle_estado.html'
    context_object_name = 'estado'

    def get_queryset(self):
        return Estado.objects.prefetch_related('incidencias__categoria')


class EstadoCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    permission_required = 'incidencias_app.add_estado'
    model = Estado
    form_class = EstadoForm
    template_name = 'incidencias_app/estado/formulario_estado.html'
    success_url = reverse_lazy('incidencias_app:estado_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Estado "{self.object.nombre}" creado correctamente.',
        )
        return response


class EstadoUpdateView(LoginRequiredMixin, PermissionRequiredMixin, UpdateView):
    permission_required = 'incidencias_app.change_estado'
    model = Estado
    form_class = EstadoForm
    template_name = 'incidencias_app/estado/formulario_estado.html'
    success_url = reverse_lazy('incidencias_app:estado_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Estado "{self.object.nombre}" actualizado correctamente.',
        )
        return response


class EstadoDeleteView(LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    permission_required = 'incidencias_app.delete_estado'
    model = Estado
    template_name = 'incidencias_app/estado/eliminar_estado.html'
    context_object_name = 'estado'
    success_url = reverse_lazy('incidencias_app:estado_list')

    def form_valid(self, form):
        nombre = self.object.nombre
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                f'No se puede eliminar el estado "{nombre}" porque está referenciado por incidencias o por el historial de auditoría.',
            )
            return redirect('incidencias_app:estado_list')
        messages.success(self.request, f'Estado "{nombre}" eliminado correctamente.')
        return response


# =============================================================================
# CONSULTA CBV — HISTORIAL DE ESTADOS (SOLO LECTURA POR AUDITORÍA)
# =============================================================================

class HistorialEstadoListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    permission_required = 'incidencias_app.view_historialestado'
    model = HistorialEstado
    template_name = 'incidencias_app/historial/listado_historial.html'
    context_object_name = 'registros'

    def get_queryset(self):
        return HistorialEstado.objects.select_related(
            'incidencia', 'estado_anterior', 'estado_nuevo'
        ).all()


class HistorialEstadoDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    permission_required = 'incidencias_app.view_historialestado'
    model = HistorialEstado
    template_name = 'incidencias_app/historial/detalle_historial.html'
    context_object_name = 'registro'

    def get_queryset(self):
        return HistorialEstado.objects.select_related(
            'incidencia', 'estado_anterior', 'estado_nuevo'
        )
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Categoria, Estado, HistorialEstado, Incidencia

User = get_user_model()


class PaginasYDocumentacionTests(TestCase):
    def test_paginas_publicas(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/acerca/').status_code, 200)
        self.assertEqual(self.client.get('/login/').status_code, 200)

    def test_swagger_redoc_y_openapi(self):
        self.assertEqual(self.client.get(reverse('swagger')).status_code, 200)
        self.assertEqual(self.client.get(reverse('redoc')).status_code, 200)
        resp_json = self.client.get(reverse('schema-json', kwargs={'format': '.json'}))
        self.assertEqual(resp_json.status_code, 200)
        self.assertIn('paths', resp_json.json())


class SeguridadAutenticacionPermisosTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user_sin_permisos = User.objects.create_user(
            username='sin_permisos', password='Password123!'
        )
        self.user_lector = User.objects.create_user(
            username='lector', password='Password123!'
        )
        grupo_lector = Group.objects.create(name='Solo Lectura')
        perm_view = Permission.objects.get(
            content_type__app_label='incidencias_app', codename='view_incidencia'
        )
        grupo_lector.permissions.add(perm_view)
        self.user_lector.groups.add(grupo_lector)

    def test_redireccion_anonimo_a_login(self):
        resp = self.client.get(reverse('incidencias_app:incidencia_list'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp['Location'])

    def test_login_logout_y_sesion(self):
        resp_login = self.client.post(
            reverse('login'),
            {'username': 'lector', 'password': 'Password123!'},
        )
        self.assertEqual(resp_login.status_code, 302)
        self.assertEqual(self.client.get(reverse('incidencias_app:incidencia_list')).status_code, 200)

        resp_logout = self.client.post(reverse('logout'))
        self.assertEqual(resp_logout.status_code, 302)
        self.assertEqual(self.client.get(reverse('incidencias_app:incidencia_list')).status_code, 302)

    def test_acceso_denegado_403_por_permisos_insuficientes(self):
        self.client.force_login(self.user_lector)
        self.assertEqual(self.client.get(reverse('incidencias_app:incidencia_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('incidencias_app:incidencia_create')).status_code, 403)
        self.assertEqual(self.client.get(reverse('incidencias_app:grupo_list')).status_code, 403)

    def test_bloqueo_fuerza_bruta_en_login(self):
        for _ in range(4):
            resp = self.client.post(
                reverse('login'),
                {'username': 'lector', 'password': 'PasswordIncorrecta!'},
            )
            self.assertEqual(resp.status_code, 200)

        # El 5.º intento fallido activa el bloqueo temporal (HTTP 429)
        resp_bloqueo = self.client.post(
            reverse('login'),
            {'username': 'lector', 'password': 'PasswordIncorrecta!'},
        )
        self.assertEqual(resp_bloqueo.status_code, 429)

        # Incluso con la contraseña correcta, sigue bloqueado mientras dure el cooldown
        resp_mientras_bloqueado = self.client.post(
            reverse('login'),
            {'username': 'lector', 'password': 'Password123!'},
        )
        self.assertEqual(resp_mientras_bloqueado.status_code, 429)

        # Al expirar el bloqueo, vuelve a permitir el acceso
        cache.clear()
        resp_ok = self.client.post(
            reverse('login'),
            {'username': 'lector', 'password': 'Password123!'},
        )
        self.assertEqual(resp_ok.status_code, 302)


class APITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser(
            username='api_admin', email='admin@test.cl', password='Password123!'
        )
        self.sin_permisos = User.objects.create_user(
            username='api_basico', password='Password123!'
        )
        self.categoria = Categoria.objects.create(nombre='Baches')
        self.pendiente = Estado.objects.create(nombre='Pendiente')
        self.resuelta = Estado.objects.create(nombre='Resuelta', es_final=True)
        self.datos = {
            'titulo': 'Bache en avenida principal',
            'descripcion': 'Hundimiento frente a la plaza',
            'direccion': 'Av. Central 100',
            'comuna': 'Temuco',
            'categoria': self.categoria.pk,
            'estado': self.pendiente.pk,
            'prioridad': 'alta',
            'nombre_reportante': 'Ciudadano de prueba',
            'correo_reportante': 'persona@example.com',
        }

    def test_api_requiere_autenticacion_y_permisos(self):
        self.assertEqual(self.client.get('/api/incidencias/').status_code, 403)
        self.client.force_authenticate(user=self.sin_permisos)
        self.assertEqual(self.client.get('/api/incidencias/').status_code, 403)

    def test_crud_completo_incidencias_y_historial(self):
        self.client.force_authenticate(user=self.admin)
        respuesta = self.client.post('/api/incidencias/', self.datos, format='json')
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        pk = respuesta.data['id']
        self.assertEqual(HistorialEstado.objects.filter(incidencia_id=pk).count(), 1)
        self.assertEqual(self.client.get('/api/incidencias/').status_code, 200)
        self.assertEqual(self.client.get(f'/api/incidencias/{pk}/').status_code, 200)
        modificados = dict(self.datos, titulo='Nueva descripción', estado=self.resuelta.pk)
        self.assertEqual(self.client.put(f'/api/incidencias/{pk}/', modificados, format='json').status_code, 200)
        self.assertEqual(HistorialEstado.objects.filter(incidencia_id=pk).count(), 2)
        self.assertEqual(self.client.patch(f'/api/incidencias/{pk}/', {'prioridad': 'critica'}, format='json').status_code, 200)
        self.assertEqual(self.client.delete(f'/api/incidencias/{pk}/').status_code, 204)
        self.assertFalse(Incidencia.objects.filter(pk=pk).exists())

    def test_crud_categorias_y_estados(self):
        self.client.force_authenticate(user=self.admin)
        for url, data in [('/api/categorias/', {'nombre': 'Basura'}), ('/api/estados/', {'nombre': 'En proceso'})]:
            respuesta = self.client.post(url, data, format='json')
            self.assertEqual(respuesta.status_code, 201)
            pk = respuesta.data['id']
            self.assertEqual(self.client.get(url).status_code, 200)
            self.assertEqual(self.client.get(f'{url}{pk}/').status_code, 200)
            self.assertEqual(self.client.put(f'{url}{pk}/', data, format='json').status_code, 200)
            self.assertEqual(self.client.patch(f'{url}{pk}/', {'descripcion': 'Probando PATCH'}, format='json').status_code, 200)
            self.assertEqual(self.client.delete(f'{url}{pk}/').status_code, 204)

    def test_historial_solo_lectura(self):
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.get('/api/historial-estados/').status_code, 200)
        self.assertEqual(self.client.post('/api/historial-estados/', {}, format='json').status_code, 405)


class CRUDWebCBVTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='web_admin', email='web@test.cl', password='Password123!'
        )
        self.client.force_login(self.admin)
        self.categoria = Categoria.objects.create(nombre='Luminarias', descripcion='Alumbrado público')
        self.pendiente = Estado.objects.create(nombre='Pendiente')
        self.resuelta = Estado.objects.create(nombre='Resuelta', es_final=True)

    def test_crud_cbv_grupos(self):
        perm = Permission.objects.get(
            content_type__app_label='incidencias_app', codename='view_incidencia'
        )
        resp = self.client.post(reverse('incidencias_app:grupo_create'), {
            'name': 'Inspectores',
            'permissions': [perm.pk],
            'usuarios': [self.admin.pk],
        })
        self.assertEqual(resp.status_code, 302)
        grupo = Group.objects.get(name='Inspectores')
        self.assertIn(self.admin, grupo.user_set.all())
        self.assertEqual(self.client.get(reverse('incidencias_app:grupo_detail', args=[grupo.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse('incidencias_app:grupo_delete', args=[grupo.pk])).status_code, 302)

    def test_crud_cbv_incidencias_y_auditoria(self):
        resp = self.client.post(reverse('incidencias_app:incidencia_create'), {
            'titulo': 'Poste sin luz',
            'descripcion': 'Luminaria apagada en pasaje',
            'direccion': 'Pasaje Sur 45',
            'comuna': 'Temuco',
            'categoria': self.categoria.pk,
            'estado': self.pendiente.pk,
            'prioridad': 'alta',
            'nombre_reportante': 'Juan Pérez',
            'correo_reportante': 'juan@example.com',
        })
        self.assertEqual(resp.status_code, 302)
        incidencia = Incidencia.objects.get(titulo='Poste sin luz')
        self.assertEqual(HistorialEstado.objects.filter(incidencia=incidencia).count(), 1)
        self.assertEqual(self.client.get(reverse('incidencias_app:incidencia_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('incidencias_app:incidencia_detail', args=[incidencia.pk])).status_code, 200)

        historial = HistorialEstado.objects.get(incidencia=incidencia)
        self.assertEqual(self.client.get(reverse('incidencias_app:historial_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('incidencias_app:historial_detail', args=[historial.pk])).status_code, 200)

        resp_upd = self.client.post(reverse('incidencias_app:incidencia_update', args=[incidencia.pk]), {
            'titulo': 'Poste reparado',
            'descripcion': 'Luminaria operativa',
            'direccion': 'Pasaje Sur 45',
            'comuna': 'Temuco',
            'categoria': self.categoria.pk,
            'estado': self.resuelta.pk,
            'prioridad': 'media',
            'nombre_reportante': 'Juan Pérez',
            'correo_reportante': 'juan@example.com',
        })
        self.assertEqual(resp_upd.status_code, 302)
        self.assertEqual(HistorialEstado.objects.filter(incidencia=incidencia).count(), 2)
        self.assertEqual(self.client.get(reverse('incidencias_app:incidencia_delete', args=[incidencia.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse('incidencias_app:incidencia_delete', args=[incidencia.pk])).status_code, 302)
        self.assertFalse(Incidencia.objects.filter(pk=incidencia.pk).exists())

    def test_crud_cbv_categorias_y_estados(self):
        self.assertEqual(self.client.get(reverse('incidencias_app:categoria_list')).status_code, 200)
        self.assertEqual(self.client.post(reverse('incidencias_app:categoria_create'), {
            'nombre': 'Semáforos', 'descripcion': 'Fallas de señalética', 'activo': True,
        }).status_code, 302)
        cat = Categoria.objects.get(nombre='Semáforos')
        self.assertEqual(self.client.get(reverse('incidencias_app:categoria_detail', args=[cat.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse('incidencias_app:categoria_update', args=[cat.pk]), {
            'nombre': 'Semáforos Urbanos', 'descripcion': 'Actualizada', 'activo': True,
        }).status_code, 302)
        self.assertEqual(self.client.post(reverse('incidencias_app:categoria_delete', args=[cat.pk])).status_code, 302)

        self.assertEqual(self.client.get(reverse('incidencias_app:estado_list')).status_code, 200)
        self.assertEqual(self.client.post(reverse('incidencias_app:estado_create'), {
            'nombre': 'En revisión', 'descripcion': 'Evaluando en terreno', 'es_final': False,
        }).status_code, 302)
        est = Estado.objects.get(nombre='En revisión')
        self.assertEqual(self.client.get(reverse('incidencias_app:estado_detail', args=[est.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse('incidencias_app:estado_update', args=[est.pk]), {
            'nombre': 'En inspección', 'descripcion': 'Actualizado', 'es_final': False,
        }).status_code, 302)
        self.assertEqual(self.client.post(reverse('incidencias_app:estado_delete', args=[est.pk])).status_code, 302)
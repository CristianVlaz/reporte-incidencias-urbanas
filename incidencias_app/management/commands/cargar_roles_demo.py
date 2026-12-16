from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db.models import Q

User = get_user_model()


class Command(BaseCommand):
    help = 'Crea grupos base (Administrador, Gestor Municipal, Ciudadano) y usuarios de prueba.'

    def handle(self, *args, **options):
        # 1. Grupo Administrador (control total de la app + gestión de grupos)
        admin_group, _ = Group.objects.get_or_create(name='Administrador')
        admin_perms = Permission.objects.filter(
            Q(content_type__app_label='incidencias_app')
            | Q(content_type__app_label='auth', content_type__model='group')
        )
        admin_group.permissions.set(admin_perms)

        # 2. Grupo Gestor Municipal (gestiona incidencias/catálogos, pero NO elimina ni gestiona grupos)
        gestor_group, _ = Group.objects.get_or_create(name='Gestor Municipal')
        gestor_codenames = [
            'view_incidencia', 'add_incidencia', 'change_incidencia',
            'view_categoria', 'add_categoria', 'change_categoria',
            'view_estado', 'add_estado', 'change_estado',
            'view_historialestado',
        ]
        gestor_group.permissions.set(
            Permission.objects.filter(
                content_type__app_label='incidencias_app',
                codename__in=gestor_codenames,
            )
        )

        # 3. Grupo Ciudadano (solo consulta y reporta incidencias; bloqueado en edición/eliminación/grupos)
        ciudadano_group, _ = Group.objects.get_or_create(name='Ciudadano')
        ciudadano_codenames = [
            'view_incidencia', 'add_incidencia',
            'view_categoria', 'view_estado',
        ]
        ciudadano_group.permissions.set(
            Permission.objects.filter(
                content_type__app_label='incidencias_app',
                codename__in=ciudadano_codenames,
            )
        )

        # Usuarios de prueba
        usuarios_demo = [
            ('admin_municipal', 'AdminDemo2026!', 'admin@municipalidad.cl', admin_group, True),
            ('gestor_municipal', 'GestorDemo2026!', 'gestor@municipalidad.cl', gestor_group, False),
            ('ciudadano_demo', 'CiudadanoDemo2026!', 'ciudadano@ejemplo.cl', ciudadano_group, False),
        ]

        for username, password, email, grupo, es_staff in usuarios_demo:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={'email': email, 'is_staff': es_staff},
            )
            if created:
                user.set_password(password)
                user.save()
            user.groups.set([grupo])
            estado = 'creado' if created else 'actualizado'
            self.stdout.write(self.style.SUCCESS(f'Usuario {username} ({estado}) -> Grupo: {grupo.name}'))

        self.stdout.write(self.style.SUCCESS('Roles y usuarios de prueba cargados correctamente.'))
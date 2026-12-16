# Sistema de Reporte de Incidencias Urbanas — Evaluación 4

Proyecto municipal N.º 30 para la asignatura **Programación Backend (INACAP 2026)**. Entrega acumulativa que integra:
- **Evaluación 1:** estructura base Django, archivos estáticos, vista pública y manejo de errores (`404.html`).
- **Evaluación 2:** modelo ORM en MySQL, scripts SQL, variables de entorno (`.env`) y API REST con Django REST Framework.
- **Evaluación 3:** CRUD web completo mediante Vistas Basadas en Clases (CBV) nativas y formularios `ModelForm` con widgets Bootstrap.
- **Evaluación 4:** autenticación mediante sesiones de Django, autorización basada en permisos y grupos (`LoginRequiredMixin` y `PermissionRequiredMixin`), protección de API REST y documentación automática OpenAPI con **`drf-yasg` (Swagger UI y ReDoc)**.

---

## Modelo de datos
- **`Categoria`**: clasificación de incidencias urbanas (`nombre`, `descripcion`, `activo`).
- **`Estado`**: etapas del ciclo de vida (`nombre`, `descripcion`, `es_final`).
- **`Incidencia`**: entidad principal relacionada con `Categoria` y `Estado` mediante `ForeignKey(..., on_delete=models.PROTECT)`.
- **`HistorialEstado`**: bitácora de auditoría inmutable generada automáticamente dentro de transacciones atómicas al crear una incidencia o cambiar su estado (desde la interfaz web, API REST o Django Admin).
- **`User` y `Group` (`django.contrib.auth`)**: gestión nativa de usuarios, grupos y permisos CRUD por modelo.

---

## Seguridad, Autenticación y Sesiones

### Autenticación y manejo de sesiones
- **Rutas de autenticación:** `/login/`, `/logout/` y `/accounts/` (`django.contrib.auth.urls`).
- **Cierre de sesión seguro:** botón *Cerrar sesión* en la barra de navegación mediante formulario `POST` con `{% csrf_token %}`.
- **Configuración de sesiones (`core/settings.py`):**
  - `SESSION_ENGINE = 'django.contrib.sessions.backends.db'` (sesiones persistidas en base de datos).
  - `SESSION_COOKIE_AGE = 3600` (expiración tras 1 hora de inactividad).
  - `SESSION_EXPIRE_AT_BROWSER_CLOSE = True` (expira al cerrar el navegador).
  - `SESSION_COOKIE_HTTPONLY = True` y `SESSION_COOKIE_SAMESITE = 'Lax'`.
  - Uso activo de `request.session` en la vista de inicio para llevar el conteo de visitas de la sesión activa.

### Protección de vistas y permisos CRUD
- Todas las vistas CBV de gestión heredan en orden estricto de `LoginRequiredMixin` y `PermissionRequiredMixin`.
  - Un usuario **no autenticado** es redirigido a `/login/?next=<ruta>` (HTTP `302`).
  - Un usuario **autenticado sin el permiso requerido** recibe HTTP `403 Forbidden`, renderizando la plantilla personalizada `templates/403.html`.
- Cada operación exige el permiso de modelo correspondiente (`view_*`, `add_*`, `change_*`, `delete_*`).
- Las plantillas HTML ocultan enlaces y botones según `perms.<app>.<permiso>` como mejora de interfaz, manteniendo la autorización real en el backend.

### Grupos y usuarios de prueba (`cargar_roles_demo`)
El comando personalizado `python manage.py cargar_roles_demo` crea 3 grupos y 3 usuarios locales de demostración:

| Grupo | Usuario de prueba | Contraseña demo | Permisos asignados |
|---|---|---|---|
| **Administrador** | `admin_municipal` | `AdminDemo2026!` | Control CRUD completo sobre `incidencias_app` y administración de `auth.Group` |
| **Gestor Municipal** | `gestor_municipal` | `GestorDemo2026!` | Ver, crear y editar incidencias, categorías y estados; consultar historial (sin eliminar ni gestionar grupos) |
| **Ciudadano** | `ciudadano_demo` | `CiudadanoDemo2026!` | Ver y crear incidencias; consultar categorías y estados (acceso `403` al intentar editar, eliminar o acceder a `/grupos/`) |

> **Nota:** Estas credenciales son únicamente para pruebas en entorno local.

---

## Rutas Web (CRUD CBV Protegido)

| Entidad | ListView | CreateView | DetailView | UpdateView | DeleteView | Permisos exigidos |
|---|---|---|---|---|---|---|
| **Incidencia** | `/incidencias/` | `/incidencias/crear/` | `/incidencias/<id>/` | `/incidencias/<id>/editar/` | `/incidencias/<id>/eliminar/` | `incidencias_app.*_incidencia` |
| **Categoría** | `/categorias/` | `/categorias/crear/` | `/categorias/<id>/` | `/categorias/<id>/editar/` | `/categorias/<id>/eliminar/` | `incidencias_app.*_categoria` |
| **Estado** | `/estados/` | `/estados/crear/` | `/estados/<id>/` | `/estados/<id>/editar/` | `/estados/<id>/eliminar/` | `incidencias_app.*_estado` |
| **HistorialEstado** | `/historial-estados/` | *Omitida* | `/historial-estados/<id>/` | *Omitida* | *Omitida* | `incidencias_app.view_historialestado` |
| **Grupos** | `/grupos/` | `/grupos/crear/` | `/grupos/<id>/` | `/grupos/<id>/editar/` | `/grupos/<id>/eliminar/` | `auth.*_group` |

### Justificación técnica de vistas omitidas en `HistorialEstado`
`HistorialEstado` expone únicamente `ListView` y `DetailView` (y `ReadOnlyModelViewSet` en la API REST) porque corresponde a una **bitácora de auditoría inmutable**. Permitir creación, edición o eliminación manual vulneraría la trazabilidad exigida por el enunciado del proyecto.

---

## Formularios (`incidencias_app/forms.py`)
Todos los formularios heredan de `forms.ModelForm` con widgets Bootstrap:
- `IncidenciaForm`: gestión de reportes ciudadanos.
- `CategoriaForm`: gestión de categorías urbanas.
- `EstadoForm`: gestión de estados del flujo.
- `GrupoForm`: administración de grupos (`auth.Group`), asignación de permisos filtrados y asociación de usuarios mediante `user_set`.

---

## API REST y Documentación OpenAPI (`drf-yasg`)

La API REST utiliza `SessionAuthentication` y `DjangoModelPermissionsConLectura` (extensión de `DjangoModelPermissions` que exige además el permiso `view_<modelo>` para peticiones `GET`).

### Endpoints de la API
| Recurso | Ruta | Métodos |
|---|---|---|
| Categorías | `/api/categorias/` | GET, POST, PUT, PATCH, DELETE |
| Estados | `/api/estados/` | GET, POST, PUT, PATCH, DELETE |
| Incidencias | `/api/incidencias/` | GET, POST, PUT, PATCH, DELETE |
| Historial de estados | `/api/historial-estados/` | GET (solo lectura) |

### Documentación automática
- **Swagger UI:** `/swagger/` (interfaz interactiva para explorar y probar endpoints con sesión activa).
- **ReDoc:** `/redoc/` (documentación navegable de endpoints y esquemas de modelos).
- **Esquema OpenAPI:** `/swagger.json` y `/swagger.yaml`.

---

## Variables de entorno y seguridad de credenciales
Las credenciales de base de datos y `SECRET_KEY` se gestionan exclusivamente mediante `python-decouple` leyendo el archivo local `.env`, el cual está excluido del repositorio en `.gitignore`.

Variables documentadas en `.env.example`:
- `SECRET_KEY`
- `DEBUG`
- `ALLOWED_HOSTS`
- `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`

Los scripts SQL de creación de base de datos, usuario y asignación de privilegios se encuentran en la carpeta `sql/`:
- `sql/01_crear_base_datos.sql`
- `sql/02_crear_usuario.sql`
- `sql/03_asignar_permisos.sql`

---

## Instalación y ejecución local

```powershell
# 1. Crear y activar ambiente virtual
py -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 3. Configurar variables de entorno
Copy-Item .env.example .env
# Editar .env con su SECRET_KEY y credenciales MySQL (ejecutar previamente los scripts de sql/)

# 4. Validar, migrar y cargar datos + roles de prueba
python manage.py check
python manage.py migrate
python manage.py load
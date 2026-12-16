from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db.models import Q

from .models import Categoria, Estado, Incidencia

User = get_user_model()


class GrupoForm(forms.ModelForm):
    permissions = forms.ModelMultipleChoiceField(
        queryset=Permission.objects.none(),
        required=False,
        label='Permisos asignados al grupo',
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
    )
    usuarios = forms.ModelMultipleChoiceField(
        queryset=User.objects.order_by('username'),
        required=False,
        label='Usuarios pertenecientes al grupo',
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = Group
        fields = ['name', 'permissions']
        labels = {
            'name': 'Nombre del grupo',
        }
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Administrador, Gestor Municipal, Ciudadano...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['permissions'].queryset = (
            Permission.objects.select_related('content_type')
            .filter(
                Q(content_type__app_label='incidencias_app')
                | Q(content_type__app_label='auth', content_type__model='group')
            )
            .order_by('content_type__app_label', 'content_type__model', 'codename')
        )
        if self.instance.pk:
            self.fields['usuarios'].initial = self.instance.user_set.all()

    def save(self, commit=True):
        grupo = super().save(commit=commit)
        if commit:
            grupo.user_set.set(self.cleaned_data['usuarios'])
        return grupo


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ['nombre', 'descripcion', 'activo']
        labels = {
            'nombre': 'Nombre de la categoría',
            'descripcion': 'Descripción',
            'activo': 'Categoría activa',
        }
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Baches, Luminarias, Basura...',
            }),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Describe el tipo de incidencias que agrupa esta categoría...',
                'rows': 3,
            }),
            'activo': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
        }


class EstadoForm(forms.ModelForm):
    class Meta:
        model = Estado
        fields = ['nombre', 'descripcion', 'es_final']
        labels = {
            'nombre': 'Nombre del estado',
            'descripcion': 'Descripción',
            'es_final': '¿Es estado final (cierra la incidencia)?',
        }
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Pendiente, En proceso, Resuelta...',
            }),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Explica cuándo corresponde aplicar este estado...',
                'rows': 3,
            }),
            'es_final': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
        }


class IncidenciaForm(forms.ModelForm):
    class Meta:
        model = Incidencia
        fields = [
            'titulo',
            'descripcion',
            'direccion',
            'comuna',
            'categoria',
            'estado',
            'prioridad',
            'nombre_reportante',
            'correo_reportante',
        ]
        labels = {
            'titulo': 'Título de la incidencia',
            'descripcion': 'Descripción detallada',
            'direccion': 'Dirección exacta o referencia',
            'comuna': 'Comuna',
            'categoria': 'Categoría',
            'estado': 'Estado actual',
            'prioridad': 'Nivel de prioridad',
            'nombre_reportante': 'Nombre del reportante',
            'correo_reportante': 'Correo electrónico de contacto',
        }
        widgets = {
            'titulo': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Luminaria apagada en esquina principal',
            }),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Detalla el problema observado, riesgos y referencias...',
                'rows': 4,
            }),
            'direccion': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Av. Alemania 0450',
            }),
            'comuna': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: Temuco',
            }),
            'categoria': forms.Select(attrs={'class': 'form-select'}),
            'estado': forms.Select(attrs={'class': 'form-select'}),
            'prioridad': forms.Select(attrs={'class': 'form-select'}),
            'nombre_reportante': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Nombre completo del ciudadano o gestor',
            }),
            'correo_reportante': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'correo@ejemplo.cl',
            }),
        }
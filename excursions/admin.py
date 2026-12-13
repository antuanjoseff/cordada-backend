from django.contrib.auth.admin import UserAdmin
from django.contrib.gis import admin
from django.utils.translation import gettext_lazy as _

from .models import (
    GrupExcursionista,
    Membresia,
    PuntTrack,
    Ruta,
    Sortida,
    Track,
    Usuari,
)


@admin.register(Usuari)
class UsuariAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'idioma', 'is_staff')
    list_filter = ('idioma', 'is_staff', 'is_superuser', 'is_active')
    fieldsets = UserAdmin.fieldsets + (
        (
            _('Dades d\'excursionista'),
            {'fields': ('telefon', 'contacte_emergencia', 'idioma')},
        ),
    )


class MembresiaInline(admin.TabularInline):
    model = Membresia
    extra = 1
    autocomplete_fields = ('usuari',)


@admin.register(GrupExcursionista)
class GrupExcursionistaAdmin(admin.ModelAdmin):
    list_display = ('nom', 'slug', 'actiu', 'creat_el')
    list_filter = ('actiu',)
    search_fields = ('nom', 'descripcio')
    prepopulated_fields = {'slug': ('nom',)}
    inlines = (MembresiaInline,)


@admin.register(Membresia)
class MembresiaAdmin(admin.ModelAdmin):
    list_display = ('usuari', 'grup', 'rol', 'estat', 'data_alta')
    list_filter = ('rol', 'estat', 'grup')
    search_fields = ('usuari__username', 'usuari__email', 'grup__nom')
    autocomplete_fields = ('usuari', 'grup')


@admin.register(Ruta)
class RutaAdmin(admin.GISModelAdmin):
    list_display = ('nom', 'grup', 'dificultat', 'distancia_m', 'desnivell_positiu_m', 'activa', 'creat_el')
    list_filter = ('dificultat', 'activa', 'grup')
    search_fields = ('nom', 'descripcio', 'grup__nom')
    autocomplete_fields = ('grup', 'creat_per')


@admin.register(Sortida)
class SortidaAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'grup', 'ruta', 'data_sortida', 'hora_inici', 'estat')
    list_filter = ('estat', 'grup', 'data_sortida')
    search_fields = ('titol', 'ruta__nom', 'grup__nom')
    autocomplete_fields = ('ruta', 'grup', 'creat_per')


@admin.register(Track)
class TrackAdmin(admin.GISModelAdmin):
    list_display = ('usuari', 'sortida', 'estat', 'iniciat_el', 'ultima_actualitzacio')
    list_filter = ('estat', 'sortida__grup')
    search_fields = ('usuari__username', 'sortida__titol', 'sortida__ruta__nom')
    autocomplete_fields = ('usuari', 'sortida')


@admin.register(PuntTrack)
class PuntTrackAdmin(admin.GISModelAdmin):
    list_display = ('track', 'timestamp', 'rebut_el')
    list_filter = ('track__sortida__grup',)
    autocomplete_fields = ('track',)

import json

from django.contrib.auth.admin import UserAdmin
from django.contrib.gis import admin
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from .gpx import parse_gpx
from .models import (
    GrupExcursionista,
    Membresia,
    PuntTrack,
    Ruta,
    Sortida,
    Track,
    Usuari,
)


def _render_route_preview(ruta: Ruta | None, map_id: str = 'ruta-preview-map'):
    if not ruta or not ruta.tracat:
        return _('Sense traçat GPX carregat.')
    geojson = ruta.tracat.geojson
    html = render_to_string(
        'admin/excursions/includes/ruta_preview_map.html',
        {
            'map_id': map_id,
            'geojson': geojson,
            'ruta_nom': ruta.nom,
        },
    )
    return mark_safe(html)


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
    readonly_fields = ('mapa_preview', 'creat_el', 'actualitzat_el')
    fieldsets = (
        (
            None,
            {
                'fields': ('grup', 'nom', 'descripcio', 'dificultat', 'activa', 'creat_per'),
            },
        ),
        (
            _('Traçat GPX i mapa'),
            {
                'fields': (
                    'fitxer_gpx',
                    'mapa_preview',
                    'distancia_m',
                    'desnivell_positiu_m',
                    'desnivell_negatiu_m',
                ),
            },
        ),
        (
            _('Geometria PostGIS (avançat)'),
            {
                'classes': ('collapse',),
                'fields': ('tracat', 'creat_el', 'actualitzat_el'),
            },
        ),
    )

    @admin.display(description=_('Previsualització al mapa'))
    def mapa_preview(self, obj):
        return _render_route_preview(obj, map_id=f'ruta-map-{obj.pk or "new"}')

    def save_model(self, request, obj, form, change):
        if 'fitxer_gpx' in form.changed_data and obj.fitxer_gpx:
            obj.fitxer_gpx.seek(0)
            parsed = parse_gpx(obj.fitxer_gpx)
            obj.tracat = parsed.tracat
            obj.distancia_m = parsed.distancia_m
            obj.desnivell_positiu_m = parsed.desnivell_positiu_m
            obj.desnivell_negatiu_m = parsed.desnivell_negatiu_m
            obj.fitxer_gpx.seek(0)
        if not obj.creat_per_id:
            obj.creat_per = request.user
        super().save_model(request, obj, form, change)

    def get_urls(self):
        custom_urls = [
            path(
                'mapa/',
                self.admin_site.admin_view(self.mapa_rutes_view),
                name='excursions_ruta_mapa',
            ),
        ]
        return custom_urls + super().get_urls()

    def mapa_rutes_view(self, request):
        grup_id = request.GET.get('grup')
        nomes_planificades = request.GET.get('planificades') == '1'

        rutes_qs = (
            Ruta.objects.filter(tracat__isnull=False)
            .select_related('grup')
            .prefetch_related('sortides')
            .order_by('grup__nom', 'nom')
        )
        if grup_id and grup_id.isdigit():
            rutes_qs = rutes_qs.filter(grup_id=int(grup_id))
        if nomes_planificades:
            rutes_qs = rutes_qs.filter(
                sortides__estat__in=[Sortida.Estat.PLANIFICADA, Sortida.Estat.EN_CURS]
            ).distinct()

        features = []
        for ruta in rutes_qs:
            sortides_planificades = [
                {
                    'titol': s.titol or ruta.nom,
                    'data': s.data_sortida.isoformat(),
                    'hora': s.hora_inici.strftime('%H:%M') if s.hora_inici else '',
                    'estat': s.get_estat_display(),
                    'url': reverse('admin:excursions_sortida_change', args=[s.pk]),
                }
                for s in ruta.sortides.all()
            ]
            features.append(
                {
                    'type': 'Feature',
                    'geometry': json.loads(ruta.tracat.geojson),
                    'properties': {
                        'id': ruta.pk,
                        'nom': ruta.nom,
                        'grup': ruta.grup.nom,
                        'grup_id': ruta.grup_id,
                        'dificultat': ruta.get_dificultat_display(),
                        'distancia_km': round(ruta.distancia_m / 1000, 2) if ruta.distancia_m else None,
                        'desnivell_positiu_m': ruta.desnivell_positiu_m,
                        'desnivell_negatiu_m': ruta.desnivell_negatiu_m,
                        'admin_url': reverse('admin:excursions_ruta_change', args=[ruta.pk]),
                        'sortides': sortides_planificades,
                    },
                }
            )

        context = {
            **self.admin_site.each_context(request),
            'title': _('Mapa de rutes planificades'),
            'grups': GrupExcursionista.objects.filter(actiu=True).order_by('nom'),
            'selected_grup_id': int(grup_id) if (grup_id and grup_id.isdigit()) else None,
            'nomes_planificades': nomes_planificades,
            'rutes_count': len(features),
            'rutes_geojson': {'type': 'FeatureCollection', 'features': features},
        }
        return TemplateResponse(request, 'admin/excursions/ruta/mapa.html', context)


@admin.register(Sortida)
class SortidaAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'grup', 'ruta', 'data_sortida', 'hora_inici', 'estat')
    list_filter = ('estat', 'grup', 'data_sortida')
    search_fields = ('titol', 'ruta__nom', 'grup__nom')
    autocomplete_fields = ('ruta', 'grup', 'creat_per')
    readonly_fields = ('mapa_preview', 'creat_el')

    @admin.display(description=_('Mapa de la ruta'))
    def mapa_preview(self, obj):
        return _render_route_preview(obj.ruta if obj.ruta_id else None, map_id=f'sortida-map-{obj.pk or "new"}')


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

import json

from django.contrib.auth.admin import UserAdmin
from django.contrib.gis import admin
from django.db.models import Prefetch
from django.http import JsonResponse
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
    list_display = (
        'avatar_thumb',
        'username',
        'email',
        'first_name',
        'last_name',
        'share_location_permission',
        'idioma',
        'is_staff',
    )
    list_display_links = ('avatar_thumb', 'username')
    list_filter = ('share_location_permission', 'idioma', 'is_staff', 'is_superuser', 'is_active')
    readonly_fields = ('avatar_preview',)
    filter_horizontal = UserAdmin.filter_horizontal + ('ubicacio_usuaris_permesos',)
    fieldsets = UserAdmin.fieldsets + (
        (
            _('Dades d\'excursionista'),
            {
                'fields': (
                    'avatar',
                    'avatar_preview',
                    'telefon',
                    'contacte_emergencia',
                    'idioma',
                    'share_location_permission',
                    'ubicacio_usuaris_permesos',
                )
            },
        ),
    )

    @admin.display(description=_('Foto'))
    def avatar_thumb(self, obj):
        if not obj.avatar:
            return '—'
        return mark_safe(
            f'<img src="{obj.avatar.url}" style="width:28px;height:28px;border-radius:50%;object-fit:cover;" />'
        )

    @admin.display(description=_('Previsualització'))
    def avatar_preview(self, obj):
        if not obj.avatar:
            return _('Sense foto de perfil')
        return mark_safe(
            f'<img src="{obj.avatar.url}" style="width:96px;height:96px;border-radius:50%;object-fit:cover;border:2px solid #6a1b9a;" />'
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
    readonly_fields = ('mapa_preview', 'iniciat_el')
    fieldsets = (
        (
            None,
            {
                'fields': ('usuari', 'sortida', 'estat', 'iniciat_el', 'finalitzat_el', 'ultima_actualitzacio'),
            },
        ),
        (
            _('Mapa del track i última posició'),
            {
                'fields': ('mapa_preview',),
            },
        ),
        (
            _('Geometria PostGIS (avançat)'),
            {
                'classes': ('collapse',),
                'fields': ('ultim_punt',),
            },
        ),
    )

    @admin.display(description=_('Mapa del track'))
    def mapa_preview(self, obj):
        if not obj or not obj.pk:
            return _('Guarda el track per visualitzar el mapa.')

        punts = list(
            obj.punts.only('id', 'ubicacio', 'timestamp').order_by('timestamp')
        )
        point = obj.ultim_punt
        timestamp = obj.ultima_actualitzacio

        if point is None and punts:
            point = punts[-1].ubicacio
            timestamp = punts[-1].timestamp

        if point is None and not punts:
            return _('Encara no hi ha cap coordenada gravada per a aquest track.')

        trail = [[pt.ubicacio.y, pt.ubicacio.x] for pt in punts if pt.ubicacio]
        if not trail and point is not None:
            trail = [[point.y, point.x]]

        planned_route = None
        if obj.sortida_id and obj.sortida.ruta_id and obj.sortida.ruta.tracat:
            planned_route = json.loads(obj.sortida.ruta.tracat.geojson)

        last_point = None
        if point is not None:
            last_point = {
                'lat': point.y,
                'lon': point.x,
                'ele': round(point.z, 1) if point.hasz else None,
                'timestamp': timestamp.isoformat() if timestamp else None,
            }

        usuari = obj.usuari
        track_data = {
            'trail': trail,
            'last_point': last_point,
            'planned_route': planned_route,
            'estat': obj.estat,
            'user': {
                'username': usuari.username,
                'nom_complet': usuari.get_full_name() or usuari.username,
                'avatar': usuari.avatar.url if usuari.avatar else None,
            },
        }
        html = render_to_string(
            'admin/excursions/includes/track_preview_map.html',
            {
                'map_id': f'track-map-{obj.pk}',
                'track_data_json': json.dumps(track_data),
                'punts_count': len(punts),
                'last_timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S') if timestamp else '',
            },
        )
        return mark_safe(html)

    def get_urls(self):
        custom_urls = [
            path(
                'mapa-posicions/',
                self.admin_site.admin_view(self.mapa_posicions_view),
                name='excursions_track_mapa_posicions',
            ),
            path(
                'mapa-posicions/data/',
                self.admin_site.admin_view(self.mapa_posicions_data_view),
                name='excursions_track_mapa_posicions_data',
            ),
        ]
        return custom_urls + super().get_urls()

    def _build_positions_payload(self, request):
        grup_id = request.GET.get('grup')
        sortida_id = request.GET.get('sortida')
        estat = request.GET.get('estat', '')

        punts_prefetch = Prefetch(
            'punts',
            queryset=PuntTrack.objects.only('id', 'track_id', 'ubicacio', 'timestamp').order_by('timestamp'),
        )
        tracks_qs = (
            Track.objects.select_related('usuari', 'sortida', 'sortida__grup', 'sortida__ruta')
            .prefetch_related(punts_prefetch)
            .order_by('-ultima_actualitzacio', '-iniciat_el')
        )

        if grup_id and grup_id.isdigit():
            tracks_qs = tracks_qs.filter(sortida__grup_id=int(grup_id))
        if sortida_id and sortida_id.isdigit():
            tracks_qs = tracks_qs.filter(sortida_id=int(sortida_id))
        if estat == 'actius':
            tracks_qs = tracks_qs.filter(
                estat__in=[Track.Estat.EN_CURS, Track.Estat.EMERGENCIA, Track.Estat.PAUSAT]
            )
        elif estat in dict(Track.Estat.choices):
            tracks_qs = tracks_qs.filter(estat=estat)

        # Una última posició per usuari (el track més recent del filtre)
        seen_users = set()
        positions = []
        planned_routes = {}

        for track in tracks_qs:
            if track.usuari_id in seen_users:
                continue

            punts = list(track.punts.all())
            point = track.ultim_punt
            timestamp = track.ultima_actualitzacio

            if point is None and punts:
                last_pt = punts[-1]
                point = last_pt.ubicacio
                timestamp = last_pt.timestamp

            if point is None:
                continue

            seen_users.add(track.usuari_id)

            trail = [[pt.ubicacio.y, pt.ubicacio.x] for pt in punts if pt.ubicacio]
            if not trail:
                trail = [[point.y, point.x]]

            ruta = track.sortida.ruta
            if ruta and ruta.tracat and ruta.pk not in planned_routes:
                planned_routes[ruta.pk] = {
                    'id': ruta.pk,
                    'nom': ruta.nom,
                    'geometry': json.loads(ruta.tracat.geojson),
                }

            positions.append(
                {
                    'track_id': track.pk,
                    'usuari_id': track.usuari_id,
                    'username': track.usuari.username,
                    'nom_complet': track.usuari.get_full_name() or track.usuari.username,
                    'avatar': (
                        request.build_absolute_uri(track.usuari.avatar.url)
                        if track.usuari.avatar
                        else None
                    ),
                    'telefon': track.usuari.telefon,
                    'contacte_emergencia': track.usuari.contacte_emergencia,
                    'grup': track.sortida.grup.nom,
                    'sortida': str(track.sortida),
                    'ruta_id': ruta.pk if ruta else None,
                    'estat': track.estat,
                    'estat_label': str(track.get_estat_display()),
                    'lat': point.y,
                    'lon': point.x,
                    'ele': round(point.z, 1) if point.hasz else None,
                    'timestamp': timestamp.isoformat() if timestamp else None,
                    'punts_count': len(punts),
                    'trail': trail,
                    'admin_url': reverse('admin:excursions_track_change', args=[track.pk]),
                }
            )

        return {
            'positions': positions,
            'planned_routes': list(planned_routes.values()),
        }

    def mapa_posicions_view(self, request):
        grup_id = request.GET.get('grup')
        sortida_id = request.GET.get('sortida')
        estat = request.GET.get('estat', '')

        payload = self._build_positions_payload(request)

        sortides_qs = Sortida.objects.select_related('grup', 'ruta').order_by('-data_sortida')
        if grup_id and grup_id.isdigit():
            sortides_qs = sortides_qs.filter(grup_id=int(grup_id))

        context = {
            **self.admin_site.each_context(request),
            'title': _('Mapa d\'últimes posicions dels usuaris'),
            'grups': GrupExcursionista.objects.filter(actiu=True).order_by('nom'),
            'sortides': sortides_qs[:50],
            'estats': Track.Estat.choices,
            'selected_grup_id': int(grup_id) if (grup_id and grup_id.isdigit()) else None,
            'selected_sortida_id': int(sortida_id) if (sortida_id and sortida_id.isdigit()) else None,
            'selected_estat': estat,
            'positions_payload': payload,
            'data_url': reverse('admin:excursions_track_mapa_posicions_data'),
        }
        return TemplateResponse(request, 'admin/excursions/track/mapa_posicions.html', context)

    def mapa_posicions_data_view(self, request):
        return JsonResponse(self._build_positions_payload(request))


@admin.register(PuntTrack)
class PuntTrackAdmin(admin.GISModelAdmin):
    list_display = ('track', 'timestamp', 'rebut_el')
    list_filter = ('track__sortida__grup',)
    autocomplete_fields = ('track',)

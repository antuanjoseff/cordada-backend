from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import GrupExcursionista, Membresia, Sortida, Track, Usuari
from .serializers import (
    CompanyCentreSerializer,
    GrupMembresiaSerializer,
    LoginTokenObtainPairSerializer,
    LogoutSerializer,
    PuntsBatchInputSerializer,
    RegistreSerializer,
    SortidaDetallSerializer,
    SortidaSerializer,
    TrackEstatSerializer,
    UsuariSerializer,
)


class RegistreView(generics.CreateAPIView):
    serializer_class = RegistreSerializer
    permission_classes = (permissions.AllowAny,)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        usuari = serializer.save()

        refresh = RefreshToken.for_user(usuari)
        return Response(
            {
                'usuari': UsuariSerializer(usuari, context={'request': request}).data,
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    serializer_class = LoginTokenObtainPairSerializer
    permission_classes = (permissions.AllowAny,)


class LogoutView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {'detail': _('Sessió tancada correctament.')},
            status=status.HTTP_200_OK,
        )


class PerfilUsuariView(generics.RetrieveUpdateAPIView):
    serializer_class = UsuariSerializer
    permission_classes = (permissions.IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_object(self):
        return self.request.user


class ElsMeusGrupsView(generics.ListAPIView):
    serializer_class = GrupMembresiaSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        return (
            GrupExcursionista.objects.filter(
                actiu=True,
                membresies__usuari=self.request.user,
                membresies__estat=Membresia.Estat.ACTIU,
            )
            .distinct()
            .order_by('nom')
        )


class CompanysCentreListView(generics.ListAPIView):
    """Retorna els membres actius dels centres excursionistes de l'usuari (excloent-lo a ell)."""

    serializer_class = CompanyCentreSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def _get_my_group_ids(self):
        return set(
            Membresia.objects.filter(
                usuari=self.request.user,
                estat=Membresia.Estat.ACTIU,
                grup__actiu=True,
            ).values_list('grup_id', flat=True)
        )

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['shared_group_ids'] = self._get_my_group_ids()
        return ctx

    def get_queryset(self):
        my_group_ids = self._get_my_group_ids()
        if not my_group_ids:
            return Usuari.objects.none()
        return (
            Usuari.objects.filter(
                is_active=True,
                membresies__grup_id__in=my_group_ids,
                membresies__estat=Membresia.Estat.ACTIU,
            )
            .exclude(pk=self.request.user.pk)
            .distinct()
            .order_by('first_name', 'last_name', 'username')
        )


class SortidesListView(generics.ListAPIView):
    serializer_class = SortidaSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        qs = (
            Sortida.objects.select_related('grup', 'ruta')
            .filter(
                grup__actiu=True,
                grup__membresies__usuari=self.request.user,
                grup__membresies__estat=Membresia.Estat.ACTIU,
            )
            .distinct()
        )

        estat_param = self.request.query_params.get('estat')
        if estat_param:
            estats = [e.strip() for e in estat_param.split(',') if e.strip()]
            if estats:
                qs = qs.filter(estat__in=estats)

        grup_param = self.request.query_params.get('grup')
        if grup_param and grup_param.isdigit():
            qs = qs.filter(grup_id=int(grup_param))

        return qs.order_by('data_sortida', 'hora_inici')


class SortidaDetailView(generics.RetrieveAPIView):
    serializer_class = SortidaDetallSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        return (
            Sortida.objects.select_related('grup', 'ruta')
            .filter(
                grup__actiu=True,
                grup__membresies__usuari=self.request.user,
                grup__membresies__estat=Membresia.Estat.ACTIU,
            )
            .distinct()
        )


def _get_sortida_for_user(user, sortida_id):
    return get_object_or_404(
        Sortida.objects.select_related('grup').filter(
            grup__actiu=True,
            grup__membresies__usuari=user,
            grup__membresies__estat=Membresia.Estat.ACTIU,
        ).distinct(),
        pk=sortida_id,
    )


class SortidaPuntsBatchView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, pk):
        sortida = _get_sortida_for_user(request.user, pk)
        serializer = PuntsBatchInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        track, _ = Track.objects.get_or_create(
            usuari=request.user,
            sortida=sortida,
            defaults={'estat': Track.Estat.EN_CURS},
        )
        rebuts = serializer.create_points_for_track(track)

        return Response(
            {
                'track_id': track.pk,
                'rebuts': rebuts,
                'total_punts': track.punts.count(),
                'estat': track.estat,
                'ultima_actualitzacio': track.ultima_actualitzacio,
            },
            status=status.HTTP_200_OK,
        )


class SortidaTrackEstatView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def patch(self, request, pk):
        sortida = _get_sortida_for_user(request.user, pk)
        track, _ = Track.objects.get_or_create(
            usuari=request.user,
            sortida=sortida,
            defaults={'estat': Track.Estat.EN_CURS},
        )
        serializer = TrackEstatSerializer(track, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class SortidaCompanysLatestView(APIView):
    """Retorna l'última posició coneguda (i avatar) de cada participant d'una sortida."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, pk):
        sortida = _get_sortida_for_user(request.user, pk)
        tracks = (
            Track.objects.select_related('usuari')
            .filter(sortida=sortida, ultim_punt__isnull=False)
            .order_by('-ultima_actualitzacio')
        )

        result = []
        for track in tracks:
            if not track.usuari.pot_veure_ubicacio(request.user):
                continue
            pt = track.ultim_punt
            avatar_url = (
                request.build_absolute_uri(track.usuari.avatar.url)
                if track.usuari.avatar
                else None
            )
            result.append(
                {
                    'track_id': track.pk,
                    'usuari_id': track.usuari_id,
                    'username': track.usuari.username,
                    'nom_complet': track.usuari.get_full_name() or track.usuari.username,
                    'avatar': avatar_url,
                    'estat': track.estat,
                    'lat': pt.y,
                    'lon': pt.x,
                    'ele': round(pt.z, 1) if pt.hasz else None,
                    'timestamp': (
                        track.ultima_actualitzacio.isoformat()
                        if track.ultima_actualitzacio
                        else None
                    ),
                }
            )
        return Response(result, status=status.HTTP_200_OK)

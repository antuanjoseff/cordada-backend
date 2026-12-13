from django.utils.translation import gettext_lazy as _
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import GrupExcursionista, Membresia, Sortida
from .serializers import (
    GrupMembresiaSerializer,
    LoginTokenObtainPairSerializer,
    LogoutSerializer,
    RegistreSerializer,
    SortidaDetallSerializer,
    SortidaSerializer,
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
                'usuari': UsuariSerializer(usuari).data,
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

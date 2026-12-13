from django.utils.translation import gettext_lazy as _
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .serializers import (
    LoginTokenObtainPairSerializer,
    LogoutSerializer,
    RegistreSerializer,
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

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken, TokenError

from .models import GrupExcursionista, Membresia, Ruta, Sortida

Usuari = get_user_model()


class UsuariSerializer(serializers.ModelSerializer):
    class Meta:
        model = Usuari
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'telefon',
            'contacte_emergencia',
            'idioma',
        )
        read_only_fields = ('id', 'username')


class RegistreSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
        style={'input_type': 'password'},
    )
    email = serializers.EmailField(required=True)

    class Meta:
        model = Usuari
        fields = (
            'username',
            'email',
            'password',
            'first_name',
            'last_name',
            'telefon',
            'contacte_emergencia',
            'idioma',
        )

    def validate_email(self, value):
        normalized = value.strip().lower()
        if Usuari.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError(
                _('Ja existeix un usuari amb aquest correu electrònic.')
            )
        return normalized

    def create(self, validated_data):
        password = validated_data.pop('password')
        usuari = Usuari(**validated_data)
        usuari.set_password(password)
        usuari.save()
        return usuari


class LoginTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        identifier = attrs.get(self.username_field, '')
        if identifier and '@' in identifier:
            user = Usuari.objects.filter(email__iexact=identifier).first()
            if user:
                attrs[self.username_field] = user.username

        data = super().validate(attrs)
        data['usuari'] = UsuariSerializer(self.user).data
        return data


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=True)

    def validate_refresh(self, value):
        try:
            self.token = RefreshToken(value)
        except TokenError:
            raise serializers.ValidationError(_('El token de refresc no és vàlid o ha caducat.'))
        return value

    def save(self, **kwargs):
        try:
            self.token.blacklist()
        except TokenError:
            raise serializers.ValidationError(
                {'refresh': _('El token de refresc no és vàlid o ja ha estat revocat.')}
            )


class GrupResumSerializer(serializers.ModelSerializer):
    class Meta:
        model = GrupExcursionista
        fields = ('id', 'nom', 'slug')


class GrupMembresiaSerializer(serializers.ModelSerializer):
    rol = serializers.SerializerMethodField()

    class Meta:
        model = GrupExcursionista
        fields = ('id', 'nom', 'slug', 'descripcio', 'rol')

    def get_rol(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        membresia = obj.membresies.filter(
            usuari=request.user,
            estat=Membresia.Estat.ACTIU,
        ).first()
        return membresia.rol if membresia else None


class RutaResumSerializer(serializers.ModelSerializer):
    te_gpx = serializers.SerializerMethodField()
    te_tracat = serializers.SerializerMethodField()

    class Meta:
        model = Ruta
        fields = (
            'id',
            'nom',
            'descripcio',
            'dificultat',
            'distancia_m',
            'desnivell_positiu_m',
            'desnivell_negatiu_m',
            'te_gpx',
            'te_tracat',
        )

    def get_te_gpx(self, obj):
        return bool(obj.fitxer_gpx)

    def get_te_tracat(self, obj):
        return obj.tracat is not None and not obj.tracat.empty


class SortidaSerializer(serializers.ModelSerializer):
    grup = GrupResumSerializer(read_only=True)
    ruta = RutaResumSerializer(read_only=True)
    titol_efectiu = serializers.SerializerMethodField()

    class Meta:
        model = Sortida
        fields = (
            'id',
            'titol',
            'titol_efectiu',
            'descripcio',
            'data_sortida',
            'hora_inici',
            'estat',
            'grup',
            'ruta',
        )

    def get_titol_efectiu(self, obj):
        return obj.titol or obj.ruta.nom


class SortidaDetallSerializer(SortidaSerializer):
    tracat_coordenades = serializers.SerializerMethodField()

    class Meta(SortidaSerializer.Meta):
        fields = SortidaSerializer.Meta.fields + ('tracat_coordenades',)

    def get_tracat_coordenades(self, obj):
        tracat = obj.ruta.tracat
        if not tracat or tracat.empty:
            return []
        coords = []
        for linestring in tracat:
            for pt in linestring.coords:
                lon = pt[0]
                lat = pt[1]
                ele = pt[2] if len(pt) > 2 else 0.0
                coords.append([lon, lat, ele])
        return coords

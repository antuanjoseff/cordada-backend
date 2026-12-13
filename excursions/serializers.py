from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from django.contrib.gis.geos import Point
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken, TokenError

from .models import GrupExcursionista, Membresia, PuntTrack, Ruta, Sortida, Track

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


class PuntTrackInputSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90.0, max_value=90.0)
    lon = serializers.FloatField(min_value=-180.0, max_value=180.0)
    ele = serializers.FloatField(required=False, default=0.0)
    timestamp = serializers.DateTimeField()


class PuntsBatchInputSerializer(serializers.Serializer):
    punts = PuntTrackInputSerializer(many=True, allow_empty=False, max_length=500)
    estat = serializers.ChoiceField(
        choices=Track.Estat.choices,
        required=False,
    )

    def create_points_for_track(self, track):
        punts_data = self.validated_data['punts']
        nous_punts = [
            PuntTrack(
                track=track,
                ubicacio=Point(p['lon'], p['lat'], p.get('ele', 0.0), srid=4326),
                timestamp=p['timestamp'],
            )
            for p in punts_data
        ]
        PuntTrack.objects.bulk_create(nous_punts, ignore_conflicts=True)

        mes_recent = max(punts_data, key=lambda p: p['timestamp'])
        update_fields = []
        if (
            track.ultima_actualitzacio is None
            or mes_recent['timestamp'] >= track.ultima_actualitzacio
        ):
            track.ultim_punt = Point(
                mes_recent['lon'],
                mes_recent['lat'],
                mes_recent.get('ele', 0.0),
                srid=4326,
            )
            track.ultima_actualitzacio = mes_recent['timestamp']
            update_fields.extend(['ultim_punt', 'ultima_actualitzacio'])

        nou_estat = self.validated_data.get('estat')
        if nou_estat and track.estat != nou_estat:
            track.estat = nou_estat
            update_fields.append('estat')
            if nou_estat == Track.Estat.FINALITZAT and track.finalitzat_el is None:
                track.finalitzat_el = timezone.now()
                update_fields.append('finalitzat_el')

        if update_fields:
            track.save(update_fields=update_fields)

        return len(punts_data)


class TrackEstatSerializer(serializers.ModelSerializer):
    class Meta:
        model = Track
        fields = ('id', 'sortida', 'estat', 'iniciat_el', 'finalitzat_el', 'ultima_actualitzacio')
        read_only_fields = ('id', 'sortida', 'iniciat_el', 'finalitzat_el', 'ultima_actualitzacio')

    def update(self, instance, validated_data):
        nou_estat = validated_data.get('estat', instance.estat)
        instance.estat = nou_estat
        if nou_estat == Track.Estat.FINALITZAT and instance.finalitzat_el is None:
            instance.finalitzat_el = timezone.now()
        elif nou_estat in (Track.Estat.EN_CURS, Track.Estat.PAUSAT):
            instance.finalitzat_el = None
        instance.save(update_fields=['estat', 'finalitzat_el'])
        return instance

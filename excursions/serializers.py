from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken, TokenError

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

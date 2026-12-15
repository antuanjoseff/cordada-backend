from django.contrib.auth.models import AbstractUser
from django.contrib.gis.db import models
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


class Usuari(AbstractUser):
    class Idioma(models.TextChoices):
        CA = 'ca', _('Català')
        ES = 'es', _('Espanyol')

    class ShareLocationPermission(models.TextChoices):
        NINGU = 'ningu', _('Ningú')
        CENTRE = 'centre', _('El meu centre excursionista')
        SELECCIONATS = 'seleccionats', _('Usuaris individuals del meu centre')
        TOTS = 'tots', _('Tots els usuaris')

    telefon = models.CharField(_('telèfon'), max_length=30, blank=True)
    contacte_emergencia = models.CharField(
        _('contacte d\'emergència'),
        max_length=150,
        blank=True,
    )
    idioma = models.CharField(
        _('idioma'),
        max_length=2,
        choices=Idioma.choices,
        default=Idioma.CA,
    )
    avatar = models.ImageField(
        _('foto de perfil'),
        upload_to='avatars/',
        null=True,
        blank=True,
    )
    share_location_permission = models.CharField(
        _('qui pot veure la meva posició'),
        max_length=20,
        choices=ShareLocationPermission.choices,
        default=ShareLocationPermission.CENTRE,
    )
    ubicacio_usuaris_permesos = models.ManyToManyField(
        'self',
        symmetrical=False,
        blank=True,
        related_name='comparteixen_ubicacio_amb_mi',
        verbose_name=_('usuaris autoritzats a veure la posició'),
    )

    class Meta:
        verbose_name = _('usuari')
        verbose_name_plural = _('usuaris')

    def pot_veure_ubicacio(self, viewer) -> bool:
        """Comprova si `viewer` té permís per veure la ubicació d'aquest usuari."""
        if not viewer or not viewer.is_authenticated:
            return False
        if viewer.pk == self.pk:
            return True
        if self.share_location_permission == self.ShareLocationPermission.NINGU:
            return False
        if self.share_location_permission == self.ShareLocationPermission.TOTS:
            return True
        if self.share_location_permission == self.ShareLocationPermission.SELECCIONATS:
            return self.ubicacio_usuaris_permesos.filter(pk=viewer.pk).exists()
        # CENTRE: han de compartir almenys un grup excursionista actiu
        viewer_group_ids = Membresia.objects.filter(
            usuari_id=viewer.pk,
            estat=Membresia.Estat.ACTIU,
            grup__actiu=True,
        ).values_list('grup_id', flat=True)
        return Membresia.objects.filter(
            usuari_id=self.pk,
            estat=Membresia.Estat.ACTIU,
            grup_id__in=viewer_group_ids,
        ).exists()

    def __str__(self):
        return self.get_full_name() or self.username


class GrupExcursionista(models.Model):
    nom = models.CharField(_('nom'), max_length=150, unique=True)
    slug = models.SlugField(_('slug'), max_length=160, unique=True, blank=True)
    descripcio = models.TextField(_('descripció'), blank=True)
    membres = models.ManyToManyField(
        Usuari,
        through='Membresia',
        related_name='grups_excursionistes',
        verbose_name=_('membres'),
    )
    actiu = models.BooleanField(_('actiu'), default=True)
    creat_el = models.DateTimeField(_('creat el'), auto_now_add=True)

    class Meta:
        verbose_name = _('grup excursionista')
        verbose_name_plural = _('grups excursionistes')
        ordering = ['nom']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nom)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom


class Membresia(models.Model):
    class Rol(models.TextChoices):
        ADMIN = 'admin', _('Administrador')
        GUIA = 'guia', _('Guia')
        MEMBRE = 'membre', _('Membre')

    class Estat(models.TextChoices):
        PENDENT = 'pendent', _('Pendent')
        ACTIU = 'actiu', _('Actiu')
        REBUTJAT = 'rebutjat', _('Rebutjat')

    usuari = models.ForeignKey(
        Usuari,
        on_delete=models.CASCADE,
        related_name='membresies',
        verbose_name=_('usuari'),
    )
    grup = models.ForeignKey(
        GrupExcursionista,
        on_delete=models.CASCADE,
        related_name='membresies',
        verbose_name=_('grup excursionista'),
    )
    rol = models.CharField(
        _('rol'),
        max_length=20,
        choices=Rol.choices,
        default=Rol.MEMBRE,
    )
    estat = models.CharField(
        _('estat'),
        max_length=20,
        choices=Estat.choices,
        default=Estat.PENDENT,
    )
    data_alta = models.DateTimeField(_('data d\'alta'), auto_now_add=True)

    class Meta:
        verbose_name = _('membresia')
        verbose_name_plural = _('membresies')
        constraints = [
            models.UniqueConstraint(
                fields=['usuari', 'grup'],
                name='unique_usuari_grup',
            ),
        ]

    def __str__(self):
        return f'{self.usuari} — {self.grup} ({self.get_rol_display()})'


class Ruta(models.Model):
    class Dificultat(models.TextChoices):
        FACIL = 'facil', _('Fàcil')
        MODERADA = 'moderada', _('Moderada')
        DIFICIL = 'dificil', _('Difícil')
        MOLT_DIFICIL = 'molt_dificil', _('Molt difícil')

    grup = models.ForeignKey(
        GrupExcursionista,
        on_delete=models.CASCADE,
        related_name='rutes',
        verbose_name=_('grup excursionista'),
    )
    nom = models.CharField(_('nom'), max_length=200)
    descripcio = models.TextField(_('descripció'), blank=True)
    dificultat = models.CharField(
        _('dificultat'),
        max_length=20,
        choices=Dificultat.choices,
        default=Dificultat.MODERADA,
    )
    fitxer_gpx = models.FileField(
        _('fitxer GPX'),
        upload_to='gpx/rutes/',
        validators=[FileExtensionValidator(allowed_extensions=['gpx'])],
        null=True,
        blank=True,
    )
    tracat = models.MultiLineStringField(
        _('traçat'),
        dim=3,
        srid=4326,
        null=True,
        blank=True,
    )
    distancia_m = models.PositiveIntegerField(
        _('distància (m)'),
        null=True,
        blank=True,
    )
    desnivell_positiu_m = models.PositiveIntegerField(
        _('desnivell positiu (m)'),
        null=True,
        blank=True,
    )
    desnivell_negatiu_m = models.PositiveIntegerField(
        _('desnivell negatiu (m)'),
        null=True,
        blank=True,
    )
    creat_per = models.ForeignKey(
        Usuari,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rutes_creades',
        verbose_name=_('creat per'),
    )
    activa = models.BooleanField(_('activa'), default=True)
    creat_el = models.DateTimeField(_('creat el'), auto_now_add=True)
    actualitzat_el = models.DateTimeField(_('actualitzat el'), auto_now=True)

    class Meta:
        verbose_name = _('ruta')
        verbose_name_plural = _('rutes')
        ordering = ['-creat_el']

    def __str__(self):
        return f'{self.nom} ({self.grup})'


class Sortida(models.Model):
    class Estat(models.TextChoices):
        PLANIFICADA = 'planificada', _('Planificada')
        EN_CURS = 'en_curs', _('En curs')
        FINALITZADA = 'finalitzada', _('Finalitzada')
        CANCEL_LADA = 'cancel_lada', _('Cancel·lada')

    ruta = models.ForeignKey(
        Ruta,
        on_delete=models.PROTECT,
        related_name='sortides',
        verbose_name=_('ruta'),
    )
    grup = models.ForeignKey(
        GrupExcursionista,
        on_delete=models.CASCADE,
        related_name='sortides',
        verbose_name=_('grup excursionista'),
    )
    titol = models.CharField(_('títol'), max_length=200, blank=True)
    descripcio = models.TextField(_('descripció'), blank=True)
    data_sortida = models.DateField(_('data de la sortida'))
    hora_inici = models.TimeField(_('hora d\'inici'), null=True, blank=True)
    estat = models.CharField(
        _('estat'),
        max_length=20,
        choices=Estat.choices,
        default=Estat.PLANIFICADA,
    )
    creat_per = models.ForeignKey(
        Usuari,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sortides_creades',
        verbose_name=_('creat per'),
    )
    creat_el = models.DateTimeField(_('creat el'), auto_now_add=True)

    class Meta:
        verbose_name = _('sortida')
        verbose_name_plural = _('sortides')
        ordering = ['-data_sortida', '-hora_inici']
        indexes = [
            models.Index(fields=['grup', 'data_sortida'], name='idx_sortida_grup_data'),
        ]

    def clean(self):
        super().clean()
        if self.ruta_id and self.grup_id and self.ruta.grup_id != self.grup_id:
            raise ValidationError(
                {'grup': _('El grup de la sortida ha de coincidir amb el grup de la ruta.')}
            )

    def save(self, *args, **kwargs):
        if self.ruta_id and not self.grup_id:
            self.grup_id = self.ruta.grup_id
        super().save(*args, **kwargs)

    def __str__(self):
        nom = self.titol or self.ruta.nom
        return f'{nom} ({self.data_sortida})'


class Track(models.Model):
    class Estat(models.TextChoices):
        EN_CURS = 'en_curs', _('En curs')
        PAUSAT = 'pausat', _('Pausat')
        FINALITZAT = 'finalitzat', _('Finalitzat')
        EMERGENCIA = 'emergencia', _('Emergència')

    usuari = models.ForeignKey(
        Usuari,
        on_delete=models.CASCADE,
        related_name='tracks',
        verbose_name=_('usuari'),
    )
    sortida = models.ForeignKey(
        Sortida,
        on_delete=models.CASCADE,
        related_name='tracks',
        verbose_name=_('sortida'),
    )
    estat = models.CharField(
        _('estat'),
        max_length=20,
        choices=Estat.choices,
        default=Estat.EN_CURS,
    )
    iniciat_el = models.DateTimeField(_('iniciat el'), auto_now_add=True)
    finalitzat_el = models.DateTimeField(_('finalitzat el'), null=True, blank=True)
    ultim_punt = models.PointField(
        _('últim punt'),
        dim=3,
        srid=4326,
        null=True,
        blank=True,
    )
    ultima_actualitzacio = models.DateTimeField(
        _('última actualització'),
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _('track')
        verbose_name_plural = _('tracks')
        ordering = ['-iniciat_el']
        constraints = [
            models.UniqueConstraint(
                fields=['usuari', 'sortida'],
                name='unique_track_usuari_sortida',
            ),
        ]

    @property
    def grup(self):
        return self.sortida.grup

    def clean(self):
        super().clean()
        if self.usuari_id and self.sortida_id:
            es_membre = Membresia.objects.filter(
                usuari_id=self.usuari_id,
                grup_id=self.sortida.grup_id,
                estat=Membresia.Estat.ACTIU,
            ).exists()
            if not es_membre:
                raise ValidationError(
                    {'usuari': _('L\'usuari ha de ser membre actiu del grup de la sortida.')}
                )

    def __str__(self):
        return f'{self.usuari} — {self.sortida}'


class PuntTrack(models.Model):
    track = models.ForeignKey(
        Track,
        on_delete=models.CASCADE,
        related_name='punts',
        verbose_name=_('track'),
    )
    ubicacio = models.PointField(_('ubicació'), dim=3, srid=4326)
    timestamp = models.DateTimeField(_('marca temporal'))
    rebut_el = models.DateTimeField(_('rebut el'), auto_now_add=True)

    class Meta:
        verbose_name = _('punt del track')
        verbose_name_plural = _('punts del track')
        ordering = ['timestamp']
        constraints = [
            models.UniqueConstraint(
                fields=['track', 'timestamp'],
                name='unique_punt_track_timestamp',
            ),
        ]
        indexes = [
            models.Index(
                fields=['track', 'timestamp'],
                name='idx_punt_track_timestamp',
            ),
        ]

    @property
    def lat(self):
        return self.ubicacio.y if self.ubicacio else None

    @property
    def lon(self):
        return self.ubicacio.x if self.ubicacio else None

    @property
    def ele(self):
        return self.ubicacio.z if self.ubicacio else None

    def __str__(self):
        return f'{self.track_id} @ {self.timestamp.isoformat()}'

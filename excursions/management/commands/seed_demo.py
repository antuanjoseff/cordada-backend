from datetime import date, time
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand

from excursions.gpx import parse_gpx
from excursions.models import GrupExcursionista, Membresia, Ruta, Sortida

Usuari = get_user_model()


class Command(BaseCommand):
    help = 'Crea dades de prova: 2 grups excursionistes, usuaris (password=username), rutes GPX i sortides.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--gpx-dir',
            default='/home/toni/Downloads',
            help='Directori on buscar els arxius .gpx per importar.',
        )

    def handle(self, *args, **options):
        gpx_dir = Path(options['gpx_dir'])

        # 1. Grups excursionistes
        ge_gavarres, _ = GrupExcursionista.objects.get_or_create(
            nom='Grup Excursionista de les Gavarres',
            defaults={
                'descripcio': 'Sortides de senderisme i muntanya per les Gavarres i el Gironès.',
                'actiu': True,
            },
        )
        ge_emporda, _ = GrupExcursionista.objects.get_or_create(
            nom="Colla Muntanyenca de l'Empordà",
            defaults={
                'descripcio': "Rutes costaneres i de muntanya pel Montgrí, l'Empordà i el Pirineu.",
                'actiu': True,
            },
        )

        # 2. Usuaris (password == username)
        users_spec = [
            ('marc', 'Marc', 'Soler', 'marc@cordada.cat', '+34600100101', 'ca'),
            ('laia', 'Laia', 'Vidal', 'laia@cordada.cat', '+34600100102', 'ca'),
            ('pau', 'Pau', 'Casals', 'pau@cordada.cat', '+34600100103', 'ca'),
            ('anna', 'Anna', 'Ferrer', 'anna@cordada.cat', '+34600100104', 'es'),
            ('oriol', 'Oriol', 'Puig', 'oriol@cordada.cat', '+34600100105', 'ca'),
        ]
        users = {}
        for username, first_name, last_name, email, telefon, idioma in users_spec:
            user, created = Usuari.objects.get_or_create(
                username=username,
                defaults={
                    'first_name': first_name,
                    'last_name': last_name,
                    'email': email,
                    'telefon': telefon,
                    'idioma': idioma,
                },
            )
            user.set_password(username)
            user.save()
            users[username] = user

        # 3. Membresies (alguns usuaris pertanyen als 2 grups)
        memberships_spec = [
            (users['marc'], ge_gavarres, Membresia.Rol.ADMIN),
            (users['laia'], ge_gavarres, Membresia.Rol.GUIA),
            (users['pau'], ge_gavarres, Membresia.Rol.MEMBRE),
            (users['anna'], ge_emporda, Membresia.Rol.ADMIN),
            (users['oriol'], ge_emporda, Membresia.Rol.GUIA),
            (users['marc'], ge_emporda, Membresia.Rol.MEMBRE),
            (users['pau'], ge_emporda, Membresia.Rol.MEMBRE),
        ]
        for usuari, grup, rol in memberships_spec:
            Membresia.objects.update_or_create(
                usuari=usuari,
                grup=grup,
                defaults={
                    'rol': rol,
                    'estat': Membresia.Estat.ACTIU,
                },
            )

        # 4. Rutes amb arxius GPX
        routes_spec = [
            (
                ge_gavarres,
                'Girona - Els Àngels',
                'Pujada clàssica al santuari dels Àngels des de Girona.',
                Ruta.Dificultat.MODERADA,
                users['marc'],
                'Girona_-_Els_Àngels.gpx',
            ),
            (
                ge_gavarres,
                'Girona - Montigalar - Madremanya - Els Àngels',
                'Ruta circular completa per les Gavarres passant per Montigalar i Madremanya.',
                Ruta.Dificultat.DIFICIL,
                users['laia'],
                'Girona_-_Montigalar_-_Madremanya_-_Els_Àngels_-_Girona.gpx',
            ),
            (
                ge_emporda,
                'Illes Medes i Montgrí',
                'Recorregut panoràmic per la zona de les Medes i el massís del Montgrí.',
                Ruta.Dificultat.FACIL,
                users['anna'],
                'Medes-2026-09-24.gpx',
            ),
        ]

        routes = {}
        for grup, nom, descripcio, dificultat, creat_per, gpx_filename in routes_spec:
            ruta, _ = Ruta.objects.get_or_create(
                grup=grup,
                nom=nom,
                defaults={
                    'descripcio': descripcio,
                    'dificultat': dificultat,
                    'creat_per': creat_per,
                    'activa': True,
                },
            )
            gpx_path = gpx_dir / gpx_filename
            if gpx_path.exists():
                parsed = parse_gpx(gpx_path)
                ruta.tracat = parsed.tracat
                ruta.distancia_m = parsed.distancia_m
                ruta.desnivell_positiu_m = parsed.desnivell_positiu_m
                ruta.desnivell_negatiu_m = parsed.desnivell_negatiu_m
                if not ruta.fitxer_gpx:
                    with gpx_path.open('rb') as f:
                        ruta.fitxer_gpx.save(gpx_filename, File(f), save=False)
                ruta.save()
                self.stdout.write(
                    self.style.SUCCESS(
                        f'Ruta importada: {ruta.nom} ({ruta.distancia_m} m, +{ruta.desnivell_positiu_m} m)'
                    )
                )
            else:
                self.stdout.write(self.style.WARNING(f'GPX no trobat: {gpx_path}'))
            routes[nom] = ruta

        # 5. Sortides planificades
        sortides_spec = [
            (
                routes['Girona - Els Àngels'],
                ge_gavarres,
                'Matinal als Àngels',
                date(2026, 12, 20),
                time(8, 30),
                Sortida.Estat.PLANIFICADA,
                users['marc'],
            ),
            (
                routes['Girona - Els Àngels'],
                ge_gavarres,
                'Repetició Els Àngels - Gener',
                date(2027, 1, 17),
                time(8, 30),
                Sortida.Estat.PLANIFICADA,
                users['laia'],
            ),
            (
                routes['Girona - Montigalar - Madremanya - Els Àngels'],
                ge_gavarres,
                'Circular Gavarres completa',
                date(2026, 12, 27),
                time(8, 0),
                Sortida.Estat.PLANIFICADA,
                users['laia'],
            ),
            (
                routes['Illes Medes i Montgrí'],
                ge_emporda,
                'Sortida de Nadal al Montgrí',
                date(2026, 12, 21),
                time(9, 0),
                Sortida.Estat.PLANIFICADA,
                users['anna'],
            ),
        ]
        for ruta, grup, titol, data_sortida, hora_inici, estat, creat_per in sortides_spec:
            Sortida.objects.get_or_create(
                ruta=ruta,
                grup=grup,
                data_sortida=data_sortida,
                defaults={
                    'titol': titol,
                    'hora_inici': hora_inici,
                    'estat': estat,
                    'creat_per': creat_per,
                },
            )

        self.stdout.write(self.style.SUCCESS('Dades de prova carregades correctament!'))

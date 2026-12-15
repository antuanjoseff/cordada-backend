from datetime import date
from io import BytesIO
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, MultiLineString
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from .models import GrupExcursionista, Membresia, PuntTrack, Ruta, Sortida, Track

Usuari = get_user_model()


class AuthTokenTests(APITestCase):
    def setUp(self):
        self.register_url = reverse('excursions:auth-register')
        self.login_url = reverse('excursions:auth-login')
        self.refresh_url = reverse('excursions:auth-refresh')
        self.logout_url = reverse('excursions:auth-logout')
        self.me_url = reverse('excursions:auth-me')

    def test_register_returns_tokens_and_user(self):
        payload = {
            'username': 'muntanyenc',
            'email': 'muntanyenc@example.com',
            'password': 'SuperSecurePassword123!',
            'first_name': 'Marc',
            'idioma': 'ca',
        }
        response = self.client.post(self.register_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['usuari']['username'], 'muntanyenc')
        self.assertEqual(response.data['usuari']['email'], 'muntanyenc@example.com')

    def test_login_with_username_and_email(self):
        Usuari.objects.create_user(
            username='anna',
            email='anna@example.com',
            password='SuperSecurePassword123!',
        )

        res_username = self.client.post(
            self.login_url,
            {'username': 'anna', 'password': 'SuperSecurePassword123!'},
            format='json',
        )
        self.assertEqual(res_username.status_code, status.HTTP_200_OK)
        self.assertIn('access', res_username.data)

        res_email = self.client.post(
            self.login_url,
            {'username': 'ANNA@example.com', 'password': 'SuperSecurePassword123!'},
            format='json',
        )
        self.assertEqual(res_email.status_code, status.HTTP_200_OK)
        self.assertEqual(res_email.data['usuari']['username'], 'anna')

    def test_me_requires_auth_and_allows_update(self):
        unauth = self.client.get(self.me_url)
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        res = self.client.post(
            self.register_url,
            {
                'username': 'laia',
                'email': 'laia@example.com',
                'password': 'SuperSecurePassword123!',
            },
            format='json',
        )
        access = res.data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')

        me_res = self.client.get(self.me_url)
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['username'], 'laia')

        patch_res = self.client.patch(
            self.me_url,
            {'telefon': '+34600111222', 'idioma': 'es'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['telefon'], '+34600111222')
        self.assertEqual(patch_res.data['idioma'], 'es')

    def test_refresh_and_logout_blacklist(self):
        res = self.client.post(
            self.register_url,
            {
                'username': 'pau',
                'email': 'pau@example.com',
                'password': 'SuperSecurePassword123!',
            },
            format='json',
        )
        access = res.data['access']
        refresh = res.data['refresh']

        refresh_res = self.client.post(self.refresh_url, {'refresh': refresh}, format='json')
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        new_refresh = refresh_res.data['refresh']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        logout_res = self.client.post(self.logout_url, {'refresh': new_refresh}, format='json')
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        reuse_res = self.client.post(self.refresh_url, {'refresh': new_refresh}, format='json')
        self.assertEqual(reuse_res.status_code, status.HTTP_401_UNAUTHORIZED)


class AdminMapTests(APITestCase):
    def setUp(self):
        self.admin_user = Usuari.objects.create_superuser(
            username='admin_test',
            email='admin_test@example.com',
            password='admin_test',
        )
        self.client.force_login(self.admin_user)
        self.grup = GrupExcursionista.objects.create(nom='Grup Prova Mapa')
        self.ruta = Ruta.objects.create(
            grup=self.grup,
            nom='Ruta Els Àngels Test',
            tracat=MultiLineString(
                LineString([(2.8214, 41.9794, 70.0), (2.8830, 41.9850, 480.0)], srid=4326),
                srid=4326,
            ),
            distancia_m=12500,
            desnivell_positiu_m=410,
        )
        self.sortida = Sortida.objects.create(
            ruta=self.ruta,
            grup=self.grup,
            titol='Sortida Test',
            data_sortida=date(2026, 12, 25),
            estat=Sortida.Estat.PLANIFICADA,
        )

    def test_admin_routes_map_view(self):
        url = reverse('admin:excursions_ruta_mapa')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, 'cordada-routes-map')
        self.assertContains(response, 'cordada-rutes-data')
        features = response.context['rutes_geojson']['features']
        self.assertEqual(len(features), 1)
        self.assertEqual(features[0]['properties']['nom'], 'Ruta Els Àngels Test')

        filtered = self.client.get(f'{url}?planificades=1&grup={self.grup.pk}')
        self.assertEqual(filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(len(filtered.context['rutes_geojson']['features']), 1)

    def test_admin_ruta_and_sortida_change_pages_include_map_preview(self):
        ruta_url = reverse('admin:excursions_ruta_change', args=[self.ruta.pk])
        ruta_res = self.client.get(ruta_url)
        self.assertEqual(ruta_res.status_code, status.HTTP_200_OK)
        self.assertContains(ruta_res, f'ruta-map-{self.ruta.pk}')

        sortida_url = reverse('admin:excursions_sortida_change', args=[self.sortida.pk])
        sortida_res = self.client.get(sortida_url)
        self.assertEqual(sortida_res.status_code, status.HTTP_200_OK)
        self.assertContains(sortida_res, f'sortida-map-{self.sortida.pk}')


class SortidesApiTests(APITestCase):
    def setUp(self):
        self.pau = Usuari.objects.create_user(
            username='pau_test',
            email='pau_test@example.com',
            password='pau_password',
        )
        self.grup_a = GrupExcursionista.objects.create(nom='Centre Excursionista A')
        self.grup_b = GrupExcursionista.objects.create(nom='Centre Excursionista B')
        Membresia.objects.create(
            usuari=self.pau,
            grup=self.grup_a,
            rol=Membresia.Rol.MEMBRE,
            estat=Membresia.Estat.ACTIU,
        )
        Membresia.objects.create(
            usuari=self.pau,
            grup=self.grup_b,
            rol=Membresia.Rol.MEMBRE,
            estat=Membresia.Estat.PENDENT,
        )
        self.ruta_a = Ruta.objects.create(
            grup=self.grup_a,
            nom='Puigmal',
            dificultat=Ruta.Dificultat.DIFICIL,
            distancia_m=14200,
            desnivell_positiu_m=1100,
            tracat=MultiLineString(
                LineString([(2.11, 42.38, 1900.0), (2.116, 42.383, 2910.0)], srid=4326),
                srid=4326,
            ),
        )
        self.ruta_b = Ruta.objects.create(
            grup=self.grup_b,
            nom='Pedraforca',
            dificultat=Ruta.Dificultat.MOLT_DIFICIL,
        )
        self.sortida_a = Sortida.objects.create(
            ruta=self.ruta_a,
            grup=self.grup_a,
            titol='Pujada al Puigmal',
            data_sortida=date(2026, 12, 20),
            estat=Sortida.Estat.PLANIFICADA,
        )
        self.sortida_b = Sortida.objects.create(
            ruta=self.ruta_b,
            grup=self.grup_b,
            titol='Volta al Pedraforca',
            data_sortida=date(2026, 12, 21),
            estat=Sortida.Estat.PLANIFICADA,
        )

    def test_sortides_scoped_to_active_memberships(self):
        url = reverse('excursions:sortides-list')
        self.assertEqual(self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(user=self.pau)
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]['id'], self.sortida_a.pk)
        self.assertEqual(res.data[0]['ruta']['nom'], 'Puigmal')
        self.assertEqual(res.data[0]['grup']['nom'], 'Centre Excursionista A')

        grups_res = self.client.get(reverse('excursions:grups-list'))
        self.assertEqual(grups_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(grups_res.data), 1)
        self.assertEqual(grups_res.data[0]['rol'], 'membre')

    def test_sortida_detail_returns_coordinates_and_blocks_other_groups(self):
        self.client.force_authenticate(user=self.pau)
        detail_a = self.client.get(
            reverse('excursions:sortides-detail', args=[self.sortida_a.pk])
        )
        self.assertEqual(detail_a.status_code, status.HTTP_200_OK)
        self.assertEqual(len(detail_a.data['tracat_coordenades']), 2)
        self.assertEqual(detail_a.data['tracat_coordenades'][0][2], 1900.0)

        detail_b = self.client.get(
            reverse('excursions:sortides-detail', args=[self.sortida_b.pk])
        )
        self.assertEqual(detail_b.status_code, status.HTTP_404_NOT_FOUND)

    def test_batch_points_ingestion_idempotent_and_updates_track(self):
        self.client.force_authenticate(user=self.pau)
        url = reverse('excursions:sortides-punts', args=[self.sortida_a.pk])

        # Bloc 1
        res1 = self.client.post(
            url,
            {
                'punts': [
                    {
                        'lat': 42.3801,
                        'lon': 2.1101,
                        'ele': 1905.0,
                        'timestamp': '2026-12-20T09:00:00Z',
                    },
                    {
                        'lat': 42.3805,
                        'lon': 2.1105,
                        'ele': 1920.0,
                        'timestamp': '2026-12-20T09:00:30Z',
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data['total_punts'], 2)

        # Reenviament duplicat + punt nou (idempotència)
        res2 = self.client.post(
            url,
            {
                'punts': [
                    {
                        'lat': 42.3805,
                        'lon': 2.1105,
                        'ele': 1920.0,
                        'timestamp': '2026-12-20T09:00:30Z',
                    },
                    {
                        'lat': 42.3810,
                        'lon': 2.1110,
                        'ele': 1950.0,
                        'timestamp': '2026-12-20T09:01:00Z',
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data['total_punts'], 3)

        track = Track.objects.get(usuari=self.pau, sortida=self.sortida_a)
        self.assertEqual(PuntTrack.objects.filter(track=track).count(), 3)
        self.assertAlmostEqual(track.ultim_punt.y, 42.3810, places=4)
        self.assertAlmostEqual(track.ultim_punt.z, 1950.0, places=1)

        # Actualitzar estat del track a finalitzat
        status_url = reverse('excursions:sortides-track', args=[self.sortida_a.pk])
        patch_res = self.client.patch(
            status_url,
            {'estat': Track.Estat.FINALITZAT},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        track.refresh_from_db()
        self.assertEqual(track.estat, Track.Estat.FINALITZAT)
        self.assertIsNotNone(track.finalitzat_el)

        # Usuari sense membresia activa al grup B no pot enviar punts
        url_b = reverse('excursions:sortides-punts', args=[self.sortida_b.pk])
        denied = self.client.post(
            url_b,
            {
                'punts': [
                    {
                        'lat': 42.2,
                        'lon': 1.7,
                        'ele': 1500.0,
                        'timestamp': '2026-12-21T09:00:00Z',
                    },
                ],
            },
            format='json',
        )
        self.assertEqual(denied.status_code, status.HTTP_404_NOT_FOUND)

    def test_avatar_upload_and_companys_latest_positions(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_authenticate(user=self.pau)

                # Generem una imatge PNG de 800x800 per provar el redimensionat a 512x512 JPEG
                buf = BytesIO()
                Image.new('RGB', (800, 800), color=(106, 27, 154)).save(buf, format='PNG')
                buf.seek(0)
                upload = SimpleUploadedFile('foto.png', buf.read(), content_type='image/png')

                me_res = self.client.patch(
                    reverse('excursions:auth-me'),
                    {'avatar': upload},
                    format='multipart',
                )
                self.assertEqual(me_res.status_code, status.HTTP_200_OK)
                self.assertIsNotNone(me_res.data['avatar'])
                self.assertIn('/media/avatars/', me_res.data['avatar'])

                self.pau.refresh_from_db()
                with Image.open(self.pau.avatar.path) as saved_img:
                    self.assertLessEqual(saved_img.width, 512)
                    self.assertLessEqual(saved_img.height, 512)

                # Enviem un punt a la sortida A i comprovem /companys/
                self.client.post(
                    reverse('excursions:sortides-punts', args=[self.sortida_a.pk]),
                    {
                        'punts': [
                            {
                                'lat': 42.3801,
                                'lon': 2.1101,
                                'ele': 1905.0,
                                'timestamp': '2026-12-20T09:00:00Z',
                            },
                        ],
                    },
                    format='json',
                )
                companys_res = self.client.get(
                    reverse('excursions:sortides-companys', args=[self.sortida_a.pk])
                )
                self.assertEqual(companys_res.status_code, status.HTTP_200_OK)
                self.assertEqual(len(companys_res.data), 1)
                self.assertEqual(companys_res.data[0]['username'], 'pau_test')
                self.assertIn('/media/avatars/', companys_res.data[0]['avatar'])

    def test_location_privacy_modes_and_club_members_endpoint(self):
        laia = Usuari.objects.create_user(
            username='laia_club',
            email='laia_club@example.com',
            password='pw',
            first_name='Laia',
            last_name='Puig',
        )
        oriol = Usuari.objects.create_user(
            username='oriol_club',
            email='oriol_club@example.com',
            password='pw',
            first_name='Oriol',
        )
        forani = Usuari.objects.create_user(
            username='forani_b',
            email='forani_b@example.com',
            password='pw',
        )
        Membresia.objects.create(usuari=laia, grup=self.grup_a, estat=Membresia.Estat.ACTIU)
        Membresia.objects.create(usuari=oriol, grup=self.grup_a, estat=Membresia.Estat.ACTIU)
        Membresia.objects.create(usuari=forani, grup=self.grup_b, estat=Membresia.Estat.ACTIU)

        # Pau llista els companys del seu centre (ha de veure laia i oriol, no forani ni a si mateix)
        self.client.force_authenticate(user=self.pau)
        club_res = self.client.get(reverse('excursions:grups-companys'))
        self.assertEqual(club_res.status_code, status.HTTP_200_OK)
        usernames = {u['username'] for u in club_res.data}
        self.assertEqual(usernames, {'laia_club', 'oriol_club'})

        # Pau envia un punt a la sortida A
        self.client.post(
            reverse('excursions:sortides-punts', args=[self.sortida_a.pk]),
            {
                'punts': [
                    {
                        'lat': 42.3801,
                        'lon': 2.1101,
                        'ele': 1905.0,
                        'timestamp': '2026-12-20T09:00:00Z',
                    },
                ],
            },
            format='json',
        )

        # No pot afegir un usuari d'un altre centre a ubicacio_usuaris_permesos
        bad_patch = self.client.patch(
            reverse('excursions:auth-me'),
            {
                'share_location_permission': Usuari.ShareLocationPermission.SELECCIONATS,
                'ubicacio_usuaris_permesos': [forani.pk],
            },
            format='json',
        )
        self.assertEqual(bad_patch.status_code, status.HTTP_400_BAD_REQUEST)

        # Pau configura privacitat SELECCIONATS només amb laia
        ok_patch = self.client.patch(
            reverse('excursions:auth-me'),
            {
                'share_location_permission': Usuari.ShareLocationPermission.SELECCIONATS,
                'ubicacio_usuaris_permesos': [laia.pk],
            },
            format='json',
        )
        self.assertEqual(ok_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(ok_patch.data['ubicacio_usuaris_permesos'], [laia.pk])

        # Laia SÍ que veu en Pau a /companys/
        self.client.force_authenticate(user=laia)
        res_laia = self.client.get(
            reverse('excursions:sortides-companys', args=[self.sortida_a.pk])
        )
        self.assertEqual([u['username'] for u in res_laia.data], ['pau_test'])

        # Oriol NO veu en Pau perquè no és a la llista de seleccionats
        self.client.force_authenticate(user=oriol)
        res_oriol = self.client.get(
            reverse('excursions:sortides-companys', args=[self.sortida_a.pk])
        )
        self.assertEqual(res_oriol.data, [])

        # Si Pau passa a NINGU, tampoc el veu la Laia
        self.client.force_authenticate(user=self.pau)
        self.client.patch(
            reverse('excursions:auth-me'),
            {'share_location_permission': Usuari.ShareLocationPermission.NINGU},
            format='json',
        )
        self.client.force_authenticate(user=laia)
        res_laia_ningu = self.client.get(
            reverse('excursions:sortides-companys', args=[self.sortida_a.pk])
        )
        self.assertEqual(res_laia_ningu.data, [])


class GpxElevationTests(APITestCase):
    def test_noisy_flat_track_filters_gps_jitter(self):
        from .gpx import compute_gain_and_loss

        # Oscil·lacions petites de ±2 m sobre un terreny pla (soroll GPS)
        elevations = [100.0 + (2.0 if i % 2 == 0 else -2.0) for i in range(40)]
        distances = [i * 10.0 for i in range(40)]
        gain, loss = compute_gain_and_loss(elevations, distances)
        self.assertEqual(gain, 0.0)
        self.assertEqual(loss, 0.0)

    def test_real_climb_and_descent_matches_trackio_logic(self):
        from .gpx import compute_gain_and_loss

        # Pujada suau de 100 m a 200 m i baixada a 120 m cada 20 m
        up = [100.0 + i * 5.0 for i in range(21)]
        down = [200.0 - i * 5.0 for i in range(1, 17)]
        elevations = up + down
        distances = [i * 20.0 for i in range(len(elevations))]
        gain, loss = compute_gain_and_loss(elevations, distances)
        self.assertGreater(gain, 85.0)
        self.assertLessEqual(gain, 100.0)
        self.assertGreater(loss, 65.0)
        self.assertLessEqual(loss, 80.0)


class AdminLatestPositionsMapTests(APITestCase):
    def setUp(self):
        from datetime import datetime, timezone
        from django.contrib.gis.geos import Point
        from .models import Membresia, PuntTrack, Track

        self.admin_user = Usuari.objects.create_superuser(
            username='admin_pos',
            email='admin_pos@example.com',
            password='admin_pos',
        )
        self.client.force_login(self.admin_user)

        self.grup = GrupExcursionista.objects.create(nom='Grup Seguiment')
        self.hiker = Usuari.objects.create_user(
            username='excursionista1',
            email='excursionista1@example.com',
            password='excursionista1',
            telefon='+34600999888',
        )
        Membresia.objects.create(
            usuari=self.hiker,
            grup=self.grup,
            rol=Membresia.Rol.MEMBRE,
            estat=Membresia.Estat.ACTIU,
        )
        self.ruta = Ruta.objects.create(
            grup=self.grup,
            nom='Ruta Seguiment',
            tracat=MultiLineString(
                LineString([(2.82, 41.97, 70.0), (2.88, 41.98, 450.0)], srid=4326),
                srid=4326,
            ),
        )
        self.sortida = Sortida.objects.create(
            ruta=self.ruta,
            grup=self.grup,
            titol='Sortida En Directe',
            data_sortida=date(2026, 12, 20),
            estat=Sortida.Estat.EN_CURS,
        )
        self.track = Track.objects.create(
            usuari=self.hiker,
            sortida=self.sortida,
            estat=Track.Estat.EN_CURS,
        )
        PuntTrack.objects.create(
            track=self.track,
            ubicacio=Point(2.83, 41.972, 120.0, srid=4326),
            timestamp=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
        )
        PuntTrack.objects.create(
            track=self.track,
            ubicacio=Point(2.85, 41.976, 250.0, srid=4326),
            timestamp=datetime(2026, 12, 20, 9, 15, tzinfo=timezone.utc),
        )

    def test_latest_positions_map_html_and_json(self):
        url = reverse('admin:excursions_track_mapa_posicions')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertContains(res, 'cordada-positions-map')
        positions = res.context['positions_payload']['positions']
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0]['username'], 'excursionista1')
        self.assertAlmostEqual(positions[0]['lat'], 41.976, places=4)
        self.assertAlmostEqual(positions[0]['lon'], 2.85, places=4)
        self.assertEqual(positions[0]['ele'], 250.0)
        self.assertEqual(len(positions[0]['trail']), 2)

        data_url = reverse('admin:excursions_track_mapa_posicions_data')
        data_res = self.client.get(f'{data_url}?estat=actius&grup={self.grup.pk}')
        self.assertEqual(data_res.status_code, status.HTTP_200_OK)
        body = data_res.json()
        self.assertEqual(len(body['positions']), 1)
        self.assertEqual(len(body['planned_routes']), 1)

        empty_res = self.client.get(f'{data_url}?estat=emergencia')
        self.assertEqual(empty_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(empty_res.json()['positions']), 0)

    def test_track_change_page_includes_trail_and_last_position_map(self):
        change_url = reverse('admin:excursions_track_change', args=[self.track.pk])
        res = self.client.get(change_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertContains(res, f'track-map-{self.track.pk}')
        self.assertContains(res, '41.976')
        self.assertContains(res, '<strong>2</strong> punts gravats')

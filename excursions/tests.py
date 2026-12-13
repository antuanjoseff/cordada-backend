from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, MultiLineString
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import GrupExcursionista, Membresia, Ruta, Sortida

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

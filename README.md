# Cordada Backend

Backend desenvolupat amb **Django**, **GeoDjango (PostgreSQL + PostGIS)** i **Django REST Framework** per a l'aplicació de gestió de grups excursionistes, rutes GPX, sortides planificades i seguiment de tracks en muntanya (amb frontend mòbil en Flutter).

## Funcionalitats principals

- **Grups excursionistes i usuaris**: relació molts-a-molts (`Membresia`) amb rols (`admin`, `guia`, `membre`) i estat d'aprovació (`pendent`, `actiu`, `rebutjat`).
- **Rutes planificades amb GPX 3D**: importació d'arxius `.gpx` a geometries 3D de PostGIS (`MultiLineStringField(dim=3, srid=4326)`) amb càlcul automàtic de distància i desnivells positiu/negatiu.
- **Sortides reutilitzables**: separació entre `Ruta` (traçat històric/reutilitzable d'un grup) i `Sortida` (planificació concreta en una data i hora).
- **Seguiment de tracks offline-first**: cada usuari grava un sol `Track` per sortida (associat exclusivament al grup que ha planificat la ruta) i envia coordenades `(lat, lon, ele, timestamp)` de forma incremental o per lots quan recupera cobertura, amb inserció idempotent i caché de l'`ultim_punt` per facilitar la localització en cas d'emergència.
- **Autenticació per tokens JWT**: pensada per a Flutter amb suport per a llargues estones sense cobertura (`access` de 60 minuts, `refresh` de 30 dies, rotació automàtica i `token_blacklist` en tancar sessió).
- **Admin de Django amb mapes Leaflet**:
  - Mapa global de rutes planificades (`/admin/excursions/ruta/mapa/`) amb filtres per grup i sortides actives.
  - Previsualització del traçat dins les fitxes de `Ruta` i `Sortida`, amb capes **ICGC Topogràfic**, **ICGC Ortofoto**, **OpenTopoMap** i **OpenStreetMap**.
- **Multiidioma d'interfície**: català (`ca`, per defecte) i espanyol (`es`).

## Tecnologies

- **Python 3.14** / **Django 6.1**
- **PostgreSQL + PostGIS** (`psycopg 3`, GDAL/GEOS)
- **Django REST Framework** + **SimpleJWT** + **django-cors-headers**
- **Gunicorn** + **WhiteNoise**
- **Docker** + **Docker Compose** + **Traefik** (HTTPS automàtic amb Let's Encrypt)

## Model de dades (`excursions`)

| Model | Descripció |
|---|---|
| `Usuari` | Model d'usuari personalitzat (`AbstractUser`) amb `telefon`, `contacte_emergencia` i `idioma` (`ca`/`es`). |
| `GrupExcursionista` | Grup excursionista (`nom`, `slug`, `descripcio`, `actiu`) vinculat als usuaris mitjançant `Membresia`. |
| `Membresia` | Pertinença única `(usuari, grup)` amb `rol`, `estat` i `data_alta`. |
| `Ruta` | Traçat reutilitzable d'un grup amb `fitxer_gpx`, `tracat` (PostGIS 3D), `distancia_m`, `desnivell_positiu_m`, `desnivell_negatiu_m` i `dificultat`. |
| `Sortida` | Planificació d'una `Ruta` en una data concreta (`data_sortida`, `hora_inici`, `estat`). |
| `Track` | Recorregut gravat per un usuari en una `Sortida` (restricció única `(usuari, sortida)`), amb `estat`, `ultim_punt` i `ultima_actualitzacio`. |
| `PuntTrack` | Punts GPS 3D (`ubicacio`, `timestamp`, `rebut_el`) amb restricció única i índex `(track, timestamp)` per a pujades per lots idempotents. |

## API d'autenticació (`/api/auth/`)

Tots els endpoints protegits requereixen la capçalera `Authorization: Bearer <access_token>`.

| Mètode | Endpoint | Accés | Descripció |
|---|---|---|---|
| `POST` | `/api/auth/register/` | Públic | Registra un nou usuari i retorna `usuari`, `access` i `refresh`. |
| `POST` | `/api/auth/login/` | Públic | Inicia sessió amb `username` o `email` + `password`; retorna `access`, `refresh` i `usuari`. |
| `POST` | `/api/auth/refresh/` | Públic | Renova el parell de tokens a partir del `refresh` token (amb rotació). |
| `POST` | `/api/auth/logout/` | Autenticat | Revoca el `refresh` token a la `blacklist`. |
| `GET` / `PATCH` | `/api/auth/me/` | Autenticat | Consulta o actualitza el perfil de l'usuari autenticat. |

## Desenvolupament local

### Requisits
- Python 3.14, PostgreSQL amb extensió PostGIS i llibreries del sistema GDAL/GEOS.

### Configuració inicial
1. Crea i activa l'entorn virtual i instal·la dependències:
   ```bash
   python3 -m venv env
   ./env/bin/pip install -r requirements.txt
   ```
2. Crea la configuració local de la base de dades (fitxer ignorat per git):
   ```bash
   cp config/db_settings.example.py config/db_settings.py
   # Edita config/db_settings.py amb les teves credencials locals
   ```
3. Assegura't que existeix `cordada_db` amb PostGIS activat (`CREATE EXTENSION IF NOT EXISTS postgis;`) i aplica les migracions:
   ```bash
   ./env/bin/python manage.py migrate
   ```
4. *(Opcional)* Carrega dades de prova (2 grups, 5 usuaris amb `contrasenya == nom d'usuari`, rutes GPX i sortides):
   ```bash
   ./env/bin/python manage.py seed_demo --gpx-dir /ruta/als/teus/gpx
   ```
5. Arrenca el servidor de desenvolupament i executa els tests:
   ```bash
   ./env/bin/python manage.py runserver
   ./env/bin/python manage.py test excursions
   ```

## Desplegament en producció (Docker + Traefik)

El projecte està preparat per desplegar-se darrere d'un **Traefik** existent connectat a la xarxa externa `webproxy` (domini configurat: `cordada.itracks.es`).

1. Clona el repositori al servidor:
   ```bash
   git clone git@github.com:antuanjoseff/cordada-backend.git
   cd cordada-backend
   ```
2. Crea el fitxer `.env` a partir de la plantilla i defineix les claus de producció:
   ```bash
   cp .env.example .env
   nano .env
   ```
3. Construeix i arrenca els contenidors (`db` PostGIS + `web` Gunicorn; executa `migrate` i `collectstatic` automàticament):
   ```bash
   docker compose up -d --build
   ```
4. Crea el superusuari de producció:
   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

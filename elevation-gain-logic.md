# Lògica de càlcul del desnivell acumulat

Aquest document explica com es calcula el desnivell acumulat positiu (`desnivell_positiu_m`) i negatiu (`desnivell_negatiu_m`) en importar un fitxer `.gpx` a `excursions/gpx.py`.

L'algoritme replica exactament la lògica de `TrackStatsCalculator` de l'aplicació Flutter **Trackio** perquè les mètriques del backend i del frontend coincideixin.

---

## El problema del càlcul punt a punt

Sumar directament la diferència d'altitud entre cada parell de punts consecutius del GPX (`ele[i] - ele[i-1]`) sobreestima enormement el desnivell real. Els receptors GPS tenen un error vertical constant (habitualment d'entre ±1 m i ±5 m): fins i tot caminant per terreny completament pla, aquestes micro-oscil·lacions es van acumulant i poden duplicar o multiplicar el desnivell positiu.

---

## Algoritme en 3 passos (`excursions/gpx.py`)

### Paràmetres

| Constant | Valor | Funció |
|---|---:|---|
| `ELEVATION_WINDOW_METERS` | `80.0` m | Amplada total de la finestra de suavitzat per distància (`±40 m`). |
| `ELEVATION_WINDOW_POINTS` | `15` | Finestra simètrica de punts utilitzada com a *fallback* si no hi ha distàncies. |
| `ELEVATION_THRESHOLD` | `4.0` m | Llindar mínim d'histèresi per comptabilitzar un canvi d'altitud. |

### Pas 1 — Distància acumulada i filtrat d'altituds vàlides

El càlcul es fa **per cada segment independent** (`<trkseg>` o `<rte>`):
- Es calcula la distància acumulada entre punts consecutius mitjançant la fórmula de **Haversine** (`_haversine_m`).
- Només els punts que disposen d'una etiqueta `<ele>` vàlida s'afegeixen a les llistes `valid_elevations` i `valid_distances`. Els punts sense altitud no contaminen el càlcul amb zeros artificials (tot i que per a la geometria 3D de PostGIS se'ls assigna `0.0`).

### Pas 2 — Suavitzat per mitjana mòbil (`smooth_elevations`)

Per a cada punt $i$ a una distància acumulada $d_i$, es calcula la mitjana aritmètica de totes les altituds contingudes dins l'interval de distància:

$$[d_i - 40\text{ m},\; d_i + 40\text{ m}]$$

La implementació fa servir dos punters (`start`, `end`) i un vector de sumes prefixades (`prefix`), aconseguint una complexitat temporal lineal **$O(n)$** fins i tot en tracks amb desenes de milers de punts.

Si no es disposa de distàncies (o `window_meters <= 0`), s'aplica un *fallback* de mitjana mòbil simètrica centrada en una finestra de `ELEVATION_WINDOW_POINTS` (15 punts).

### Pas 3 — Filtre d'histèresi / llindar (`compute_gain_and_loss`)

Un cop obtinguda la corba suavitzada `smoothed`, es recorre seqüencialment mantenint l'última altitud confirmada `last_valid = smoothed[0]`:

```python
for i in range(1, len(smoothed)):
    diff = smoothed[i] - last_valid
    if abs(diff) >= threshold:  # 4.0 m
        if diff > 0:
            gain += diff
        else:
            loss += abs(diff)
        last_valid = smoothed[i]
```

- Si la variació respecte a `last_valid` és menor de **4,0 m**, s'ignora (no se suma i `last_valid` no canvia), evitant que el soroll residual o petits canvis de pendent s'acumulin.
- Quan la variació arriba o supera els **4,0 m**, s'acumula íntegrament a `gain` (si és positiva) o a `loss` (si és negativa) i s'actualitza `last_valid`.
- Finalment, els totals de cada segment se sumen i s'arrodoneixen a metres enters.

---

## Impacte en rutes reals

Comparativa sobre els fitxers GPX de prova importats amb `seed_demo`:

| Ruta | Distància | Desnivell + (abans, brut) | Desnivell + (ara, suavitzat) |
|---|---:|---:|---:|
| Girona - Els Àngels | 33,1 km | +2.160 m | **+1.035 m** |
| Girona - Montigalar - Madremanya - Els Àngels | 42,5 km | +2.238 m | **+1.318 m** |
| Illes Medes i Montgrí | 13,0 km | +808 m | **+105 m** |

---

## Referències al codi

- Implementació: `excursions/gpx.py` (`smooth_elevations`, `compute_gain_and_loss`, `parse_gpx`)
- Tests unitaris: `excursions/tests.py` (`GpxElevationTests`)

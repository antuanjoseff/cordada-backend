from django.db import migrations

from excursions.gpx import compute_metrics_from_multilinestring, parse_gpx


def recalculate_route_elevation(apps, schema_editor):
    Ruta = apps.get_model('excursions', 'Ruta')
    for ruta in Ruta.objects.filter(tracat__isnull=False):
        distancia_m = None
        desnivell_positiu_m = None
        desnivell_negatiu_m = None

        if ruta.fitxer_gpx and ruta.fitxer_gpx.storage.exists(ruta.fitxer_gpx.name):
            try:
                with ruta.fitxer_gpx.open('rb') as gpx_file:
                    parsed = parse_gpx(gpx_file)
                distancia_m = parsed.distancia_m
                desnivell_positiu_m = parsed.desnivell_positiu_m
                desnivell_negatiu_m = parsed.desnivell_negatiu_m
            except Exception:
                distancia_m = None

        if distancia_m is None:
            distancia_m, desnivell_positiu_m, desnivell_negatiu_m = (
                compute_metrics_from_multilinestring(ruta.tracat)
            )

        ruta.distancia_m = distancia_m
        ruta.desnivell_positiu_m = desnivell_positiu_m
        ruta.desnivell_negatiu_m = desnivell_negatiu_m
        ruta.save(
            update_fields=['distancia_m', 'desnivell_positiu_m', 'desnivell_negatiu_m']
        )


class Migration(migrations.Migration):

    dependencies = [
        ('excursions', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(
            recalculate_route_elevation,
            migrations.RunPython.noop,
        ),
    ]

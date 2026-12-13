import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from django.contrib.gis.geos import LineString, MultiLineString

# Paràmetres idèntics a TrackStatsCalculator de l'app Flutter Trackio
ELEVATION_WINDOW_METERS = 80.0
ELEVATION_WINDOW_POINTS = 15
ELEVATION_THRESHOLD = 4.0


@dataclass
class GpxParsedData:
    tracat: MultiLineString
    distancia_m: int
    desnivell_positiu_m: int
    desnivell_negatiu_m: int


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _local_tag(tag: str) -> str:
    if '}' in tag:
        return tag.split('}', 1)[1]
    return tag


def _extract_point(elem: ET.Element) -> tuple[float, float, float | None]:
    lat = float(elem.attrib['lat'])
    lon = float(elem.attrib['lon'])
    ele: float | None = None
    for child in elem:
        if _local_tag(child.tag) == 'ele' and child.text:
            try:
                ele = float(child.text.strip())
            except ValueError:
                ele = None
            break
    return (lon, lat, ele)


def smooth_elevations(
    elevations: list[float],
    distances: list[float] | None = None,
    window_meters: float = ELEVATION_WINDOW_METERS,
    window_points: int = ELEVATION_WINDOW_POINTS,
) -> list[float]:
    """Suavitza les altituds amb mitjana mòbil per finestra de distància (o de punts)."""
    n = len(elevations)
    if n < 2:
        return list(elevations)

    if distances is not None and len(distances) == n and window_meters > 0:
        smoothed = [0.0] * n
        half_window = window_meters / 2.0
        prefix = [0.0] * (n + 1)
        for i, val in enumerate(elevations):
            prefix[i + 1] = prefix[i] + val

        start = 0
        end = 0
        for i in range(n):
            d = distances[i]
            while start < n and distances[start] < d - half_window:
                start += 1
            while end < n and distances[end] <= d + half_window:
                end += 1

            count = end - start
            if count <= 0:
                smoothed[i] = elevations[i]
            else:
                smoothed[i] = (prefix[end] - prefix[start]) / count
        return smoothed

    # Fallback per finestra simètrica de punts
    smoothed = [0.0] * n
    radius = (1 if window_points < 1 else window_points) // 2
    for i in range(n):
        start = max(0, i - radius)
        end = min(n, i + radius + 1)
        smoothed[i] = sum(elevations[start:end]) / (end - start)
    return smoothed


def compute_gain_and_loss(
    elevations: list[float],
    distances: list[float] | None = None,
    window_meters: float = ELEVATION_WINDOW_METERS,
    threshold: float = ELEVATION_THRESHOLD,
) -> tuple[float, float]:
    """Calcula el desnivell acumulat positiu i negatiu amb suavitzat i llindar d'histèresi."""
    if len(elevations) < 2:
        return (0.0, 0.0)

    smoothed = smooth_elevations(
        elevations,
        distances=distances,
        window_meters=window_meters,
    )

    gain = 0.0
    loss = 0.0
    last_valid = smoothed[0]

    for i in range(1, len(smoothed)):
        diff = smoothed[i] - last_valid
        if abs(diff) >= threshold:
            if diff > 0:
                gain += diff
            else:
                loss += abs(diff)
            last_valid = smoothed[i]

    return (gain, loss)


def compute_metrics_from_multilinestring(tracat: MultiLineString) -> tuple[int, int, int]:
    """Calcula (distancia_m, desnivell_positiu_m, desnivell_negatiu_m) des d'un MultiLineString 3D."""
    total_dist = 0.0
    total_gain = 0.0
    total_loss = 0.0

    for linestring in tracat:
        coords = linestring.coords
        if len(coords) < 2:
            continue

        seg_dist = 0.0
        valid_elevations: list[float] = []
        valid_distances: list[float] = []

        for i, coord in enumerate(coords):
            lon, lat = coord[0], coord[1]
            ele = coord[2] if len(coord) >= 3 else None
            if i > 0:
                prev_lon, prev_lat = coords[i - 1][0], coords[i - 1][1]
                seg_dist += _haversine_m(prev_lat, prev_lon, lat, lon)
            if ele is not None:
                valid_elevations.append(float(ele))
                valid_distances.append(seg_dist)

        total_dist += seg_dist
        seg_gain, seg_loss = compute_gain_and_loss(valid_elevations, valid_distances)
        total_gain += seg_gain
        total_loss += seg_loss

    return (
        int(round(total_dist)),
        int(round(total_gain)),
        int(round(total_loss)),
    )


def parse_gpx(source) -> GpxParsedData:
    """Parse a GPX file path or file-like object into a 3D MultiLineString and metrics."""
    tree = ET.parse(source)
    root = tree.getroot()

    segments: list[list[tuple[float, float, float | None]]] = []

    for elem in root.iter():
        if _local_tag(elem.tag) == 'trkseg':
            pts = [
                _extract_point(pt)
                for pt in elem
                if _local_tag(pt.tag) == 'trkpt' and 'lat' in pt.attrib and 'lon' in pt.attrib
            ]
            if len(pts) >= 2:
                segments.append(pts)

    if not segments:
        for elem in root.iter():
            if _local_tag(elem.tag) == 'rte':
                pts = [
                    _extract_point(pt)
                    for pt in elem
                    if _local_tag(pt.tag) == 'rtept' and 'lat' in pt.attrib and 'lon' in pt.attrib
                ]
                if len(pts) >= 2:
                    segments.append(pts)

    if not segments:
        raise ValueError('El fitxer GPX no conté cap traçat vàlid amb almenys 2 punts.')

    total_dist = 0.0
    total_gain = 0.0
    total_loss = 0.0
    linestrings: list[LineString] = []

    for seg in segments:
        coords_3d = [(lon, lat, ele if ele is not None else 0.0) for lon, lat, ele in seg]
        linestrings.append(LineString(coords_3d, srid=4326))

        seg_dist = 0.0
        valid_elevations: list[float] = []
        valid_distances: list[float] = []

        for i, (lon, lat, ele) in enumerate(seg):
            if i > 0:
                prev_lon, prev_lat, _ = seg[i - 1]
                seg_dist += _haversine_m(prev_lat, prev_lon, lat, lon)
            if ele is not None:
                valid_elevations.append(ele)
                valid_distances.append(seg_dist)

        total_dist += seg_dist
        seg_gain, seg_loss = compute_gain_and_loss(valid_elevations, valid_distances)
        total_gain += seg_gain
        total_loss += seg_loss

    return GpxParsedData(
        tracat=MultiLineString(*linestrings, srid=4326),
        distancia_m=int(round(total_dist)),
        desnivell_positiu_m=int(round(total_gain)),
        desnivell_negatiu_m=int(round(total_loss)),
    )

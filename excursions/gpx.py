import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from django.contrib.gis.geos import LineString, MultiLineString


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


def _extract_point(elem: ET.Element) -> tuple[float, float, float]:
    lat = float(elem.attrib['lat'])
    lon = float(elem.attrib['lon'])
    ele = 0.0
    for child in elem:
        if _local_tag(child.tag) == 'ele' and child.text:
            try:
                ele = float(child.text.strip())
            except ValueError:
                ele = 0.0
            break
    return (lon, lat, ele)


def parse_gpx(source) -> GpxParsedData:
    """Parse a GPX file path or file-like object into a 3D MultiLineString and metrics."""
    tree = ET.parse(source)
    root = tree.getroot()

    segments: list[list[tuple[float, float, float]]] = []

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
        linestrings.append(LineString(seg, srid=4326))
        for i in range(1, len(seg)):
            lon1, lat1, ele1 = seg[i - 1]
            lon2, lat2, ele2 = seg[i]
            total_dist += _haversine_m(lat1, lon1, lat2, lon2)
            diff_ele = ele2 - ele1
            if diff_ele > 0:
                total_gain += diff_ele
            elif diff_ele < 0:
                total_loss += abs(diff_ele)

    return GpxParsedData(
        tracat=MultiLineString(*linestrings, srid=4326),
        distancia_m=int(round(total_dist)),
        desnivell_positiu_m=int(round(total_gain)),
        desnivell_negatiu_m=int(round(total_loss)),
    )

"""Smart stop clustering (time + Haversine distance) and GPS route smoothing."""

import math
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

EARTH_RADIUS_METERS = 6_371_000.0


@dataclass(frozen=True)
class PlacedPoint:
    """Minimal placed photo input for stop clustering."""

    media_id: UUID
    captured_at_utc: datetime
    latitude: float
    longitude: float


@dataclass
class StopCluster:
    """Clustered stop candidate produced from placed photos."""

    title: str
    latitude: float
    longitude: float
    smoothed_latitude: float
    smoothed_longitude: float
    arrived_at: datetime
    departed_at: datetime
    media_ids: list[UUID]


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def cluster_placed_points(
    points: list[PlacedPoint],
    *,
    max_distance_meters: float = 350.0,
    max_time_gap_minutes: int = 120,
    starting_index: int = 1,
) -> list[StopCluster]:
    """Group chronologically sorted placed photos by time gap and spatial proximity."""
    if not points:
        return []

    sorted_pts = sorted(points, key=lambda p: p.captured_at_utc)
    clusters: list[list[PlacedPoint]] = []
    current: list[PlacedPoint] = [sorted_pts[0]]
    centroid_lat = sorted_pts[0].latitude
    centroid_lon = sorted_pts[0].longitude

    max_gap_seconds = max_time_gap_minutes * 60

    for pt in sorted_pts[1:]:
        prev_pt = current[-1]
        time_gap = (pt.captured_at_utc - prev_pt.captured_at_utc).total_seconds()
        distance = haversine_meters(centroid_lat, centroid_lon, pt.latitude, pt.longitude)

        if time_gap <= max_gap_seconds and distance <= max_distance_meters:
            current.append(pt)
            n = len(current)
            centroid_lat = sum(p.latitude for p in current) / n
            centroid_lon = sum(p.longitude for p in current) / n
        else:
            clusters.append(current)
            current = [pt]
            centroid_lat = pt.latitude
            centroid_lon = pt.longitude

    clusters.append(current)

    stops: list[StopCluster] = []
    for idx, group in enumerate(clusters):
        lat = round(sum(p.latitude for p in group) / len(group), 7)
        lon = round(sum(p.longitude for p in group) / len(group), 7)
        stops.append(
            StopCluster(
                title=f"Stop {starting_index + idx}",
                latitude=lat,
                longitude=lon,
                smoothed_latitude=lat,
                smoothed_longitude=lon,
                arrived_at=group[0].captured_at_utc,
                departed_at=group[-1].captured_at_utc,
                media_ids=[p.media_id for p in group],
            )
        )
    return stops


def smooth_route_coordinates(coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Dampen GPS zig-zag outliers and micro-jitter while preserving city-scale anchors."""
    n = len(coords)
    if n <= 2:
        return [(round(lat, 7), round(lon, 7)) for lat, lon in coords]

    smoothed: list[tuple[float, float]] = [(round(coords[0][0], 7), round(coords[0][1], 7))]

    for i in range(1, n - 1):
        prev_lat, prev_lon = coords[i - 1]
        curr_lat, curr_lon = coords[i]
        next_lat, next_lon = coords[i + 1]

        d_prev = haversine_meters(prev_lat, prev_lon, curr_lat, curr_lon)
        d_next = haversine_meters(curr_lat, curr_lon, next_lat, next_lon)
        d_span = haversine_meters(prev_lat, prev_lon, next_lat, next_lon)

        mid_lat = (prev_lat + next_lat) / 2.0
        mid_lon = (prev_lon + next_lon) / 2.0

        # Single-stop GPS spike outlier: jumps > 2km away and snaps right back.
        if d_prev > 2000.0 and d_next > 2000.0 and d_span < 0.35 * (d_prev + d_next):
            out_lat = 0.35 * curr_lat + 0.65 * mid_lat
            out_lon = 0.35 * curr_lon + 0.65 * mid_lon
        # Local walking-scale GPS jitter (< 1.5km neighbors): gentle 3-point smoothing.
        elif d_prev < 1500.0 and d_next < 1500.0:
            out_lat = 0.2 * prev_lat + 0.6 * curr_lat + 0.2 * next_lat
            out_lon = 0.2 * prev_lon + 0.6 * curr_lon + 0.2 * next_lon
        else:
            out_lat, out_lon = curr_lat, curr_lon

        smoothed.append((round(out_lat, 7), round(out_lon, 7)))

    smoothed.append((round(coords[-1][0], 7), round(coords[-1][1], 7)))
    return smoothed

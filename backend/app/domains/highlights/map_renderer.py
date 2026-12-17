"""Real-tile CartoDB Web Mercator map renderer with OSRM road snapping & Catmull-Rom splines."""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, overload

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

logger = logging.getLogger(__name__)

MapStyle = Literal["positron", "voyager", "dark_matter"]

TILE_TEMPLATES: dict[MapStyle, str] = {
    "positron": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    "voyager": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    "dark_matter": "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
}
_OSM_FALLBACK_URL = "https://tile.openstreetmap.de/{z}/{x}/{y}.png"

_FONT_CANDIDATES = (
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
)


def _hex_rgb(hx: str, fb: tuple[int, int, int]) -> tuple[int, int, int]:
    c = hx.strip().lstrip("#")
    if len(c) != 6:
        return fb
    try:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    except ValueError:
        return fb


def _load_pin_font(size: int) -> ImageFont.ImageFont:
    for p in _FONT_CANDIDATES:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def _lat_lon_to_world_px(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    lat_c = max(-85.0, min(85.0, lat))
    siny = math.sin(math.radians(lat_c))
    siny = max(-0.9999, min(0.9999, siny))
    scale = 256.0 * (2**zoom)
    x = (lon + 180.0) / 360.0 * scale
    y = (0.5 - math.log((1.0 + siny) / (1.0 - siny)) / (4.0 * math.pi)) * scale
    return x, y


def _haversine_km(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    lat1, lon1 = math.radians(p1[0]), math.radians(p1[1])
    lat2, lon2 = math.radians(p2[0]), math.radians(p2[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0 * 2.0 * math.asin(min(1.0, math.sqrt(a)))


def catmull_rom_spline(
    points: list[tuple[float, float]],
    samples_per_segment: int = 18,
) -> list[tuple[float, float]]:
    """Smooth natural cubic spline through waypoints so inter-stop arcs never look boxy."""
    if len(points) < 2:
        return list(points)
    if len(points) == 2:
        (x0, y0), (x1, y1) = points
        dx, dy = x1 - x0, y1 - y0
        cx = (x0 + x1) * 0.5 - dy * 0.14
        cy = (y0 + y1) * 0.5 + dx * 0.14
        out: list[tuple[float, float]] = []
        for i in range(samples_per_segment + 1):
            t = i / samples_per_segment
            u = 1.0 - t
            px = u * u * x0 + 2 * u * t * cx + t * t * x1
            py = u * u * y0 + 2 * u * t * cy + t * t * y1
            out.append((px, py))
        return out

    ext = [points[0], *points, points[-1]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for j in range(samples_per_segment):
            t = j / samples_per_segment
            t2, t3 = t * t, t * t * t
            lat = 0.5 * (
                (2 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3
            )
            lon = 0.5 * (
                (2 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3
            )
            out.append((lat, lon))
    out.append(points[-1])
    return out


async def _fetch_osrm_segment(
    client: httpx.AsyncClient,
    p1: tuple[float, float],
    p2: tuple[float, float],
) -> list[tuple[float, float]] | None:
    if _haversine_km(p1, p2) > 450.0:
        return None
    url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{p1[1]:.6f},{p1[0]:.6f};{p2[1]:.6f},{p2[0]:.6f}"
    )
    try:
        r = await client.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            timeout=5.5,
        )
        if r.status_code != 200:
            return None
        routes = r.json().get("routes") or []
        if not routes:
            return None
        raw_coords = (routes[0].get("geometry") or {}).get("coordinates") or []
        pts = [(float(c[1]), float(c[0])) for c in raw_coords if len(c) >= 2]
        return pts if len(pts) >= 2 else None
    except Exception:
        return None


async def resolve_smooth_route(
    stops: list[tuple[float, float]],
    *,
    allow_network: bool = True,
) -> tuple[list[tuple[float, float]], str]:
    """Snap nearby legs to real roads via OSRM and smooth remaining legs with Catmull-Rom."""
    if len(stops) < 2:
        return list(stops), "single_pin"

    if not allow_network:
        return catmull_rom_spline(stops), "spline_offline"

    path_pts: list[tuple[float, float]] = []
    used_osrm = False
    async with httpx.AsyncClient(
        headers={"User-Agent": "TripTaleStudio/1.0 (+https://triptale.local)"},
        follow_redirects=True,
    ) as client:
        for i in range(len(stops) - 1):
            a, b = stops[i], stops[i + 1]
            seg = await _fetch_osrm_segment(client, a, b)
            if seg:
                used_osrm = True
                if path_pts:
                    path_pts.extend(seg[1:])
                else:
                    path_pts.extend(seg)
            else:
                curved = catmull_rom_spline([a, b], samples_per_segment=16)
                if path_pts:
                    path_pts.extend(curved[1:])
                else:
                    path_pts.extend(curved)

    return path_pts, ("osrm_routed" if used_osrm else "catmull_rom_spline")


def _choose_zoom_and_pixel_center(
    coords: list[tuple[float, float]],
    width: int,
    height: int,
    padding_ratio: float = 0.16,
) -> tuple[int, float, float]:
    """Compute exact Web Mercator zoom and pixel-space bounding-box center across all points."""
    if not coords:
        cx, cy = _lat_lon_to_world_px(20.0, 0.0, 2)
        return 2, cx, cy

    lats = [c[0] for c in coords]
    lons = [c[1] for c in coords]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)

    if len(coords) == 1 or (max_lat - min_lat < 1e-4 and max_lon - min_lon < 1e-4):
        cx, cy = _lat_lon_to_world_px(
            (min_lat + max_lat) * 0.5, (min_lon + max_lon) * 0.5, 13
        )
        return 13, cx, cy

    avail_w = max(40.0, width * (1.0 - 2.0 * padding_ratio))
    avail_h = max(40.0, height * (1.0 - 2.0 * padding_ratio))
    chosen_z = 2
    for z in range(16, 1, -1):
        x0, y1 = _lat_lon_to_world_px(min_lat, min_lon, z)
        x1, y0 = _lat_lon_to_world_px(max_lat, max_lon, z)
        if abs(x1 - x0) <= avail_w and abs(y1 - y0) <= avail_h:
            chosen_z = z
            break

    # Center in true Web Mercator world pixel coordinates rather than raw lat arithmetic mean
    wx0, wy1 = _lat_lon_to_world_px(min_lat, min_lon, chosen_z)
    wx1, wy0 = _lat_lon_to_world_px(max_lat, max_lon, chosen_z)
    return chosen_z, (wx0 + wx1) * 0.5, (wy0 + wy1) * 0.5


async def _fetch_tile(
    client: httpx.AsyncClient,
    style: MapStyle,
    z: int,
    x: int,
    y: int,
    cache_dir: Path,
) -> tuple[Image.Image | None, bool]:
    n = 2**z
    if y < 0 or y >= n:
        return None, False
    wx = x % n

    # Try native Esri basemap tile first, then fall back to openstreetmap.de if unavailable
    candidates = [
        (TILE_TEMPLATES[style].format(z=z, x=wx, y=y), f"esri_v2:{style}", True),
        (_OSM_FALLBACK_URL.format(z=z, x=wx, y=y), "osm_de_v2", False),
    ]
    for url, cache_tag, is_native_style in candidates:
        cache_key = hashlib.sha256(f"{cache_tag}:{z}:{wx}:{y}".encode()).hexdigest()[:16]
        cached_path = cache_dir / f"{cache_key}.png"
        if cached_path.exists() and cached_path.stat().st_size > 200:
            try:
                with Image.open(cached_path) as im:
                    return im.convert("RGB"), is_native_style
            except Exception:
                pass

        for attempt in range(2):
            try:
                resp = await client.get(url, timeout=7.0)
                if resp.status_code == 200 and len(resp.content) > 200:
                    with Image.open(io.BytesIO(resp.content)) as im:
                        tile = im.convert("RGB")
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    cached_path.write_bytes(resp.content)
                    return tile, is_native_style
                if resp.status_code in (429, 502, 503, 504) and attempt == 0:
                    await asyncio.sleep(0.25)
                    continue
                break
            except Exception:
                if attempt == 0:
                    await asyncio.sleep(0.2)
                    continue
                break
    return None, False


def _draw_topographic_fallback(
    width: int,
    height: int,
    bg_rgb: tuple[int, int, int],
    border_rgb: tuple[int, int, int],
    is_dark: bool,
) -> Image.Image:
    """Subtle latitude/longitude topography backdrop if tiles cannot be fetched."""
    img = Image.new("RGB", (width, height), bg_rgb)
    draw = ImageDraw.Draw(img)
    grid_col = tuple(max(0, min(255, c + (12 if is_dark else -10))) for c in bg_rgb)
    step = max(38, min(width, height) // 7)
    for gx in range(step // 2, width, step):
        draw.line([(gx, 0), (gx, height)], fill=grid_col, width=1)
    for gy in range(step // 2, height, step):
        draw.line([(0, gy), (width, gy)], fill=grid_col, width=1)
    # Soft topographic elevation rings
    ring_col = tuple(max(0, min(255, c + (18 if is_dark else -14))) for c in bg_rgb)
    for idx in range(1, 5):
        pad = idx * step // 2
        draw.arc(
            [-pad, -pad, width + pad, height + pad],
            start=190,
            end=350,
            fill=ring_col,
            width=2,
        )
    _ = border_rgb
    return img


async def _build_basemap_image(
    *,
    bbox_coords: list[tuple[float, float]],
    width: int,
    height: int,
    style: MapStyle,
    bg_rgb: tuple[int, int, int],
    tint_rgb: tuple[int, int, int],
    is_dark: bool,
    cache_dir: Path,
    allow_network: bool,
) -> tuple[Image.Image, int, float, float, bool]:
    z, cx, cy = _choose_zoom_and_pixel_center(bbox_coords, width, height, padding_ratio=0.16)

    if not allow_network or not bbox_coords:
        base = _draw_topographic_fallback(width, height, bg_rgb, tint_rgb, is_dark)
        return base, z, cx, cy, False

    x_min = cx - width / 2.0
    y_min = cy - height / 2.0
    tx_start = int(math.floor(x_min / 256.0))
    ty_start = int(math.floor(y_min / 256.0))
    tx_end = int(math.floor((x_min + width) / 256.0))
    ty_end = int(math.floor((y_min + height) / 256.0))
    n = 2**z

    coords_list = [
        (tx, ty)
        for tx in range(tx_start, tx_end + 1)
        for ty in range(ty_start, ty_end + 1)
        if 0 <= ty < n
    ]
    if not coords_list:
        return (
            _draw_topographic_fallback(width, height, bg_rgb, tint_rgb, is_dark),
            z,
            cx,
            cy,
            False,
        )

    canvas = Image.new("RGB", (width, height), bg_rgb)
    tiles_ok = 0
    native_count = 0
    async with httpx.AsyncClient(
        headers={
            "User-Agent": "TripTale/1.0 (https://github.com; contact: triptale-app)",
            "Accept": "image/png,image/*;q=0.8,*/*;q=0.5",
        },
        follow_redirects=True,
    ) as client:
        tasks = [
            _fetch_tile(client, style, z, tx, ty, cache_dir) for tx, ty in coords_list
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for (tx, ty), res in zip(coords_list, results, strict=False):
            if isinstance(res, tuple):
                tile, is_native = res
                if isinstance(tile, Image.Image):
                    px = int(round(tx * 256 - x_min))
                    py = int(round(ty * 256 - y_min))
                    canvas.paste(tile, (px, py))
                    tiles_ok += 1
                    if is_native:
                        native_count += 1

    # Only accept tile map when all visible tiles rendered cleanly (prevents half-blank grid squares)
    if tiles_ok < len(coords_list):
        return (
            _draw_topographic_fallback(width, height, bg_rgb, tint_rgb, is_dark),
            z,
            cx,
            cy,
            False,
        )

    mostly_osm_fallback = native_count == 0
    if style == "dark_matter" and mostly_osm_fallback:
        canvas = ImageOps.invert(canvas)
        canvas = ImageEnhance.Color(canvas).enhance(0.28)
        canvas = ImageEnhance.Contrast(canvas).enhance(1.16)
        canvas = Image.blend(canvas, Image.new("RGB", (width, height), bg_rgb), alpha=0.22)
    elif style == "dark_matter":
        canvas = ImageEnhance.Contrast(canvas).enhance(1.08)
        canvas = Image.blend(canvas, Image.new("RGB", (width, height), bg_rgb), alpha=0.14)
    elif style == "positron":
        canvas = ImageEnhance.Color(canvas).enhance(0.55 if not mostly_osm_fallback else 0.36)
        canvas = ImageEnhance.Brightness(canvas).enhance(1.03)
        canvas = Image.blend(canvas, Image.new("RGB", (width, height), tint_rgb), alpha=0.06)
    else:
        canvas = ImageEnhance.Color(canvas).enhance(0.85)
        canvas = Image.blend(canvas, Image.new("RGB", (width, height), tint_rgb), alpha=0.06)

    return canvas, z, cx, cy, True


def _route_to_pixels(
    route_coords: list[tuple[float, float]],
    z: int,
    cx: float,
    cy: float,
    width: int,
    height: int,
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for lat, lon in route_coords:
        wx, wy = _lat_lon_to_world_px(lat, lon, z)
        pts.append((wx - cx + width * 0.5, wy - cy + height * 0.5))
    return pts


def _composite_route_overlay(
    base_img: Image.Image,
    route_px: list[tuple[float, float]],
    stop_px: list[tuple[float, float]],
    accent_rgb: tuple[int, int, int],
    ink_rgb: tuple[int, int, int],
    surface_rgb: tuple[int, int, int],
) -> Image.Image:
    w, h = base_img.size
    rgba = base_img.convert("RGBA")

    if len(route_px) >= 2:
        # Soft outer route glow
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        g_draw = ImageDraw.Draw(glow)
        g_draw.line(
            route_px,
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 125),
            width=max(8, min(w, h) // 34),
            joint="curve",
        )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=max(3, min(w, h) // 90)))
        rgba = Image.alpha_composite(rgba, glow)

        # Crisp core route curve
        stroke_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        s_draw = ImageDraw.Draw(stroke_layer)
        s_draw.line(
            route_px,
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 242),
            width=max(3, min(w, h) // 110),
            joint="curve",
        )
        rgba = Image.alpha_composite(rgba, stroke_layer)

    # Numbered stop pins
    pin_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    p_draw = ImageDraw.Draw(pin_layer)
    pin_r = max(8, min(w, h) // 36)
    font = _load_pin_font(max(9, int(pin_r * 1.15)))
    for idx, (px, py) in enumerate(stop_px):
        is_end = idx in (0, len(stop_px) - 1)
        fill_col = accent_rgb if is_end else ink_rgb
        ring_col = surface_rgb
        p_draw.ellipse(
            [px - pin_r - 3, py - pin_r - 3, px + pin_r + 3, py + pin_r + 3],
            fill=(ring_col[0], ring_col[1], ring_col[2], 235),
        )
        p_draw.ellipse(
            [px - pin_r, py - pin_r, px + pin_r, py + pin_r],
            fill=(fill_col[0], fill_col[1], fill_col[2], 255),
        )
        txt = str(idx + 1)
        p_draw.text(
            (px, py),
            txt,
            fill=(surface_rgb[0], surface_rgb[1], surface_rgb[2], 255),
            font=font,
            anchor="mm",
        )

    rgba = Image.alpha_composite(rgba, pin_layer)
    return rgba.convert("RGB")


async def render_route_map_png(
    *,
    stops: list[tuple[float, float]],
    width: int = 640,
    height: int = 420,
    style: MapStyle = "positron",
    bg_hex: str = "#F3F7FD",
    surface_hex: str = "#FFFFFF",
    ink_hex: str = "#0F172A",
    accent_hex: str = "#1D4ED8",
    tint_hex: str = "#2563EB",
    is_dark: bool = False,
    cache_dir: Path | None = None,
    allow_network: bool = True,
) -> tuple[bytes, str]:
    """Render a theme-matched real-tile map PNG with routed curves & stop pins."""
    resolved_cache = cache_dir or Path("./storage_local/_map_cache")
    bg_rgb = _hex_rgb(bg_hex, (243, 247, 253))
    surf_rgb = _hex_rgb(surface_hex, (255, 255, 255))
    ink_rgb = _hex_rgb(ink_hex, (15, 23, 42))
    acc_rgb = _hex_rgb(accent_hex, (29, 78, 216))
    tint_rgb = _hex_rgb(tint_hex, acc_rgb)

    route_coords, route_mode = await resolve_smooth_route(stops, allow_network=allow_network)
    bbox_coords = list(dict.fromkeys([*stops, *route_coords]))
    basemap, z, cx, cy, fetched_tiles = await _build_basemap_image(
        bbox_coords=bbox_coords,
        width=width,
        height=height,
        style=style,
        bg_rgb=bg_rgb,
        tint_rgb=tint_rgb,
        is_dark=is_dark,
        cache_dir=resolved_cache,
        allow_network=allow_network,
    )

    route_px = _route_to_pixels(route_coords, z, cx, cy, width, height)
    stop_px = _route_to_pixels(stops, z, cx, cy, width, height)
    final = _composite_route_overlay(basemap, route_px, stop_px, acc_rgb, ink_rgb, surf_rgb)
    buf = io.BytesIO()
    final.save(buf, format="PNG", optimize=True)
    source_tag = f"{style if fetched_tiles else 'topo'}:{route_mode}"
    return buf.getvalue(), source_tag


@dataclass(slots=True)
class AnimatedMapSequence(Sequence[np.ndarray]):
    """Lazy on-demand sequence of route-drawing RGB frames to keep memory under 10 MB."""

    basemap: Image.Image
    route_px: list[tuple[float, float]]
    stop_px: list[tuple[float, float]]
    width: int
    height: int
    num_frames: int
    acc_rgb: tuple[int, int, int]
    ink_rgb: tuple[int, int, int]
    surf_rgb: tuple[int, int, int]
    title: str
    title_font: ImageFont.ImageFont | ImageFont.FreeTypeFont

    def __len__(self) -> int:
        return self.num_frames

    @overload
    def __getitem__(self, index: int) -> np.ndarray: ...

    @overload
    def __getitem__(self, index: slice) -> list[np.ndarray]: ...

    def __getitem__(self, index: int | slice) -> np.ndarray | list[np.ndarray]:
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(self.num_frames))]
        if index < 0:
            index += self.num_frames
        if index < 0 or index >= self.num_frames:
            raise IndexError("AnimatedMapSequence index out of range")
        t = index / max(1, self.num_frames - 1)
        eased = 1.0 - (1.0 - t) ** 2.2
        total_r = len(self.route_px)
        upto = max(2, int(round(eased * total_r))) if total_r >= 2 else total_r
        visible_route = self.route_px[:upto]
        n_stops = max(1, int(round(eased * len(self.stop_px)))) if self.stop_px else 0
        frame_img = _composite_route_overlay(
            self.basemap,
            visible_route,
            self.stop_px[:n_stops],
            self.acc_rgb,
            self.ink_rgb,
            self.surf_rgb,
        )
        if self.title:
            d = ImageDraw.Draw(frame_img)
            box_w = min(self.width - 120, int(len(self.title) * 20 + 84))
            bx0 = (self.width - box_w) // 2
            by0 = max(60, int(self.height * 0.08))
            d.rounded_rectangle(
                [bx0, by0, bx0 + box_w, by0 + 68],
                radius=22,
                fill=self.surf_rgb,
                outline=self.acc_rgb,
                width=2,
            )
            d.text(
                (self.width // 2, by0 + 34),
                self.title[:36],
                fill=self.ink_rgb,
                font=self.title_font,
                anchor="mm",
            )
        return np.asarray(frame_img, dtype=np.uint8)


async def render_animated_map_frames(
    *,
    stops: list[tuple[float, float]],
    width: int,
    height: int,
    num_frames: int,
    style: MapStyle = "positron",
    bg_hex: str = "#F3F7FD",
    surface_hex: str = "#FFFFFF",
    ink_hex: str = "#0F172A",
    accent_hex: str = "#1D4ED8",
    tint_hex: str = "#2563EB",
    is_dark: bool = False,
    title: str = "",
    cache_dir: Path | None = None,
    allow_network: bool = True,
) -> AnimatedMapSequence:
    """Produce lazy smooth progressive route-drawing RGB frames for video opener."""
    resolved_cache = cache_dir or Path("./storage_local/_map_cache")
    bg_rgb = _hex_rgb(bg_hex, (243, 247, 253))
    surf_rgb = _hex_rgb(surface_hex, (255, 255, 255))
    ink_rgb = _hex_rgb(ink_hex, (15, 23, 42))
    acc_rgb = _hex_rgb(accent_hex, (29, 78, 216))
    tint_rgb = _hex_rgb(tint_hex, acc_rgb)

    route_coords, _ = await resolve_smooth_route(stops, allow_network=allow_network)
    bbox_coords = list(dict.fromkeys([*stops, *route_coords]))
    basemap, z, cx, cy, _ = await _build_basemap_image(
        bbox_coords=bbox_coords,
        width=width,
        height=height,
        style=style,
        bg_rgb=bg_rgb,
        tint_rgb=tint_rgb,
        is_dark=is_dark,
        cache_dir=resolved_cache,
        allow_network=allow_network,
    )
    route_px = _route_to_pixels(route_coords, z, cx, cy, width, height)
    stop_px = _route_to_pixels(stops, z, cx, cy, width, height)
    title_font = _load_pin_font(max(24, min(width, height) // 24))

    return AnimatedMapSequence(
        basemap=basemap,
        route_px=route_px,
        stop_px=stop_px,
        width=width,
        height=height,
        num_frames=max(1, num_frames),
        acc_rgb=acc_rgb,
        ink_rgb=ink_rgb,
        surf_rgb=surf_rgb,
        title=title,
        title_font=title_font,
    )

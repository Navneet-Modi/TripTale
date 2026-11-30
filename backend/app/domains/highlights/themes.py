"""Dynamic 8-Theme Engine driven by k-means photo palette extraction and scene cues."""

from __future__ import annotations

import colorsys
import io
from dataclasses import dataclass
from typing import Literal

import numpy as np
from PIL import Image, ImageOps

from app.domains.highlights.schemas import HighlightTheme, PhotobookAtmosphere

StudioThemeId = Literal[
    "cobalt_morning",
    "warm_heritage",
    "coastal_breeze",
    "forest_mist",
    "nocturne_neon",
    "vintage_film",
    "minimalist_gallery",
    "scrapbook_postcard",
]


@dataclass(frozen=True, slots=True)
class StudioThemeSpec:
    """Design tokens, typography pairing, map tile style, and grading profile per theme."""

    id: StudioThemeId
    name: str
    is_dark: bool
    bg_hex: str
    surface_hex: str
    ink_hex: str
    muted_hex: str
    accent_hex: str
    accent_soft_hex: str
    border_hex: str
    tint_hex: str
    tint_strength: float
    map_style: Literal["positron", "voyager", "dark_matter"]
    font_display: str
    font_sans: str
    atmosphere: PhotobookAtmosphere
    highlight_theme: HighlightTheme
    film_grain: float = 0.035
    scrapbook_accents: bool = False
    film_frame: bool = False


STUDIO_THEMES: dict[StudioThemeId, StudioThemeSpec] = {
    "cobalt_morning": StudioThemeSpec(
        id="cobalt_morning",
        name="Cobalt Morning",
        is_dark=False,
        bg_hex="#F3F7FD",
        surface_hex="#FFFFFF",
        ink_hex="#0F172A",
        muted_hex="#475569",
        accent_hex="#1D4ED8",
        accent_soft_hex="#DBEAFE",
        border_hex="#CBD5E1",
        tint_hex="#2563EB",
        tint_strength=0.06,
        map_style="positron",
        font_display="'Instrument Serif', 'Playfair Display', Georgia, serif",
        font_sans="'Plus Jakarta Sans', 'Inter', system-ui, sans-serif",
        atmosphere="midnight_gallery",
        highlight_theme="clean_editorial",
        film_grain=0.025,
    ),
    "warm_heritage": StudioThemeSpec(
        id="warm_heritage",
        name="Warm Heritage",
        is_dark=False,
        bg_hex="#F4EAD9",
        surface_hex="#FBF6EE",
        ink_hex="#231812",
        muted_hex="#6D5445",
        accent_hex="#B84528",
        accent_soft_hex="#F3D8CC",
        border_hex="#D6BEA6",
        tint_hex="#C58B32",
        tint_strength=0.07,
        map_style="voyager",
        font_display="'Cormorant Garamond', 'Playfair Display', Georgia, serif",
        font_sans="'DM Sans', system-ui, sans-serif",
        atmosphere="terracotta_atelier",
        highlight_theme="warm_postcard",
        film_grain=0.04,
    ),
    "coastal_breeze": StudioThemeSpec(
        id="coastal_breeze",
        name="Coastal Breeze",
        is_dark=False,
        bg_hex="#F1F8FB",
        surface_hex="#FFFFFF",
        ink_hex="#0F2936",
        muted_hex="#4D6E7E",
        accent_hex="#0284C7",
        accent_soft_hex="#E0F2FE",
        border_hex="#BAE6FD",
        tint_hex="#0EA5E9",
        tint_strength=0.055,
        map_style="positron",
        font_display="'Playfair Display', Georgia, serif",
        font_sans="'Plus Jakarta Sans', system-ui, sans-serif",
        atmosphere="midnight_gallery",
        highlight_theme="clean_editorial",
        film_grain=0.025,
    ),
    "forest_mist": StudioThemeSpec(
        id="forest_mist",
        name="Forest & Mist",
        is_dark=True,
        bg_hex="#15231C",
        surface_hex="#1D2F26",
        ink_hex="#EEF5F0",
        muted_hex="#A4BFB0",
        accent_hex="#74C69D",
        accent_soft_hex="#274235",
        border_hex="#314B3E",
        tint_hex="#52B788",
        tint_strength=0.065,
        map_style="dark_matter",
        font_display="'Cormorant Garamond', Georgia, serif",
        font_sans="'Inter', system-ui, sans-serif",
        atmosphere="sage_expedition",
        highlight_theme="nostalgic_film",
        film_grain=0.04,
    ),
    "nocturne_neon": StudioThemeSpec(
        id="nocturne_neon",
        name="Nocturne Neon",
        is_dark=True,
        bg_hex="#0D111A",
        surface_hex="#161D2C",
        ink_hex="#F3F6FC",
        muted_hex="#9AA7C1",
        accent_hex="#38BDF8",
        accent_soft_hex="#1E293B",
        border_hex="#28354D",
        tint_hex="#6366F1",
        tint_strength=0.06,
        map_style="dark_matter",
        font_display="'Space Grotesk', 'Inter', system-ui, sans-serif",
        font_sans="'Plus Jakarta Sans', system-ui, sans-serif",
        atmosphere="midnight_gallery",
        highlight_theme="nostalgic_film",
        film_grain=0.035,
    ),
    "vintage_film": StudioThemeSpec(
        id="vintage_film",
        name="Vintage Film 35mm",
        is_dark=False,
        bg_hex="#EFE8DB",
        surface_hex="#FAF7F0",
        ink_hex="#1F1A15",
        muted_hex="#6C6054",
        accent_hex="#C9642A",
        accent_soft_hex="#F4DFCF",
        border_hex="#D2C6B4",
        tint_hex="#D4A359",
        tint_strength=0.08,
        map_style="voyager",
        font_display="'Libre Baskerville', Georgia, serif",
        font_sans="'Space Mono', 'IBM Plex Mono', monospace",
        atmosphere="velvet_editorial",
        highlight_theme="nostalgic_film",
        film_grain=0.055,
        film_frame=True,
    ),
    "minimalist_gallery": StudioThemeSpec(
        id="minimalist_gallery",
        name="Minimalist Gallery",
        is_dark=False,
        bg_hex="#FAF9F6",
        surface_hex="#FFFFFF",
        ink_hex="#181715",
        muted_hex="#736E66",
        accent_hex="#8C5E3C",
        accent_soft_hex="#F1EDE6",
        border_hex="#E5E0D7",
        tint_hex="#9E8A76",
        tint_strength=0.035,
        map_style="positron",
        font_display="'Cormorant Garamond', Georgia, serif",
        font_sans="'Inter', system-ui, sans-serif",
        atmosphere="midnight_gallery",
        highlight_theme="clean_editorial",
        film_grain=0.02,
    ),
    "scrapbook_postcard": StudioThemeSpec(
        id="scrapbook_postcard",
        name="Scrapbook Postcard",
        is_dark=False,
        bg_hex="#F5EFE4",
        surface_hex="#FFFDF9",
        ink_hex="#261D15",
        muted_hex="#766656",
        accent_hex="#C2412D",
        accent_soft_hex="#F7DFD9",
        border_hex="#DACBB6",
        tint_hex="#D99B52",
        tint_strength=0.06,
        map_style="voyager",
        font_display="'Fraunces', Georgia, serif",
        font_sans="'DM Sans', system-ui, sans-serif",
        atmosphere="terracotta_atelier",
        highlight_theme="warm_postcard",
        film_grain=0.045,
        scrapbook_accents=True,
    ),
}


def clean_copy_no_ellipsis(text: str, limit: int) -> str:
    """Fit editorial copy cleanly onto sentence/word boundaries without '...' truncation."""
    clean = " ".join((text or "").replace("…", "").replace("...", "").split())
    if len(clean) <= limit:
        return clean
    head = clean[:limit]
    # Prefer ending at a complete sentence boundary when substantive copy precedes it
    for sep in (". ", "! ", "? "):
        idx = head.rfind(sep)
        if idx >= max(10, limit // 3):
            return head[: idx + 1].strip()
    words = head.rsplit(" ", 1)[0].split()
    dangling = {
        "of",
        "in",
        "on",
        "at",
        "by",
        "to",
        "for",
        "and",
        "or",
        "the",
        "a",
        "an",
        "with",
        "as",
        "into",
        "from",
        "toward",
        "under",
        "over",
    }
    while len(words) > 2 and words[-1].lower().strip(" ,;:-") in dangling:
        words.pop()
    clipped = " ".join(words).strip(" ,;:-")
    return clipped if len(clipped) >= max(4, limit // 3) else head.rstrip(" ,;:-")


@dataclass(frozen=True, slots=True)
class PhotoPaletteMetrics:
    """Extracted color statistics across a set of trip photos."""

    dominant_rgb: tuple[int, int, int]
    accent_rgb: tuple[int, int, int]
    dominant_hex: str
    accent_hex: str
    mean_luminance: float
    mean_saturation: float
    blue_ratio: float
    cyan_ratio: float
    green_ratio: float
    warm_ratio: float
    dark_ratio: float


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def extract_collection_palette(images_bytes: list[bytes]) -> PhotoPaletteMetrics:
    """Fast k-means style quantized clustering over sampled pixels from collection photos."""
    samples: list[np.ndarray] = []
    for raw in images_bytes[:6]:
        try:
            with Image.open(io.BytesIO(raw)) as img:
                rgb = ImageOps.exif_transpose(img).convert("RGB")
                rgb = rgb.resize((48, 48), Image.Resampling.BILINEAR)
                samples.append(np.asarray(rgb, dtype=np.float32).reshape(-1, 3))
        except Exception:
            continue

    if not samples:
        return PhotoPaletteMetrics(
            dominant_rgb=(29, 78, 216),
            accent_rgb=(56, 189, 248),
            dominant_hex="#1d4ed8",
            accent_hex="#38bdf8",
            mean_luminance=148.0,
            mean_saturation=0.35,
            blue_ratio=0.1,
            cyan_ratio=0.05,
            green_ratio=0.05,
            warm_ratio=0.1,
            dark_ratio=0.1,
        )

    arr = np.concatenate(samples, axis=0)
    mean_lum = float((0.299 * arr[:, 0] + 0.587 * arr[:, 1] + 0.114 * arr[:, 2]).mean())

    # Convert sample subset to HSV to detect color families cleanly
    r_n, g_n, b_n = arr[:, 0] / 255.0, arr[:, 1] / 255.0, arr[:, 2] / 255.0
    cmax = np.maximum(np.maximum(r_n, g_n), b_n)
    cmin = np.minimum(np.minimum(r_n, g_n), b_n)
    diff = cmax - cmin
    sat = np.where(cmax > 1e-5, diff / np.maximum(1e-5, cmax), 0.0)
    mean_sat = float(sat.mean())

    # Compute hues in degrees [0, 360) for colorful pixels
    hue = np.zeros_like(cmax)
    mask = diff > 1e-4
    r_eq = mask & (cmax == r_n)
    g_eq = mask & (cmax == g_n) & ~r_eq
    b_eq = mask & ~r_eq & ~g_eq
    hue[r_eq] = (60.0 * ((g_n[r_eq] - b_n[r_eq]) / diff[r_eq])) % 360.0
    hue[g_eq] = (60.0 * ((b_n[g_eq] - r_n[g_eq]) / diff[g_eq]) + 120.0) % 360.0
    hue[b_eq] = (60.0 * ((r_n[b_eq] - g_n[b_eq]) / diff[b_eq]) + 240.0) % 360.0

    colorful = sat >= 0.22
    n_tot = float(max(1, len(arr)))
    blue_ratio = float(np.sum(colorful & (hue >= 205) & (hue <= 255))) / n_tot
    cyan_ratio = float(np.sum(colorful & (hue >= 175) & (hue < 205))) / n_tot
    green_ratio = float(np.sum(colorful & (hue >= 75) & (hue <= 165))) / n_tot
    warm_ratio = float(np.sum(colorful & ((hue <= 48) | (hue >= 335)))) / n_tot
    luma_px = 0.299 * arr[:, 0] + 0.587 * arr[:, 1] + 0.114 * arr[:, 2]
    dark_ratio = float(np.sum(luma_px < 68)) / n_tot

    # Mini k-means (k=4, 6 iterations) over vibrant pixels for dominant & accent swatch
    vibrant_arr = arr[colorful] if np.sum(colorful) >= 24 else arr
    rng = np.random.default_rng(7)
    idx = rng.choice(len(vibrant_arr), size=min(4, len(vibrant_arr)), replace=False)
    centroids = vibrant_arr[idx].copy()
    for _ in range(6):
        dists = np.linalg.norm(vibrant_arr[:, None, :] - centroids[None, :, :], axis=2)
        labels = np.argmin(dists, axis=1)
        for k in range(len(centroids)):
            pts = vibrant_arr[labels == k]
            if len(pts) > 0:
                centroids[k] = pts.mean(axis=0)
    counts = np.bincount(
        np.argmin(np.linalg.norm(vibrant_arr[:, None, :] - centroids[None, :, :], axis=2), axis=1),
        minlength=len(centroids),
    )
    order = np.argsort(-counts)
    dom_rgb = tuple(int(np.clip(v, 10, 245)) for v in centroids[order[0]])
    acc_candidate = centroids[order[1]] if len(order) > 1 else centroids[order[0]]
    # Ensure vibrant accent if secondary centroid is flat grey
    hr, hg, hb = acc_candidate / 255.0
    _, ls, lv = colorsys.rgb_to_hsv(float(hr), float(hg), float(hb))
    if ls < 0.25:
        for k in order:
            cr, cg, cb = centroids[k] / 255.0
            _, ks, _ = colorsys.rgb_to_hsv(float(cr), float(cg), float(cb))
            if ks >= 0.3:
                acc_candidate = centroids[k]
                break
    acc_rgb = tuple(int(np.clip(v, 24, 245)) for v in acc_candidate)

    return PhotoPaletteMetrics(
        dominant_rgb=(dom_rgb[0], dom_rgb[1], dom_rgb[2]),
        accent_rgb=(acc_rgb[0], acc_rgb[1], acc_rgb[2]),
        dominant_hex=_rgb_to_hex((dom_rgb[0], dom_rgb[1], dom_rgb[2])),
        accent_hex=_rgb_to_hex((acc_rgb[0], acc_rgb[1], acc_rgb[2])),
        mean_luminance=mean_lum,
        mean_saturation=mean_sat,
        blue_ratio=blue_ratio,
        cyan_ratio=cyan_ratio,
        green_ratio=green_ratio,
        warm_ratio=warm_ratio,
        dark_ratio=dark_ratio,
    )


def select_dynamic_theme(
    *,
    images_bytes: list[bytes],
    scene_hint: str | None = None,
    requested_theme_id: str | None = None,
    fallback_highlight_theme: HighlightTheme = "clean_editorial",
) -> tuple[StudioThemeSpec, PhotoPaletteMetrics]:
    """Choose the ideal theme among 8 curated editorial styles from image pixels + scene cues."""
    metrics = extract_collection_palette(images_bytes)

    if requested_theme_id and requested_theme_id in STUDIO_THEMES:
        return STUDIO_THEMES[requested_theme_id], metrics  # type: ignore[index]

    hint = (scene_hint or "").lower()
    # Explicit scene keywords from Curator / title / places
    if any(k in hint for k in ("marathon", "run", "stadium", "cobalt", "city run", "morning race")):
        return STUDIO_THEMES["cobalt_morning"], metrics
    if any(k in hint for k in ("beach", "ocean", "sea", "coast", "island", "bay")):
        return STUDIO_THEMES["coastal_breeze"], metrics
    if any(k in hint for k in ("forest", "bamboo", "mountain", "trail", "jungle", "pine")):
        return STUDIO_THEMES["forest_mist"], metrics
    if any(k in hint for k in ("night", "neon", "midnight", "skyline", "lantern", "twilight")):
        if metrics.mean_luminance < 115:
            return STUDIO_THEMES["nocturne_neon"], metrics

    # Color-palette driven selection — vibrant blues NEVER receive a dark brown default!
    if metrics.blue_ratio >= 0.16 or (
        metrics.blue_ratio > metrics.warm_ratio * 1.35 and metrics.blue_ratio > 0.08
    ):
        if metrics.cyan_ratio >= metrics.blue_ratio * 0.7:
            return STUDIO_THEMES["coastal_breeze"], metrics
        return STUDIO_THEMES["cobalt_morning"], metrics
    if metrics.cyan_ratio >= 0.14:
        return STUDIO_THEMES["coastal_breeze"], metrics
    if metrics.green_ratio >= 0.16 and metrics.green_ratio > metrics.warm_ratio:
        return STUDIO_THEMES["forest_mist"], metrics
    if metrics.dark_ratio >= 0.56 and metrics.mean_luminance < 88:
        return STUDIO_THEMES["nocturne_neon"], metrics
    if metrics.warm_ratio >= 0.18:
        if fallback_highlight_theme == "warm_postcard":
            return STUDIO_THEMES["scrapbook_postcard"], metrics
        return STUDIO_THEMES["warm_heritage"], metrics
    if metrics.mean_luminance >= 168 and metrics.mean_saturation < 0.28:
        return STUDIO_THEMES["minimalist_gallery"], metrics

    # Respect subtle collection mood when pixels are evenly balanced
    if fallback_highlight_theme == "nostalgic_film":
        return STUDIO_THEMES["vintage_film"], metrics
    if fallback_highlight_theme == "warm_postcard":
        return STUDIO_THEMES["scrapbook_postcard"], metrics
    return STUDIO_THEMES["minimalist_gallery"], metrics

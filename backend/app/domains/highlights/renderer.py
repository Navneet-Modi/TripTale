"""Modular Pillow export renderer powered by TripTale's 4-Agent Creative Pipeline."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.domains.highlights.focal import smart_fit_photo
from app.domains.highlights.schemas import ExportFormat, HighlightTheme

_FONT_SEARCH_DIRS = (
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
)


@dataclass(frozen=True, slots=True)
class ThemePalette:
    """Color and framing tokens per editorial highlight theme."""

    bg: tuple[int, int, int]
    card_bg: tuple[int, int, int]
    ink: tuple[int, int, int]
    muted: tuple[int, int, int]
    accent: tuple[int, int, int]
    border: tuple[int, int, int]
    film_sprockets: bool = False


THEME_PALETTES: dict[HighlightTheme, ThemePalette] = {
    "clean_editorial": ThemePalette(
        bg=(234, 219, 200),
        card_bg=(32, 26, 22),
        ink=(32, 24, 19),
        muted=(98, 82, 70),
        accent=(184, 72, 42),
        border=(196, 174, 150),
    ),
    "warm_postcard": ThemePalette(
        bg=(238, 224, 202),
        card_bg=(44, 32, 24),
        ink=(44, 30, 20),
        muted=(112, 88, 70),
        accent=(186, 82, 40),
        border=(202, 176, 144),
    ),
    "nostalgic_film": ThemePalette(
        bg=(20, 18, 17),
        card_bg=(34, 30, 28),
        ink=(247, 241, 232),
        muted=(186, 176, 164),
        accent=(234, 128, 92),
        border=(66, 58, 53),
        film_sprockets=True,
    ),
}


@dataclass(slots=True)
class RenderPhotoEntry:
    """Photo/video clip bytes or path + caption + place metadata passed into renderer."""

    image_bytes: bytes
    caption: str | None = None
    place_name: str | None = None
    video_bytes: bytes | None = None
    video_path: Path | None = None


@dataclass(slots=True)
class DirectedRenderContext:
    """Visual direction from the 4-Agent Pipeline injected cleanly into Pillow renderers."""

    headline: str
    subtitle: str
    editorial_note: str
    layout_variant: str
    bg_hex: str
    surface_hex: str
    ink_hex: str
    muted_hex: str
    accent_hex: str
    border_hex: str
    captions: list[str] = field(default_factory=list)
    focals: list[tuple[float, float]] = field(default_factory=list)


def _hex_rgb(hx: str, fb: tuple[int, int, int]) -> tuple[int, int, int]:
    c = hx.strip().lstrip("#")
    if len(c) != 6:
        return fb
    try:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    except ValueError:
        return fb


def _palette_from_context(theme: HighlightTheme, ctx: DirectedRenderContext | None) -> ThemePalette:
    base = THEME_PALETTES[theme]
    if ctx is None:
        return base
    return ThemePalette(
        bg=_hex_rgb(ctx.bg_hex, base.bg),
        card_bg=_hex_rgb(ctx.surface_hex, base.card_bg),
        ink=_hex_rgb(ctx.ink_hex, base.ink),
        muted=_hex_rgb(ctx.muted_hex, base.muted),
        accent=_hex_rgb(ctx.accent_hex, base.accent),
        border=_hex_rgb(ctx.border_hex, base.border),
        film_sprockets=base.film_sprockets,
    )


def _load_font(size: int, *, serif: bool = False, bold: bool = False) -> ImageFont.ImageFont:
    candidates: list[str] = []
    if serif:
        candidates.append("DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf")
    candidates.append("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    candidates.append("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")

    for directory in _FONT_SEARCH_DIRS:
        for fname in candidates:
            path = directory / fname
            if path.exists():
                try:
                    return ImageFont.truetype(str(path), size=size)
                except OSError:
                    continue
    return ImageFont.load_default(size=size)


def _open_cover(
    image_bytes: bytes,
    target_w: int,
    target_h: int,
    focal: tuple[float, float] | None = None,
) -> Image.Image:
    fx, fy = focal if focal is not None else (None, None)
    return smart_fit_photo(
        image_bytes, target_w, target_h, focal_x=fx, focal_y=fy, backdrop_blur=True
    )


def _build_atmospheric_backdrop(
    w: int,
    h: int,
    palette: ThemePalette,
    seed_photo: bytes | None,
) -> Image.Image:
    """Create rich radial-tinted, subtly textured backdrop (never dead plain white)."""
    base = Image.new("RGB", (w, h), palette.bg)
    if seed_photo:
        aura = smart_fit_photo(seed_photo, max(120, w // 6), max(120, h // 6), backdrop_blur=False)
        aura = aura.resize((w, h), Image.Resampling.BILINEAR).filter(
            ImageFilter.GaussianBlur(radius=max(36, min(w, h) // 14))
        )
        base = Image.blend(base, aura, alpha=0.18)

    # Subtle paper grain texture
    rng = np.random.default_rng(19)
    arr = np.asarray(base, dtype=np.int16)
    noise = rng.integers(-4, 5, size=(min(512, h), min(512, w), 1), dtype=np.int16)
    tiled = np.tile(noise, ((h // noise.shape[0]) + 1, (w // noise.shape[1]) + 1, 1))[:h, :w]
    textured = np.clip(arr + tiled, 0, 255).astype(np.uint8)
    return Image.fromarray(textured)


def _clip_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> str:
    clean = " ".join(text.strip().split())
    if not clean:
        return ""
    if draw.textlength(clean, font=font) <= max_width:
        return clean
    while len(clean) > 2 and draw.textlength(clean + "…", font=font) > max_width:
        clean = clean[:-1]
    return clean.rstrip() + "…"


def _wrap_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
    max_lines: int = 2,
) -> list[str]:
    words = text.strip().split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if draw.textlength(cand, font=font) <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    remaining_idx = sum(len(ln.split()) for ln in lines)
    tail = " ".join(words[remaining_idx:])
    if tail:
        lines.append(_clip_text(draw, tail, font, max_width))
    return lines[:max_lines]


def _draw_route_panel(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    coords: list[tuple[float, float]],
    palette: ThemePalette,
) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=22,
        fill=palette.card_bg,
        outline=palette.border,
        width=2,
    )
    pad = 26
    inner_w = max(20, (x1 - x0) - 2 * pad)
    inner_h = max(20, (y1 - y0) - 2 * pad)

    if len(coords) < 2:
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=palette.accent)
        return

    lats = [c[0] for c in coords]
    lons = [c[1] for c in coords]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    span_lon = max(1e-5, max_lon - min_lon)
    span_lat = max(1e-5, max_lat - min_lat)

    pts: list[tuple[int, int]] = []
    for lat, lon in coords:
        nx = (lon - min_lon) / span_lon
        ny = 1.0 - (lat - min_lat) / span_lat
        px = int(x0 + pad + nx * inner_w)
        py = int(y0 + pad + ny * inner_h)
        pts.append((px, py))

    draw.line(pts, fill=palette.accent, width=5, joint="curve")
    for idx, (px, py) in enumerate(pts):
        r = 8 if idx in (0, len(pts) - 1) else 5
        fill = palette.accent if idx in (0, len(pts) - 1) else palette.ink
        draw.ellipse(
            [px - r, py - r, px + r, py + r],
            fill=fill,
            outline=palette.card_bg,
            width=2,
        )


def _draw_film_sprockets(draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
    hole_w, hole_h = 20, 32
    step = 64
    for y in range(28, height - 36, step):
        draw.rounded_rectangle([14, y, 14 + hole_w, y + hole_h], radius=5, fill=(56, 51, 48))
        draw.rounded_rectangle(
            [width - 14 - hole_w, y, width - 14, y + hole_h],
            radius=5,
            fill=(56, 51, 48),
        )


def _render_story_9x16(
    palette: ThemePalette,
    title: str,
    subtitle: str | None,
    date_range: str,
    place_labels: list[str],
    route_coords: list[tuple[float, float]],
    photos: list[RenderPhotoEntry],
    ctx: DirectedRenderContext | None,
) -> Image.Image:
    w, h = 1080, 1920
    seed_bytes = photos[0].image_bytes if photos else None
    canvas = _build_atmospheric_backdrop(w, h, palette, seed_bytes)
    draw = ImageDraw.Draw(canvas)
    if palette.film_sprockets:
        _draw_film_sprockets(draw, w, h)

    margin_x = 76
    inner_w = w - margin_x * 2

    kicker_font = _load_font(24, bold=True)
    title_font = _load_font(60, serif=True, bold=True)
    sub_font = _load_font(28)
    caption_font = _load_font(25)

    eff_title = ctx.headline if ctx else title
    eff_sub = ctx.subtitle if ctx else (subtitle or date_range or "Travel Chronicle")
    layout_v = ctx.layout_variant if ctx else "poster_marquee"

    draw.text((margin_x, 82), "TRIPTALE STORY CARD", fill=palette.accent, font=kicker_font)
    title_lines = _wrap_lines(draw, eff_title, title_font, inner_w, max_lines=2)
    cur_y = 124
    for ln in title_lines:
        draw.text((margin_x, cur_y), ln, fill=palette.ink, font=title_font)
        cur_y += 70

    draw.text(
        (margin_x, cur_y + 8),
        _clip_text(draw, eff_sub, sub_font, inner_w),
        fill=palette.muted,
        font=sub_font,
    )

    hero_y = cur_y + 72
    if layout_v == "triptych_film" and len(photos) >= 3:
        strip_h = 380
        gap = 24
        for idx in range(3):
            y0 = hero_y + idx * (strip_h + gap)
            focal = ctx.focals[idx] if ctx and idx < len(ctx.focals) else None
            cap = (
                ctx.captions[idx]
                if ctx and idx < len(ctx.captions)
                else (photos[idx].caption or photos[idx].place_name or f"Scene {idx + 1}")
            )
            draw.rounded_rectangle(
                [margin_x, y0, margin_x + inner_w, y0 + strip_h],
                radius=24,
                fill=palette.card_bg,
                outline=palette.border,
                width=2,
            )
            img = _open_cover(photos[idx].image_bytes, inner_w - 28, strip_h - 68, focal=focal)
            canvas.paste(img, (margin_x + 14, y0 + 14))
            draw.text(
                (margin_x + 22, y0 + strip_h - 44),
                _clip_text(draw, cap, caption_font, inner_w - 44),
                fill=palette.ink,
                font=caption_font,
            )
    else:
        hero_h = 740
        if photos:
            f0 = ctx.focals[0] if ctx and ctx.focals else None
            c0 = (
                ctx.captions[0]
                if ctx and ctx.captions
                else (photos[0].caption or photos[0].place_name or "Featured Moment")
            )
            hero_img = _open_cover(photos[0].image_bytes, inner_w - 28, hero_h - 68, focal=f0)
            draw.rounded_rectangle(
                [margin_x, hero_y, margin_x + inner_w, hero_y + hero_h],
                radius=28,
                fill=palette.card_bg,
                outline=palette.border,
                width=2,
            )
            canvas.paste(hero_img, (margin_x + 14, hero_y + 14))
            draw.text(
                (margin_x + 22, hero_y + hero_h - 46),
                _clip_text(draw, c0, caption_font, inner_w - 44),
                fill=palette.muted,
                font=caption_font,
            )

        grid_y = hero_y + hero_h + 30
        tile_gap = 24
        tile_w = (inner_w - tile_gap) // 2
        tile_h = 410
        for idx in range(2):
            tx = margin_x + idx * (tile_w + tile_gap)
            draw.rounded_rectangle(
                [tx, grid_y, tx + tile_w, grid_y + tile_h],
                radius=24,
                fill=palette.card_bg,
                outline=palette.border,
                width=2,
            )
            p_idx = idx + 1 if len(photos) > idx + 1 else 0
            if photos:
                fi = ctx.focals[p_idx] if ctx and p_idx < len(ctx.focals) else None
                cap = (
                    ctx.captions[p_idx]
                    if ctx and p_idx < len(ctx.captions)
                    else (
                        photos[p_idx].place_name or photos[p_idx].caption or f"Highlight {idx + 2}"
                    )
                )
                tile_img = _open_cover(
                    photos[p_idx].image_bytes, tile_w - 24, tile_h - 66, focal=fi
                )
                canvas.paste(tile_img, (tx + 12, grid_y + 12))
                draw.text(
                    (tx + 18, grid_y + tile_h - 44),
                    _clip_text(draw, cap, caption_font, tile_w - 36),
                    fill=palette.muted,
                    font=caption_font,
                )

    # Bottom route panel + places footer
    route_box = (margin_x, 1550, margin_x + 330, 1824)
    _draw_route_panel(draw, route_box, route_coords, palette)

    places_x = margin_x + 362
    places_w = inner_w - 362
    draw.text((places_x, 1564), "STOPS VISITED", fill=palette.accent, font=kicker_font)
    places_text = place_labels[:3] if place_labels else ["Curated Moments"]
    for p_idx, p_label in enumerate(places_text):
        draw.text(
            (places_x, 1608 + p_idx * 42),
            _clip_text(draw, f"•  {p_label}", caption_font, places_w),
            fill=palette.ink,
            font=caption_font,
        )
    if ctx and ctx.editorial_note:
        note_lines = _wrap_lines(draw, ctx.editorial_note, sub_font, places_w, max_lines=2)
        for ni, nline in enumerate(note_lines):
            draw.text((places_x, 1744 + ni * 34), nline, fill=palette.muted, font=sub_font)
    return canvas


def _render_summary_card(
    palette: ThemePalette,
    title: str,
    subtitle: str | None,
    date_range: str,
    place_labels: list[str],
    route_coords: list[tuple[float, float]],
    photos: list[RenderPhotoEntry],
    ctx: DirectedRenderContext | None,
) -> Image.Image:
    w, h = 1600, 1000
    seed_bytes = photos[0].image_bytes if photos else None
    canvas = _build_atmospheric_backdrop(w, h, palette, seed_bytes)
    draw = ImageDraw.Draw(canvas)

    margin = 58
    left_w = 870
    right_x = margin + left_w + 46
    right_w = w - right_x - margin

    title_font = _load_font(52, serif=True, bold=True)
    sub_font = _load_font(25)
    kicker_font = _load_font(21, bold=True)
    body_font = _load_font(23)

    eff_title = ctx.headline if ctx else title
    eff_sub = ctx.subtitle if ctx else (date_range or subtitle or "TripTale Postcard")
    eff_note = ctx.editorial_note if ctx else (subtitle or "")

    # Outer editorial border framing
    draw.rounded_rectangle(
        [28, 28, w - 28, h - 28],
        radius=34,
        fill=None,
        outline=palette.border,
        width=2,
    )

    if photos:
        f0 = ctx.focals[0] if ctx and ctx.focals else None
        hero = _open_cover(photos[0].image_bytes, left_w, 556, focal=f0)
        draw.rounded_rectangle(
            [margin - 6, margin - 6, margin + left_w + 6, margin + 562],
            radius=26,
            fill=palette.card_bg,
            outline=palette.border,
            width=2,
        )
        canvas.paste(hero, (margin, margin))

    strip_y = margin + 588
    strip_gap = 20
    strip_w = (left_w - strip_gap * 2) // 3
    strip_h = h - strip_y - margin
    for idx in range(3):
        sx = margin + idx * (strip_w + strip_gap)
        p_idx = idx + 1 if len(photos) > idx + 1 else 0
        if photos:
            fi = ctx.focals[p_idx] if ctx and p_idx < len(ctx.focals) else None
            thumb = _open_cover(photos[p_idx].image_bytes, strip_w, strip_h, focal=fi)
            draw.rounded_rectangle(
                [sx - 3, strip_y - 3, sx + strip_w + 3, strip_y + strip_h + 3],
                radius=18,
                fill=palette.card_bg,
                outline=palette.border,
                width=2,
            )
            canvas.paste(thumb, (sx, strip_y))

    draw.text((right_x, margin), "JOURNEY POSTCARD", fill=palette.accent, font=kicker_font)
    title_lines = _wrap_lines(draw, eff_title, title_font, right_w, max_lines=2)
    ty = margin + 38
    for ln in title_lines:
        draw.text((right_x, ty), ln, fill=palette.ink, font=title_font)
        ty += 60

    draw.text(
        (right_x, ty + 6),
        _clip_text(draw, eff_sub, sub_font, right_w),
        fill=palette.muted,
        font=sub_font,
    )

    note_y = ty + 48
    if eff_note:
        for nl in _wrap_lines(draw, eff_note, body_font, right_w, max_lines=2):
            draw.text((right_x, note_y), nl, fill=palette.ink, font=body_font)
            note_y += 32

    map_top = max(margin + 250, note_y + 18)
    _draw_route_panel(
        draw,
        (right_x, map_top, right_x + right_w, map_top + 330),
        route_coords,
        palette,
    )

    places_top = map_top + 360
    draw.text((right_x, places_top), "HIGHLIGHT STOPS", fill=palette.accent, font=kicker_font)
    for p_idx, p_label in enumerate((place_labels or ["Captured Moments"])[:4]):
        if places_top + 36 + p_idx * 38 > h - margin:
            break
        draw.text(
            (right_x, places_top + 36 + p_idx * 38),
            _clip_text(draw, f"·  {p_label}", body_font, right_w),
            fill=palette.ink,
            font=body_font,
        )
    return canvas


def _render_photo_frame(
    palette: ThemePalette,
    title: str,
    subtitle: str | None,
    date_range: str,
    place_labels: list[str],
    route_coords: list[tuple[float, float]],
    photos: list[RenderPhotoEntry],
    ctx: DirectedRenderContext | None,
) -> Image.Image:
    # 4:5 gallery print ratio (2400 x 3000) suited for fine framing
    w, h = 2400, 3000
    seed_bytes = photos[0].image_bytes if photos else None
    canvas = _build_atmospheric_backdrop(w, h, palette, seed_bytes)
    draw = ImageDraw.Draw(canvas)

    outer_pad = 140
    draw.rounded_rectangle(
        [outer_pad, outer_pad, w - outer_pad, h - outer_pad],
        radius=36,
        fill=palette.card_bg,
        outline=palette.border,
        width=5,
    )
    # Fine gallery inner bevel hairline
    bevel = outer_pad + 42
    draw.rounded_rectangle(
        [bevel, bevel, w - bevel, h - bevel],
        radius=24,
        fill=None,
        outline=palette.accent,
        width=2,
    )

    inner_x = outer_pad + 112
    inner_w = w - inner_x * 2

    title_font = _load_font(82, serif=True, bold=True)
    sub_font = _load_font(36)
    kicker_font = _load_font(28, bold=True)
    cap_font = _load_font(32)

    eff_title = ctx.headline if ctx else title
    eff_sub = ctx.subtitle if ctx else (date_range or subtitle or "Collector Archive")
    eff_note = (
        ctx.editorial_note
        if ctx
        else (photos[0].caption if photos else None) or (photos[0].place_name if photos else "")
    )

    hero_y = outer_pad + 104
    hero_h = 1520
    if photos:
        f0 = ctx.focals[0] if ctx and ctx.focals else None
        hero = _open_cover(photos[0].image_bytes, inner_w, hero_h, focal=f0)
        canvas.paste(hero, (inner_x, hero_y))

    strip_y = hero_y + hero_h + 56
    strip_gap = 38
    tile_w = (inner_w - strip_gap * 2) // 3
    tile_h = 450
    for idx in range(3):
        tx = inner_x + idx * (tile_w + strip_gap)
        p_idx = idx + 1 if len(photos) > idx + 1 else 0
        if photos:
            fi = ctx.focals[p_idx] if ctx and p_idx < len(ctx.focals) else None
            img = _open_cover(photos[p_idx].image_bytes, tile_w, tile_h, focal=fi)
            canvas.paste(img, (tx, strip_y))

    footer_y = strip_y + tile_h + 74
    draw.text(
        (inner_x, footer_y), "TRIPTALE GALLERY EDITION", fill=palette.accent, font=kicker_font
    )
    draw.text(
        (inner_x, footer_y + 46),
        _clip_text(draw, eff_title, title_font, inner_w - 460),
        fill=palette.ink,
        font=title_font,
    )
    meta = "  ·  ".join(p for p in [eff_sub, *place_labels[:2]] if p)
    draw.text(
        (inner_x, footer_y + 154),
        _clip_text(draw, meta, sub_font, inner_w - 460),
        fill=palette.muted,
        font=sub_font,
    )
    if eff_note:
        for ni, nline in enumerate(
            _wrap_lines(draw, eff_note, cap_font, inner_w - 460, max_lines=2)
        ):
            draw.text((inner_x, footer_y + 216 + ni * 42), nline, fill=palette.ink, font=cap_font)

    _draw_route_panel(
        draw,
        (inner_x + inner_w - 420, footer_y + 10, inner_x + inner_w, footer_y + 310),
        route_coords,
        palette,
    )
    return canvas


def render_highlight_export(
    *,
    export_format: ExportFormat,
    theme: HighlightTheme,
    title: str,
    subtitle: str | None,
    date_range: str,
    place_labels: list[str],
    route_coords: list[tuple[float, float]],
    photos: list[RenderPhotoEntry],
    directed: DirectedRenderContext | None = None,
) -> tuple[bytes, str, Literal["png"]]:
    """Render a highlight collection into high-resolution PNG bytes."""
    palette = _palette_from_context(theme, directed)

    if export_format == "story_9x16_png":
        img = _render_story_9x16(
            palette, title, subtitle, date_range, place_labels, route_coords, photos, directed
        )
    elif export_format == "summary_card_png":
        img = _render_summary_card(
            palette, title, subtitle, date_range, place_labels, route_coords, photos, directed
        )
    else:
        img = _render_photo_frame(
            palette, title, subtitle, date_range, place_labels, route_coords, photos, directed
        )

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), "image/png", "png"

"""Playwright Chromium high-DPI HTML/CSS renderer for Postcards, Frames, Posters & Books."""

from __future__ import annotations

import base64
import html
import io
import math
from dataclasses import dataclass, field
from typing import Literal

from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

from app.domains.highlights.focal import analyze_photo_framing
from app.domains.highlights.themes import (
    PhotoPaletteMetrics,
    StudioThemeSpec,
    clean_copy_no_ellipsis,
)

_GOOGLE_FONTS_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
    "family=Cormorant+Garamond:ital,wght@0,500;0,600;0,700;1,500"
    "&family=Fraunces:opsz,wght@9..144,500;9..144,600"
    "&family=Instrument+Serif:ital@0;1"
    "&family=Plus+Jakarta+Sans:wght@400;500;600;700"
    '&family=Space+Mono:wght@400;700&display=swap">'
)


@dataclass(slots=True)
class HtmlRenderPhoto:
    """Enhanced image payload and editorial metadata passed into Playwright HTML templates."""

    image_bytes: bytes
    caption: str
    place_name: str
    focal_x: float = 0.5
    focal_y: float = 0.42
    pull_quote: str | None = None
    captured_label: str = ""
    is_portrait: bool = False


@dataclass(slots=True)
class HtmlRenderInput:
    """Complete visual, cartographic, and typographic bundle for static Playwright rendering."""

    theme: StudioThemeSpec
    palette_metrics: PhotoPaletteMetrics
    headline: str
    subtitle: str
    editorial_note: str
    date_range: str
    place_labels: list[str]
    route_coords: list[tuple[float, float]]
    map_png_bytes: bytes
    photos: list[HtmlRenderPhoto] = field(default_factory=list)
    layout_variant: str = "split_postcard"
    spread_layouts: list[str] = field(default_factory=list)


def _img_data_uri(raw: bytes) -> str:
    try:
        with Image.open(io.BytesIO(raw)) as img:
            fmt = (img.format or "JPEG").upper()
            mime = "image/png" if fmt == "PNG" else "image/jpeg"
            if fmt not in ("PNG", "JPEG"):
                buf = io.BytesIO()
                ImageOps.exif_transpose(img).convert("RGB").save(buf, format="JPEG", quality=91)
                raw = buf.getvalue()
                mime = "image/jpeg"
    except Exception:
        mime = "image/png"
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _format_coord_badge(coords: list[tuple[float, float]]) -> str:
    if not coords:
        return "TRIPTALE ARCHIVE"
    lat, lon = coords[0]
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"{abs(lat):.2f}° {ns} · {abs(lon):.2f}° {ew}"


_clamp_clean = clean_copy_no_ellipsis


def _base_head_css(spec: StudioThemeSpec, metrics: PhotoPaletteMetrics, include_fonts: bool) -> str:
    links = _GOOGLE_FONTS_LINK if include_fonts else ""
    radius_px = "4px" if spec.id == "minimalist_gallery" else "14px"
    grain_op = f"{spec.film_grain:.3f}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
{links}
<style>
  :root {{
    --bg: {spec.bg_hex};
    --surface: {spec.surface_hex};
    --ink: {spec.ink_hex};
    --muted: {spec.muted_hex};
    --accent: {spec.accent_hex};
    --accent-soft: {spec.accent_soft_hex};
    --border: {spec.border_hex};
    --aura-a: {metrics.dominant_hex}26;
    --aura-b: {metrics.accent_hex}22;
    --font-display: {spec.font_display};
    --font-sans: {spec.font_sans};
    --radius: {radius_px};
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: 100%;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--font-sans);
    -webkit-font-smoothing: antialiased;
    overflow: hidden;
  }}
  .stage {{
    position: relative;
    width: 100%;
    height: 100%;
    background:
      radial-gradient(circle at 14% 16%, var(--aura-a) 0%, transparent 48%),
      radial-gradient(circle at 86% 84%, var(--aura-b) 0%, transparent 52%),
      var(--bg);
    overflow: hidden;
  }}
  .grain {{
    pointer-events: none;
    position: absolute;
    inset: 0;
    opacity: {grain_op};
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 180 180' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.82' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
    z-index: 40;
  }}
  .photo-box {{
    position: relative;
    overflow: hidden;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    box-shadow: 0 12px 26px -12px rgba(10, 12, 18, 0.28);
  }}
  .photo-box img.bg-blur {{
    position: absolute;
    inset: -12px;
    width: calc(100% + 24px);
    height: calc(100% + 24px);
    object-fit: cover;
    filter: blur(18px) brightness(0.86);
    opacity: 0.45;
  }}
  .photo-box img.fg {{
    position: relative;
    width: 100%;
    height: 100%;
    display: block;
    z-index: 2;
  }}
  .serif {{ font-family: var(--font-display); }}
  .mono {{ font-family: 'Space Mono', ui-monospace, monospace; }}
  .no-clip {{
    overflow-wrap: break-word;
    word-wrap: break-word;
    hyphens: none;
  }}
</style>
</head>"""


def _photo_img_html(p: HtmlRenderPhoto, *, slot_landscape: bool = True) -> str:
    uri = _img_data_uri(p.image_bytes)
    alt = html.escape(p.caption or p.place_name)
    pos = f"{round(p.focal_x * 100)}% {round(p.focal_y * 100)}%"
    mismatch = (p.is_portrait and slot_landscape) or ((not p.is_portrait) and (not slot_landscape))
    fit = "contain" if mismatch else "cover"
    bg_blur = f'<img class="bg-blur" src="{uri}" alt="" />' if mismatch else ""
    return f'{bg_blur}<img class="fg" src="{uri}" alt="{alt}" style="object-fit:{fit}; object-position:{pos};" />'


def _build_postcard_html(data: HtmlRenderInput, *, include_fonts: bool) -> str:
    """Viewport 800x500 @ 2x = 1600x1000 high-DPI Landscape Trip Postcard."""
    spec = data.theme
    photos = data.photos or []
    hero = photos[0] if photos else None
    support = [photos[i % len(photos)] for i in range(1, 4)] if photos else []
    map_uri = _img_data_uri(data.map_png_bytes)

    headline = html.escape(_clamp_clean(data.headline, 28))
    subtitle = html.escape(_clamp_clean(data.subtitle or data.date_range, 55))
    note = html.escape(_clamp_clean(data.editorial_note, 125))
    coords_label = html.escape(_format_coord_badge(data.route_coords))
    stops = [
        html.escape(_clamp_clean(s, 26)) for s in (data.place_labels or ["Captured Route"])[:4]
    ]
    stops_html = "".join(
        f'<li><span class="dot">{idx + 1}</span><span>{label}</span></li>'
        for idx, label in enumerate(stops)
    )
    thumbs_html = "".join(
        f'<div class="photo-box thumb">{_photo_img_html(p, slot_landscape=True)}</div>'
        for p in support
    )
    hero_html = _photo_img_html(hero, slot_landscape=True) if hero else ""
    stamp_badge = " · POSTMARK" if spec.scrapbook_accents else ""

    return f"""{_base_head_css(spec, data.palette_metrics, include_fonts)}
<body>
<div class="stage postcard" style="width:800px; height:500px; padding:24px;">
  <div class="grain"></div>
  <div style="position:relative; z-index:5; height:100%; display:grid; grid-template-columns:1.32fr 1fr; gap:20px; border:1px solid var(--border); border-radius:16px; padding:18px; background: color-mix(in srgb, var(--surface) 44%, transparent);">
    <div style="display:grid; grid-template-rows:1fr 94px; gap:12px; min-height:0;">
      <div class="photo-box" style="height:100%;">
        {hero_html}
        <div class="mono" style="position:absolute; top:10px; left:10px; z-index:4; background:rgba(12,16,24,0.72); color:#f8fafc; font-size:9px; letter-spacing:0.08em; padding:4px 8px; border-radius:999px;">
          {coords_label}{stamp_badge}
        </div>
      </div>
      <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:10px;">
        {thumbs_html}
      </div>
    </div>

    <div style="display:flex; flex-direction:column; justify-content:space-between; gap:10px; min-width:0; padding:2px 4px;">
      <div>
        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px;">
          <span style="font-size:9px; font-weight:700; letter-spacing:0.18em; text-transform:uppercase; color:var(--accent);">
            TRIPTALE POSTCARD
          </span>
          <span class="mono" style="font-size:8.5px; padding:3px 7px; border-radius:999px; background:var(--accent-soft); color:var(--accent);">
            {html.escape(spec.name.upper())}
          </span>
        </div>
        <h1 class="serif no-clip" style="font-size:29px; line-height:1.06; font-weight:600; color:var(--ink);">
          {headline}
        </h1>
        <p class="no-clip" style="margin-top:5px; font-size:11.5px; font-weight:500; color:var(--muted);">
          {subtitle}
        </p>
        <p class="no-clip" style="margin-top:7px; font-size:11px; line-height:1.38; color:var(--ink); opacity:0.88;">
          {note}
        </p>
      </div>

      <div style="position:relative; height:166px; border-radius:12px; overflow:hidden; border:1px solid var(--border); background:var(--surface); box-shadow: 0 8px 18px -10px rgba(0,0,0,0.25);">
        <img src="{map_uri}" alt="Route map" style="width:100%; height:100%; object-fit:contain; display:block;" />
      </div>

      <div>
        <div style="font-size:8.5px; font-weight:700; letter-spacing:0.16em; text-transform:uppercase; color:var(--accent); margin-bottom:5px;">
          Journey Stops
        </div>
        <ul style="list-style:none; display:grid; grid-template-columns:1fr 1fr; gap:4px 10px; font-size:10px; color:var(--ink);">
          {stops_html}
        </ul>
      </div>
    </div>
  </div>
</div>
<style>
  .postcard .thumb {{ position:relative; height:100%; }}
  .postcard .thumb .cap {{
    position:absolute; left:6px; right:6px; bottom:5px; z-index:4;
    font-size:8.5px; font-weight:600; color:#fff;
    text-shadow: 0 1px 4px rgba(0,0,0,0.85);
    line-height:1.15;
  }}
  .postcard ul li {{ display:flex; align-items:center; gap:5px; min-width:0; }}
  .postcard ul li .dot {{
    flex:0 0 auto; width:14px; height:14px; border-radius:999px;
    background:var(--accent-soft); color:var(--accent); font-size:8px; font-weight:700;
    display:inline-flex; align-items:center; justify-content:center;
  }}
</style>
</body></html>"""


def _build_wall_frame_html(data: HtmlRenderInput, *, include_fonts: bool) -> str:
    """Viewport 1200x1500 @ 2x = 2400x3000 Print-Ready 4:5 Museum Wall Frame."""
    spec = data.theme
    photos = data.photos or []
    hero = photos[0] if photos else None
    strip = [photos[i % len(photos)] for i in range(1, 4)] if photos else []
    map_uri = _img_data_uri(data.map_png_bytes)

    headline = html.escape(_clamp_clean(data.headline, 28))
    subtitle = html.escape(_clamp_clean(data.subtitle or data.date_range, 55))
    note = html.escape(_clamp_clean(data.editorial_note, 125))
    place_meta = html.escape(" · ".join(_clamp_clean(p, 24) for p in data.place_labels[:3]))
    strip_html = "".join(
        f'<div class="photo-box" style="height:224px;">{_photo_img_html(p, slot_landscape=True)}</div>'
        for p in strip
    )
    hero_html = _photo_img_html(hero, slot_landscape=False) if hero else ""
    film_class = "35mm-border" if spec.film_frame else ""

    return f"""{_base_head_css(spec, data.palette_metrics, include_fonts)}
<body>
<div class="stage {film_class}" style="width:1200px; height:1500px; padding:66px;">
  <div class="grain"></div>
  <div style="position:relative; z-index:5; width:100%; height:100%; background:var(--surface); border:2px solid var(--border); border-radius:16px; padding:20px; box-shadow:0 28px 60px -22px rgba(0,0,0,0.34);">
    <div style="width:100%; height:100%; border:1px solid var(--accent); border-radius:10px; padding:34px; display:flex; flex-direction:column; justify-content:space-between; gap:24px;">
      <div class="photo-box" style="flex:1 1 auto; min-height:0; border-radius:8px;">
        {hero_html}
      </div>

      <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:20px;">
        {strip_html}
      </div>

      <div style="display:grid; grid-template-columns:1fr 220px; gap:28px; align-items:center; border-top:1px solid var(--border); padding-top:22px;">
        <div style="min-width:0;">
          <div style="font-size:12px; font-weight:700; letter-spacing:0.24em; text-transform:uppercase; color:var(--accent);">
            TRIPTALE GALLERY EDITION · {html.escape(spec.name.upper())}
          </div>
          <h1 class="serif no-clip" style="margin-top:8px; font-size:48px; line-height:1.04; font-weight:600; color:var(--ink);">
            {headline}
          </h1>
          <p class="no-clip" style="margin-top:8px; font-size:15px; font-weight:600; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted);">
            {subtitle}{f" · {place_meta}" if place_meta else ""}
          </p>
          <p class="no-clip" style="margin-top:10px; font-size:17px; line-height:1.42; color:var(--ink); opacity:0.88;">
            {note}
          </p>
        </div>

        <div style="height:170px; width:220px; border-radius:10px; overflow:hidden; border:1px solid var(--border); background:var(--surface);">
          <img src="{map_uri}" alt="Route mini map" style="width:100%; height:100%; object-fit:contain; display:block;" />
        </div>
      </div>
    </div>
  </div>
</div>
</body></html>"""


def _build_story_poster_html(data: HtmlRenderInput, *, include_fonts: bool) -> str:
    """Viewport 540x960 @ 2x = 1080x1920 Mobile-Safe 9:16 Social Story Poster."""
    spec = data.theme
    photos = data.photos or []
    hero = photos[0] if photos else None
    p1 = photos[1 % len(photos)] if photos else None
    p2 = photos[2 % len(photos)] if photos else None
    map_uri = _img_data_uri(data.map_png_bytes)

    headline = html.escape(_clamp_clean(data.headline, 28))
    subtitle = html.escape(_clamp_clean(data.subtitle or data.date_range, 55))
    tagline = html.escape(_clamp_clean(data.editorial_note, 95))
    stops = [
        html.escape(_clamp_clean(s, 28)) for s in (data.place_labels or ["Featured Route"])[:3]
    ]
    stops_html = "".join(
        f'<div style="display:flex; align-items:center; gap:6px; font-size:11.5px; font-weight:600; color:var(--ink);">'
        f'<span style="width:7px; height:7px; border-radius:999px; background:var(--accent); flex:0 0 auto;"></span>'
        f'<span class="no-clip">{s}</span></div>'
        for s in stops
    )
    tilt = data.layout_variant != "triptych_film"
    r1 = "transform:rotate(-1.3deg);" if tilt else ""
    r2 = "transform:rotate(1.4deg);" if tilt else ""

    return f"""{_base_head_css(spec, data.palette_metrics, include_fonts)}
<body>
<div class="stage" style="width:540px; height:960px; padding:52px 32px 34px; display:flex; flex-direction:column; justify-content:space-between; gap:18px;">
  <div class="grain"></div>
  <div style="position:relative; z-index:5;">
    <div style="display:flex; align-items:center; justify-content:space-between;">
      <span style="font-size:10px; font-weight:700; letter-spacing:0.22em; text-transform:uppercase; color:var(--accent);">
        TRIPTALE STORY POSTER
      </span>
      <span class="mono" style="font-size:9px; color:var(--muted);">
        {_format_coord_badge(data.route_coords)}
      </span>
    </div>
    <h1 class="serif no-clip" style="margin-top:8px; font-size:38px; line-height:1.05; font-weight:600; color:var(--ink);">
      {headline}
    </h1>
    <p class="no-clip" style="margin-top:6px; font-size:13px; color:var(--muted);">
      {subtitle}
    </p>
  </div>

  <div style="position:relative; z-index:5; flex:1 1 auto; display:grid; grid-template-rows:1.45fr 1fr; gap:14px; min-height:0;">
    <div class="photo-box" style="padding:7px; background:var(--surface);">
      <div style="position:relative; width:100%; height:100%; border-radius:10px; overflow:hidden;">
        {_photo_img_html(hero, slot_landscape=True) if hero else ""}
        <div style="position:absolute; left:10px; right:10px; bottom:9px; z-index:4; background:rgba(12,15,22,0.72); color:#fff; padding:5px 10px; border-radius:8px; font-size:11px; font-weight:500;">
          {html.escape(_clamp_clean(hero.caption or hero.place_name, 45)) if hero else ""}
        </div>
      </div>
    </div>

    <div style="display:grid; grid-template-columns:1fr 1fr; gap:14px; min-height:0;">
      <div class="photo-box" style="padding:6px; background:var(--surface); {r1}">
        <div style="position:relative; width:100%; height:100%; border-radius:8px; overflow:hidden;">
          {_photo_img_html(p1, slot_landscape=False) if p1 else ""}
          <div style="position:absolute; left:8px; right:8px; bottom:7px; z-index:4; background:rgba(12,15,22,0.72); color:#fff; padding:4px 8px; border-radius:6px; font-size:10px;">
            {html.escape(_clamp_clean(p1.caption or p1.place_name, 34)) if p1 else ""}
          </div>
        </div>
      </div>
      <div class="photo-box" style="padding:6px; background:var(--surface); {r2}">
        <div style="position:relative; width:100%; height:100%; border-radius:8px; overflow:hidden;">
          {_photo_img_html(p2, slot_landscape=False) if p2 else ""}
          <div style="position:absolute; left:8px; right:8px; bottom:7px; z-index:4; background:rgba(12,15,22,0.72); color:#fff; padding:4px 8px; border-radius:6px; font-size:10px;">
            {html.escape(_clamp_clean(p2.caption or p2.place_name, 34)) if p2 else ""}
          </div>
        </div>
      </div>
    </div>
  </div>

  <div style="position:relative; z-index:5; display:grid; grid-template-columns:156px 1fr; gap:14px; align-items:center; padding:12px; border-radius:16px; background:var(--surface); border:1px solid var(--border); box-shadow:0 10px 24px -12px rgba(0,0,0,0.22);">
    <div style="height:122px; border-radius:10px; overflow:hidden; border:1px solid var(--border); background:var(--surface);">
      <img src="{map_uri}" alt="Route map" style="width:100%; height:100%; object-fit:contain; display:block;" />
    </div>
    <div style="display:flex; flex-direction:column; gap:6px; min-width:0;">
      <span style="font-size:9px; font-weight:700; letter-spacing:0.18em; text-transform:uppercase; color:var(--accent);">
        ROUTE &amp; STOPS
      </span>
      <div style="display:flex; flex-direction:column; gap:3px;">
        {stops_html}
      </div>
      <p class="no-clip" style="font-size:11px; line-height:1.35; color:var(--muted); margin-top:2px;">
        {tagline}
      </p>
    </div>
  </div>
</div>
</body></html>"""


def _render_html_to_png_sync(html_doc: str, vp_w: int, vp_h: int, scale: int) -> bytes:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
        )
        try:
            page = browser.new_page(
                viewport={"width": vp_w, "height": vp_h},
                device_scale_factor=scale,
            )
            page.set_content(html_doc, wait_until="domcontentloaded", timeout=8000)
            try:
                page.evaluate(
                    "() => Promise.race([document.fonts ? document.fonts.ready : Promise.resolve(), "
                    "new Promise(r => setTimeout(r, 900))])"
                )
            except Exception:
                pass
            return page.screenshot(type="png")
        finally:
            browser.close()


def enrich_render_photos(photos: list[HtmlRenderPhoto]) -> list[HtmlRenderPhoto]:
    """Ensure focal coordinates and portrait flags are populated accurately for HTML templates."""
    out: list[HtmlRenderPhoto] = []
    for p in photos:
        if math.isclose(p.focal_x, 0.5) and math.isclose(p.focal_y, 0.42):
            info = analyze_photo_framing(p.image_bytes)
            p.focal_x = info.focal_x
            p.focal_y = info.focal_y
            p.is_portrait = info.is_portrait
        else:
            try:
                with Image.open(io.BytesIO(p.image_bytes)) as im:
                    oriented = ImageOps.exif_transpose(im)
                    p.is_portrait = oriented.height > oriented.width * 1.05
            except Exception:
                pass
        out.append(p)
    return out


def render_static_export_playwright(
    *,
    export_format: Literal["story_9x16_png", "summary_card_png", "photo_frame_png"],
    data: HtmlRenderInput,
    include_fonts: bool = True,
) -> bytes:
    """Render Postcard (1600x1000), Wall Frame (2400x3000), or Story (1080x1920) via Chromium."""
    data.photos = enrich_render_photos(data.photos)
    if export_format == "story_9x16_png":
        html_doc = _build_story_poster_html(data, include_fonts=include_fonts)
        return _render_html_to_png_sync(html_doc, vp_w=540, vp_h=960, scale=2)
    if export_format == "summary_card_png":
        html_doc = _build_postcard_html(data, include_fonts=include_fonts)
        return _render_html_to_png_sync(html_doc, vp_w=800, vp_h=500, scale=2)
    html_doc = _build_wall_frame_html(data, include_fonts=include_fonts)
    return _render_html_to_png_sync(html_doc, vp_w=1200, vp_h=1500, scale=2)

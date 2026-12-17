"""Unit tests for BlueprintLoader, Dynamic 8-Theme Engine, Photo Enhancer, Maps & Copy Limits."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.domains.highlights.blueprint_loader import DEFAULT_BLUEPRINTS_DIR, BlueprintLoader
from app.domains.highlights.map_renderer import catmull_rom_spline, render_route_map_png
from app.domains.highlights.multi_agent import CopyPackage, _clean_no_ellipsis
from app.domains.highlights.photo_enhancer import enhance_photo_bytes
from app.domains.highlights.service import _collect_route_coords
from app.domains.highlights.themes import STUDIO_THEMES, select_dynamic_theme


def _solid_or_gradient_bytes(rgb_main: tuple[int, int, int], w: int = 320, h: int = 240) -> bytes:
    img = Image.new("RGB", (w, h), rgb_main)
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, w - 20, h - 20], fill=rgb_main, outline=(245, 248, 255), width=4)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def test_blueprint_loader_discovers_all_seven_specs() -> None:
    loader = BlueprintLoader(DEFAULT_BLUEPRINTS_DIR)
    files = loader.available_blueprints()
    expected = {
        "00_theme_and_photo_enhancer.md",
        "01_map_renderer.md",
        "02_trip_postcard.md",
        "03_wall_frame.md",
        "04_story_poster.md",
        "05_editorial_photobook.md",
        "06_video_reel_and_audio.md",
    }
    assert expected.issubset(set(files))
    assert len(STUDIO_THEMES) >= 8

    postcard_doc = loader.load_for_format("summary_card")
    assert "TRIPTALE" in postcard_doc.upper() or "POSTCARD" in postcard_doc.upper()
    assert "OSRM" in postcard_doc
    reel_doc = loader.load_for_format("social_reel")
    assert "ZERO VOICEOVER" in reel_doc.upper()


def test_dynamic_theme_never_picks_brown_for_vibrant_blue_photos() -> None:
    blue_run_photo = _solid_or_gradient_bytes((22, 82, 232))
    theme, metrics = select_dynamic_theme(
        images_bytes=[blue_run_photo],
        scene_hint="Bengaluru Marathon Dawn Run",
    )
    assert theme.id in ("cobalt_morning", "coastal_breeze")
    assert metrics.blue_ratio > 0.25

    forest_photo = _solid_or_gradient_bytes((34, 130, 62))
    forest_theme, _ = select_dynamic_theme(
        images_bytes=[forest_photo],
        scene_hint="Arashiyama Bamboo Path",
    )
    assert forest_theme.id == "forest_mist"


def test_photo_enhancer_lifts_flat_dark_photo() -> None:
    dark_cast = _solid_or_gradient_bytes((38, 46, 36), w=420, h=300)
    out = enhance_photo_bytes(dark_cast, theme_tint_hex="#1D4ED8", tint_strength=0.06)
    with Image.open(io.BytesIO(out)) as im:
        assert im.size == (420, 300)
        pixels = list(im.convert("L").get_flattened_data())
        mean_luma = sum(pixels) / len(pixels)
        assert mean_luma > 46


@pytest.mark.asyncio
async def test_route_map_renders_curved_splines_and_png(tmp_path: Path) -> None:
    coords = [(12.9716, 77.5946), (12.9810, 77.6080), (12.9615, 77.6387)]
    curved = catmull_rom_spline(coords, samples_per_segment=12)
    assert len(curved) > len(coords) * 8

    png_bytes, source = await render_route_map_png(
        stops=coords,
        width=480,
        height=300,
        style="positron",
        cache_dir=tmp_path,
        allow_network=False,
    )
    assert source.endswith("spline_offline")
    with Image.open(io.BytesIO(png_bytes)) as map_img:
        assert map_img.size == (480, 300)


def test_zero_truncation_clean_clamping() -> None:
    raw = "A Remarkably Extraordinary Morning Run Through Lush Bengaluru Parks..."
    clamped = _clean_no_ellipsis(raw, 28)
    assert len(clamped) <= 28
    assert "..." not in clamped and "…" not in clamped
    pkg = CopyPackage(
        headline=clamped,
        subtitle=_clean_no_ellipsis("Cubbon Park to MG Road and Beyond Forevermore", 55),
        editorial_note="Clean lines without trailing dots",
        captions=[
            _clean_no_ellipsis("Sunlight breaking over cobalt race jerseys at mile four", 45)
        ],
        pull_quotes=[None],
        agent_label="Test",
    )
    assert len(pkg.subtitle) <= 55 and "..." not in pkg.subtitle
    assert len(pkg.captions[0]) <= 45 and "..." not in pkg.captions[0]


def test_collect_route_coords_falls_back_to_collection_photo_gps() -> None:
    from types import SimpleNamespace
    from uuid import uuid4

    m1, m2 = uuid4(), uuid4()
    items = [SimpleNamespace(stop_id=None, media_id=m1), SimpleNamespace(stop_id=None, media_id=m2)]
    media_map = {
        m1: SimpleNamespace(latitude=35.0116, longitude=135.7681),
        m2: SimpleNamespace(latitude=34.9671, longitude=135.7727),
    }
    coords = _collect_route_coords(items, {}, media_map, [])  # type: ignore[arg-type]
    assert coords == [(35.0116, 135.7681), (34.9671, 135.7727)]


@pytest.mark.asyncio
async def test_route_map_handles_empty_coords_without_fake_city(tmp_path: Path) -> None:
    png_bytes, source = await render_route_map_png(
        stops=[],
        width=320,
        height=200,
        style="positron",
        cache_dir=tmp_path,
        allow_network=False,
    )
    assert source.startswith("topo:")
    with Image.open(io.BytesIO(png_bytes)) as img:
        assert img.size == (320, 200)

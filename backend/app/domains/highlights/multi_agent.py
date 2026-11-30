"""Collaborative 4-Agent AI Pipeline for Books, Cards, and Frames.

Pipeline architecture:
  1. Context & Curator Agent  (Gemini Vision -> OpenRouter): theme, focal boxes, color mood.
  2. Design & Layout Agent    (OpenRouter -> Gemini): format geometry & contrast palette.
  3. Copywriting Agent        (Groq -> Gemini): character-budgeted editorial prose.
  4. Quality Assurance Critic (Cross-Model): scores coherence & triggers revision if < 8/10.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Literal

import httpx
from PIL import Image, ImageOps

from app.core.config import Settings
from app.domains.highlights.blueprint_loader import get_blueprint_loader
from app.domains.highlights.focal import PhotoAnalysis, analyze_photo_framing
from app.domains.highlights.renderer import RenderPhotoEntry
from app.domains.highlights.schemas import AIProvider, HighlightTheme, PhotobookAtmosphere
from app.domains.highlights.themes import (
    STUDIO_THEMES,
    PhotoPaletteMetrics,
    StudioThemeId,
    StudioThemeSpec,
    clean_copy_no_ellipsis,
    select_dynamic_theme,
)

logger = logging.getLogger(__name__)

CreativeFormat = Literal["book", "summary_card", "story_9x16_card", "photo_frame"]


@dataclass(frozen=True, slots=True)
class FormatBudgetSpec:
    """Extensible design & copy constraint specification per output format."""

    format_name: CreativeFormat
    allowed_layouts: tuple[str, ...]
    title_max: int
    subtitle_max: int
    note_max: int
    caption_max: int
    default_layout: str


FORMAT_SPECS: dict[CreativeFormat, FormatBudgetSpec] = {
    "book": FormatBudgetSpec(
        format_name="book",
        allowed_layouts=(
            "hero_fullbleed",
            "editorial_duo",
            "asymmetric_trio",
            "map_chapter",
            "moment_spotlight",
        ),
        title_max=42,
        subtitle_max=72,
        note_max=220,
        caption_max=88,
        default_layout="hero_fullbleed",
    ),
    "summary_card": FormatBudgetSpec(
        format_name="summary_card",
        allowed_layouts=("split_postcard", "atlas_horizon", "editorial_grid"),
        title_max=28,
        subtitle_max=55,
        note_max=125,
        caption_max=45,
        default_layout="split_postcard",
    ),
    "story_9x16_card": FormatBudgetSpec(
        format_name="story_9x16_card",
        allowed_layouts=("poster_marquee", "polaroid_stack", "triptych_film"),
        title_max=28,
        subtitle_max=55,
        note_max=95,
        caption_max=45,
        default_layout="poster_marquee",
    ),
    "photo_frame": FormatBudgetSpec(
        format_name="photo_frame",
        allowed_layouts=("museum_mat", "gallery_plaque", "duotone_diptych"),
        title_max=28,
        subtitle_max=55,
        note_max=125,
        caption_max=45,
        default_layout="museum_mat",
    ),
}


@dataclass(slots=True)
class CuratedSlot:
    """Subject, focal box, color aura, and role for a photo analyzed by Curator Agent."""

    index: int
    media_id: str
    subject_note: str
    place_name: str
    focal_x: float
    focal_y: float
    is_portrait: bool
    dominant_hex: str
    accent_hex: str


@dataclass(slots=True)
class CuratorBrief:
    """Structured output from Agent 1 (Context & Curator)."""

    theme_statement: str
    narrative_arc: str
    mood_keywords: list[str]
    atmosphere: PhotobookAtmosphere
    slots: list[CuratedSlot]
    agent_label: str


@dataclass(slots=True)
class LayoutBlueprint:
    """Structured output from Agent 2 (Design & Layout)."""

    layout_variant: str
    atmosphere: PhotobookAtmosphere
    studio_theme: StudioThemeSpec
    bg_hex: str
    surface_hex: str
    ink_hex: str
    muted_hex: str
    accent_hex: str
    border_hex: str
    spread_layouts: list[str]
    agent_label: str


@dataclass(slots=True)
class CopyPackage:
    """Structured output from Agent 3 (Copywriting & Content)."""

    headline: str
    subtitle: str
    editorial_note: str
    captions: list[str]
    pull_quotes: list[str | None]
    agent_label: str


@dataclass(slots=True)
class CriticReview:
    """Structured output from Agent 4 (Quality Assurance Critic)."""

    approved: bool
    qa_score: int
    issues: list[str]
    revision_instructions: str
    agent_label: str


@dataclass(slots=True)
class MultiAgentResult:
    """Critic-approved creative direction across Curator, Designer, Copywriter & Critic."""

    creative_format: CreativeFormat
    curator: CuratorBrief
    layout: LayoutBlueprint
    copy: CopyPackage
    critic: CriticReview
    palette_metrics: PhotoPaletteMetrics
    revisions_done: int = 0
    agents_summary: str = ""
    blueprint_files: list[str] = field(default_factory=list)
    fallback_note: str | None = field(default=None)


_clean_no_ellipsis = clean_copy_no_ellipsis


_CLICHE_PATTERNS = (
    "moments collected along the road",
    "captured moment",
    "unforgettable memories await",
    "great trip memories",
)

_ATMOSPHERE_PALETTES: dict[PhotobookAtmosphere, tuple[str, str, str, str, str, str]] = {
    "midnight_gallery": ("#151311", "#201c19", "#f6efe5", "#bfb3a2", "#ea8c68", "#3a322c"),
    "terracotta_atelier": ("#ead8c3", "#f6ecdf", "#241913", "#6a5244", "#b84528", "#cbb298"),
    "sage_expedition": ("#16211c", "#1f2e27", "#edf5ef", "#a6bdb0", "#8fd1a6", "#31463c"),
    "velvet_editorial": ("#211419", "#2d1b22", "#f8edf0", "#ccb3bc", "#e6b47a", "#472c37"),
}


def _hex_to_rgb(hx: str, default: tuple[int, int, int]) -> tuple[int, int, int]:
    clean = hx.strip().lstrip("#")
    if len(clean) != 6:
        return default
    try:
        return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))
    except ValueError:
        return default


def _rel_lum(rgb: tuple[int, int, int]) -> float:
    def _lin(c: int) -> float:
        x = c / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def _contrast_ratio(c1: str, c2: str) -> float:
    l1 = _rel_lum(_hex_to_rgb(c1, (20, 20, 20)))
    l2 = _rel_lum(_hex_to_rgb(c2, (240, 240, 240)))
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _encode_b64(image_bytes: bytes, edge: int = 320) -> str:
    with Image.open(io.BytesIO(image_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        oriented.thumbnail((edge, edge), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        oriented.save(buf, format="JPEG", quality=76)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def _extract_json(raw: str) -> dict | None:
    text = raw.strip()
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        brace = re.search(r"\{.*\}", text, re.DOTALL)
        if brace:
            text = brace.group(0)
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


async def _ask_gemini(
    client: httpx.AsyncClient,
    api_key: str,
    prompt: str,
    b64_images: list[str] | None = None,
) -> tuple[dict | None, str | None]:
    parts: list[dict] = [{"text": prompt}]
    for b64 in (b64_images or [])[:8]:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})
    for model in ("gemini-3-flash-preview", "gemini-3.5-flash"):
        try:
            r = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": api_key},
                json={
                    "contents": [{"parts": parts}],
                    "generationConfig": {
                        "temperature": 0.65,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=30.0,
            )
            if r.status_code != 200:
                continue
            for cand in r.json().get("candidates") or []:
                for part in (cand.get("content") or {}).get("parts") or []:
                    if part.get("text"):
                        parsed = _extract_json(part["text"])
                        if parsed:
                            return parsed, f"Gemini ({model})"
        except Exception as exc:
            logger.debug("Gemini agent call %s failed: %s", model, exc)
    return None, None


async def _ask_openrouter(
    client: httpx.AsyncClient,
    api_key: str,
    prompt: str,
    b64_images: list[str] | None = None,
) -> tuple[dict | None, str | None]:
    if b64_images:
        content: str | list[dict] = [{"type": "text", "text": prompt}]
        for b64 in b64_images[:6]:
            content.append(
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
            )
        models = (
            "nvidia/nemotron-3.5-super-vl:free",
            "google/gemma-4-31b-it:free",
            "openrouter/free",
        )
    else:
        content = prompt
        models = ("nvidia/nemotron-3.5-super-vl:free", "openrouter/free")
    for model in models:
        try:
            r = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": content}],
                    "temperature": 0.65,
                },
                timeout=30.0,
            )
            if r.status_code != 200:
                continue
            choices = r.json().get("choices") or []
            if choices:
                txt = (choices[0].get("message") or {}).get("content") or ""
                parsed = _extract_json(txt)
                if parsed:
                    return parsed, f"OpenRouter ({model.split(':')[0]})"
        except Exception as exc:
            logger.debug("OpenRouter agent call %s failed: %s", model, exc)
    return None, None


async def _ask_groq(
    client: httpx.AsyncClient,
    api_key: str,
    prompt: str,
) -> tuple[dict | None, str | None]:
    for model in ("qwen/qwen3.8-27b", "openai/gpt-oss-120b"):
        try:
            r = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.65,
                },
                timeout=22.0,
            )
            if r.status_code != 200:
                continue
            choices = r.json().get("choices") or []
            if choices:
                txt = (choices[0].get("message") or {}).get("content") or ""
                parsed = _extract_json(txt)
                if parsed:
                    return parsed, f"Groq ({model})"
        except Exception as exc:
            logger.debug("Groq agent call %s failed: %s", model, exc)
    return None, None


async def _run_curator_agent(
    client: httpx.AsyncClient,
    settings: Settings,
    ai_provider: AIProvider,
    trip_title: str,
    place_labels: list[str],
    records: list[tuple[str, RenderPhotoEntry]],
    analyses: list[PhotoAnalysis],
    thumbs: list[str],
) -> CuratorBrief:
    """Agent 1: Context & Curator inspects photos + stops to establish ground-truth theme."""
    fb_slots = [
        CuratedSlot(
            index=i,
            media_id=mid,
            subject_note=entry.caption or entry.place_name or f"Scene at {trip_title}",
            place_name=entry.place_name or (place_labels[0] if place_labels else trip_title),
            focal_x=info.focal_x,
            focal_y=info.focal_y,
            is_portrait=info.is_portrait,
            dominant_hex=info.dominant_hex,
            accent_hex=info.accent_hex,
        )
        for i, ((mid, entry), info) in enumerate(zip(records, analyses, strict=False))
    ]
    places_str = ", ".join(place_labels[:3]) or "the journey"
    fallback = CuratorBrief(
        theme_statement=f"Visual chronicle of {trip_title} across {places_str}",
        narrative_arc="Opening arrival -> Candid exploration -> Golden horizon finale",
        mood_keywords=["editorial", "warm", "documentary"],
        atmosphere="midnight_gallery",
        slots=fb_slots,
        agent_label="OpenCV Focal Curator",
    )
    if settings.app_env == "test":
        return fallback

    ctx = [
        {
            "index": s.index,
            "place": s.place_name,
            "user_caption": records[s.index][1].caption or "",
            "orientation": "portrait" if s.is_portrait else "landscape",
            "cv_focal": [round(s.focal_x, 2), round(s.focal_y, 2)],
        }
        for s in fb_slots[:10]
    ]
    prompt = (
        f"You are Agent 1 (Context & Curator) for a luxury travel piece titled '{trip_title}'.\n"
        f"Places visited: {json.dumps(place_labels[:10])}\n"
        f"Photo metadata: {json.dumps(ctx)}\n\n"
        "Inspect the photos and extract cohesive creative curation. Return ONLY valid JSON:\n"
        "{\n"
        '  "theme_statement": "1 crisp sentence describing the real visual story and mood",\n'
        '  "narrative_arc": "Opening -> Middle -> Closing emotional progression",\n'
        '  "mood_keywords": ["3 concrete visual mood words"],\n'
        '  "atmosphere": "midnight_gallery"|"terracotta_atelier"|'
        '"sage_expedition"|"velvet_editorial",\n'
        '  "slots": [{"subject_note": "visible scene in photo i", '
        '"focal_x": 0.5, "focal_y": 0.4}]\n'
        "}"
    )

    data: dict | None = None
    label: str | None = None
    if ai_provider == "openrouter" and settings.openrouter_api_key:
        data, label = await _ask_openrouter(client, settings.openrouter_api_key, prompt, thumbs)
    elif ai_provider == "groq" and settings.groq_api_key:
        data, label = await _ask_groq(client, settings.groq_api_key, prompt)
    elif settings.gemini_api_key:
        data, label = await _ask_gemini(client, settings.gemini_api_key, prompt, thumbs)
    if data is None and settings.openrouter_api_key:
        data, label = await _ask_openrouter(client, settings.openrouter_api_key, prompt, thumbs)

    if not data:
        return fallback

    valid_atmo = set(_ATMOSPHERE_PALETTES)
    atmo = data.get("atmosphere")
    raw_slots = data.get("slots") if isinstance(data.get("slots"), list) else []
    merged_slots: list[CuratedSlot] = []
    for i, s in enumerate(fb_slots):
        rs = raw_slots[i] if i < len(raw_slots) and isinstance(raw_slots[i], dict) else {}
        try:
            fx = float(rs.get("focal_x", s.focal_x))
            fy = float(rs.get("focal_y", s.focal_y))
        except (TypeError, ValueError):
            fx, fy = s.focal_x, s.focal_y
        merged_slots.append(
            CuratedSlot(
                index=s.index,
                media_id=s.media_id,
                subject_note=str(rs.get("subject_note") or s.subject_note).strip()[:140],
                place_name=s.place_name,
                focal_x=float(max(0.15, min(0.85, fx * 0.4 + s.focal_x * 0.6))),
                focal_y=float(max(0.14, min(0.76, fy * 0.4 + s.focal_y * 0.6))),
                is_portrait=s.is_portrait,
                dominant_hex=s.dominant_hex,
                accent_hex=s.accent_hex,
            )
        )

    kws = data.get("mood_keywords")
    return CuratorBrief(
        theme_statement=str(data.get("theme_statement") or fallback.theme_statement).strip()[:220],
        narrative_arc=str(data.get("narrative_arc") or fallback.narrative_arc).strip()[:180],
        mood_keywords=[str(k) for k in kws[:4]]
        if isinstance(kws, list) and kws
        else fallback.mood_keywords,
        atmosphere=atmo if atmo in valid_atmo else fallback.atmosphere,
        slots=merged_slots,
        agent_label=label or fallback.agent_label,
    )


async def _run_designer_agent(
    client: httpx.AsyncClient,
    settings: Settings,
    ai_provider: AIProvider,
    spec: FormatBudgetSpec,
    curator: CuratorBrief,
    base_theme: StudioThemeSpec,
    blueprint_doc: str,
    forced_atmosphere: PhotobookAtmosphere | None = None,
    forced_theme_id: StudioThemeId | None = None,
    revision_notes: str | None = None,
) -> LayoutBlueprint:
    """Agent 2: Design & Layout selects format-specific geometry & contrast-safe palette."""
    atmo_theme_map: dict[PhotobookAtmosphere, StudioThemeId] = {
        "midnight_gallery": base_theme.id,
        "terracotta_atelier": "warm_heritage",
        "sage_expedition": "forest_mist",
        "velvet_editorial": "vintage_film",
    }
    chosen_theme = base_theme
    if forced_theme_id and forced_theme_id in STUDIO_THEMES:
        chosen_theme = STUDIO_THEMES[forced_theme_id]
    elif forced_atmosphere:
        chosen_theme = STUDIO_THEMES[atmo_theme_map[forced_atmosphere]]

    atmo = forced_atmosphere or chosen_theme.atmosphere
    spread_cycle = (
        "hero_fullbleed",
        "editorial_duo",
        "asymmetric_trio",
        "map_chapter",
        "moment_spotlight",
    )
    fallback = LayoutBlueprint(
        layout_variant=spec.default_layout,
        atmosphere=atmo,
        studio_theme=chosen_theme,
        bg_hex=chosen_theme.bg_hex,
        surface_hex=chosen_theme.surface_hex,
        ink_hex=chosen_theme.ink_hex,
        muted_hex=chosen_theme.muted_hex,
        accent_hex=chosen_theme.accent_hex,
        border_hex=chosen_theme.border_hex,
        spread_layouts=[spread_cycle[i % len(spread_cycle)] for i in range(len(curator.slots))],
        agent_label=f"Theme Designer ({chosen_theme.name})",
    )
    if settings.app_env == "test":
        return fallback

    orientations = [
        {
            "idx": s.index,
            "portrait": s.is_portrait,
            "dominant": s.dominant_hex,
            "accent": s.accent_hex,
        }
        for s in curator.slots[:10]
    ]
    rev_block = f"\nCRITICAL CRITIC REVISION REQUIRED: {revision_notes}\n" if revision_notes else ""
    prompt = (
        f"You are Agent 2 (Design & Layout Architect) for format '{spec.format_name}'.\n"
        f"Creative Blueprint Guidelines:\n{blueprint_doc[:1800]}\n\n"
        f"Curator Theme: {curator.theme_statement}\nMood: {curator.mood_keywords}\n"
        f"Pixel-Recommended Theme: '{chosen_theme.id}' ({chosen_theme.name}).\n"
        f"Photo Specs: {json.dumps(orientations)}\n"
        f"Allowed layout_variant values: {list(spec.allowed_layouts)}\n"
        f"Allowed studio_theme_id values: {list(STUDIO_THEMES.keys())}\n"
        f"Allowed atmosphere values: {list(_ATMOSPHERE_PALETTES.keys())}{rev_block}\n"
        "Respond ONLY with valid JSON:\n"
        "{\n"
        f'  "layout_variant": "{spec.default_layout}",\n'
        f'  "studio_theme_id": "{chosen_theme.id}",\n'
        f'  "atmosphere": "{atmo}",\n'
        '  "spread_layouts": ["hero_fullbleed"|"editorial_duo"|"asymmetric_trio"'
        '|"map_chapter"|"moment_spotlight"]\n'
        "}"
    )

    data: dict | None = None
    label: str | None = None
    if ai_provider == "gemini" and settings.gemini_api_key:
        data, label = await _ask_gemini(client, settings.gemini_api_key, prompt)
    elif ai_provider == "groq" and settings.groq_api_key:
        data, label = await _ask_groq(client, settings.groq_api_key, prompt)
    else:
        if settings.openrouter_api_key and "OpenRouter" not in curator.agent_label:
            data, label = await _ask_openrouter(client, settings.openrouter_api_key, prompt)
        if data is None and settings.gemini_api_key:
            data, label = await _ask_gemini(client, settings.gemini_api_key, prompt)

    if not data:
        return fallback

    raw_tid = data.get("studio_theme_id")
    if forced_theme_id and forced_theme_id in STUDIO_THEMES:
        final_theme = STUDIO_THEMES[forced_theme_id]
    elif forced_atmosphere:
        final_theme = chosen_theme
    elif isinstance(raw_tid, str) and raw_tid in STUDIO_THEMES:
        final_theme = STUDIO_THEMES[raw_tid]  # type: ignore[index]
    else:
        final_theme = chosen_theme

    chosen_atmo = forced_atmosphere or final_theme.atmosphere
    if _contrast_ratio(final_theme.ink_hex, final_theme.bg_hex) < 4.5:
        final_theme = STUDIO_THEMES["minimalist_gallery"]

    layout_v = data.get("layout_variant")
    if layout_v not in spec.allowed_layouts:
        layout_v = spec.default_layout

    raw_spreads = data.get("spread_layouts") if isinstance(data.get("spread_layouts"), list) else []
    out_spreads: list[str] = []
    for i in range(len(curator.slots)):
        cand = raw_spreads[i] if i < len(raw_spreads) else spread_cycle[i % len(spread_cycle)]
        val = cand if cand in spread_cycle else spread_cycle[i % len(spread_cycle)]
        if i > 0 and val == out_spreads[-1]:
            val = spread_cycle[(spread_cycle.index(val) + 1) % len(spread_cycle)]
        out_spreads.append(val)

    return LayoutBlueprint(
        layout_variant=str(layout_v),
        atmosphere=chosen_atmo,
        studio_theme=final_theme,
        bg_hex=final_theme.bg_hex,
        surface_hex=final_theme.surface_hex,
        ink_hex=final_theme.ink_hex,
        muted_hex=final_theme.muted_hex,
        accent_hex=final_theme.accent_hex,
        border_hex=final_theme.border_hex,
        spread_layouts=out_spreads,
        agent_label=label or fallback.agent_label,
    )


async def _run_copywriter_agent(
    client: httpx.AsyncClient,
    settings: Settings,
    ai_provider: AIProvider,
    spec: FormatBudgetSpec,
    trip_title: str,
    curator: CuratorBrief,
    layout: LayoutBlueprint,
    blueprint_doc: str,
    revision_notes: str | None = None,
) -> CopyPackage:
    """Agent 3: Copywriting & Content crafts context-rich, zero-truncation editorial prose."""
    places = list(dict.fromkeys(s.place_name for s in curator.slots if s.place_name))
    fb_captions = [
        _clean_no_ellipsis(s.subject_note or s.place_name, spec.caption_max) for s in curator.slots
    ]
    fallback = CopyPackage(
        headline=_clean_no_ellipsis(trip_title, spec.title_max),
        subtitle=_clean_no_ellipsis(
            f"{places[0]} to {places[-1]}"
            if len(places) >= 2
            else (places[0] if places else "Travel Journal"),
            spec.subtitle_max,
        ),
        editorial_note=_clean_no_ellipsis(
            f"Frames across {', '.join(places[:3])}" if places else f"Highlights from {trip_title}",
            spec.note_max,
        ),
        captions=fb_captions,
        pull_quotes=[None] * len(curator.slots),
        agent_label="Structured Copywriter",
    )
    if settings.app_env == "test":
        return fallback

    slots_ctx = [
        {"index": s.index, "place": s.place_name, "scene": s.subject_note}
        for s in curator.slots[:12]
    ]
    rev_block = f"\nCRITICAL CRITIC REVISION REQUIRED: {revision_notes}\n" if revision_notes else ""
    prompt = (
        f"You are Agent 3 (Editorial Copywriter) writing for format '{spec.format_name}' "
        f"(layout='{layout.layout_variant}', theme='{layout.studio_theme.name}').\n"
        f"Format & Copy Blueprint:\n{blueprint_doc[:1600]}\n\n"
        f"Trip: '{trip_title}'. Curator Theme: '{curator.theme_statement}'.\n"
        f"Observed scenes (do NOT invent places not listed): {json.dumps(slots_ctx)}\n"
        f"HARD ZERO-TRUNCATION LIMITS -> headline <= {spec.title_max} chars, "
        f"subtitle <= {spec.subtitle_max} chars, editorial_note <= {spec.note_max} chars, "
        f"caption <= {spec.caption_max} chars. NEVER include '...' or ellipsis.{rev_block}\n"
        "Respond ONLY with valid JSON:\n"
        "{\n"
        '  "headline": "Evocative concise title fitting character limit",\n'
        '  "subtitle": "Crisp place-anchored subtitle",\n'
        '  "editorial_note": "1-2 poetic, grounded sentences fit for this piece",\n'
        '  "captions": ["Concise grounded caption per photo index"],\n'
        '  "pull_quotes": ["Short whisper quote or null per photo"]\n'
        "}"
    )

    data: dict | None = None
    label: str | None = None
    if ai_provider == "gemini" and settings.gemini_api_key:
        data, label = await _ask_gemini(client, settings.gemini_api_key, prompt)
    elif ai_provider == "openrouter" and settings.openrouter_api_key:
        data, label = await _ask_openrouter(client, settings.openrouter_api_key, prompt)
    else:
        if settings.groq_api_key:
            data, label = await _ask_groq(client, settings.groq_api_key, prompt)
        if data is None and settings.gemini_api_key:
            data, label = await _ask_gemini(client, settings.gemini_api_key, prompt)
        if data is None and settings.openrouter_api_key:
            data, label = await _ask_openrouter(client, settings.openrouter_api_key, prompt)

    if not data:
        return fallback

    raw_caps = data.get("captions") if isinstance(data.get("captions"), list) else []
    raw_quotes = data.get("pull_quotes") if isinstance(data.get("pull_quotes"), list) else []
    caps: list[str] = []
    quotes: list[str | None] = []
    for i, fb_c in enumerate(fb_captions):
        c = str(raw_caps[i] if i < len(raw_caps) and raw_caps[i] else fb_c)
        caps.append(_clean_no_ellipsis(c, spec.caption_max) or fb_c)
        q_raw = raw_quotes[i] if i < len(raw_quotes) else None
        quotes.append(
            _clean_no_ellipsis(str(q_raw), 80) if q_raw and str(q_raw).lower() != "null" else None
        )

    return CopyPackage(
        headline=_clean_no_ellipsis(str(data.get("headline") or fallback.headline), spec.title_max),
        subtitle=_clean_no_ellipsis(
            str(data.get("subtitle") or fallback.subtitle), spec.subtitle_max
        ),
        editorial_note=_clean_no_ellipsis(
            str(data.get("editorial_note") or fallback.editorial_note), spec.note_max
        ),
        captions=caps,
        pull_quotes=quotes,
        agent_label=label or fallback.agent_label,
    )


async def _run_critic_agent(
    client: httpx.AsyncClient,
    settings: Settings,
    spec: FormatBudgetSpec,
    curator: CuratorBrief,
    layout: LayoutBlueprint,
    copy: CopyPackage,
) -> CriticReview:
    """Agent 4: Quality Assurance Critic verifies grounding, budgets, clichés, and harmony."""
    issues: list[str] = []
    blob = f"{copy.headline} {copy.subtitle} {copy.editorial_note} {' '.join(copy.captions)}"
    lowered_blob = blob.lower()
    for bad in _CLICHE_PATTERNS:
        if bad in lowered_blob:
            issues.append(f"Avoid generic cliché '{bad}'")
    if "..." in blob or "…" in blob:
        issues.append("Text contains forbidden ellipsis truncation")
    if len(copy.headline) > spec.title_max or len(copy.subtitle) > spec.subtitle_max:
        issues.append("Title or subtitle exceeds zero-truncation budget")
    if _contrast_ratio(layout.ink_hex, layout.bg_hex) < 4.5:
        issues.append("Text contrast ratio against background too low")
    if len(copy.headline.strip()) < 3:
        issues.append("Headline too short")

    if settings.app_env == "test":
        score = 9 if not issues else 6
        return CriticReview(
            approved=not issues,
            qa_score=score,
            issues=issues,
            revision_instructions="; ".join(issues),
            agent_label="Rubric QA Critic",
        )

    prompt = (
        f"You are Agent 4 (Editorial Critic) auditing a '{spec.format_name}' output.\n"
        f"Theme: {curator.theme_statement}\n"
        f"Design Theme: {layout.studio_theme.name} | Layout: {layout.layout_variant}\n"
        f"Headline ({len(copy.headline)}/{spec.title_max}): {copy.headline!r}\n"
        f"Subtitle ({len(copy.subtitle)}/{spec.subtitle_max}): {copy.subtitle!r}\n"
        f"Note: {copy.editorial_note!r}\n"
        f"Sample Captions: {json.dumps(copy.captions[:5])}\n"
        f"Known Trip Places: {json.dumps(list({s.place_name for s in curator.slots}))}\n\n"
        "Score 1-10 on originality, place accuracy (no invented places), harmony"
        " & zero truncation.\n"
        "Respond ONLY with valid JSON: "
        '{"approved": true|false, "qa_score": 9, "issues": [], "revision_instructions": ""}'
    )

    data: dict | None = None
    label: str | None = None
    if settings.gemini_api_key and "Gemini" not in copy.agent_label:
        data, label = await _ask_gemini(client, settings.gemini_api_key, prompt)
    elif settings.openrouter_api_key and "OpenRouter" not in copy.agent_label:
        data, label = await _ask_openrouter(client, settings.openrouter_api_key, prompt)
    elif settings.groq_api_key:
        data, label = await _ask_groq(client, settings.groq_api_key, prompt)
    elif settings.gemini_api_key:
        data, label = await _ask_gemini(client, settings.gemini_api_key, prompt)

    if not data:
        return CriticReview(
            approved=not issues,
            qa_score=8 if not issues else 6,
            issues=issues,
            revision_instructions="; ".join(issues),
            agent_label="Deterministic QA Critic",
        )

    try:
        llm_score = max(1, min(10, int(data.get("qa_score", 8))))
    except (TypeError, ValueError):
        llm_score = 8
    llm_issues = [str(x) for x in (data.get("issues") or []) if str(x).strip()]
    all_issues = issues + llm_issues
    approved = bool(data.get("approved", llm_score >= 8)) and llm_score >= 8 and not issues
    return CriticReview(
        approved=approved,
        qa_score=min(llm_score, 6 if issues else 10),
        issues=all_issues,
        revision_instructions=str(
            data.get("revision_instructions") or "; ".join(all_issues)
        ).strip(),
        agent_label=label or "Cross-Model QA Critic",
    )


async def run_collaborative_pipeline(
    *,
    settings: Settings,
    ai_provider: AIProvider,
    creative_format: CreativeFormat,
    trip_title: str,
    place_labels: list[str],
    records: list[tuple[str, RenderPhotoEntry]],
    forced_atmosphere: PhotobookAtmosphere | None = None,
    forced_theme_id: StudioThemeId | None = None,
    fallback_highlight_theme: HighlightTheme = "clean_editorial",
) -> MultiAgentResult:
    """Execute Blueprint-guided Curator -> Designer -> Copywriter -> Critic QA pipeline."""
    spec = FORMAT_SPECS[creative_format]
    sample = records[:16]
    loader = get_blueprint_loader()
    blueprint_doc = loader.load_for_format(creative_format)

    analyses = await asyncio.to_thread(
        lambda: [analyze_photo_framing(entry.image_bytes) for _, entry in sample]
    )
    raw_images = [entry.image_bytes for _, entry in sample[:6]]
    thumbs = (
        await asyncio.to_thread(lambda: [_encode_b64(e.image_bytes, 300) for _, e in sample[:8]])
        if settings.app_env != "test"
        else []
    )

    async with httpx.AsyncClient(timeout=35.0) as client:
        curator = await _run_curator_agent(
            client, settings, ai_provider, trip_title, place_labels, sample, analyses, thumbs
        )
        scene_hint = " ".join(
            [trip_title, curator.theme_statement, *curator.mood_keywords, *place_labels[:4]]
        )
        base_theme, palette_metrics = await asyncio.to_thread(
            select_dynamic_theme,
            images_bytes=raw_images,
            scene_hint=scene_hint,
            requested_theme_id=forced_theme_id,
            fallback_highlight_theme=fallback_highlight_theme,
        )
        layout = await _run_designer_agent(
            client,
            settings,
            ai_provider,
            spec,
            curator,
            base_theme,
            blueprint_doc,
            forced_atmosphere=forced_atmosphere,
            forced_theme_id=forced_theme_id,
        )
        copy = await _run_copywriter_agent(
            client, settings, ai_provider, spec, trip_title, curator, layout, blueprint_doc
        )
        critic = await _run_critic_agent(client, settings, spec, curator, layout, copy)

        revisions = 0
        if not critic.approved and critic.revision_instructions:
            revisions = 1
            layout = await _run_designer_agent(
                client,
                settings,
                ai_provider,
                spec,
                curator,
                base_theme,
                blueprint_doc,
                forced_atmosphere=forced_atmosphere,
                forced_theme_id=forced_theme_id,
                revision_notes=critic.revision_instructions,
            )
            copy = await _run_copywriter_agent(
                client,
                settings,
                ai_provider,
                spec,
                trip_title,
                curator,
                layout,
                blueprint_doc,
                revision_notes=critic.revision_instructions,
            )
            critic = await _run_critic_agent(client, settings, spec, curator, layout, copy)

    summary = (
        f"Curator: {curator.agent_label} · Designer: {layout.studio_theme.name} "
        f"· Copy: {copy.agent_label} · Critic: {critic.agent_label} ({critic.qa_score}/10)"
    )
    return MultiAgentResult(
        creative_format=creative_format,
        curator=curator,
        layout=layout,
        copy=copy,
        critic=critic,
        palette_metrics=palette_metrics,
        revisions_done=revisions,
        agents_summary=summary,
        blueprint_files=loader.available_blueprints(),
    )

"""Multi-provider Vision AI Director for TripTale social reels and editorial photobooks."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Literal

import cv2
import httpx
import numpy as np
from PIL import Image, ImageOps

from app.core.config import Settings
from app.domains.highlights.blueprint_loader import get_blueprint_loader
from app.domains.highlights.focal import PhotoAnalysis, analyze_photo_framing
from app.domains.highlights.renderer import RenderPhotoEntry
from app.domains.highlights.schemas import (
    AIProvider,
    MusicMood,
    PhotobookAtmosphere,
    SocialPlatform,
)

logger = logging.getLogger(__name__)

MotionStyle = Literal["zoom_in", "zoom_out", "pan_left", "pan_right"]
TransitionStyle = Literal["whip_left", "zoom_punch", "flash_warm", "dissolve"]
ColorGrade = Literal["golden_film", "crisp_editorial", "cool_cinema", "vibrant_travel"]
ClipPacingRole = Literal["hook_snap", "montage_fast", "hero_hold"]
SpreadLayout = Literal["hero_fullbleed", "editorial_duo", "journal_postcard"]


@dataclass(slots=True)
class DirectedClipPlan:
    """AI framing, motion, pacing role, transition, and overlay caption per reel shot."""

    caption: str
    focal_x: float
    focal_y: float
    motion_style: MotionStyle
    transition: TransitionStyle
    pacing_role: ClipPacingRole = "montage_fast"


@dataclass(slots=True)
class ReelDirectionPlan:
    """Complete AI-directed video reel script, rhythm, and visual specification."""

    hook_title: str
    subtitle_line: str
    music_query: str
    color_grade: ColorGrade
    clips: list[DirectedClipPlan]
    provider_used: str


@dataclass(slots=True)
class AutoCuratedSelection:
    """Selected and narrative-sequenced photo IDs + AI-generated edit title."""

    media_ids: list[str]
    suggested_title: str
    suggested_subtitle: str
    provider_used: str


@dataclass(slots=True)
class BookPageDirection:
    """AI editorial caption, pull quote, layout, and subject focal box for a book page."""

    media_id: str
    caption: str
    pull_quote: str | None
    focal_x: float
    focal_y: float
    dominant_hex: str
    accent_hex: str
    spread_layout: SpreadLayout


@dataclass(slots=True)
class BookEditionPlan:
    """Complete AI-curated coffee-table photobook direction."""

    poetic_title: str
    dedication_preface: str
    atmosphere: PhotobookAtmosphere
    chapter_notes: list[str] = field(default_factory=list)
    pages: list[BookPageDirection] = field(default_factory=list)
    provider_used: str = "OpenCV Editorial"


def _encode_thumb_b64(image_bytes: bytes, max_edge: int = 384) -> str:
    with Image.open(io.BytesIO(image_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        oriented.thumbnail((max_edge, max_edge), Image.Resampling.BILINEAR)
        out = io.BytesIO()
        oriented.save(out, format="JPEG", quality=78)
        return base64.b64encode(out.getvalue()).decode("ascii")


def _extract_json_object(raw_text: str) -> dict | None:
    text = raw_text.strip()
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
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


async def _call_gemini_vision(
    client: httpx.AsyncClient,
    api_key: str,
    prompt: str,
    thumb_b64s: list[str],
) -> tuple[dict | None, str | None]:
    parts: list[dict] = [{"text": prompt}]
    for b64 in thumb_b64s:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

    for model in ("gemini-3-flash-preview", "gemini-3.5-flash"):
        try:
            resp = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": api_key},
                json={
                    "contents": [{"parts": parts}],
                    "generationConfig": {
                        "temperature": 0.75,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=35.0,
            )
            if resp.status_code != 200:
                continue
            candidates = resp.json().get("candidates") or []
            for cand in candidates:
                for p in (cand.get("content") or {}).get("parts") or []:
                    if p.get("text"):
                        parsed = _extract_json_object(p["text"])
                        if parsed:
                            return parsed, f"Gemini ({model})"
        except Exception as exc:
            logger.debug("Gemini vision %s failed: %s", model, exc)
    return None, None


async def _call_openrouter_vision(
    client: httpx.AsyncClient,
    api_key: str,
    prompt: str,
    thumb_b64s: list[str],
) -> tuple[dict | None, str | None]:
    content: list[dict] = [{"type": "text", "text": prompt}]
    for b64 in thumb_b64s[:8]:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
            }
        )

    for model in (
        "nvidia/nemotron-3.5-super-vl:free",
        "google/gemma-4-31b-it:free",
        "openrouter/free",
    ):
        try:
            resp = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": content}],
                    "temperature": 0.7,
                },
                timeout=35.0,
            )
            if resp.status_code != 200:
                continue
            choices = resp.json().get("choices") or []
            if choices:
                txt = (choices[0].get("message") or {}).get("content") or ""
                parsed = _extract_json_object(txt)
                if parsed:
                    return parsed, f"OpenRouter ({model.split(':')[0]})"
        except Exception as exc:
            logger.debug("OpenRouter %s failed: %s", model, exc)
    return None, None


async def _call_groq_polish(
    client: httpx.AsyncClient,
    api_key: str,
    prompt: str,
) -> tuple[dict | None, str | None]:
    for model in ("qwen/qwen3.8-27b", "openai/gpt-oss-120b"):
        try:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                },
                timeout=20.0,
            )
            if resp.status_code != 200:
                continue
            choices = resp.json().get("choices") or []
            if choices:
                txt = (choices[0].get("message") or {}).get("content") or ""
                parsed = _extract_json_object(txt)
                if parsed:
                    return parsed, f"Groq ({model})"
        except Exception as exc:
            logger.debug("Groq %s failed: %s", model, exc)
    return None, None


def _default_reel_plan(
    title: str,
    subtitle: str | None,
    photos: list[RenderPhotoEntry],
    analyses: list[PhotoAnalysis],
    mood: MusicMood,
) -> ReelDirectionPlan:
    motions: tuple[MotionStyle, ...] = ("zoom_in", "pan_right", "zoom_out", "pan_left")
    transitions: tuple[TransitionStyle, ...] = (
        "whip_left",
        "zoom_punch",
        "flash_warm",
        "dissolve",
    )
    clips: list[DirectedClipPlan] = []
    for idx, (entry, info) in enumerate(zip(photos, analyses, strict=False)):
        cap = (
            (entry.caption or "").strip() or (entry.place_name or "").strip() or f"Moment {idx + 1}"
        )
        if idx < 2:
            role: ClipPacingRole = "hook_snap"
        elif idx == len(photos) - 1 or idx % 3 == 2:
            role = "hero_hold"
        else:
            role = "montage_fast"
        clips.append(
            DirectedClipPlan(
                caption=cap[:44],
                focal_x=info.focal_x,
                focal_y=info.focal_y,
                motion_style=motions[idx % len(motions)],
                transition=transitions[idx % len(transitions)],
                pacing_role=role,
            )
        )

    query_map: dict[MusicMood, str] = {
        "warm_acoustic": "acoustic guitar travel folk loop",
        "upbeat_wanderlust": "upbeat indie pop beat loop",
        "lofi_chill": "lofi chill hip hop beat",
        "cinematic_ambient": "cinematic inspiring piano strings",
        "none": "ambient",
    }
    return ReelDirectionPlan(
        hook_title=title[:32].rstrip(),
        subtitle_line=(subtitle or "Golden frames along the route")[:55].rstrip(),
        music_query=query_map[mood],
        color_grade="golden_film" if mood in ("warm_acoustic", "lofi_chill") else "vibrant_travel",
        clips=clips,
        provider_used="OpenCV Focal Director",
    )


async def direct_travel_reel(
    *,
    settings: Settings,
    ai_provider: AIProvider,
    platform: SocialPlatform,
    mood: MusicMood,
    title: str,
    subtitle: str | None,
    photos: list[RenderPhotoEntry],
) -> ReelDirectionPlan:
    """Analyze photos via Vision AI & OpenCV so reels have crisp story hooks and safe crops."""
    analyses = await asyncio.to_thread(
        lambda: [analyze_photo_framing(p.image_bytes) for p in photos]
    )
    fallback = _default_reel_plan(title, subtitle, photos, analyses, mood)
    if settings.app_env == "test":
        return fallback

    reel_blueprint = get_blueprint_loader().load_for_format("social_reel", max_chars=2000)
    thumbs = await asyncio.to_thread(
        lambda: [_encode_thumb_b64(p.image_bytes) for p in photos[:12]]
    )
    context_items = [
        {
            "index": i,
            "place": p.place_name or "Unknown place",
            "user_caption": p.caption or "",
            "cv_focal": [round(a.focal_x, 2), round(a.focal_y, 2)],
        }
        for i, (p, a) in enumerate(zip(photos[:24], analyses[:24], strict=False))
    ]
    prompt = (
        f"You are an elite travel filmmaker editing a {platform} video reel titled '{title}'.\n"
        f"Studio Video & Audio Blueprint:\n{reel_blueprint}\n\n"
        f"Music mood: {mood}. Photo metadata:\n{json.dumps(context_items)}\n\n"
        "Inspect the images carefully. Reply ONLY with valid JSON matching this schema:\n"
        "{\n"
        '  "hook_title": "Punchy 3-5 word cinematic hook",\n'
        '  "subtitle_line": "Short poetic tagline (max 8 words)",\n'
        '  "music_query": "3-4 word instrumental query (e.g. indie acoustic sunset guitar)",\n'
        '  "color_grade": "golden_film" | "crisp_editorial" | "cool_cinema" | "vibrant_travel",\n'
        '  "clips": [\n'
        '    {"caption": "2-5 word punchy overlay for photo i", "focal_x": 0.5, "focal_y": 0.38, '
        '"motion_style": "zoom_in"|"zoom_out"|"pan_left"|"pan_right", '
        '"transition": "whip_left"|"zoom_punch"|"flash_warm"|"dissolve", '
        '"pacing_role": "hook_snap"|"montage_fast"|"hero_hold"}\n'
        "  ]\n"
        "}\n"
        "IMPORTANT: Keep heads and faces inside frame using focal_x (0.15-0.85) and "
        "focal_y (0.15-0.75)."
    )

    ai_json: dict | None = None
    provider_label: str | None = None

    async with httpx.AsyncClient(timeout=35.0) as client:
        if ai_provider == "gemini" and settings.gemini_api_key:
            ai_json, provider_label = await _call_gemini_vision(
                client, settings.gemini_api_key, prompt, thumbs
            )
        elif ai_provider == "openrouter" and settings.openrouter_api_key:
            ai_json, provider_label = await _call_openrouter_vision(
                client, settings.openrouter_api_key, prompt, thumbs
            )
        elif ai_provider == "groq" and settings.groq_api_key:
            groq_prompt = (
                f"Write a punchy travel reel script for '{title}' ({platform}, mood={mood}) "
                f"with metadata {json.dumps(context_items)}. Return strict JSON with "
                "hook_title, subtitle_line, music_query, color_grade, clips."
            )
            ai_json, provider_label = await _call_groq_polish(
                client, settings.groq_api_key, groq_prompt
            )
        else:
            # Auto waterfall: Gemini Vision -> OpenRouter Vision -> Groq Storyteller
            if settings.gemini_api_key:
                ai_json, provider_label = await _call_gemini_vision(
                    client, settings.gemini_api_key, prompt, thumbs
                )
            if ai_json is None and settings.openrouter_api_key:
                ai_json, provider_label = await _call_openrouter_vision(
                    client, settings.openrouter_api_key, prompt, thumbs
                )
            if ai_json is None and settings.groq_api_key:
                ai_json, provider_label = await _call_groq_polish(
                    client,
                    settings.groq_api_key,
                    prompt.replace("Inspect the images carefully. ", ""),
                )

    if not ai_json:
        return fallback

    valid_grades = {"golden_film", "crisp_editorial", "cool_cinema", "vibrant_travel"}
    valid_motions = {"zoom_in", "zoom_out", "pan_left", "pan_right"}
    valid_trans = {"whip_left", "zoom_punch", "flash_warm", "dissolve"}
    valid_pacing = {"hook_snap", "montage_fast", "hero_hold"}

    raw_clips = ai_json.get("clips") if isinstance(ai_json.get("clips"), list) else []
    merged_clips: list[DirectedClipPlan] = []
    for idx, fb_clip in enumerate(fallback.clips):
        rc = raw_clips[idx] if idx < len(raw_clips) and isinstance(raw_clips[idx], dict) else {}
        cap = str(rc.get("caption") or fb_clip.caption).strip()[:48]
        try:
            fx = float(rc.get("focal_x", fb_clip.focal_x))
            fy = float(rc.get("focal_y", fb_clip.focal_y))
        except (TypeError, ValueError):
            fx, fy = fb_clip.focal_x, fb_clip.focal_y
        fx = float(max(0.15, min(0.85, (fx * 0.45 + fb_clip.focal_x * 0.55))))
        fy = float(max(0.14, min(0.76, (fy * 0.45 + fb_clip.focal_y * 0.55))))

        m_style = rc.get("motion_style")
        t_style = rc.get("transition")
        p_role = rc.get("pacing_role")
        merged_clips.append(
            DirectedClipPlan(
                caption=cap or fb_clip.caption,
                focal_x=fx,
                focal_y=fy,
                motion_style=m_style if m_style in valid_motions else fb_clip.motion_style,
                transition=t_style if t_style in valid_trans else fb_clip.transition,
                pacing_role=p_role if p_role in valid_pacing else fb_clip.pacing_role,
            )
        )

    grade = ai_json.get("color_grade")
    return ReelDirectionPlan(
        hook_title=str(ai_json.get("hook_title") or fallback.hook_title).strip()[:52],
        subtitle_line=str(ai_json.get("subtitle_line") or fallback.subtitle_line).strip()[:78],
        music_query=str(ai_json.get("music_query") or fallback.music_query).strip()[:48],
        color_grade=grade if grade in valid_grades else fallback.color_grade,
        clips=merged_clips,
        provider_used=provider_label or fallback.provider_used,
    )


def _score_photo_aesthetics_sync(image_bytes: bytes) -> float:
    """Compute crispness + exposure dynamic range + composition score for fallback curation."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        oriented.thumbnail((256, 256), Image.Resampling.BILINEAR)
        arr = np.asarray(oriented, dtype=np.uint8)
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    mean_l = float(gray.mean())
    exposure_ok = max(0.2, 1.0 - abs(mean_l - 128.0) / 140.0)
    sat = float(cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)[:, :, 1].mean()) / 255.0
    return (min(sharpness, 800.0) / 250.0) * 1.4 + exposure_ok + sat * 1.2


async def select_and_sequence_best_photos(
    *,
    settings: Settings,
    ai_provider: AIProvider,
    trip_title: str,
    candidates: list[tuple[str, RenderPhotoEntry]],
    max_clips: int | None = None,
) -> AutoCuratedSelection:
    """Pick sharpest, diverse scenes cleanly scaled to trip size and order narrative arc."""
    total_avail = len(candidates)
    if max_clips is None:
        auto_n = total_avail if total_avail <= 10 else min(18, max(10, round(total_avail * 0.75)))
    else:
        auto_n = max_clips
    target_n = max(1, min(auto_n, total_avail))
    pool = candidates[:24]

    scores = await asyncio.to_thread(
        lambda: [_score_photo_aesthetics_sync(entry.image_bytes) for _, entry in pool]
    )
    ranked_indices = sorted(range(len(pool)), key=lambda idx: scores[idx], reverse=True)
    # Spread selections across chronological stops before sorting aesthetically for variety
    chosen_fb = sorted(ranked_indices[:target_n])
    fb_ids = [pool[i][0] for i in chosen_fb]
    fallback = AutoCuratedSelection(
        media_ids=fb_ids,
        suggested_title=f"{trip_title} Edit",
        suggested_subtitle="Curated best moments",
        provider_used="OpenCV Sharpness & Color Selector",
    )

    if settings.app_env == "test" or len(pool) <= 1:
        return fallback

    thumbs = await asyncio.to_thread(
        lambda: [_encode_thumb_b64(entry.image_bytes, 256) for _, entry in pool]
    )
    meta = [
        {
            "index": i,
            "media_id": mid,
            "place": entry.place_name or "Travel stop",
            "caption": entry.caption or "",
            "cv_score": round(scores[i], 2),
        }
        for i, (mid, entry) in enumerate(pool)
    ]
    prompt = (
        f"You are a master video editor building an energetic short reel edit for '{trip_title}'.\n"
        f"Candidate photos ({len(pool)} total): {json.dumps(meta)}\n\n"
        f"Select the best {target_n} DISTINCT photos (avoid near-duplicates; prioritize sharp "
        "faces, scenic landmarks, food/atmosphere, and rich color) and SEQUENCE them into a bold "
        "short-edit narrative order (1. punchy visual hook -> 2. exciting mid-trip momentum -> "
        "3. emotional climax -> 4. memorable closing frame).\n"
        "Respond ONLY with valid JSON:\n"
        "{\n"
        '  "selected_indices": [0, 4, 2, ...],\n'
        '  "suggested_title": "Punchy 3-5 word edit title",\n'
        '  "suggested_subtitle": "Short atmospheric subtitle"\n'
        "}"
    )

    ai_json: dict | None = None
    provider_label: str | None = None
    async with httpx.AsyncClient(timeout=40.0) as client:
        if ai_provider == "gemini" and settings.gemini_api_key:
            ai_json, provider_label = await _call_gemini_vision(
                client, settings.gemini_api_key, prompt, thumbs
            )
        elif ai_provider == "openrouter" and settings.openrouter_api_key:
            ai_json, provider_label = await _call_openrouter_vision(
                client, settings.openrouter_api_key, prompt, thumbs[:8]
            )
        elif ai_provider == "groq" and settings.groq_api_key:
            ai_json, provider_label = await _call_groq_polish(client, settings.groq_api_key, prompt)
        else:
            if settings.gemini_api_key:
                ai_json, provider_label = await _call_gemini_vision(
                    client, settings.gemini_api_key, prompt, thumbs
                )
            if ai_json is None and settings.openrouter_api_key:
                ai_json, provider_label = await _call_openrouter_vision(
                    client, settings.openrouter_api_key, prompt, thumbs[:8]
                )
            if ai_json is None and settings.groq_api_key:
                ai_json, provider_label = await _call_groq_polish(
                    client, settings.groq_api_key, prompt
                )

    if not ai_json:
        return fallback

    raw_idxs = ai_json.get("selected_indices")
    chosen_ids: list[str] = []
    seen: set[int] = set()
    if isinstance(raw_idxs, list):
        for x in raw_idxs:
            try:
                idx = int(x)
            except (TypeError, ValueError):
                continue
            if 0 <= idx < len(pool) and idx not in seen:
                seen.add(idx)
                chosen_ids.append(pool[idx][0])
            if len(chosen_ids) >= target_n:
                break

    if not chosen_ids:
        return fallback

    return AutoCuratedSelection(
        media_ids=chosen_ids,
        suggested_title=str(ai_json.get("suggested_title") or fallback.suggested_title).strip()[
            :90
        ],
        suggested_subtitle=str(
            ai_json.get("suggested_subtitle") or fallback.suggested_subtitle
        ).strip()[:120],
        provider_used=provider_label or fallback.provider_used,
    )


async def direct_photobook_edition(
    *,
    settings: Settings,
    ai_provider: AIProvider,
    trip_title: str,
    photo_records: list[tuple[str, RenderPhotoEntry]],
) -> BookEditionPlan:
    """Design atmospheric book spreads, poetry, pull-quotes, and focal boxes via Vision AI."""
    sample = photo_records[:18]
    analyses = await asyncio.to_thread(
        lambda: [analyze_photo_framing(entry.image_bytes) for _, entry in sample]
    )

    layouts: tuple[SpreadLayout, ...] = ("hero_fullbleed", "editorial_duo", "journal_postcard")
    fallback_pages = [
        BookPageDirection(
            media_id=mid,
            caption=entry.caption or entry.place_name or f"Captured Moment {idx + 1}",
            pull_quote=None,
            focal_x=info.focal_x,
            focal_y=info.focal_y,
            dominant_hex=info.dominant_hex,
            accent_hex=info.accent_hex,
            spread_layout=layouts[idx % len(layouts)],
        )
        for idx, ((mid, entry), info) in enumerate(zip(sample, analyses, strict=False))
    ]
    fallback = BookEditionPlan(
        poetic_title=trip_title,
        dedication_preface=(
            f"A collected volume of footsteps, golden light, and quiet detours from {trip_title}."
        ),
        atmosphere="midnight_gallery",
        chapter_notes=[],
        pages=fallback_pages,
        provider_used="OpenCV Color & Framing",
    )
    if settings.app_env == "test" or not sample:
        return fallback

    thumbs = await asyncio.to_thread(
        lambda: [_encode_thumb_b64(entry.image_bytes, 320) for _, entry in sample[:10]]
    )
    meta = [
        {
            "index": i,
            "media_id": mid,
            "place": entry.place_name or "On the road",
            "caption": entry.caption or "",
            "orientation": "portrait" if info.is_portrait else "landscape",
        }
        for i, ((mid, entry), info) in enumerate(zip(sample[:10], analyses[:10], strict=False))
    ]
    prompt = (
        f"You are an art book editor designing a luxury travel book for '{trip_title}'.\n"
        f"Metadata: {json.dumps(meta)}\n\n"
        "Inspect the photos and respond ONLY with valid JSON:\n"
        "{\n"
        '  "poetic_title": "Evocative editorial title for the volume (max 7 words)",\n'
        '  "dedication_preface": "Warm 2-sentence poetic book preface on the trip",\n'
        '  "atmosphere": "midnight_gallery" | "terracotta_atelier" | '
        '"sage_expedition" | "velvet_editorial",\n'
        '  "pages": [\n'
        '    {"caption": "Evocative editorial caption (6-14 words)", '
        '"pull_quote": "Short memorable 4-7 word whisper note or null", '
        '"focal_x": 0.5, "focal_y": 0.38, '
        '"spread_layout": "hero_fullbleed"|"editorial_duo"|"journal_postcard"}\n'
        "  ]\n"
        "}"
    )

    ai_json: dict | None = None
    provider_label: str | None = None

    async with httpx.AsyncClient(timeout=35.0) as client:
        if ai_provider == "openrouter" and settings.openrouter_api_key:
            ai_json, provider_label = await _call_openrouter_vision(
                client, settings.openrouter_api_key, prompt, thumbs
            )
        elif ai_provider == "groq" and settings.groq_api_key:
            ai_json, provider_label = await _call_groq_polish(
                client,
                settings.groq_api_key,
                prompt.replace("Inspect the photos and respond", "Respond"),
            )
        elif settings.gemini_api_key:
            ai_json, provider_label = await _call_gemini_vision(
                client, settings.gemini_api_key, prompt, thumbs
            )
        if ai_json is None and settings.openrouter_api_key:
            ai_json, provider_label = await _call_openrouter_vision(
                client, settings.openrouter_api_key, prompt, thumbs
            )
        if ai_json is None and settings.groq_api_key:
            ai_json, provider_label = await _call_groq_polish(client, settings.groq_api_key, prompt)

    if not ai_json:
        return fallback

    valid_atmo = {
        "midnight_gallery",
        "terracotta_atelier",
        "sage_expedition",
        "velvet_editorial",
    }
    valid_layouts = {"hero_fullbleed", "editorial_duo", "journal_postcard"}
    raw_pages = ai_json.get("pages") if isinstance(ai_json.get("pages"), list) else []

    out_pages: list[BookPageDirection] = []
    for idx, fb_page in enumerate(fallback_pages):
        rp = raw_pages[idx] if idx < len(raw_pages) and isinstance(raw_pages[idx], dict) else {}
        cap = str(rp.get("caption") or fb_page.caption).strip()[:160]
        pq_raw = rp.get("pull_quote")
        pq = str(pq_raw).strip()[:90] if pq_raw and str(pq_raw).lower() != "null" else None
        try:
            fx = float(rp.get("focal_x", fb_page.focal_x))
            fy = float(rp.get("focal_y", fb_page.focal_y))
        except (TypeError, ValueError):
            fx, fy = fb_page.focal_x, fb_page.focal_y
        fx = float(max(0.15, min(0.85, fx * 0.4 + fb_page.focal_x * 0.6)))
        fy = float(max(0.14, min(0.76, fy * 0.4 + fb_page.focal_y * 0.6)))
        sl = rp.get("spread_layout")
        out_pages.append(
            BookPageDirection(
                media_id=fb_page.media_id,
                caption=cap or fb_page.caption,
                pull_quote=pq,
                focal_x=fx,
                focal_y=fy,
                dominant_hex=fb_page.dominant_hex,
                accent_hex=fb_page.accent_hex,
                spread_layout=sl if sl in valid_layouts else fb_page.spread_layout,
            )
        )

    atmo = ai_json.get("atmosphere")
    return BookEditionPlan(
        poetic_title=str(ai_json.get("poetic_title") or trip_title).strip()[:90],
        dedication_preface=str(
            ai_json.get("dedication_preface") or fallback.dedication_preface
        ).strip()[:320],
        atmosphere=atmo if atmo in valid_atmo else fallback.atmosphere,
        pages=out_pages,
        provider_used=provider_label or fallback.provider_used,
    )

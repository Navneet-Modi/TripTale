"""High-craft 1080p 30fps AI-directed, beat-synced short video edit renderer (H.264 + AAC)."""

from __future__ import annotations

import gc
import io
import math
import subprocess
import tempfile
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.domains.highlights.ai_director import ColorGrade, DirectedClipPlan, ReelDirectionPlan
from app.domains.highlights.photo_enhancer import enhance_photo_bytes
from app.domains.highlights.renderer import RenderPhotoEntry
from app.domains.highlights.schemas import HighlightTheme, MusicMood, SocialPlatform

_FONT_DIRS = (
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
)


@dataclass(frozen=True, slots=True)
class PlatformSpec:
    """Crisp 1080p framing, 30fps pacing, and soundtrack defaults per social platform."""

    label: str
    width: int
    height: int
    fps: int
    transition_seconds: float
    default_mood: MusicMood


PLATFORM_SPECS: dict[SocialPlatform, PlatformSpec] = {
    "instagram_reels": PlatformSpec(
        label="Instagram Reels (9:16 · 1080p)",
        width=1080,
        height=1920,
        fps=30,
        transition_seconds=0.34,
        default_mood="warm_acoustic",
    ),
    "tiktok": PlatformSpec(
        label="TikTok (9:16 · 1080p)",
        width=1080,
        height=1920,
        fps=30,
        transition_seconds=0.28,
        default_mood="upbeat_wanderlust",
    ),
    "square_feed": PlatformSpec(
        label="Social Feed Square (1:1 · 1080p)",
        width=1080,
        height=1080,
        fps=30,
        transition_seconds=0.32,
        default_mood="lofi_chill",
    ),
}


@dataclass(frozen=True, slots=True)
class EditShot:
    """Single variable-duration rhythmic shot aligned to musical beats."""

    clip_idx: int
    start_frame: int
    end_frame: int
    trans_frames: int
    montage_split_idx: int | None = None


def build_edit_timeline(
    *,
    num_clips: int,
    fps: int,
    spec: PlatformSpec,
    clips_meta: list[DirectedClipPlan],
    beat_times: list[float],
    intro_frames: int = 0,
) -> tuple[list[EditShot], list[float], int]:
    """Construct dynamic variable-tempo cut points locked onto musical beats (not a slideshow)."""
    trans_frames = max(6, int(round(spec.transition_seconds * fps)))
    pace_scale = 1.32 if num_clips <= 4 else (1.0 if num_clips <= 10 else 0.78)
    role_seconds = {
        "hook_snap": (0.95 if spec.default_mood == "upbeat_wanderlust" else 1.08) * pace_scale,
        "montage_fast": 1.32 * pace_scale,
        "hero_hold": 2.05 * pace_scale,
    }

    beat_arr = sorted(b for b in beat_times if b > 0.35)
    shots: list[EditShot] = []
    cut_times: list[float] = []
    cursor = max(0, intro_frames - (trans_frames if intro_frames > 0 else 0))

    for i in range(num_clips):
        role = clips_meta[i].pacing_role if i < len(clips_meta) else "montage_fast"
        base_sec = role_seconds.get(role, 1.35)
        raw_end_sec = (cursor / fps) + base_sec

        # Snap cut cleanly to nearest musical beat within +-0.32s so cuts land on drums/chords
        snapped_sec = raw_end_sec
        if beat_arr and i < num_clips - 1:
            nearest = min(beat_arr, key=lambda b: abs(b - raw_end_sec))
            if abs(nearest - raw_end_sec) <= 0.34 and nearest - (cursor / fps) >= 0.72:
                snapped_sec = nearest

        dur_frames = max(int(0.75 * fps), int(round((snapped_sec - cursor / fps) * fps)))
        end_frame = cursor + dur_frames

        # Insert dynamic split-panel montage on fast mid-reel beat when >= 4 photos exist
        split_idx: int | None = None
        if num_clips >= 4 and i >= 2 and i % 3 == 2:
            split_idx = (i + 1) % num_clips

        shots.append(
            EditShot(
                clip_idx=i,
                start_frame=cursor,
                end_frame=end_frame,
                trans_frames=trans_frames if (i > 0 or intro_frames > 0) else 0,
                montage_split_idx=split_idx,
            )
        )
        if i > 0 or intro_frames > 0:
            cut_times.append(round(cursor / fps, 3))

        # Overlap by trans_frames for seamless kinetic whip/zoom transitions
        if i < num_clips - 1:
            cursor = max(cursor + int(0.55 * fps), end_frame - trans_frames)

    total_frames = shots[-1].end_frame if shots else max(intro_frames, fps * 2)
    return shots, cut_times, total_frames


def _load_video_font(size: int, *, serif: bool = False, bold: bool = False) -> ImageFont.ImageFont:
    candidates: list[str] = []
    if serif:
        candidates.append("DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf")
    candidates.append("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    candidates.append("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")

    for directory in _FONT_DIRS:
        for fname in candidates:
            path = directory / fname
            if path.exists():
                try:
                    return ImageFont.truetype(str(path), size=size)
                except OSError:
                    continue
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=4)
def _vignette_mask(h: int, w: int) -> np.ndarray:
    """Cache radial vignette float32 mask per output resolution."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dist2 = ((xx / w - 0.5) * 1.85) ** 2 + ((yy / h - 0.5) * 1.85) ** 2
    return np.clip(1.0 - 0.24 * dist2, 0.62, 1.0)[:, :, None]


def _apply_cinema_grade(rgb_np: np.ndarray, grade: ColorGrade) -> np.ndarray:
    """High-contrast film LUT curves, split-toning, and subtle natural lens vignette."""
    arr = rgb_np.astype(np.float32) / 255.0
    # Filmic toe & shoulder S-curve
    arr = np.clip(arr * arr * (3.0 - 2.0 * arr) * 0.28 + arr * 0.72, 0.0, 1.0)

    if grade == "golden_film":
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.06 + 0.015, 0.0, 1.0)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.02 + 0.008, 0.0, 1.0)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.93 + 0.014, 0.0, 1.0)
    elif grade == "cool_cinema":
        shadow_w = np.clip(1.0 - arr.mean(axis=2, keepdims=True) * 1.6, 0.0, 1.0)
        arr[:, :, 2:3] = np.clip(arr[:, :, 2:3] + shadow_w * 0.06, 0.0, 1.0)
        arr[:, :, 0:1] = np.clip(arr[:, :, 0:1] + (1.0 - shadow_w) * 0.035, 0.0, 1.0)
    elif grade == "vibrant_travel":
        lum = arr.mean(axis=2, keepdims=True)
        arr = np.clip(lum + (arr - lum) * 1.18, 0.0, 1.0)
    else:
        arr = np.clip(arr * 1.04 - 0.01, 0.0, 1.0)

    h, w, _ = arr.shape
    vignette = _vignette_mask(h, w)
    out = np.clip(arr * vignette * 255.0, 0, 255).astype(np.uint8)
    del arr
    return out


class SampledVideoClip:
    """Compact JPEG-backed sequence of sampled video frames (~2 MB vs ~186 MB raw)."""

    def __init__(self, jpeg_frames: list[bytes]) -> None:
        self._jpegs = jpeg_frames
        self._last_idx = -1
        self._last_rgb: np.ndarray | None = None

    def __len__(self) -> int:
        return len(self._jpegs)

    def frame_at(self, idx: int) -> np.ndarray | None:
        if not self._jpegs:
            return None
        clamped = max(0, min(len(self._jpegs) - 1, idx))
        if clamped != self._last_idx or self._last_rgb is None:
            buf = np.frombuffer(self._jpegs[clamped], dtype=np.uint8)
            bgr = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            if bgr is None:
                return None
            self._last_rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            self._last_idx = clamped
        return self._last_rgb.copy()

    def clear(self) -> None:
        self._jpegs.clear()
        self._last_rgb = None
        self._last_idx = -1


def _extract_sampled_frames_from_path(
    clip_path: Path,
    out_w: int,
    out_h: int,
    num_samples: int,
    clip: DirectedClipPlan,
    grade: ColorGrade,
) -> SampledVideoClip | None:
    jpegs: list[bytes] = []
    cap = cv2.VideoCapture(str(clip_path))
    try:
        if not cap.isOpened():
            return None
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total <= 0:
            return None
        indices = np.linspace(0, max(0, total - 1), max(1, num_samples), dtype=int)
        last_idx = -1
        last_jpg: bytes | None = None
        for target in indices:
            if int(target) != last_idx or last_jpg is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(target))
                ok, bgr = cap.read()
                if not ok or bgr is None:
                    continue
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                sh, sw = rgb.shape[:2]
                scale = max(out_w / max(1, sw), out_h / max(1, sh))
                nw, nh = max(out_w, int(round(sw * scale))), max(out_h, int(round(sh * scale)))
                resized = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_LINEAR)
                cx = int(clip.focal_x * nw)
                cy = int(clip.focal_y * nh)
                x0 = max(0, min(nw - out_w, cx - out_w // 2))
                y0 = max(0, min(nh - out_h, cy - out_h // 2))
                cropped = resized[y0 : y0 + out_h, x0 : x0 + out_w]
                graded_rgb = _apply_cinema_grade(cropped, grade)
                graded_bgr = cv2.cvtColor(graded_rgb, cv2.COLOR_RGB2BGR)
                ok_enc, enc = cv2.imencode(".jpg", graded_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                if ok_enc:
                    last_jpg = enc.tobytes()
                    last_idx = int(target)
            if last_jpg is not None:
                jpegs.append(last_jpg)
    finally:
        cap.release()
    return SampledVideoClip(jpegs) if jpegs else None


def _decode_sampled_video_frames(
    video_bytes: bytes | None,
    out_w: int,
    out_h: int,
    num_samples: int,
    clip: DirectedClipPlan,
    grade: ColorGrade,
    *,
    video_path: Path | None = None,
) -> SampledVideoClip | None:
    """Decode & focal-crop evenly spaced live frames from an uploaded trip video clip."""
    if video_path is not None and video_path.exists():
        return _extract_sampled_frames_from_path(video_path, out_w, out_h, num_samples, clip, grade)
    if not video_bytes:
        return None
    with tempfile.NamedTemporaryFile(suffix=".mp4") as tmp:
        tmp.write(video_bytes)
        tmp.flush()
        return _extract_sampled_frames_from_path(
            Path(tmp.name), out_w, out_h, num_samples, clip, grade
        )


def _prepare_overscan_np(
    image_bytes: bytes,
    out_w: int,
    out_h: int,
    clip: DirectedClipPlan,
    grade: ColorGrade,
    tint_hex: str = "#2563EB",
) -> np.ndarray:
    """Enhance & prepare full-bleed 1.24x overscan canvas (no dull blur box borders)."""
    enhanced = enhance_photo_bytes(image_bytes, theme_tint_hex=tint_hex, tint_strength=0.06)
    with Image.open(io.BytesIO(enhanced)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        sw, sh = oriented.size
        min_w = int(round(out_w * 1.24))
        min_h = int(round(out_h * 1.24))
        # Cover-scale while preserving full wide aspect for smooth horizontal panning
        scale = max(min_w / max(1, sw), min_h / max(1, sh))
        tw = max(min_w, int(round(sw * scale)))
        th = max(min_h, int(round(sh * scale)))
        resized = oriented.resize((tw, th), Image.Resampling.LANCZOS)
    _ = clip
    return _apply_cinema_grade(np.asarray(resized, dtype=np.uint8), grade)


@dataclass(frozen=True, slots=True)
class OverlayPatch:
    """Tightly cropped RGBA overlay rectangle to avoid full-canvas memory buffers."""

    x0: int
    y0: int
    rgba: np.ndarray


def _make_caption_overlay(
    width: int,
    height: int,
    caption: str,
    place_name: str | None,
) -> OverlayPatch | None:
    """Minimal sleek kinetic lower-third caption & location badge as compact RGBA patch."""
    clean_cap = " ".join((caption or "").strip().split())
    clean_place = " ".join((place_name or "").strip().split())
    if not clean_cap and not clean_place:
        return None

    cap_font = _load_video_font(max(24, width // 24), bold=True)
    place_font = _load_video_font(max(16, width // 42), bold=True)

    probe_img = Image.new("RGBA", (1, 1))
    probe_draw = ImageDraw.Draw(probe_img)
    max_w = int(width * 0.78)
    while len(clean_cap) > 2 and probe_draw.textlength(clean_cap, font=cap_font) > max_w:
        clean_cap = clean_cap[:-1]

    cap_tw = probe_draw.textlength(clean_cap, font=cap_font) if clean_cap else 0
    place_tw = probe_draw.textlength(clean_place.upper(), font=place_font) if clean_place else 0
    tw = max(cap_tw, place_tw)

    pad_x = int(width * 0.032)
    box_w = min(width - 24, int(tw + pad_x * 2))
    has_two = bool(clean_cap and clean_place and clean_place.lower() != clean_cap.lower())
    box_h = max(62, int(width // 16) + (28 if has_two else 0) + 18)
    bx = (width - box_w) // 2
    by = height - int(height * 0.095) - box_h

    pad = 4
    crop_w = box_w + pad * 2
    crop_h = box_h + pad * 2
    overlay = Image.new("RGBA", (crop_w, crop_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rounded_rectangle(
        [pad, pad, pad + box_w, pad + box_h],
        radius=box_h // 2,
        fill=(14, 13, 12, 178),
        outline=(255, 255, 255, 76),
        width=2,
    )

    ty = pad + 18
    cx = pad + box_w // 2
    if has_two:
        draw.text(
            (cx, ty + 8),
            clean_place.upper(),
            fill=(242, 136, 102, 248),
            font=place_font,
            anchor="mm",
        )
        ty += 30
    if clean_cap:
        draw.text(
            (cx, ty + (box_h + pad - ty) // 2 - 4),
            clean_cap,
            fill=(255, 255, 255, 250),
            font=cap_font,
            anchor="mm",
        )
    elif clean_place:
        draw.text(
            (cx, pad + box_h // 2),
            clean_place,
            fill=(255, 255, 255, 250),
            font=cap_font,
            anchor="mm",
        )
    return OverlayPatch(
        x0=max(0, bx - pad),
        y0=max(0, by - pad),
        rgba=np.asarray(overlay, dtype=np.uint8),
    )


def _make_title_overlay(
    width: int,
    height: int,
    hook_title: str,
    subtitle_line: str,
    date_range: str,
) -> OverlayPatch:
    title_font = _load_video_font(max(44, width // 13), serif=True, bold=True)
    sub_font = _load_video_font(max(24, width // 32))

    cy_abs = int(height * 0.42)
    y0 = max(0, cy_abs - 110)
    band_h = min(height - y0, 235)
    cx = width // 2
    cy_rel = cy_abs - y0

    overlay = Image.new("RGBA", (width, band_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([0, 0, width, band_h], fill=(12, 10, 9, 125))

    clean_title = " ".join(hook_title.strip().split())
    while len(clean_title) > 2 and draw.textlength(clean_title, font=title_font) > width * 0.86:
        clean_title = clean_title[:-1]
    draw.text(
        (cx, cy_rel - 10),
        clean_title,
        fill=(255, 255, 255, 255),
        font=title_font,
        anchor="mm",
    )

    sub_text = subtitle_line or date_range
    if sub_text:
        clean_sub = " ".join(sub_text.strip().split())
        while len(clean_sub) > 2 and draw.textlength(clean_sub, font=sub_font) > width * 0.84:
            clean_sub = clean_sub[:-1]
        draw.text(
            (cx, cy_rel + 62),
            clean_sub,
            fill=(244, 212, 188, 240),
            font=sub_font,
            anchor="mm",
        )
    return OverlayPatch(x0=0, y0=y0, rgba=np.asarray(overlay, dtype=np.uint8))


def _render_motion_frame_cv(
    overscan: np.ndarray,
    out_w: int,
    out_h: int,
    t_norm: float,
    clip: DirectedClipPlan,
    beat_pulse: float,
    time_sec: float,
) -> np.ndarray:
    """Fast sub-pixel OpenCV affine warp with exponential speed-ramp + gimbal micro-drift."""
    oh, ow, _ = overscan.shape
    # Fast whip entry into silky hold speed-ramp
    ramped = 1.0 - (1.0 - max(0.0, min(1.0, t_norm))) ** 2.6

    if clip.motion_style == "zoom_in":
        zoom = 1.02 + 0.19 * ramped + beat_pulse
        cx, cy = clip.focal_x, clip.focal_y
    elif clip.motion_style == "zoom_out":
        zoom = 1.22 - 0.18 * ramped + beat_pulse
        cx, cy = clip.focal_x, clip.focal_y
    elif clip.motion_style == "pan_right":
        zoom = 1.13 + beat_pulse
        cx = max(0.22, clip.focal_x - 0.06) + 0.12 * ramped
        cy = clip.focal_y
    else:
        zoom = 1.13 + beat_pulse
        cx = min(0.78, clip.focal_x + 0.06) - 0.12 * ramped
        cy = clip.focal_y

    # Organic handheld micro-drift prevents robotic slideshow rigidity
    drift_x = math.sin(time_sec * 1.9) * 0.008
    drift_y = math.cos(time_sec * 1.5) * 0.006
    cx = float(max(0.12, min(0.88, cx + drift_x)))
    cy = float(max(0.12, min(0.88, cy + drift_y)))

    # Compute affine transform mapping overscan -> (out_w, out_h)
    base_scale = max(out_w / ow, out_h / oh) * zoom
    tx = (out_w * 0.5) - (cx * ow) * base_scale
    ty = (out_h * 0.5) - (cy * oh) * base_scale
    # Clamp translation so edges never expose black bars
    tx = min(0.0, max(out_w - ow * base_scale, tx))
    ty = min(0.0, max(out_h - oh * base_scale, ty))

    mat = np.array([[base_scale, 0.0, tx], [0.0, base_scale, ty]], dtype=np.float32)
    return cv2.warpAffine(
        overscan,
        mat,
        (out_w, out_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _apply_edit_transition(
    prev_frame: np.ndarray,
    cur_frame: np.ndarray,
    t_norm: float,
    kind: str,
) -> np.ndarray:
    """High-energy whip smear, zoom-through burst, warm light-leak flash, or optical dissolve."""
    eased = 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, t_norm)))
    h, w, _ = cur_frame.shape

    if kind == "whip_left":
        shift = int(w * (1.0 - eased))
        out = np.empty_like(cur_frame)
        if shift < w:
            out[:, : w - shift] = prev_frame[:, shift:]
        if shift > 0:
            out[:, w - shift :] = cur_frame[:, :shift]
        k = max(1, int(round(math.sin(math.pi * t_norm) * 26))) | 1
        if k > 1:
            out = cv2.blur(out, (k, 1))
        return out

    if kind == "zoom_punch":
        scale = 1.0 + 0.28 * (1.0 - eased)
        nw, nh = max(2, int(w / scale)), max(2, int(h / scale))
        x0, y0 = (w - nw) // 2, (h - nh) // 2
        zoomed = cv2.resize(
            cur_frame[y0 : y0 + nh, x0 : x0 + nw],
            (w, h),
            interpolation=cv2.INTER_LINEAR,
        )
        blended = cv2.addWeighted(prev_frame, 1.0 - eased, zoomed, eased, 0.0)
        return blended

    if kind == "flash_warm":
        mix = cv2.addWeighted(prev_frame, 1.0 - eased, cur_frame, eased, 0.0).astype(np.float32)
        flash = (math.sin(math.pi * t_norm) ** 2) * 0.45
        warm = np.array([255.0, 226.0, 188.0], dtype=np.float32)
        return np.clip(mix * (1.0 - flash) + warm * flash, 0, 255).astype(np.uint8)

    return cv2.addWeighted(prev_frame, 1.0 - eased, cur_frame, eased, 0.0)


def _blend_rgba_slide(
    frame: np.ndarray,
    patch: OverlayPatch | None,
    alpha_scale: float,
    y_offset_px: int = 0,
) -> np.ndarray:
    if patch is None or alpha_scale <= 0.01:
        return frame
    h, w, _ = frame.shape
    ph, pw, _ = patch.rgba.shape
    dst_y0 = patch.y0 + y_offset_px
    dst_y1 = dst_y0 + ph
    dst_x0 = patch.x0
    dst_x1 = min(w, dst_x0 + pw)

    src_y0 = max(0, -dst_y0)
    src_y1 = ph - max(0, dst_y1 - h)
    src_x0 = max(0, -dst_x0)
    src_x1 = min(pw, dst_x1 - dst_x0)

    clamped_y0 = max(0, dst_y0)
    clamped_y1 = min(h, dst_y1)
    clamped_x0 = max(0, dst_x0)
    if clamped_y1 <= clamped_y0 or src_x1 <= src_x0 or src_y1 <= src_y0:
        return frame

    sub_rgba = patch.rgba[src_y0:src_y1, src_x0:src_x1]
    alpha = (sub_rgba[:, :, 3:4].astype(np.float32) / 255.0) * alpha_scale
    src_rgb = sub_rgba[:, :, :3].astype(np.float32)
    roi = frame[clamped_y0:clamped_y1, clamped_x0 : clamped_x0 + (src_x1 - src_x0)].astype(
        np.float32
    )
    blended = np.clip(roi * (1.0 - alpha) + src_rgb * alpha, 0, 255).astype(np.uint8)
    frame[clamped_y0:clamped_y1, clamped_x0 : clamped_x0 + (src_x1 - src_x0)] = blended
    return frame


def _verify_mp4_integrity(mp4_path: Path, expected_w: int, expected_h: int, fps: int) -> None:
    """Probe generated video with OpenCV to ensure valid non-empty frames & target size."""
    cap = cv2.VideoCapture(str(mp4_path))
    try:
        if not cap.isOpened():
            raise RuntimeError("Rendered MP4 failed OpenCV stream verification")
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        ok, _ = cap.read()
        if not ok or w != expected_w or h != expected_h or frames < fps // 2:
            raise RuntimeError(
                f"MP4 mismatch: {w}x{h} ({frames} frames), expected {expected_w}x{expected_h}"
            )
    finally:
        cap.release()


def render_directed_reel_mp4(
    *,
    platform: SocialPlatform,
    theme: HighlightTheme,
    date_range: str,
    photos: list[RenderPhotoEntry],
    plan: ReelDirectionPlan,
    shots: list[EditShot],
    total_frames: int,
    audio_wav_path: Path,
    beat_times: list[float],
    map_frames: Sequence[np.ndarray] | None = None,
    tint_hex: str = "#2563EB",
    accent_rgb: tuple[int, int, int] = (29, 78, 216),
    target_width: int | None = None,
    target_height: int | None = None,
) -> bytes:
    """Render beat-synced H.264/AAC reel edit with lazy asset caching for low RAM."""
    _ = theme
    spec = PLATFORM_SPECS[platform]
    w = target_width or spec.width
    h = target_height or spec.height
    fps = spec.fps

    chosen = photos[:24]
    clips_meta = plan.clips[: len(chosen)]
    clip_cache: OrderedDict[int, tuple[np.ndarray, SampledVideoClip | None]] = OrderedDict()

    def _get_clip_assets(idx: int) -> tuple[np.ndarray, SampledVideoClip | None]:
        cached = clip_cache.get(idx)
        if cached is not None:
            clip_cache.move_to_end(idx)
            return cached
        p = chosen[idx]
        c = clips_meta[idx]
        overscan = _prepare_overscan_np(p.image_bytes, w, h, c, plan.color_grade, tint_hex=tint_hex)
        vid_clip = (
            _decode_sampled_video_frames(
                p.video_bytes,
                w,
                h,
                18,
                c,
                plan.color_grade,
                video_path=p.video_path,
            )
            if (p.video_path is not None or p.video_bytes)
            else None
        )
        entry = (overscan, vid_clip)
        clip_cache[idx] = entry
        while len(clip_cache) > 2:
            _evicted_idx, (_ov, evicted_vc) = clip_cache.popitem(last=False)
            if evicted_vc is not None:
                evicted_vc.clear()
            del _ov
            gc.collect()
        return entry

    caption_overlays = [
        _make_caption_overlay(w, h, c.caption, p.place_name)
        for p, c in zip(chosen, clips_meta, strict=False)
    ]
    title_overlay = _make_title_overlay(w, h, plan.hook_title, plan.subtitle_line, date_range)
    intro_len = len(map_frames) if map_frames else 0

    beat_set = (
        np.array(beat_times, dtype=np.float32) if beat_times else np.array([], dtype=np.float32)
    )
    rng = np.random.default_rng(13)
    # Pre-bake grain strip so each frame uses a zero-copy slice instead of np.roll
    grain_strip = rng.integers(-5, 6, size=(h + 128, w, 1), dtype=np.int16)

    with tempfile.TemporaryDirectory(prefix="triptale_1080p_") as tmp_dir:
        out_mp4 = Path(tmp_dir) / "reel_1080p.mp4"
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-s",
            f"{w}x{h}",
            "-pix_fmt",
            "rgb24",
            "-r",
            str(fps),
            "-i",
            "-",
            "-i",
            str(audio_wav_path),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-threads",
            "1",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None

        title_frames = min(total_frames, int(fps * 1.25))
        for f_idx in range(total_frames):
            t_sec = f_idx / fps
            beat_pulse = 0.0
            if len(beat_set):
                dt = float(np.min(np.abs(beat_set - t_sec)))
                if dt < 0.20:
                    beat_pulse = 0.032 * math.exp(-((dt / 0.08) ** 2))

            # Locate current shot
            cur_shot_i = 0
            for idx, s in enumerate(shots):
                if f_idx >= s.start_frame:
                    cur_shot_i = idx

            cur_s = shots[cur_shot_i]
            cur_len = max(1, cur_s.end_frame - cur_s.start_frame)
            cur_progress = max(0.0, min(1.0, (f_idx - cur_s.start_frame) / cur_len))

            def _render_shot_frame(
                shot: EditShot,
                prog: float,
                pulse: float = beat_pulse,
                cur_t: float = t_sec,
            ) -> np.ndarray:
                overscan, live_clip = _get_clip_assets(shot.clip_idx)
                live_frame: np.ndarray | None = None
                if live_clip is not None and len(live_clip) > 0:
                    v_i = min(len(live_clip) - 1, int(round(prog * (len(live_clip) - 1))))
                    live_frame = live_clip.frame_at(v_i)
                if live_frame is not None:
                    base = live_frame
                else:
                    base = _render_motion_frame_cv(
                        overscan,
                        w,
                        h,
                        prog,
                        clips_meta[shot.clip_idx],
                        pulse,
                        cur_t,
                    )
                # Dynamic split-panel montage on high-energy beat
                if shot.montage_split_idx is not None and len(chosen) > 1:
                    alt_overscan, _ = _get_clip_assets(shot.montage_split_idx)
                    alt = _render_motion_frame_cv(
                        alt_overscan,
                        w,
                        h,
                        min(1.0, prog + 0.15),
                        clips_meta[shot.montage_split_idx],
                        pulse,
                        cur_t + 0.5,
                    )
                    split_y = h // 2
                    gap = 8
                    base_top = cv2.resize(base[h // 6 : (h * 5) // 6], (w, split_y - gap // 2))
                    alt_bot = cv2.resize(alt[h // 6 : (h * 5) // 6], (w, h - split_y - gap // 2))
                    out = np.full((h, w, 3), 18, dtype=np.uint8)
                    out[: split_y - gap // 2] = base_top
                    out[split_y + gap // 2 :] = alt_bot
                    return out
                return base

            if map_frames is not None and f_idx < shots[0].start_frame:
                rgb = map_frames[min(f_idx, intro_len - 1)].copy()
            elif (
                map_frames is not None
                and cur_shot_i == 0
                and cur_s.trans_frames > 0
                and (f_idx - cur_s.start_frame) < cur_s.trans_frames
            ):
                f_prev = map_frames[min(f_idx, intro_len - 1)]
                f_cur = _render_shot_frame(cur_s, cur_progress)
                t_trans = (f_idx - cur_s.start_frame) / max(1, cur_s.trans_frames)
                rgb = _apply_edit_transition(f_prev, f_cur, t_trans, "dissolve")
            else:
                in_trans = (
                    cur_shot_i > 0
                    and cur_s.trans_frames > 0
                    and (f_idx - cur_s.start_frame) < cur_s.trans_frames
                )
                if in_trans:
                    prev_s = shots[cur_shot_i - 1]
                    prev_len = max(1, prev_s.end_frame - prev_s.start_frame)
                    prev_prog = (f_idx - prev_s.start_frame) / prev_len
                    f_prev = _render_shot_frame(prev_s, prev_prog)
                    f_cur = _render_shot_frame(cur_s, cur_progress)
                    t_trans = (f_idx - cur_s.start_frame) / max(1, cur_s.trans_frames)
                    rgb = _apply_edit_transition(
                        f_prev, f_cur, t_trans, clips_meta[cur_s.clip_idx].transition
                    )
                    rgb = _blend_rgba_slide(
                        rgb, caption_overlays[cur_s.clip_idx], t_trans, int((1.0 - t_trans) * 24)
                    )
                else:
                    rgb = _render_shot_frame(cur_s, cur_progress)
                    if f_idx >= shots[0].start_frame:
                        slide_in = min(1.0, (f_idx - cur_s.start_frame) / max(1, int(fps * 0.25)))
                        rgb = _blend_rgba_slide(
                            rgb,
                            caption_overlays[cur_s.clip_idx],
                            slide_in,
                            int((1.0 - slide_in) * 22),
                        )

            title_start = shots[0].start_frame
            if title_start <= f_idx < title_start + title_frames:
                rel = f_idx - title_start
                fade_t = (
                    1.0
                    if rel < title_frames * 0.6
                    else max(0.0, 1.0 - (rel - title_frames * 0.6) / (title_frames * 0.4))
                )
                rgb = _blend_rgba_slide(rgb, title_overlay, fade_t, int((1.0 - fade_t) * -18))

            # Subtle shifting 35mm grain for organic cinematic texture
            shift_y = (f_idx * 17) % 128
            grain = grain_strip[shift_y : shift_y + h]
            rgb = np.clip(rgb.astype(np.int16) + grain, 0, 255).astype(np.uint8)

            # Top animated story progress hairline colored to dynamic theme accent
            prog_px = max(2, int(round((f_idx / max(1, total_frames - 1)) * w)))
            rgb[0:5, :prog_px] = np.array(accent_rgb, dtype=np.uint8)

            if f_idx > total_frames - int(fps * 0.4):
                out_alpha = max(0.0, min(1.0, (total_frames - f_idx) / max(1, int(fps * 0.4))))
                rgb = cv2.convertScaleAbs(rgb, alpha=out_alpha)

            proc.stdin.write(rgb.tobytes())

        clip_cache.clear()
        gc.collect()
        proc.stdin.close()
        stderr_out = proc.stderr.read() if proc.stderr else b""
        ret = proc.wait(timeout=180)
        if ret != 0 or not out_mp4.exists():
            err_msg = stderr_out.decode(errors="replace")[:400]
            raise RuntimeError(f"FFmpeg 1080p edit failed (code {ret}): {err_msg}")
        _verify_mp4_integrity(out_mp4, w, h, fps)
        return out_mp4.read_bytes()

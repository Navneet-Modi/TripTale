"""Subject- and face-aware focal detection, orientation helpers, and backdrop-safe framing."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps

_HAAR_PATH = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
_FACE_CASCADE: cv2.CascadeClassifier | None = (
    cv2.CascadeClassifier(str(_HAAR_PATH)) if _HAAR_PATH.exists() else None
)


@dataclass(frozen=True, slots=True)
class PhotoAnalysis:
    """Computed subject focal point, orientation, and sampled mood colors."""

    focal_x: float
    focal_y: float
    width: int
    height: int
    is_portrait: bool
    dominant_hex: str
    accent_hex: str


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def _extract_mood_colors(rgb_img: Image.Image) -> tuple[str, str]:
    """Sample rich shadow/backdrop and vibrant accent colors from an image."""
    tiny = rgb_img.resize((48, 48), Image.Resampling.BILINEAR)
    arr = np.asarray(tiny, dtype=np.float32).reshape(-1, 3)

    # Darken median slightly for deep gallery backdrop harmony
    median_rgb = np.median(arr, axis=0)
    backdrop = np.clip(median_rgb * 0.28 + np.array([18.0, 16.0, 15.0]), 14, 92)

    # Pick highest-saturation midtone pixel cluster for accent
    max_c = arr.max(axis=1)
    min_c = arr.min(axis=1)
    sat = (max_c - min_c) / np.maximum(1.0, max_c)
    lum = arr.mean(axis=1)
    score = sat * np.exp(-((lum - 135.0) ** 2) / (2.0 * 65.0**2))
    best_idx = int(np.argmax(score))
    if score[best_idx] < 0.08:
        accent = np.array([191.0, 92.0, 58.0])
    else:
        accent = np.clip(arr[best_idx] * 1.05, 45, 235)

    return (
        _rgb_to_hex((int(backdrop[0]), int(backdrop[1]), int(backdrop[2]))),
        _rgb_to_hex((int(accent[0]), int(accent[1]), int(accent[2]))),
    )


def analyze_photo_framing(image_bytes: bytes) -> PhotoAnalysis:
    """Compute subject focal point (faces -> gradient saliency) and mood colors quickly."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        orig_w, orig_h = oriented.size
        dominant_hex, accent_hex = _extract_mood_colors(oriented)

        scale = min(1.0, 480.0 / max(1, orig_w, orig_h))
        sw = max(32, int(round(orig_w * scale)))
        sh = max(32, int(round(orig_h * scale)))
        small = oriented.resize((sw, sh), Image.Resampling.BILINEAR) if scale < 1.0 else oriented

        rgb_np = np.asarray(small, dtype=np.uint8)
        gray = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2GRAY)

        # 1. Primary: Haar frontal face bounding box union (biased upward for headroom)
        if _FACE_CASCADE is not None and not _FACE_CASCADE.empty():
            faces = _FACE_CASCADE.detectMultiScale(
                gray,
                scaleFactor=1.12,
                minNeighbors=4,
                minSize=(max(20, sw // 16), max(20, sh // 16)),
            )
            if len(faces) > 0:
                xs = [x + w * 0.5 for (x, _y, w, _h) in faces]
                ys = [y + h * 0.36 for (_x, y, _w, h) in faces]
                areas = [float(w * h) for (_x, _y, w, h) in faces]
                total_area = max(1.0, sum(areas))
                fx = sum(x * a for x, a in zip(xs, areas, strict=False)) / total_area / sw
                fy = sum(y * a for y, a in zip(ys, areas, strict=False)) / total_area / sh
                return PhotoAnalysis(
                    focal_x=float(np.clip(fx, 0.15, 0.85)),
                    focal_y=float(np.clip(fy, 0.12, 0.82)),
                    width=orig_w,
                    height=orig_h,
                    is_portrait=orig_h > orig_w * 1.05,
                    dominant_hex=dominant_hex,
                    accent_hex=accent_hex,
                )

        # 2. Fallback: Laplacian edge sharpness + upper-third bias for natural composition
        lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
        lap = cv2.GaussianBlur(lap, (0, 0), sigmaX=max(2.0, sw * 0.04))
        yy, xx = np.mgrid[0:sh, 0:sw]
        center_prior = np.exp(-(((xx / sw - 0.5) ** 2) / 0.18 + ((yy / sh - 0.44) ** 2) / 0.16))
        weight = (lap + 1e-3) * center_prior
        total = float(weight.sum())
        if total > 0:
            fx = float((weight * (xx / sw)).sum() / total)
            fy = float((weight * (yy / sh)).sum() / total)
        else:
            fx, fy = 0.5, 0.45

        return PhotoAnalysis(
            focal_x=float(np.clip(fx, 0.2, 0.8)),
            focal_y=float(np.clip(fy, 0.18, 0.78)),
            width=orig_w,
            height=orig_h,
            is_portrait=orig_h > orig_w * 1.05,
            dominant_hex=dominant_hex,
            accent_hex=accent_hex,
        )


def smart_fit_photo(
    image_bytes: bytes,
    target_w: int,
    target_h: int,
    *,
    focal_x: float | None = None,
    focal_y: float | None = None,
    backdrop_blur: bool = True,
) -> Image.Image:
    """Frame a photo without slicing subjects — uses ambient blurred stage for mismatches."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        src_w, src_h = oriented.size

    if focal_x is None or focal_y is None:
        analysis = analyze_photo_framing(image_bytes)
        fx = analysis.focal_x if focal_x is None else focal_x
        fy = analysis.focal_y if focal_y is None else focal_y
    else:
        fx, fy = focal_x, focal_y

    src_ratio = src_w / max(1, src_h)
    dst_ratio = target_w / max(1, target_h)
    ratio_mismatch = max(src_ratio / max(0.1, dst_ratio), dst_ratio / max(0.1, src_ratio))

    # When orientation disagrees sharply (e.g., tall portrait on wide frame), render full
    # subject framed over an atmospheric blurred backdrop rather than cropping faces/edges.
    if backdrop_blur and ratio_mismatch > 1.55:
        bg = ImageOps.fit(
            oriented,
            (target_w, target_h),
            method=Image.Resampling.BILINEAR,
            centering=(float(np.clip(fx, 0.1, 0.9)), float(np.clip(fy, 0.1, 0.9))),
        ).filter(ImageFilter.GaussianBlur(radius=max(18, min(target_w, target_h) // 22)))
        dark_overlay = Image.new("RGB", (target_w, target_h), (14, 12, 11))
        bg = Image.blend(bg, dark_overlay, alpha=0.34)

        pad_scale = 0.90
        fit_w = int(target_w * pad_scale)
        fit_h = int(target_h * pad_scale)
        fg = ImageOps.contain(oriented, (fit_w, fit_h), method=Image.Resampling.LANCZOS)
        paste_x = (target_w - fg.width) // 2
        paste_y = int((target_h - fg.height) * 0.47)
        bg.paste(fg, (paste_x, paste_y))
        return bg

    return ImageOps.fit(
        oriented,
        (target_w, target_h),
        method=Image.Resampling.LANCZOS,
        centering=(float(np.clip(fx, 0.05, 0.95)), float(np.clip(fy, 0.05, 0.95))),
    )

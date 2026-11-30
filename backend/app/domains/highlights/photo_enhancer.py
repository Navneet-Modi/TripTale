"""Fast non-destructive Python photo enhancement pipeline + optional HF enhancer."""

from __future__ import annotations

import io
import logging

import httpx
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

logger = logging.getLogger(__name__)


def _hex_to_rgb(hx: str) -> tuple[int, int, int]:
    clean = hx.strip().lstrip("#")
    if len(clean) != 6:
        return (180, 140, 100)
    try:
        return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))
    except ValueError:
        return (180, 140, 100)


def enhance_photo_bytes(
    image_bytes: bytes,
    *,
    theme_tint_hex: str = "#2563EB",
    tint_strength: float = 0.06,
) -> bytes:
    """Apply auto-white-balance, exposure recovery, vibrance, sharpening & cohesive theme tint."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert("RGB")
        # Cap extreme phone dimensions slightly to keep downstream rendering crisp & fast
        if max(oriented.size) > 2600:
            oriented.thumbnail((2600, 2600), Image.Resampling.LANCZOS)

        arr = np.asarray(oriented, dtype=np.float32)

        # 1. Gentle Gray-World white-balance normalization (35% blend preserves sunsets/neon)
        channel_means = arr.reshape(-1, 3).mean(axis=0) + 1e-4
        gray_mean = float(channel_means.mean())
        gains = np.clip(gray_mean / channel_means, 0.82, 1.22)
        wb_arr = np.clip(arr * gains, 0, 255)
        arr = arr * 0.65 + wb_arr * 0.35

        # 2. Gentle exposure recovery when dark/underexposed
        luma = float((0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]).mean())
        if luma < 108.0:
            gamma = max(0.76, luma / 118.0)
            arr = 255.0 * np.power(np.clip(arr / 255.0, 0.0, 1.0), gamma)

        # 3. Micro theme color grade (soft cohesive look across all trip frames)
        strength = max(0.0, min(0.12, tint_strength))
        if strength > 0.005:
            tr, tg, tb = _hex_to_rgb(theme_tint_hex)
            tint_vec = np.array([tr, tg, tb], dtype=np.float32)
            arr = arr * (1.0 - strength) + tint_vec * strength

        enhanced = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

        # 4. Contrast (+10%), Vibrance/Color (+10%), and light unsharp mask
        enhanced = ImageEnhance.Contrast(enhanced).enhance(1.10)
        enhanced = ImageEnhance.Color(enhanced).enhance(1.10)
        enhanced = enhanced.filter(ImageFilter.UnsharpMask(radius=1.2, percent=65, threshold=3))

        out = io.BytesIO()
        enhanced.save(out, format="JPEG", quality=92, optimize=True)
        return out.getvalue()


async def maybe_upscale_with_hf(
    image_bytes: bytes,
    hf_token: str,
) -> bytes:
    """Optional Hugging Face enhancement for tiny source images; never blocks or fails."""
    if not hf_token:
        return image_bytes
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            if max(img.size) >= 900:
                return image_bytes
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://router.huggingface.co/hf-inference/models/caidas/swin2SR-classical-sr-x2-64",
                headers={"Authorization": f"Bearer {hf_token}"},
                content=image_bytes,
            )
            if resp.status_code == 200 and len(resp.content) > 4000:
                with Image.open(io.BytesIO(resp.content)) as upscaled:
                    upscaled.verify()
                return resp.content
    except Exception as exc:
        logger.debug("Optional HF upscaling skipped cleanly: %s", exc)
    return image_bytes

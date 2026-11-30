"""Local OpenCV YuNet + SFace face detection, crop generation, and cosine clustering."""

from __future__ import annotations

import asyncio
import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import cv2
import httpx
import numpy as np
from PIL import Image, ImageOps

from app.core.config import get_settings

logger = logging.getLogger(__name__)

YUNET_MODEL_NAME = "face_detection_yunet_2023mar.onnx"
SFACE_MODEL_NAME = "face_recognition_sface_2021dec.onnx"
YUNET_URL = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
SFACE_URL = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"

FACE_DETECTION_MIN_CONFIDENCE = 0.72
FACE_SIMILARITY_THRESHOLD = 0.40
FACE_CROP_SIZE = 160


@dataclass(slots=True)
class DetectedFacePayload:
    """Normalized bounding box, embedding vector, and cropped WebP avatar bytes."""

    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    confidence: float
    embedding: list[float]
    crop_webp: bytes


class FaceEngine(Protocol):
    """Pluggable face detection & embedding provider for photos."""

    async def detect_and_embed(self, image_bytes: bytes) -> list[DetectedFacePayload]:
        """Detect faces inside an image and compute L2-normalized embeddings + crops."""


class OpenCVFaceEngine:
    """OpenCV Zoo YuNet detector + SFace 128-D recognizer running locally (no API key needed)."""

    def __init__(self, models_dir: Path | None = None) -> None:
        settings = get_settings()
        self._models_dir = models_dir or (Path(settings.storage_local_dir) / "_models")
        self._download_lock = asyncio.Lock()

    async def ensure_models(self) -> tuple[Path, Path]:
        """Ensure YuNet and SFace ONNX weights are cached locally."""
        yunet_path = self._models_dir / YUNET_MODEL_NAME
        sface_path = self._models_dir / SFACE_MODEL_NAME
        if yunet_path.exists() and sface_path.exists():
            return yunet_path, sface_path

        async with self._download_lock:
            self._models_dir.mkdir(parents=True, exist_ok=True)
            async with httpx.AsyncClient(follow_redirects=True, timeout=60.0) as client:
                for path, url in ((yunet_path, YUNET_URL), (sface_path, SFACE_URL)):
                    if path.exists() and path.stat().st_size > 10_000:
                        continue
                    logger.info("Downloading OpenCV face model %s", path.name)
                    resp = await client.get(url)
                    resp.raise_for_status()
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(resp.content)
                    tmp.replace(path)
        return yunet_path, sface_path

    def _detect_sync(
        self,
        image_bytes: bytes,
        yunet_path: Path,
        sface_path: Path,
    ) -> list[DetectedFacePayload]:
        with Image.open(io.BytesIO(image_bytes)) as img:
            oriented = ImageOps.exif_transpose(img).convert("RGB")
            orig_w, orig_h = oriented.size
            if orig_w < 32 or orig_h < 32:
                return []

            max_dim = 1400
            scale = min(1.0, max_dim / max(orig_w, orig_h))
            det_w = max(32, int(round(orig_w * scale)))
            det_h = max(32, int(round(orig_h * scale)))
            resized = (
                oriented.resize((det_w, det_h), Image.Resampling.LANCZOS)
                if scale < 1.0
                else oriented
            )
            rgb_np = np.asarray(resized)
            bgr_np = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2BGR)

            detector = cv2.FaceDetectorYN.create(
                str(yunet_path),
                "",
                (det_w, det_h),
                score_threshold=FACE_DETECTION_MIN_CONFIDENCE,
                nms_threshold=0.3,
                top_k=50,
            )
            _, raw_faces = detector.detect(bgr_np)
            if raw_faces is None or len(raw_faces) == 0:
                return []

            recognizer = cv2.FaceRecognizerSF.create(str(sface_path), "")
            detected: list[DetectedFacePayload] = []

            for face_row in raw_faces:
                conf = float(face_row[-1])
                x, y, w, h = (
                    float(face_row[0]),
                    float(face_row[1]),
                    float(face_row[2]),
                    float(face_row[3]),
                )
                if w < 18 or h < 18 or conf < FACE_DETECTION_MIN_CONFIDENCE:
                    continue

                aligned = recognizer.alignCrop(bgr_np, face_row)
                feat = recognizer.feature(aligned).astype(np.float32).flatten()
                norm = float(np.linalg.norm(feat))
                if norm <= 1e-8:
                    continue
                unit_emb = (feat / norm).tolist()

                # Crop slightly padded square portrait thumbnail in original RGB coordinates
                cx = (x + w * 0.5) / det_w * orig_w
                cy = (y + h * 0.48) / det_h * orig_h
                box_side = max(w / det_w * orig_w, h / det_h * orig_h) * 1.48
                left = max(0, int(round(cx - box_side * 0.5)))
                top = max(0, int(round(cy - box_side * 0.5)))
                right = min(orig_w, int(round(cx + box_side * 0.5)))
                bottom = min(orig_h, int(round(cy + box_side * 0.5)))
                if right <= left or bottom <= top:
                    continue

                crop_img = oriented.crop((left, top, right, bottom)).resize(
                    (FACE_CROP_SIZE, FACE_CROP_SIZE),
                    Image.Resampling.LANCZOS,
                )
                crop_buf = io.BytesIO()
                crop_img.save(crop_buf, format="WEBP", quality=84)

                detected.append(
                    DetectedFacePayload(
                        bbox_x=max(0.0, min(1.0, x / det_w)),
                        bbox_y=max(0.0, min(1.0, y / det_h)),
                        bbox_w=max(0.0, min(1.0, w / det_w)),
                        bbox_h=max(0.0, min(1.0, h / det_h)),
                        confidence=round(conf, 4),
                        embedding=[round(float(v), 6) for v in unit_emb],
                        crop_webp=crop_buf.getvalue(),
                    )
                )

            return detected

    async def detect_and_embed(self, image_bytes: bytes) -> list[DetectedFacePayload]:
        """Run YuNet + SFace inference off the event loop and return normalized faces."""
        yunet_path, sface_path = await self.ensure_models()
        return await asyncio.to_thread(self._detect_sync, image_bytes, yunet_path, sface_path)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two face embedding vectors."""
    if not a or not b or len(a) != len(b):
        return -1.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na <= 1e-8 or nb <= 1e-8:
        return -1.0
    return float(np.dot(va, vb) / (na * nb))


def compute_centroid(embeddings: list[list[float]]) -> list[float]:
    """Compute the L2-normalized centroid embedding across a group of faces."""
    if not embeddings:
        return []
    mat = np.asarray(embeddings, dtype=np.float32)
    mean = np.mean(mat, axis=0)
    norm = float(np.linalg.norm(mean))
    if norm <= 1e-8:
        return embeddings[0]
    return (mean / norm).tolist()

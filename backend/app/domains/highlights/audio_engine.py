"""Music acquisition, spectral beat detection, and multi-SFX cinematic sound design (no TTS)."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

import httpx
import imageio_ffmpeg
import numpy as np

from app.core.config import Settings
from app.domains.highlights.schemas import AudioMode, MusicMood

logger = logging.getLogger(__name__)

SAMPLE_RATE = 44100

MOOD_MUSIC_QUERIES: dict[MusicMood, list[str]] = {
    "warm_acoustic": ["indie acoustic guitar instrumental", "warm folk acoustic background"],
    "upbeat_wanderlust": ["uplifting indie electronic beat", "modern summer chill pop loop"],
    "lofi_chill": ["lofi chill hip hop instrumental", "chillhop jazzy piano beat"],
    "cinematic_ambient": ["cinematic inspiring piano strings", "ambient travel film score"],
    "none": [],
}

_NOVELTY_KEYWORDS = ("funny", "cartoon", "comedy", "parody", "8-bit", "chiptune", "country", "joke")


@dataclass(slots=True)
class MixedAudioResult:
    """Mastered stereo soundtrack WAV, detected musical beat timestamps, and SFX/music labels."""

    wav_path: Path
    beat_times: list[float]
    music_source: str
    sfx_source: str | None


def _decode_audio_to_stereo(raw_bytes: bytes, target_seconds: float | None = None) -> np.ndarray:
    """Decode arbitrary MP3/WAV/OGG bytes into 44.1 kHz stereo float32 PCM in [-1, 1]."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory(prefix="triptale_aud_") as tmp_dir:
        in_path = Path(tmp_dir) / "input_audio"
        out_path = Path(tmp_dir) / "decoded.wav"
        in_path.write_bytes(raw_bytes)
        cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(in_path),
            "-ac",
            "2",
            "-ar",
            str(SAMPLE_RATE),
            "-f",
            "wav",
            str(out_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, check=False)
        if proc.returncode != 0 or not out_path.exists():
            raise RuntimeError("FFmpeg audio decode failed")
        with wave.open(str(out_path), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            channels = wf.getnchannels()
            pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
            if channels == 1:
                pcm = np.stack([pcm, pcm], axis=1)
            else:
                pcm = pcm.reshape(-1, channels)[:, :2]

    if target_seconds is not None:
        needed = max(SAMPLE_RATE, int(math.ceil(target_seconds * SAMPLE_RATE)))
        if len(pcm) < needed:
            repeats = int(math.ceil(needed / max(1, len(pcm))))
            pcm = np.tile(pcm, (repeats, 1))
        pcm = pcm[:needed]
    return pcm


def _synthesize_fallback_beat(duration_sec: float, mood: MusicMood) -> np.ndarray:
    """Rhythmic offline groove with soft pulse & warm chord pad used when offline/in tests."""
    total = max(SAMPLE_RATE, int(math.ceil(duration_sec * SAMPLE_RATE)))
    if mood == "none":
        return np.zeros((total, 2), dtype=np.float32)

    chords_map: dict[MusicMood, tuple[float, list[list[float]]]] = {
        "warm_acoustic": (
            0.55,
            [
                [261.63, 329.63, 392.00, 493.88],
                [196.00, 246.94, 293.66, 369.99],
                [220.00, 261.63, 329.63, 440.00],
                [174.61, 220.00, 261.63, 329.63],
            ],
        ),
        "upbeat_wanderlust": (
            0.46,
            [
                [293.66, 369.99, 440.00, 554.37],
                [220.00, 277.18, 329.63, 415.30],
                [246.94, 293.66, 369.99, 493.88],
                [196.00, 246.94, 293.66, 369.99],
            ],
        ),
        "lofi_chill": (
            0.65,
            [
                [174.61, 220.00, 261.63, 329.63],
                [164.81, 196.00, 246.94, 293.66],
                [146.83, 174.61, 220.00, 261.63],
                [130.81, 164.81, 196.00, 246.94],
            ],
        ),
        "cinematic_ambient": (
            0.80,
            [
                [130.81, 196.00, 261.63, 392.00],
                [146.83, 220.00, 293.66, 440.00],
                [164.81, 246.94, 329.63, 493.88],
                [174.61, 261.63, 349.23, 523.25],
            ],
        ),
    }
    step_sec, prog = chords_map[mood]
    left = np.zeros(total, dtype=np.float32)
    right = np.zeros(total, dtype=np.float32)
    for step in range(int(math.ceil(duration_sec / step_sec))):
        s0 = int(step * step_sec * SAMPLE_RATE)
        s1 = min(total, int((step + 1) * step_sec * SAMPLE_RATE))
        if s1 <= s0:
            break
        n = s1 - s0
        t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
        env = np.minimum(1.0, t / 0.03) * np.exp(-2.6 * t / step_sec)
        freqs = prog[step % len(prog)]
        tone = np.zeros(n, dtype=np.float32)
        for idx, f in enumerate(freqs):
            tone += (0.14 / (idx + 1)) * np.sin(2.0 * math.pi * f * t)
        # Subtle warm low-end pulse on every downbeat
        if step % 2 == 0:
            kick_len = min(n, int(0.11 * SAMPLE_RATE))
            kt = np.arange(kick_len, dtype=np.float32) / SAMPLE_RATE
            kick_env = np.exp(-28.0 * kt)
            kick_wave = np.sin(2.0 * math.pi * (95.0 * np.exp(-9.0 * kt)) * kt)
            tone[:kick_len] += 0.25 * kick_wave * kick_env
        left[s0:s1] += tone * env
        right[s0:s1] += tone * env * 0.94
    return np.clip(np.stack([left, right], axis=1), -0.85, 0.85)


def detect_music_beats(audio: np.ndarray, duration_sec: float) -> list[float]:
    """Detect rhythmic downbeat and transient timestamps via spectral-flux peaks."""
    if len(audio) < SAMPLE_RATE:
        return [round(t, 2) for t in np.arange(0.65, duration_sec - 0.3, 1.35)]

    mono = audio.mean(axis=1)
    hop = 512
    usable = (len(mono) // hop) * hop
    if usable < hop * 10:
        return [round(t, 2) for t in np.arange(0.65, duration_sec - 0.3, 1.35)]

    frames = mono[:usable].reshape(-1, hop)
    energy = np.sqrt(np.mean(frames**2, axis=1) + 1e-8)
    flux = np.maximum(0.0, np.diff(energy, prepend=energy[0]))
    threshold = float(np.mean(flux) + 0.95 * np.std(flux))
    min_gap = int(0.65 * SAMPLE_RATE / hop)

    beats: list[float] = []
    last_idx = -min_gap
    for i, val in enumerate(flux):
        t = i * hop / SAMPLE_RATE
        if t < 0.45 or t > duration_sec - 0.45:
            continue
        if val >= threshold and (i - last_idx) >= min_gap:
            beats.append(round(t, 2))
            last_idx = i

    if len(beats) < 3:
        beats = [round(t, 2) for t in np.arange(0.7, max(1.2, duration_sec - 0.4), 1.3)]
    return beats


async def _fetch_freesound_clip(
    client: httpx.AsyncClient,
    api_key: str,
    queries: list[str],
    cache_dir: Path,
    *,
    min_sec: float,
    max_sec: float,
) -> tuple[bytes, str] | None:
    """Search Freesound HQ previews and cache downloaded MP3 locally."""
    for query in queries:
        key = hashlib.sha256(f"fs:{query}:{min_sec}:{max_sec}".encode()).hexdigest()[:16]
        cached_mp3 = cache_dir / f"{key}.mp3"
        cached_meta = cache_dir / f"{key}.txt"
        if cached_mp3.exists() and cached_mp3.stat().st_size > 4000:
            label = cached_meta.read_text() if cached_meta.exists() else f"Freesound ({query})"
            return cached_mp3.read_bytes(), label

        try:
            resp = await client.get(
                "https://freesound.org/apiv2/search/text/",
                params={
                    "query": query,
                    "filter": f"duration:[{min_sec:.1f} TO {max_sec:.1f}]",
                    "sort": "downloads_desc",
                    "token": api_key,
                    "fields": "id,name,duration,previews",
                    "page_size": 8,
                },
            )
            if resp.status_code != 200:
                continue
            for item in resp.json().get("results", []):
                name_l = str(item.get("name", "")).lower()
                if min_sec >= 10.0 and any(bad in name_l for bad in _NOVELTY_KEYWORDS):
                    continue
                previews = item.get("previews") or {}
                mp3_url = previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3")
                if not mp3_url:
                    continue
                dl = await client.get(mp3_url, follow_redirects=True)
                if dl.status_code == 200 and len(dl.content) > 4000:
                    label = f"Freesound · {item.get('name', query)[:46]}"
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    cached_mp3.write_bytes(dl.content)
                    cached_meta.write_text(label)
                    return dl.content, label
        except Exception as exc:
            logger.debug("Freesound query %s failed: %s", query, exc)
    return None


async def _fetch_jamendo_track(
    client: httpx.AsyncClient,
    client_id: str,
    queries: list[str],
    cache_dir: Path,
) -> tuple[bytes, str] | None:
    """Fetch royalty-free instrumental tracks from Jamendo API matched to mood."""
    for query in queries:
        key = hashlib.sha256(f"jam:{query}".encode()).hexdigest()[:16]
        cached_mp3 = cache_dir / f"{key}.mp3"
        cached_meta = cache_dir / f"{key}.txt"
        if cached_mp3.exists() and cached_mp3.stat().st_size > 16000:
            label = cached_meta.read_text() if cached_meta.exists() else "Jamendo Track"
            return cached_mp3.read_bytes(), label
        try:
            tag = " ".join(query.split()[:2])
            resp = await client.get(
                "https://api.jamendo.com/v3.0/tracks/",
                params={
                    "client_id": client_id,
                    "format": "json",
                    "limit": 6,
                    "search": tag,
                    "vocalinstrumental": "instrumental",
                    "order": "popularity_total",
                },
            )
            if resp.status_code != 200:
                continue
            for track in resp.json().get("results", []):
                url = track.get("audio")
                if not url:
                    continue
                dl = await client.get(url, follow_redirects=True)
                if dl.status_code == 200 and len(dl.content) > 16000:
                    label = f"Jamendo · {track.get('name', 'Track')[:46]}"
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    cached_mp3.write_bytes(dl.content)
                    cached_meta.write_text(label)
                    return dl.content, label
        except Exception as exc:
            logger.debug("Jamendo fetch (%s) failed: %s", query, exc)
    return None


async def _fetch_elevenlabs_sfx(
    client: httpx.AsyncClient,
    api_key: str,
    prompt_text: str,
    duration_sec: float,
    cache_dir: Path,
) -> tuple[bytes, str] | None:
    """Optional ElevenLabs Sound Effects API (strictly SFX generation, zero TTS/voice)."""
    key = hashlib.sha256(f"el_sfx:{prompt_text}:{duration_sec:.1f}".encode()).hexdigest()[:16]
    cached_mp3 = cache_dir / f"{key}.mp3"
    if cached_mp3.exists() and cached_mp3.stat().st_size > 2000:
        return cached_mp3.read_bytes(), f"ElevenLabs SFX · {prompt_text[:34]}"
    try:
        resp = await client.post(
            "https://api.elevenlabs.io/v1/sound-generation",
            headers={"xi-api-key": api_key, "Content-Type": "application/json"},
            json={
                "text": prompt_text,
                "duration_seconds": max(0.5, min(4.0, duration_sec)),
                "prompt_influence": 0.45,
            },
            timeout=15.0,
        )
        if resp.status_code == 200 and len(resp.content) > 2000:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cached_mp3.write_bytes(resp.content)
            return resp.content, f"ElevenLabs SFX · {prompt_text[:34]}"
    except Exception as exc:
        logger.debug("ElevenLabs SFX skipped: %s", exc)
    return None


def _synthesize_whoosh_sfx(duration_sec: float = 0.36) -> np.ndarray:
    """Clean procedural swooshing transition transient when remote SFX isn't fetched."""
    n = max(1, int(duration_sec * SAMPLE_RATE))
    rng = np.random.default_rng(7)
    noise = rng.normal(0.0, 1.0, n).astype(np.float32)
    # Moving-average low-pass sweep for smooth air whoosh
    win = np.ones(48, dtype=np.float32) / 48.0
    filtered = np.convolve(noise, win, mode="same")
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)
    env = np.maximum(0.0, np.sin(math.pi * t)) ** 1.8
    out = filtered * env * 0.38
    return np.stack([out, out * 0.94], axis=1)


async def prepare_music_track(
    *,
    settings: Settings,
    mood: MusicMood,
    music_query: str | None,
    duration_sec: float,
) -> tuple[np.ndarray, list[float], str]:
    """Fetch & decode real music track first so cut timing can align cleanly to its beats."""
    total_samples = max(SAMPLE_RATE, int(math.ceil(duration_sec * SAMPLE_RATE)))
    if mood == "none":
        music = np.zeros((total_samples, 2), dtype=np.float32)
        return music, detect_music_beats(music, duration_sec), "Silent"

    if settings.app_env == "test":
        music = _synthesize_fallback_beat(duration_sec, mood)
        return music, detect_music_beats(music, duration_sec), f"Studio Groove ({mood})"

    cache_dir = Path(settings.storage_local_dir) / "_audio_cache"
    queries = ([music_query] if music_query else []) + list(MOOD_MUSIC_QUERIES[mood])
    fetched: tuple[bytes, str] | None = None

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        # Primary Music: Jamendo royalty-free instrumental tracks matched to trip mood
        if settings.jamendo_client_id and queries:
            fetched = await _fetch_jamendo_track(
                client, settings.jamendo_client_id, queries, cache_dir
            )
        # Fallback Music: Freesound ambient/instrumental loops
        if fetched is None and settings.freesound_api_key:
            fetched = await _fetch_freesound_clip(
                client,
                settings.freesound_api_key,
                queries,
                cache_dir,
                min_sec=15.0,
                max_sec=180.0,
            )

    if fetched is not None:
        raw_bytes, label = fetched
        music = await asyncio.to_thread(_decode_audio_to_stereo, raw_bytes, duration_sec)
    else:
        music = _synthesize_fallback_beat(duration_sec, mood)
        label = f"Warm Beat ({mood})"

    peak = float(np.max(np.abs(music))) if len(music) else 1.0
    if peak > 1e-4:
        music = music * (0.78 / peak)
    beats = await asyncio.to_thread(detect_music_beats, music, duration_sec)
    return music, beats, label


async def finalize_music_sfx_mix(
    *,
    settings: Settings,
    music: np.ndarray,
    music_source: str,
    beat_times: list[float],
    cut_times: list[float],
    audio_mode: AudioMode,
    duration_sec: float,
    out_wav_path: Path,
) -> MixedAudioResult:
    """Layer transition whooshes/shutter hits directly onto cut frames + master WAV cleanly."""
    total_samples = len(music)
    cache_dir = Path(settings.storage_local_dir) / "_audio_cache"

    if audio_mode == "sfx_only":
        bed = np.zeros_like(music)
        final_music_label = "SFX Only"
    else:
        bed = music.copy()
        final_music_label = music_source

    sfx_source: str | None = None
    if audio_mode in ("music_and_sfx", "sfx_only") and cut_times:
        whoosh_pcm: np.ndarray | None = None
        shutter_pcm: np.ndarray | None = None
        ambient_pcm: np.ndarray | None = None

        if settings.app_env != "test":
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                if settings.freesound_api_key:
                    w_res = await _fetch_freesound_clip(
                        client,
                        settings.freesound_api_key,
                        ["whoosh swoosh transition", "cinematic transition whoosh"],
                        cache_dir,
                        min_sec=0.15,
                        max_sec=1.6,
                    )
                    s_res = await _fetch_freesound_clip(
                        client,
                        settings.freesound_api_key,
                        ["camera shutter click single", "film camera shutter"],
                        cache_dir,
                        min_sec=0.08,
                        max_sec=1.2,
                    )
                    a_res = await _fetch_freesound_clip(
                        client,
                        settings.freesound_api_key,
                        ["morning street breeze ambience", "soft nature wind waves ambience"],
                        cache_dir,
                        min_sec=1.5,
                        max_sec=8.0,
                    )
                else:
                    w_res = s_res = a_res = None

                # Optional ElevenLabs Sound Effects API fallback (strictly non-vocal SFX)
                if w_res is None and settings.elevenlabs_api_key:
                    w_res = await _fetch_elevenlabs_sfx(
                        client,
                        settings.elevenlabs_api_key,
                        "Subtle soft cinematic air whoosh transition",
                        0.6,
                        cache_dir,
                    )
                if s_res is None and settings.elevenlabs_api_key:
                    s_res = await _fetch_elevenlabs_sfx(
                        client,
                        settings.elevenlabs_api_key,
                        "Crisp mechanical 35mm camera shutter click",
                        0.5,
                        cache_dir,
                    )

            if w_res is not None:
                try:
                    whoosh_pcm = await asyncio.to_thread(_decode_audio_to_stereo, w_res[0], 0.55)
                    sfx_source = w_res[1]
                except Exception:
                    whoosh_pcm = None
            if s_res is not None:
                try:
                    shutter_pcm = await asyncio.to_thread(_decode_audio_to_stereo, s_res[0], 0.35)
                    sfx_source = sfx_source or s_res[1]
                except Exception:
                    shutter_pcm = None
            if a_res is not None:
                try:
                    ambient_pcm = await asyncio.to_thread(_decode_audio_to_stereo, a_res[0], 1.8)
                except Exception:
                    ambient_pcm = None

        if whoosh_pcm is None:
            whoosh_pcm = _synthesize_whoosh_sfx(0.36)
            sfx_source = sfx_source or "Layered Cut Whoosh SFX"

        # Mix subtle 1.8s ambient opener bed under the opening card
        if ambient_pcm is not None and len(ambient_pcm) > 100:
            amb_peak = float(np.max(np.abs(ambient_pcm))) or 1.0
            amb_n = min(total_samples, len(ambient_pcm))
            amb_env = np.linspace(1.0, 0.0, amb_n, dtype=np.float32)[:, None]
            bed[:amb_n] += (ambient_pcm[:amb_n] * (0.14 / amb_peak)) * amb_env

        w_peak = float(np.max(np.abs(whoosh_pcm))) or 1.0
        whoosh_gain = 0.42 if audio_mode == "sfx_only" else 0.25
        whoosh_pcm = whoosh_pcm * (whoosh_gain / w_peak)

        # -4 dB linear attenuation (~0.631) on background music during SFX peaks
        for idx, cut_t in enumerate(cut_times):
            clip_pcm = whoosh_pcm
            if shutter_pcm is not None and idx % 3 == 1:
                sp = float(np.max(np.abs(shutter_pcm))) or 1.0
                clip_pcm = shutter_pcm * ((0.35 if audio_mode == "sfx_only" else 0.22) / sp)
            offset = max(0, int((cut_t - 0.14) * SAMPLE_RATE))
            end = min(total_samples, offset + len(clip_pcm))
            if end > offset:
                seg_n = end - offset
                duck = (
                    1.0 - 0.37 * np.sin(np.linspace(0.0, math.pi, seg_n, dtype=np.float32))[:, None]
                )
                bed[offset:end] = bed[offset:end] * duck + clip_pcm[:seg_n]

    fade_in_n = min(total_samples // 6, int(1.0 * SAMPLE_RATE))
    fade_out_n = min(total_samples // 4, int(2.0 * SAMPLE_RATE))
    if fade_in_n > 10:
        bed[:fade_in_n] *= np.linspace(0.0, 1.0, fade_in_n, dtype=np.float32)[:, None]
    if fade_out_n > 10:
        bed[-fade_out_n:] *= np.linspace(1.0, 0.0, fade_out_n, dtype=np.float32)[:, None]

    bed = np.nan_to_num(bed, nan=0.0, posinf=0.96, neginf=-0.96)
    bed = np.clip(bed, -0.96, 0.96)
    int16_pcm = (bed * 32767.0).astype(np.int16)

    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = out_wav_path.with_suffix(".raw.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(int16_pcm.tobytes())

    # FFmpeg EBU R128 loudness normalization (loudnorm) when active music/sfx exists
    if audio_mode != "sfx_only" and float(np.max(np.abs(bed))) > 0.02:
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        proc = await asyncio.to_thread(
            subprocess.run,
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(raw_wav),
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ac",
                "2",
                "-ar",
                str(SAMPLE_RATE),
                str(out_wav_path),
            ],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0 and out_wav_path.exists() and out_wav_path.stat().st_size > 1000:
            raw_wav.unlink(missing_ok=True)
        else:
            raw_wav.replace(out_wav_path)
    else:
        raw_wav.replace(out_wav_path)

    _ = duration_sec
    return MixedAudioResult(
        wav_path=out_wav_path,
        beat_times=beat_times,
        music_source=final_music_label,
        sfx_source=sfx_source,
    )

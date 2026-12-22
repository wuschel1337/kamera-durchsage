"""Text über eine Sprachausgabe von Home Assistant in einen Clip für die Kamera umwandeln."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

API = "http://supervisor/core/api"
CACHE = Path("/data/cache")
CACHE_FILES = 50
MAX_TEXT = 300  # Zeichen
MAX_SECONDS = 40
CLOUD = "tts.home_assistant_cloud"


def request(path: str, data: dict | None = None, timeout: int = 40) -> bytes:
    call = urllib.request.Request(
        API + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Authorization": f"Bearer {os.environ['SUPERVISOR_TOKEN']}",
                 "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(call, timeout=timeout) as reply:
            return reply.read()
    except urllib.error.HTTPError as error:
        detail = error.read()[:200].decode("utf-8", "replace")
        raise RuntimeError(f"Sprachausgabe: HTTP {error.code} {detail}") from error


def find_engine() -> str:
    names = sorted(s["entity_id"] for s in json.loads(request("/states"))
                   if s["entity_id"].startswith("tts."))
    if not names:
        raise RuntimeError("In Home Assistant ist keine Sprachausgabe (tts) eingerichtet")
    return CLOUD if CLOUD in names else names[0]


def fetch_speech(text: str, engine: str, language: str, voice: str) -> bytes:
    data: dict = {"engine_id": engine or find_engine(), "message": text}
    if language:
        data["language"] = language
    if voice:
        data["options"] = {"voice": voice}
    path = json.loads(request("/tts_get_url", data))["path"]
    return request(path.removeprefix("/api"))


def encode(audio: bytes, filters: str) -> bytes:
    """AAC-LC, 16 kHz, mono, 32 kbit/s, so wie es die Kamera erwartet."""
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-t", str(MAX_SECONDS),
         "-af", filters,
         "-ar", "16000", "-ac", "1", "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "32k",
         "-f", "adts", "pipe:1"],
        input=audio, capture_output=True, timeout=60, check=False,
    )
    if result.returncode or not result.stdout:
        raise RuntimeError("Ton umwandeln: " + result.stderr.decode("utf-8", "replace")[-200:])
    return result.stdout


def to_clip(audio: bytes) -> bytes:
    """Sprache auf gleichmäßige, gut hörbare Lautstärke bringen."""
    return encode(audio, "highpass=f=150,loudnorm=I=-14:TP=-1.5:LRA=7,adelay=250:all=1,apad=pad_dur=0.2")


def scale(data: bytes, percent: int) -> bytes:
    """Clip leiser machen. Quadratisch, damit 50 % auch etwa halb so laut klingt."""
    if percent >= 100:
        return data
    return encode(data, f"volume={(percent / 100) ** 2:.4f}")


def to_mp3(data: bytes) -> bytes:
    """Clip zum Anhören am Handy oder PC, klingt wie an der Kamera."""
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3", "pipe:1"],
        input=data, capture_output=True, timeout=60, check=False,
    )
    if result.returncode or not result.stdout:
        raise RuntimeError("Vorschau umwandeln: " + result.stderr.decode("utf-8", "replace")[-200:])
    return result.stdout


def clip(text: str, engine: str = "", language: str = "", voice: str = "", style: str = "") -> bytes:
    """Fertiger Clip. Einmal erzeugte Texte liegen im Zwischenspeicher und starten sofort."""
    key = hashlib.sha256(json.dumps([1, text, engine, language, voice] + ([style] if style else [])).encode()).hexdigest()[:32]
    file = CACHE / f"{key}.aac"
    if file.exists():
        file.touch()
        return file.read_bytes()
    data = to_clip(fetch_speech(f"{style} {text}" if style else text, engine, language, voice))
    CACHE.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(".part")
    part.write_bytes(data)
    part.replace(file)
    for old in sorted(CACHE.glob("*.aac"), key=lambda f: f.stat().st_mtime)[:-CACHE_FILES]:
        old.unlink(missing_ok=True)
    return data

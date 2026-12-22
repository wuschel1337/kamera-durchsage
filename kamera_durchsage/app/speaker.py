"""Ton über den Lautsprecher der Kamera ausgeben (lokal, Port 8000)."""
from __future__ import annotations

import io
import time

from pyezvizapi import HcNetSdkLanEndpoint, HcNetSdkPurePythonClient
from pyezvizapi.streaming.local.hcnetsdk.talk import iter_hcnetsdk_talk_aac_frames

FRAME_SECONDS = 0.064  # 1024 Samples bei 16 kHz
TIMEOUT = 8.0


def play(host: str, serial: str, code: str, clip: bytes, port: int = 8000) -> int | None:
    """Spielt einen AAC-Clip (16 kHz, mono, 32 kbit/s) ab.

    Meldet sich genau einmal an und wirft bei jedem Problem eine Ausnahme.
    Rückgabe: eingestellte Lautstärke der Kamera, falls lesbar.
    """
    frames = list(iter_hcnetsdk_talk_aac_frames(io.BytesIO(clip)))
    client = HcNetSdkPurePythonClient(
        HcNetSdkLanEndpoint(serial=serial, host=host, command_port=port), code
    )
    duration = len(frames) * FRAME_SECONDS
    with client.open_talk(timeout=TIMEOUT, duration_seconds=duration + 15) as talk:
        due = time.monotonic()
        for frame in frames:
            talk.send_audio(frame)
            due += FRAME_SECONDS
            time.sleep(max(0.0, due - time.monotonic()))
        time.sleep(0.6)  # letzte Töne ausspielen lassen, bevor der Kanal schließt
    try:
        return client.audioout_volume().volume
    except Exception:  # nur eine Zusatzinfo, der Ton ist schon raus
        return None

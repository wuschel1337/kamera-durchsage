"""Ton über den Lautsprecher der Kamera ausgeben (lokal, Port 8000)."""
from __future__ import annotations

import io
import time
from collections.abc import Callable

from pyezvizapi import HcNetSdkLanEndpoint, HcNetSdkPurePythonClient
from pyezvizapi.streaming.local.hcnetsdk.protocol_types.framing import (
    HcNetSdkCommandPortControlTemplate,
)
from pyezvizapi.streaming.local.hcnetsdk.talk import (
    HcNetSdkTalkSession,
    iter_hcnetsdk_talk_aac_frames,
)

FRAME_SECONDS = 0.064  # 1024 Samples bei 16 kHz
TIMEOUT = 8.0
START_TALK = 0x111030
VARIANT_PAUSE = 4  # Sekunden zwischen zwei Versuchen der Diagnose


class VariantSession(HcNetSdkTalkSession):
    """Sprechkanal mit vorgegebenem Aufbau der Startanfrage (nur für die Diagnose)."""

    start_tail: bytes = b""

    def _command(self, client, session, request, local_ip, deadline, operation):  # type: ignore[override]
        if request.command_id == START_TALK:
            request = HcNetSdkCommandPortControlTemplate(START_TALK, body_tail=self.start_tail)
        return HcNetSdkTalkSession._command(client, session, request, local_ip, deadline, operation)


def seconds(clip: bytes) -> float:
    """Länge eines Clips."""
    return len(list(iter_hcnetsdk_talk_aac_frames(io.BytesIO(clip)))) * FRAME_SECONDS


def connect(host: str, serial: str, code: str, port: int) -> HcNetSdkPurePythonClient:
    return HcNetSdkPurePythonClient(
        HcNetSdkLanEndpoint(serial=serial, host=host, command_port=port), code
    )


def send(talk: HcNetSdkTalkSession, frames: list[bytes]) -> None:
    due = time.monotonic()
    for frame in frames:
        talk.send_audio(frame)
        due += FRAME_SECONDS
        time.sleep(max(0.0, due - time.monotonic()))
    time.sleep(0.6)  # letzte Töne ausspielen lassen, bevor der Kanal schließt


def play(host: str, serial: str, code: str, clip: bytes, port: int = 8000) -> int | None:
    """Spielt einen AAC-Clip (16 kHz, mono, 32 kbit/s) ab.

    Meldet sich genau einmal an und wirft bei jedem Problem eine Ausnahme.
    Rückgabe: eingestellte Lautstärke der Kamera, falls lesbar.
    """
    frames = list(iter_hcnetsdk_talk_aac_frames(io.BytesIO(clip)))
    client = connect(host, serial, code, port)
    with client.open_talk(timeout=TIMEOUT, duration_seconds=len(frames) * FRAME_SECONDS + 15) as talk:
        send(talk, frames)
    try:
        return client.audioout_volume().volume
    except Exception:  # nur eine Zusatzinfo, der Ton ist schon raus
        return None


def diagnose(host: str, serial: str, code: str, clip: bytes, port: int,
             log: Callable[[str], None]) -> str | None:
    """Liest Ton-Einstellungen (ändert nichts) und probiert Arten, den Kanal zu öffnen.

    Rückgabe: Name der ersten Variante, die funktioniert hat.
    """
    client = connect(host, serial, code, port)
    reads = {
        "Lautsprecher": client.audioout_volume,
        "Mikrofon": client.audio_input_param,
        "Tonformate": client.audio_video_compress_info,
        "Dienste": client.ipc_capabilities,
    }
    for name, read in reads.items():
        try:
            log(f"{name}: {str(read())[:600]}")
        except Exception as error:
            log(f"{name}: nicht lesbar ({type(error).__name__}: {error})")

    frames = list(iter_hcnetsdk_talk_aac_frames(io.BytesIO(clip)))
    variants = {
        "kurz, Kanal 1": bytes(4),
        "lang, Kanal 1": bytes(64),
        "kurz, Kanal 2": (1).to_bytes(4, "big"),
        "lang, Kanal 2": (1).to_bytes(4, "big") + bytes(60),
    }
    for name, tail in variants.items():
        talk = client.open_talk(timeout=TIMEOUT, duration_seconds=len(frames) * FRAME_SECONDS + 15)
        talk.__class__ = type("Variant", (VariantSession,), {"start_tail": tail})
        try:
            with talk:
                send(talk, frames)
        except Exception as error:
            log(f"Variante {name}: {type(error).__name__}: {error}")
            time.sleep(VARIANT_PAUSE)
            continue
        log(f"Variante {name}: Ton gesendet")
        return name
    return None

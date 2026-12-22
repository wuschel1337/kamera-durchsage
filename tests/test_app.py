import sys
from pathlib import Path

import pytest

APP = Path(__file__).parents[1] / "kamera_durchsage" / "app"
sys.path.insert(0, str(APP))

import main  # noqa: E402
import speaker  # noqa: E402
from pyezvizapi.streaming.local.hcnetsdk.talk import HcNetSdkTalkSession  # noqa: E402

CLIP = (APP / "gong.aac").read_bytes()
OPTIONS = {"host": "192.0.2.10", "serial": "ab1234567", "code": "GEHEIM"}


@pytest.fixture
def log():
    return []


def announcer(log, options=OPTIONS, clock=lambda: 0.0):
    return main.Announcer(options, CLIP, lambda state, details: log.append((state, details)), clock)


def test_missing_setup_never_contacts_camera(log, monkeypatch):
    monkeypatch.setattr(speaker, "play", lambda *a: pytest.fail("Kamera angesprochen"))
    announcer(log, {"host": "192.0.2.10"}).run("gong")
    assert log == [("Einrichtung fehlt", {"fehlt": "Seriennummer, Prüfcode"})]


def test_success(log, monkeypatch):
    seen = []
    monkeypatch.setattr(speaker, "play", lambda *a: seen.append(a) or 80)
    announcer(log).run("gong")
    assert seen == [("192.0.2.10", "AB1234567", "GEHEIM", CLIP, 8000)]
    assert [s for s, _ in log] == ["Spielt ab", "Abgespielt"]
    assert log[-1][1]["lautstaerke"] == 80


def test_error_hides_code_and_pauses(log, monkeypatch):
    calls = []

    def refuse(*_):
        calls.append(1)
        raise RuntimeError("refused GEHEIM")

    now = [0.0]
    monkeypatch.setattr(speaker, "play", refuse)
    a = announcer(log, clock=lambda: now[0])
    a.run("gong")
    assert log[-1] == ("Fehler", {"fehler": "RuntimeError: refused ***"})
    now[0] = 30
    a.run("gong")
    assert log[-1][0] == "Pause nach Fehler" and len(calls) == 1
    now[0] = 61
    a.run("gong")
    assert len(calls) == 2


def test_clip_is_sent_completely(monkeypatch):
    sent = []
    monkeypatch.setattr(HcNetSdkTalkSession, "__enter__", lambda self: self)
    monkeypatch.setattr(HcNetSdkTalkSession, "send_audio", lambda self, frame: sent.append(frame))
    monkeypatch.setattr(speaker.time, "sleep", lambda _: None)
    monkeypatch.setattr(speaker.HcNetSdkPurePythonClient, "audioout_volume",
                        lambda self: (_ for _ in ()).throw(OSError()))
    assert speaker.play("192.0.2.10", "AB1234567", "x", CLIP) is None
    assert b"".join(sent) == CLIP


def test_diagnose_tries_variants_until_one_works(log, monkeypatch):
    tails, texts = [], []

    def enter(self):
        tails.append(self.start_tail)
        if len(tails) < 3:
            raise RuntimeError("start refused")
        return self

    monkeypatch.setattr(HcNetSdkTalkSession, "__enter__", enter)
    monkeypatch.setattr(HcNetSdkTalkSession, "send_audio", lambda self, frame: None)
    monkeypatch.setattr(speaker.time, "sleep", lambda _: None)
    for name in ("audioout_volume", "audio_input_param", "audio_video_compress_info", "ipc_capabilities"):
        monkeypatch.setattr(speaker.HcNetSdkPurePythonClient, name,
                            lambda self: (_ for _ in ()).throw(OSError("x")))
    found = speaker.diagnose("192.0.2.10", "AB1234567", "x", CLIP, 8000, texts.append)
    assert found == "kurz, Kanal 2"
    assert tails == [bytes(4), bytes(64), b"\0\0\0\1"]


def test_start_request_is_replaced(monkeypatch):
    seen = []
    monkeypatch.setattr(HcNetSdkTalkSession, "_command", staticmethod(lambda *a: seen.append(a[2])))
    talk = speaker.connect("192.0.2.10", "AB1234567", "x", 8000).open_talk()
    talk.__class__ = type("V", (speaker.VariantSession,), {"start_tail": b"1234"})
    make = speaker.HcNetSdkCommandPortControlTemplate
    talk._command(None, None, make(speaker.START_TALK, body_tail=b""), "", 0, "start")
    talk._command(None, None, make(0x110044, body_tail=b"q"), "", 0, "query")
    assert [r.body_tail for r in seen] == [b"1234", b"q"]

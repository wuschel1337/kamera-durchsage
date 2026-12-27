import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

APP = Path(__file__).parents[1] / "kamera_durchsage" / "app"
sys.path.insert(0, str(APP))

import main  # noqa: E402
import speaker  # noqa: E402
import voice  # noqa: E402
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
    announcer(log, {"host": "192.0.2.10"}).run({"job": "gong"})
    assert log == [("Einrichtung fehlt", {"fehlt": "Seriennummer, Prüfcode"})]


def test_success(log, monkeypatch):
    seen = []
    monkeypatch.setattr(speaker, "play", lambda *a: seen.append(a) or 80)
    announcer(log).run({"job": "gong"})
    assert seen == [("192.0.2.10", "AB1234567", "GEHEIM", CLIP, 8000)]
    assert [s for s, _ in log] == ["Spielt ab", "Abgespielt"]
    assert log[-1][1]["lautstaerke"] == 100 and log[-1][1]["lautstaerke_kamera"] == 80


def test_error_hides_code_and_pauses(log, monkeypatch):
    calls = []

    def refuse(*_):
        calls.append(1)
        raise RuntimeError("refused GEHEIM")

    now = [0.0]
    monkeypatch.setattr(speaker, "play", refuse)
    a = announcer(log, clock=lambda: now[0])
    a.run({"job": "gong"})
    assert log[-1] == ("Fehler", {"fehler": "RuntimeError: refused ***"})
    now[0] = 30
    a.run({"job": "gong"})
    assert log[-1][0] == "Pause nach Fehler" and len(calls) == 1
    now[0] = 61
    a.run({"job": "gong"})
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


def test_parse():
    assert main.parse("gong") == {"job": "gong"}
    for bad in ("", "x", "[]", "1", '{"text": " "}', '{"text": 5}'):
        assert main.parse(bad) is None
    assert main.parse('{"text": " Hallo\\n Test ", "voice": "A", "gong": true}') == {
        "job": "text", "text": "Hallo Test", "gong": True, "voice": "A"}
    assert len(main.parse(json.dumps({"text": "a" * 900}))["text"]) == 300


def test_text_with_gong_and_voice(log, monkeypatch):
    asked, sent = [], []
    monkeypatch.setattr(voice, "clip", lambda text, **kw: asked.append((text, kw)) or b"TON")
    monkeypatch.setattr(speaker, "play", lambda *a: sent.append(a[3]))
    a = announcer(log, {**OPTIONS, "tts_voice": "Standard", "tts_language": "de-DE"})
    a.run({"job": "text", "text": "Hallo", "gong": True, "voice": "B"})
    a.run({"job": "text", "text": "Hallo", "gong": False})
    assert asked[0] == ("Hallo", {"engine": "", "language": "de-DE", "voice": "B"})
    assert asked[1][1]["voice"] == "Standard"
    assert sent == [CLIP + b"TON", b"TON"]


def test_speech_error_does_not_block_camera(log, monkeypatch):
    def broken(*_, **__):
        raise RuntimeError("keine Stimme")

    monkeypatch.setattr(voice, "clip", broken)
    monkeypatch.setattr(speaker, "play", lambda *a: 50)
    a = announcer(log)
    a.run({"job": "text", "text": "Hallo", "gong": False})
    assert log[-1][0] == "Fehler"
    a.run({"job": "gong"})
    assert log[-1][0] == "Abgespielt"


def test_clip_format_and_cache(monkeypatch, tmp_path):
    calls = []
    wav = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=400:duration=2",
                          "-f", "wav", "pipe:1"], capture_output=True, check=True).stdout

    def fake(path, data=None, timeout=0):
        calls.append((path, data))
        return b'{"path": "/api/tts_proxy/x.mp3"}' if path == "/tts_get_url" else wav

    monkeypatch.setattr(voice, "request", fake)
    monkeypatch.setattr(voice, "CACHE", tmp_path / "cache")
    first = voice.clip("Hallo", engine="tts.x", voice="A")
    assert voice.clip("Hallo", engine="tts.x", voice="A") == first
    assert [c[0] for c in calls] == ["/tts_get_url", "/tts_proxy/x.mp3"]
    assert calls[0][1] == {"engine_id": "tts.x", "message": "Hallo", "options": {"voice": "A"}}
    frames = list(speaker.iter_hcnetsdk_talk_aac_frames(io.BytesIO(CLIP + first)))
    assert b"".join(frames) == CLIP + first
    assert 2.2 < (len(frames) * 0.064 - 3.4) < 3.0


def level(clip):
    out = subprocess.run(["ffmpeg", "-i", "pipe:0", "-af", "volumedetect", "-f", "null", "-"],
                         input=clip, capture_output=True, check=True).stderr.decode()
    return float(out.split("mean_volume:")[1].split()[0])


def test_volume(log, monkeypatch, tmp_path):
    assert [main.parse_volume(v) for v in ("50", "50.0", "5", "101", "x", "nan", "inf")] == [
        50, 50, None, None, None, None, None]
    assert main.load_volume(tmp_path / "fehlt") == 100
    assert voice.scale(CLIP, 100) is CLIP
    quiet = voice.scale(CLIP, 50)
    assert 10.5 < level(CLIP) - level(quiet) < 13.5
    assert b"".join(speaker.iter_hcnetsdk_talk_aac_frames(io.BytesIO(quiet))) == quiet
    sent = []
    monkeypatch.setattr(speaker, "play", lambda *a: sent.append(a[3]))
    a = announcer(log)
    a.volume = 50
    a.run({"job": "gong"})
    monkeypatch.setattr(voice, "scale", lambda *_: (_ for _ in ()).throw(RuntimeError("x")))
    a.run({"job": "gong"})
    assert sent == [quiet, CLIP] and log[-1][0] == "Abgespielt"


def test_selftest_is_silent_and_separate(log, monkeypatch):
    sent, tests = [], []
    monkeypatch.setattr(voice, "fetch_speech", lambda *a, **k: CLIP)
    monkeypatch.setattr(speaker, "play", lambda *a: sent.append(a[3]))
    a = main.Announcer(OPTIONS, CLIP, lambda s, d: log.append(s), lambda: 0.0, lambda s, d: tests.append((s, d)))
    a.run(main.parse("selbsttest"))
    assert log == [] and tests[0][0] == "ok" and "zeitpunkt" in tests[0][1]
    assert level(sent[0]) < -80

    monkeypatch.setattr(speaker, "play", lambda *a: (_ for _ in ()).throw(RuntimeError("zu GEHEIM")))
    a.run({"job": "selbsttest"})
    assert tests[1][0] == "fehler" and tests[1][1]["fehler"] == "Kamera: RuntimeError: zu ***"
    a.run({"job": "selbsttest"})
    assert len(tests) == 2

    monkeypatch.setattr(voice, "fetch_speech", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("weg")))
    b = main.Announcer(OPTIONS, CLIP, lambda s, d: None, lambda: 0.0, lambda s, d: tests.append((s, d)))
    b.run({"job": "selbsttest"})
    assert tests[2][1]["fehler"].startswith("Sprachausgabe") and b.blocked_until == 0


def test_style_intro_fallback_and_preview(log, monkeypatch, tmp_path):
    asked, results = [], []

    def speech(text, engine, language, voice):
        asked.append((text, engine, voice))
        if engine == "tts.kaputt":
            raise RuntimeError("weg")
        return CLIP

    monkeypatch.setattr(voice, "fetch_speech", speech)
    monkeypatch.setattr(voice, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(main, "PREVIEW_DIR", tmp_path / "media")
    monkeypatch.setattr(speaker, "play", lambda *a: pytest.fail("Kamera angesprochen"))
    a = main.Announcer(OPTIONS, CLIP, lambda s, d: log.append(s), lambda: 0.0, report_preview=results.append)
    a.run(main.parse(json.dumps({"text": "Hallo", "style": "Sprich tief:", "engine": "tts.kaputt", "voice": "x",
                                 "intro": "weihnachten", "preview": "probe_1",
                                 "fallback": {"engine": "tts.gut", "voice": "B"}})))
    assert asked == [("Sprich tief: Hallo", "tts.kaputt", "x"), ("Hallo", "tts.gut", "B")]
    file = tmp_path / "media" / "probe_1.mp3"
    assert results == [{"name": "probe_1", "datei": str(file), "sekunden": round(speaker.seconds((APP / "weihnachten.aac").read_bytes()) + speaker.seconds(voice.to_clip(CLIP)), 1)}] and file.stat().st_size > 20000
    assert log == []
    assert "preview" not in main.parse('{"text": "x", "preview": "../boese"}')
    bells = (APP / "weihnachten.aac").read_bytes()
    assert b"".join(speaker.iter_hcnetsdk_talk_aac_frames(io.BytesIO(bells + CLIP))) == bells + CLIP


@pytest.mark.parametrize("name", main.INTROS)
def test_every_intro_plays(name):
    clip = (APP / main.INTROS[name]).read_bytes()
    assert main.parse(json.dumps({"text": "x", "intro": name}))["intro"] == name
    assert 1 < speaker.seconds(clip) < 5
    assert b"".join(speaker.iter_hcnetsdk_talk_aac_frames(io.BytesIO(clip + CLIP))) == clip + CLIP

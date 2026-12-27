"""Kamera-Durchsage: Knopf und Status per MQTT in Home Assistant."""
from __future__ import annotations

import json
import logging
import os
import queue
import re
import signal
import threading
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

import speaker
import voice

LOG = logging.getLogger("durchsage")

BASE = "kamera_durchsage"
AVAILABLE = f"{BASE}/available"
COMMAND = f"{BASE}/command"
STATUS = f"{BASE}/status"
DETAILS = f"{BASE}/details"
TEST = f"{BASE}/selftest"
TEST_DETAILS = f"{BASE}/selftest/details"
VOLUME = f"{BASE}/volume"
VOLUME_SET = f"{BASE}/volume/set"
VOLUME_FILE = Path("/data/volume")
VOLUME_MIN, VOLUME_MAX = 10, 100
PREVIEW = f"{BASE}/preview"
PREVIEW_DIR = Path("/media/kamera_durchsage")
INTROS = {"gong": "gong.aac", "weihnachten": "weihnachten.aac", "ostern": "ostern.aac"}
PAUSE_AFTER_ERROR = 60  # Sekunden, damit falsche Zugangsdaten die Kamera nicht sperren

DEVICE = {
    "identifiers": [BASE],
    "name": "Kamera-Durchsage",
    "manufacturer": "wuschel1337",
    "model": "Kamera-Durchsage Add-on",
}


def discovery() -> dict[str, dict]:
    common = {"availability_topic": AVAILABLE, "device": DEVICE}
    return {
        f"homeassistant/button/{BASE}/gong/config": {
            **common,
            "name": "Gong",
            "unique_id": f"{BASE}_gong",
            "default_entity_id": f"button.{BASE}_gong",
            "icon": "mdi:bell-ring",
            "command_topic": COMMAND,
            "payload_press": "gong",
        },
        f"homeassistant/notify/{BASE}/text/config": {
            **common,
            "name": "Durchsage",
            "unique_id": f"{BASE}_text",
            "default_entity_id": f"notify.{BASE}_durchsage",
            "icon": "mdi:bullhorn",
            "command_topic": COMMAND,
            "command_template": '{"text": {{ value | to_json }}}',
        },
        f"homeassistant/number/{BASE}/volume/config": {
            **common,
            "name": "Lautstärke",
            "unique_id": f"{BASE}_volume",
            "default_entity_id": f"number.{BASE}_lautstaerke",
            "icon": "mdi:volume-high",
            "command_topic": VOLUME_SET,
            "state_topic": VOLUME,
            "min": VOLUME_MIN,
            "max": VOLUME_MAX,
            "step": 5,
            "mode": "slider",
            "unit_of_measurement": "%",
        },
        f"homeassistant/button/{BASE}/diagnose/config": {
            **common,
            "name": "Diagnose",
            "unique_id": f"{BASE}_diagnose",
            "default_entity_id": f"button.{BASE}_diagnose",
            "icon": "mdi:stethoscope",
            "entity_category": "diagnostic",
            "command_topic": COMMAND,
            "payload_press": "diagnose",
        },
        f"homeassistant/sensor/{BASE}/status/config": {
            **common,
            "name": "Status",
            "unique_id": f"{BASE}_status",
            "default_entity_id": f"sensor.{BASE}_status",
            "icon": "mdi:bullhorn",
            "state_topic": STATUS,
            "json_attributes_topic": DETAILS,
        },
        f"homeassistant/button/{BASE}/selftest/config": {
            **common,
            "name": "Selbsttest starten",
            "unique_id": f"{BASE}_selftest_start",
            "default_entity_id": f"button.{BASE}_selbsttest_starten",
            "icon": "mdi:shield-search",
            "entity_category": "diagnostic",
            "command_topic": COMMAND,
            "payload_press": "selbsttest",
        },
        f"homeassistant/sensor/{BASE}/selftest/config": {
            **common,
            "name": "Selbsttest",
            "unique_id": f"{BASE}_selftest",
            "default_entity_id": f"sensor.{BASE}_selbsttest",
            "icon": "mdi:shield-check",
            "entity_category": "diagnostic",
            "state_topic": TEST,
            "json_attributes_topic": TEST_DETAILS,
        },
    }


def parse(payload: str) -> dict | None:
    """Befehl lesen: „gong“, „diagnose“, „selbsttest“ oder JSON mit „text“. Alles andere ergibt None."""
    if payload in ("gong", "diagnose", "selbsttest"):
        return {"job": payload}
    try:
        data = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("text"), str) or not data["text"].strip():
        return None
    job = {"job": "text", "text": " ".join(data["text"].split())[:voice.MAX_TEXT],
           "gong": data.get("gong") is True}
    for name in ("voice", "language", "engine", "style"):
        if isinstance(data.get(name), str):
            job[name] = data[name].strip()[:voice.MAX_TEXT]
    if data.get("intro") in INTROS:
        job["intro"] = data["intro"]
    if isinstance(data.get("fallback"), dict):  # Stimme, falls die erste nicht antwortet
        job["fallback"] = {k: v.strip() for k, v in data["fallback"].items()
                           if k in ("voice", "language", "engine") and isinstance(v, str)}
    if isinstance(data.get("preview"), str) and re.fullmatch(r"[a-z0-9_-]{1,40}", data["preview"]):
        job["preview"] = data["preview"]
    return job


def parse_volume(payload: str) -> int | None:
    try:
        value = round(float(payload))
    except (ValueError, OverflowError):
        return None
    return value if VOLUME_MIN <= value <= VOLUME_MAX else None


def load_volume(file: Path) -> int:
    try:
        return parse_volume(file.read_text(encoding="utf-8")) or VOLUME_MAX
    except OSError:
        return VOLUME_MAX


class Announcer:
    """Spielt ab und meldet das Ergebnis. Läuft immer nur einmal gleichzeitig."""

    def __init__(self, options: dict, clip: bytes, report: Callable[[str, dict], None],
                 clock: Callable[[], float] = time.monotonic,
                 report_test: Callable[[str, dict], None] = lambda state, details: None,
                 report_preview: Callable[[dict], None] = lambda result: None) -> None:
        self.host = (options.get("host") or "").strip()
        self.serial = (options.get("serial") or "").strip().upper()
        self.code = (options.get("code") or "").strip()
        self.port = int(options.get("port") or 8000)
        self.clip = clip
        self.speech = {name: (options.get(f"tts_{name}") or "").strip()
                       for name in ("engine", "language", "voice")}
        self.report = report
        self.report_test = report_test
        self.report_preview = report_preview
        self.clock = clock
        self.blocked_until = 0.0
        self.volume = VOLUME_MAX

    @property
    def missing(self) -> list[str]:
        fields = {"IP-Adresse": self.host, "Seriennummer": self.serial, "Prüfcode": self.code}
        return [name for name, value in fields.items() if not value]

    def report_idle(self) -> None:
        if self.missing:
            self.report("Einrichtung fehlt", {"fehlt": ", ".join(self.missing)})
        else:
            self.report("Bereit", {})

    def run(self, job: dict) -> None:
        if job["job"] == "selbsttest":
            self.selftest()
            return
        if "preview" in job:
            self.preview(job)
            return
        if self.missing:
            self.report_idle()
            return
        wait = self.blocked_until - self.clock()
        if wait > 0:
            LOG.warning("Nach dem Fehler noch %d s Pause", wait)
            self.report("Pause nach Fehler", {"sekunden": int(wait) + 1})
            return
        if job["job"] == "diagnose":
            self.diagnose()
        elif job["job"] == "text":
            self.say(job)
        else:
            self.announce(self.clip)

    def hide_code(self, text: str) -> str:
        return text.replace(self.code, "***")

    def diagnose(self) -> None:
        self.report("Diagnose läuft", {})
        try:
            found = speaker.diagnose(self.host, self.serial, self.code, self.clip, self.port,
                                     lambda text: LOG.info("Diagnose: %s", self.hide_code(text)))
        except Exception as error:
            text = self.hide_code(f"{type(error).__name__}: {error}")
            LOG.error("Diagnose abgebrochen: %s", text)
            self.report("Fehler", {"fehler": text})
            return
        finally:
            self.blocked_until = self.clock() + PAUSE_AFTER_ERROR
        LOG.info("Diagnose fertig, funktioniert: %s", found or "keine Variante")
        self.report("Diagnose fertig", {"funktioniert": found or "keine Variante"})

    def selftest(self) -> None:
        """Der ganze Weg einer Durchsage, nur ohne Ton: Stimme holen, umwandeln, zur Kamera senden.

        Meldet sich nur im eigenen Sensor, der Status der letzten Durchsage bleibt stehen.
        """
        if not self.missing and self.blocked_until > self.clock():
            return  # Kamera hat gerade Pause, das letzte Ergebnis gilt weiter
        details = {"zeitpunkt": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        step = "Einrichtung"
        try:
            if self.missing:
                raise RuntimeError("es fehlt: " + ", ".join(self.missing))
            step = "Sprachausgabe"
            speech = voice.to_clip(voice.fetch_speech("Selbsttest", **self.speech))
            silent = voice.scale(speech, 0)
            step = "Kamera"
            speaker.play(self.host, self.serial, self.code, silent, self.port)
        except Exception as error:
            if step == "Kamera":
                self.blocked_until = self.clock() + PAUSE_AFTER_ERROR
            text = f"{step}: {type(error).__name__}: {error}"
            text = self.hide_code(text) if self.code else text
            LOG.error("Selbsttest fehlgeschlagen: %s", text)
            self.report_test("fehler", {**details, "fehler": text[:250]})
            return
        LOG.info("Selbsttest ok")
        self.report_test("ok", details)

    def build(self, job: dict) -> bytes:
        """Vorspann und gesprochener Text als ein Clip."""
        speech = {k: job.get(k) or v for k, v in self.speech.items()}
        if job.get("style"):
            speech["style"] = job["style"]
        try:
            clip = voice.clip(job["text"], **speech)
        except Exception as error:
            if not job.get("fallback"):
                raise
            LOG.warning("Ersatzstimme, die erste antwortet nicht: %s", error)
            clip = voice.clip(job["text"], **{k: job["fallback"].get(k, "") for k in self.speech})
        intro = job.get("intro") or ("gong" if job["gong"] else "")
        if intro == "gong":
            return self.clip + clip
        return (Path(__file__).parent / INTROS[intro]).read_bytes() + clip if intro else clip

    def preview(self, job: dict) -> None:
        """Nur eine Datei zum Anhören schreiben, die Kamera bleibt still."""
        file = PREVIEW_DIR / f"{job['preview']}.mp3"
        try:
            clip = self.build(job)
            seconds = round(speaker.seconds(clip), 1)
            data = voice.to_mp3(clip)
            PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        except Exception as error:
            LOG.error("Vorschau fehlgeschlagen: %s", error)
            self.report_preview({"name": job["preview"], "fehler": f"{type(error).__name__}: {error}"[:250]})
            return
        LOG.info("Vorschau geschrieben: %s", file)
        self.report_preview({"name": job["preview"], "datei": str(file), "sekunden": seconds})

    def say(self, job: dict) -> None:
        self.report("Bereitet vor", {"text": job["text"]})
        try:
            clip = self.build(job)
        except Exception as error:  # die Kamera war noch nicht beteiligt, also keine Pause
            text = self.hide_code(f"{type(error).__name__}: {error}")
            LOG.error("Text nicht gesprochen: %s", text)
            self.report("Fehler", {"fehler": text, "text": job["text"]})
            return
        self.announce(clip, {"text": job["text"]})

    def announce(self, clip: bytes, info: dict | None = None) -> None:
        info = info or {}
        self.report("Spielt ab", info)
        started = time.monotonic()
        try:
            clip = voice.scale(clip, self.volume)
        except Exception as error:  # dann lieber in voller Lautstärke als gar nicht
            LOG.warning("Lautstärke nicht angepasst: %s", error)
        try:
            volume = speaker.play(self.host, self.serial, self.code, clip, self.port)
        except Exception as error:
            self.blocked_until = self.clock() + PAUSE_AFTER_ERROR
            text = self.hide_code(f"{type(error).__name__}: {error}")
            LOG.error("Abspielen fehlgeschlagen: %s", text)
            self.report("Fehler", {"fehler": text, **info})
            return
        seconds = round(time.monotonic() - started, 1)
        LOG.info("Abgespielt in %s s, Lautstärke %s %%, Kamera %s", seconds, self.volume, volume)
        self.report("Abgespielt", {"dauer_s": seconds, "lautstaerke": self.volume,
                                    "lautstaerke_kamera": volume, **info})


def mqtt_service() -> dict:
    """Zugangsdaten des MQTT-Brokers vom Supervisor holen."""
    request = urllib.request.Request(
        "http://supervisor/services/mqtt",
        headers={"Authorization": f"Bearer {os.environ['SUPERVISOR_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=10) as reply:
        return json.load(reply)["data"]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    options = json.loads(Path("/data/options.json").read_text(encoding="utf-8"))
    clip = (Path(__file__).parent / "gong.aac").read_bytes()
    service = mqtt_service()

    jobs: queue.SimpleQueue[dict] = queue.SimpleQueue()
    busy = threading.Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def report(state: str, details: dict) -> None:
        client.publish(DETAILS, json.dumps(details, ensure_ascii=False), qos=1, retain=True)
        client.publish(STATUS, state, qos=1, retain=True)

    def report_test(state: str, details: dict) -> None:
        client.publish(TEST_DETAILS, json.dumps(details, ensure_ascii=False), qos=1, retain=True)
        client.publish(TEST, state, qos=1, retain=True)

    def report_preview(result: dict) -> None:
        client.publish(PREVIEW, json.dumps(result, ensure_ascii=False), qos=1)

    announcer = Announcer(options, clip, report, report_test=report_test, report_preview=report_preview)
    announcer.volume = load_volume(VOLUME_FILE)

    def on_connect(_client, _userdata, _flags, reason, _properties) -> None:
        if reason.is_failure:
            LOG.error("MQTT-Anmeldung abgelehnt: %s", reason)
            return
        for topic, payload in discovery().items():
            client.publish(topic, json.dumps(payload, ensure_ascii=False), qos=1, retain=True)
        client.subscribe([(COMMAND, 0), (VOLUME_SET, 0)])
        client.publish(VOLUME, announcer.volume, qos=1, retain=True)
        client.publish(AVAILABLE, "online", qos=1, retain=True)
        announcer.report_idle()
        LOG.info("Mit MQTT verbunden")

    def on_message(_client, _userdata, message) -> None:
        if message.topic == VOLUME_SET:
            value = parse_volume(message.payload.decode("utf-8", "replace"))
            if value is None or message.retain:
                return
            announcer.volume = value
            try:
                VOLUME_FILE.write_text(str(value), encoding="utf-8")
            except OSError as error:
                LOG.warning("Lautstärke nicht gespeichert: %s", error)
            client.publish(VOLUME, value, qos=1, retain=True)
            return
        job = parse(message.payload.decode("utf-8", "replace"))
        if message.retain or job is None:
            return  # gespeicherte Befehle nie nachholen, z. B. nach einem Neustart
        if busy.is_set():
            LOG.info("Es läuft schon eine Durchsage, Druck ignoriert")
            return
        busy.set()
        jobs.put(job)

    def stop(*_args) -> None:
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    client.on_connect = on_connect
    client.on_message = on_message
    if service.get("username"):
        client.username_pw_set(service["username"], service.get("password"))
    if service.get("ssl"):
        client.tls_set()
    client.will_set(AVAILABLE, "offline", qos=1, retain=True)
    client.connect_async(service["host"], int(service["port"]), keepalive=60)
    client.loop_start()
    if announcer.missing:
        LOG.warning("Noch nicht eingerichtet, es fehlt: %s", ", ".join(announcer.missing))
    try:
        while True:
            job = jobs.get()
            try:
                announcer.run(job)
            finally:
                busy.clear()
    finally:
        client.publish(AVAILABLE, "offline", qos=1, retain=True).wait_for_publish(3)
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
